"""Bevölkerungs-Cache: Roundtrip, Determinismus und Sidecar-Abbruch (Ticket #11.2).

Alle Tests treiben den Export mit der Fixture-Bevölkerung (TK 2023) und
``tmp_path``; es gibt keine Assertion gegen ``data/`` (DoR-Regel). Die
Grössenwerte aus gh-pages-vorschlag.md §9.1 sind Mess-Orakel, keine
Requirements — gebunden wird nur Code-Verhalten.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from steuerschweiz.aggregation import fuehre_aus, lade_aus_npz, vergleiche
from steuerschweiz.aggregation.szenario import (
    datenstand_hash,
    erstelle_szenario,
    kalibrierungsstand,
)
from steuerschweiz.bevoelkerung import (
    FELDER,
    GeneratorDaten,
    als_engine_eingabe,
    erzeuge,
    exportiere,
    lade_sidecar,
    seitenwagen,
)
from steuerschweiz.bevoelkerung.npz_export import NpzFehler
from steuerschweiz.daten import lade_daten
from steuerschweiz.daten.schema import SzenarioVorgabe

ERZEUGT = datetime(2026, 12, 2, 12, 0)


def _export(lauf: Any, ziel: Path) -> Any:
    return exportiere(
        lauf.bevoelkerung,
        ziel,
        datenstand_hash=datenstand_hash(lauf.datenstand, lauf.kalibrierung),
        kalibrierungsstand=kalibrierungsstand(lauf.kalibrierung),
        erzeugt_am=ERZEUGT,
    )


def _assert_dataclass_gleich(links: Any, rechts: Any, pfad: str = "") -> None:
    """Vergleicht verschachtelte Dataclasses und Numpy-Arrays bitgenau."""

    assert type(links) is type(rechts), pfad
    for feld in fields(type(links)):
        hier = f"{pfad}.{feld.name}" if pfad else feld.name
        a = getattr(links, feld.name)
        b = getattr(rechts, feld.name)
        if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
            assert isinstance(a, np.ndarray) and isinstance(b, np.ndarray), hier
            assert a.dtype == b.dtype, hier
            assert np.array_equal(a, b), hier
        elif is_dataclass(a) and not isinstance(a, type):
            _assert_dataclass_gleich(a, b, hier)
        else:
            assert a == b, hier


def _szenario(lauf: Any) -> Any:
    tarife = [tarif.model_dump(mode="json") for tarif in lauf.datenstand.tarife.tarife]
    stufen = tarife[0]["stufen"]
    assert isinstance(stufen, list)
    stufen[1]["satz"] = 4.5
    aenderung = SzenarioVorgabe.model_validate({"beschreibung": "Cache-Test", "tarife": tarife})
    return erstelle_szenario("cache", aenderung, lauf, erstellt_am=ERZEUGT)


def test_roundtrip_engine_eingabe_ist_bitidentisch(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    ziel = tmp_path / "bevoelkerung.npz"
    _export(lauf, ziel)

    geladen = lade_aus_npz(ziel, basis=fixture_basis)

    _assert_dataclass_gleich(
        als_engine_eingabe(lauf.bevoelkerung), als_engine_eingabe(geladen.bevoelkerung)
    )
    for feld in ("typ", "erwachsene", "kinder", "dezil", "gewicht", "gemeinde"):
        links = getattr(lauf.bevoelkerung.haushalte, feld)
        rechts = getattr(geladen.bevoelkerung.haushalte, feld)
        assert links.dtype == rechts.dtype, feld
        assert np.array_equal(links, rechts), feld
    assert geladen.anzahl_haushalte == lauf.anzahl_haushalte
    assert geladen.anzahl_personen == lauf.anzahl_personen
    assert geladen.bevoelkerung.seed == lauf.bevoelkerung.seed
    assert geladen.bevoelkerung.dezilgrenzen == lauf.bevoelkerung.dezilgrenzen


def test_roundtrip_vergleiche_liefert_identische_berichtswerte(
    fixture_basis: Path, tmp_path: Path
) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    ziel = tmp_path / "bevoelkerung.npz"
    _export(lauf, ziel)
    geladen = lade_aus_npz(ziel, basis=fixture_basis)
    szenario = _szenario(lauf)

    direkt = vergleiche(lauf, szenario)
    aus_cache = vergleiche(geladen, szenario)

    _assert_dataclass_gleich(direkt.bericht, aus_cache.bericht)
    assert direkt.messung == aus_cache.messung
    assert direkt.metriken == aus_cache.metriken
    assert direkt.aenderungen == aus_cache.aenderungen
    assert direkt.datenstand_hash == aus_cache.datenstand_hash
    assert direkt.kalibrierungsstand == aus_cache.kalibrierungsstand


def test_npz_enthaelt_genau_den_dokumentierten_array_satz(
    fixture_basis: Path, tmp_path: Path
) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    ziel = tmp_path / "bevoelkerung.npz"
    ergebnis = _export(lauf, ziel)

    with np.load(ziel, allow_pickle=False) as archiv:
        assert set(archiv.files) == set(FELDER)
        for name in FELDER:
            array = archiv[name]
            erwartet = (
                np.float64
                if name in {"einkommen", "uebrige_einkuenfte", "gewicht", "dezilgrenzen"}
                else np.int64
            )
            assert array.dtype == erwartet, name
        assert archiv["erwerbsstatus"].shape == (lauf.anzahl_haushalte, 2)

    assert ergebnis.sidecar.sha256 == sha256(ziel.read_bytes()).hexdigest()
    assert ergebnis.roh_bytes > 0
    assert ergebnis.datei_bytes > 0


def test_sidecar_traegt_provenienz(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    ziel = tmp_path / "bevoelkerung.npz"
    _export(lauf, ziel)

    sidecar = lade_sidecar(ziel)

    assert seitenwagen(ziel).is_file()
    assert sidecar.seed == lauf.bevoelkerung.seed
    assert sidecar.anzahl_haushalte == lauf.anzahl_haushalte
    assert sidecar.anzahl_personen == lauf.anzahl_personen
    assert sidecar.datenstand_hash == datenstand_hash(lauf.datenstand, lauf.kalibrierung)
    assert sidecar.kalibrierungsstand == kalibrierungsstand(lauf.kalibrierung)
    assert sidecar.erzeugt_am == ERZEUGT


def test_gleicher_seed_byte_identisch_und_anderer_seed_abweichend(
    fixture_basis: Path, daten: GeneratorDaten, tmp_path: Path
) -> None:
    stand = lade_daten("TK", 2023, basis=fixture_basis)
    hash_wert = datenstand_hash(stand, None)
    kalibrierung = kalibrierungsstand(None)

    links = erzeuge(daten, haushalte=40, seed=7)
    rechts = erzeuge(daten, haushalte=40, seed=7)
    anders = erzeuge(daten, haushalte=40, seed=8)
    pfade = [tmp_path / name for name in ("links.npz", "rechts.npz", "anders.npz")]
    for bevoelkerung, pfad in zip((links, rechts, anders), pfade, strict=True):
        exportiere(
            bevoelkerung,
            pfad,
            datenstand_hash=hash_wert,
            kalibrierungsstand=kalibrierung,
            erzeugt_am=ERZEUGT,
        )

    hashes = [sha256(pfad.read_bytes()).hexdigest() for pfad in pfade]
    assert hashes[0] == hashes[1]
    assert hashes[0] != hashes[2]


def test_fehlender_sidecar_bricht_ab(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    ziel = tmp_path / "bevoelkerung.npz"
    _export(lauf, ziel)
    seitenwagen(ziel).unlink()

    with pytest.raises(NpzFehler, match="Datei fehlt"):
        lade_aus_npz(ziel, basis=fixture_basis)


def test_fehlendes_sidecar_pflichtfeld_bricht_ab(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    ziel = tmp_path / "bevoelkerung.npz"
    _export(lauf, ziel)
    neben = seitenwagen(ziel)
    inhalt = yaml.safe_load(neben.read_text(encoding="utf-8"))
    del inhalt["seed"]
    neben.write_text(yaml.safe_dump(inhalt, sort_keys=False), encoding="utf-8")

    with pytest.raises(NpzFehler, match="Pflichtwert fehlt"):
        lade_aus_npz(ziel, basis=fixture_basis)


def test_abweichende_sha256_bricht_ab(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    ziel = tmp_path / "bevoelkerung.npz"
    _export(lauf, ziel)
    ziel.write_bytes(ziel.read_bytes() + b"\0")

    with pytest.raises(NpzFehler, match="SHA-256"):
        lade_aus_npz(ziel, basis=fixture_basis)


def test_abweichender_datenstand_bricht_ab(
    fixture_basis: Path, fixture_kopie: Path, tmp_path: Path
) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    ziel = tmp_path / "bevoelkerung.npz"
    _export(lauf, ziel)

    tarife = fixture_kopie / "tk" / "2023" / "tarife.yaml"
    tarife.write_text(
        tarife.read_text(encoding="utf-8").replace("stand: 2023-01-01", "stand: 2023-02-01"),
        encoding="utf-8",
    )

    with pytest.raises(NpzFehler, match="anderen Datenstand"):
        lade_aus_npz(ziel, basis=fixture_kopie)
