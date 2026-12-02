"""Browser-Worker-Naht: Manifest, Slice-Transfer und Merge (Ticket #11.4).

Testdesign QA: Versionen exakt gepinnt; Slices gehen einmal per transferable
ArrayBuffer in den Worker, Folge-Anfragen tragen keine Bevölkerungs-Arrays,
und keine Anfrage mutiert die Arrays. Der Merge ist eine Python-Funktion und
trifft den Volllauf im NFR-001-Massstab (CHF 0.01 je Berichtswert).

Keine Assertion gegen ``data/`` oder die 700k-NPZ: alle Läufe nutzen den
Fixture-Kanton ``TK`` und eine im Test exportierte NPZ (DoR-Regel).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import fields, is_dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from steuerschweiz.aggregation import (
    Lauf,
    als_json,
    datenstand_hash,
    erstelle_szenario,
    fuehre_aus,
    kalibrierungsstand,
    vergleiche,
)
from steuerschweiz.aggregation.teilaggregate import Teilaggregat
from steuerschweiz.bevoelkerung import exportiere
from steuerschweiz.browser import (
    Arbeiter,
    ManifestFehler,
    ProtokollFehler,
    Segment,
    anfrage,
    lade_haupt,
    lade_manifest,
    pruefe_anfrage,
    segment_nachricht,
    transfer_liste,
)
from steuerschweiz.browser.protokoll import SEGMENT_FELDER
from steuerschweiz.daten.schema import SzenarioAenderung

TOLERANZ_CHF = 0.01
ERZEUGT = datetime(2026, 12, 2, 12, 0)
STATIC = Path(__file__).resolve().parents[1] / "src/steuerschweiz/web/static/browser"


@pytest.fixture
def lauf(fixture_basis: Path) -> Lauf:
    """Kleiner Volllauf des Fixture-Kantons TK (keine data/-Inhalte)."""

    return fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=240, seed=17)


@pytest.fixture
def szenario(lauf: Lauf):
    """Reines Tarifstufen-Szenario mit einer geänderten Stufe."""

    tarife = list(lauf.datenstand.tarife.tarife)
    stufen = list(tarife[0].stufen)
    stufen[1] = stufen[1].model_copy(update={"satz": stufen[1].satz + 0.5})
    tarife[0] = tarife[0].model_copy(update={"stufen": tuple(stufen)})
    return erstelle_szenario(
        "merge",
        SzenarioAenderung(tarife=tuple(tarife)),
        lauf,
        erstellt_am=ERZEUGT,
    )


@pytest.fixture
def haupt(lauf: Lauf, fixture_basis: Path, tmp_path: Path):
    """NPZ-Fixture im tmp-Verzeichnis plus drei Segmente."""

    ziel = tmp_path / "bevoelkerung.npz"
    exportiere(
        lauf.bevoelkerung,
        ziel,
        datenstand_hash=datenstand_hash(lauf.datenstand, lauf.kalibrierung),
        kalibrierungsstand=kalibrierungsstand(lauf.kalibrierung),
        erzeugt_am=ERZEUGT,
    )
    return lade_haupt(ziel, basis=fixture_basis, anzahl_worker=3)


def _arbeiter(haupt: Any) -> list[Arbeiter]:
    return [
        Arbeiter(
            datenstand=haupt.quelle.datenstand,
            segment=segment,
            typ_anzahl=haupt.typ_anzahl,
            schwelle=haupt.quelle.gewinn_schwelle_chf,
        )
        for segment in haupt.segmente
    ]


def _assert_gleich(links: Any, rechts: Any, pfad: str = "") -> None:
    """Vergleicht Dataclasses, Sequenzen und Zahlen (Flucht CHF 0.01)."""

    if isinstance(links, float) or isinstance(rechts, float):
        assert abs(float(links) - float(rechts)) <= TOLERANZ_CHF, pfad
        return
    if is_dataclass(links) and not isinstance(links, type):
        assert is_dataclass(rechts) and type(links) is type(rechts), pfad
        for feld in fields(type(links)):
            _assert_gleich(
                getattr(links, feld.name),
                getattr(rechts, feld.name),
                f"{pfad}.{feld.name}" if pfad else feld.name,
            )
        return
    if isinstance(links, dict):
        assert isinstance(rechts, dict), pfad
        assert set(links) == set(rechts), pfad
        for schluessel in links:
            _assert_gleich(links[schluessel], rechts[schluessel], f"{pfad}.{schluessel}")
        return
    if isinstance(links, Sequence) and not isinstance(links, (str, bytes)):
        assert isinstance(rechts, Sequence) and not isinstance(rechts, (str, bytes)), pfad
        assert len(links) == len(rechts), pfad
        for index, (a, b) in enumerate(zip(links, rechts, strict=True)):
            _assert_gleich(a, b, f"{pfad}[{index}]")
        return
    assert links == rechts, pfad


def test_manifest_pinnt_versionen_exakt() -> None:
    manifest = lade_manifest()
    assert manifest.pyodide == "314.0.8"
    assert manifest.numpy == "2.4.6"
    assert manifest.pydantic == "2.12.5"
    assert manifest.pydantic_core == "2.41.5"
    assert manifest.pyyaml == "6.0.3"
    assert manifest.meta == "Live im Browser, Pyodide 314.0.8, numpy 2.4.6"
    assert "v314.0.8" in manifest.pyodide_url


def test_manifest_lehnt_bereichsangabe_ab(tmp_path: Path) -> None:
    inhalt = json.loads((STATIC / "manifest.json").read_text(encoding="utf-8"))
    inhalt["numpy"] = ">=2.4"
    pfad = tmp_path / "manifest.json"
    pfad.write_text(json.dumps(inhalt), encoding="utf-8")
    with pytest.raises(ManifestFehler, match="exakte Version"):
        lade_manifest(pfad)


def test_meta_string_muss_zu_versionen_passen(tmp_path: Path) -> None:
    inhalt = json.loads((STATIC / "manifest.json").read_text(encoding="utf-8"))
    inhalt["meta"] = "Live im Browser"
    pfad = tmp_path / "manifest.json"
    pfad.write_text(json.dumps(inhalt), encoding="utf-8")
    with pytest.raises(ManifestFehler, match="passt nicht"):
        lade_manifest(pfad)


def test_js_hat_keine_eigene_versionskopie() -> None:
    """Versionen stehen nur im Manifest; Worker und Loader lesen sie zur Laufzeit."""

    for name in ("pyodide-worker.js", "pyodide-loader.js"):
        quelle = (STATIC / name).read_text(encoding="utf-8")
        assert "314.0.8" not in quelle
        assert "2.4.6" not in quelle


def test_slice_transfer_einmalig_und_unveraendert(haupt: Any) -> None:
    segment: Segment = haupt.segmente[1]
    arrays = segment.arrays()
    nachricht = segment_nachricht(segment)
    transfer = transfer_liste(segment)

    assert nachricht["typ"] == "segment"
    assert set(transfer) == set(SEGMENT_FELDER)
    for name in transfer:
        assert arrays[name].flags.c_contiguous
        assert nachricht["arrays"][name].nbytes > 0

    kopie = Segment.aus_nachricht(nachricht)
    for name in SEGMENT_FELDER:
        assert np.array_equal(kopie.arrays()[name], arrays[name]), name
        assert kopie.arrays()[name].dtype == arrays[name].dtype, name

    vorher = {name: arrays[name].copy() for name in SEGMENT_FELDER}
    arbeiter = _arbeiter(haupt)[1]
    arbeiter.rechne(None)
    for name in SEGMENT_FELDER:
        assert np.array_equal(segment.arrays()[name], vorher[name]), name

    folge = anfrage({"kanton": "TK"}, kennung=7)
    assert "arrays" not in folge and "transfer" not in folge
    pruefe_anfrage(folge)
    with pytest.raises(ProtokollFehler):
        pruefe_anfrage({"typ": "rechne", "arrays": {}})


def test_transfer_liste_lehnt_skalare_ab(haupt: Any) -> None:
    """Nur echte Arrays sind transferierbar; ein Skalar ist ein Protokollfehler."""

    segment: Segment = haupt.segmente[0]
    skalar = replace(segment, eingabe=replace(segment.eingabe, verheiratet=np.array(True)))
    with pytest.raises(ProtokollFehler, match="ndim"):
        transfer_liste(skalar)


def test_merge_trifft_volllauf(haupt: Any, lauf: Lauf, szenario: Any) -> None:
    arbeiter = _arbeiter(haupt)
    teile = [a.rechne(szenario) for a in arbeiter]

    assert sum(teil.anzahl_haushalte for teil in teile) == lauf.anzahl_haushalte
    assert all(teil.anzahl_haushalte > 0 for teil in teile)

    gemerged = haupt.teile_zusammen(teile, szenario)
    voll = vergleiche(lauf, szenario)

    assert gemerged.bericht is None
    assert gemerged.szenario == voll.szenario
    assert gemerged.aenderungen == voll.aenderungen
    assert gemerged.datenstand_hash == voll.datenstand_hash
    _assert_gleich(gemerged.messung, voll.messung, "messung")
    _assert_gleich(gemerged.metriken, voll.metriken, "metriken")

    # Dieselbe JSON-Funktion wie die API konsumiert beide Ergebnisse.
    _assert_gleich(
        als_json(lauf, ergebnis=gemerged),
        als_json(lauf, ergebnis=voll),
        "json",
    )


def test_merge_ueber_json_antwort_der_worker(haupt: Any, lauf: Lauf, szenario: Any) -> None:
    """Der Worker überträgt nur die JSON-Fassung; der Merge baut sie zurück."""

    teile = [Teilaggregat.aus_dict(a.rechne(szenario).als_dict()) for a in _arbeiter(haupt)]
    gemerged = haupt.teile_zusammen([teil.als_dict() for teil in teile], szenario)
    _assert_gleich(gemerged.metriken, vergleiche(lauf, szenario).metriken, "metriken")


def test_invarianten_cache_bleibt_warm(haupt: Any) -> None:
    arbeiter = _arbeiter(haupt)[0]
    assert arbeiter.cache.fehlschlaege == 1  # Baseline beim Laden gerechnet
    assert arbeiter.cache.treffer == 0
    arbeiter.rechne(None)
    assert arbeiter.cache.fehlschlaege == 1
    assert arbeiter.cache.treffer == 1
    arbeiter.rechne(None)
    assert arbeiter.cache.fehlschlaege == 1
    assert arbeiter.cache.treffer == 2


def test_lade_haupt_teilt_die_bevoelkerung_vollstaendig(haupt: Any, lauf: Lauf) -> None:
    assert haupt.quelle.anzahl_haushalte == lauf.anzahl_haushalte
    assert len(haupt.segmente) == 3
    assert haupt.arbeiter_parameter() == {
        "kanton": "TK",
        "jahr": 2023,
        "typ_anzahl": len(haupt.quelle.haushaltstypen),
        "schwelle": haupt.quelle.gewinn_schwelle_chf,
    }
