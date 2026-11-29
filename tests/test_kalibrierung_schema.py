"""``kalibrierung.yaml``: Schema, Pflichtwerte und Lader (FR-016(f), FR-027, FR-029)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml

from steuerschweiz.daten import Datenfehler, lade_kalibrierung, schreibe_kalibrierung
from steuerschweiz.daten.schema import KALIBRIERUNGSHEBEL, Hebel, Kalibrierung


def _hebel(hebel: str, **werte: object) -> dict[str, object]:
    daten: dict[str, object] = {
        "id": hebel,
        "quelle": f"{hebel}.csv#feld",
        "anker": ["a"],
        "start": 1.0,
        "wert": 1.02,
        "schritte": 2,
    }
    daten.update(werte)
    return daten


def _inhalt(**werte: object) -> dict[str, object]:
    daten: dict[str, object] = {
        "quelle": "Test",
        "referenzjahr": 2023,
        "stand": "2023-01-01",
        "status": "verbindlich",
        "kanton": "TK",
        "verfahren": "Testverfahren",
        "dauer_sekunden": 1.5,
        "hebel": [_hebel(hebel) for hebel in KALIBRIERUNGSHEBEL],
        "protokoll": [
            {
                "schritt": 0,
                "hebel": "einkommensverteilung",
                "faktor": 1.0,
                "abweichungen": {"a": -0.10},
            }
        ],
        "befund": [{"anker": "a", "abweichung": -0.04, "bemerkung": ""}],
    }
    daten.update(werte)
    return daten


def _schreibe(pfad: Path, inhalt: dict[str, object]) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(yaml.safe_dump(inhalt, sort_keys=False), encoding="utf-8")


def _pfad(basis: Path) -> Path:
    return basis / "tk" / "2023" / "kalibrierung.yaml"


def test_lader_liest_faktoren_und_protokoll(tmp_path: Path) -> None:
    _schreibe(_pfad(tmp_path), _inhalt())

    kalibrierung = lade_kalibrierung("TK", 2023, basis=tmp_path)

    assert kalibrierung is not None
    assert kalibrierung.faktoren()["einkommensverteilung"] == pytest.approx(1.02)
    assert all(hebel.start == 1.0 for hebel in kalibrierung.hebel)
    assert all(hebel.schritte == 2 for hebel in kalibrierung.hebel)
    assert kalibrierung.protokoll[0].abweichungen == {"a": -0.10}


def test_fehlende_datei_ist_unkalibriert(tmp_path: Path) -> None:
    assert lade_kalibrierung("TK", 2023, basis=tmp_path) is None

    with pytest.raises(Datenfehler, match="kalibrierung.yaml"):
        lade_kalibrierung("TK", 2023, basis=tmp_path, pflicht=True)


def test_unvollstaendiges_hebel_set_bricht_ab(tmp_path: Path) -> None:
    inhalt = _inhalt()
    inhalt["hebel"] = [_hebel(hebel) for hebel in KALIBRIERUNGSHEBEL[:-1]]
    _schreibe(_pfad(tmp_path), inhalt)

    with pytest.raises(Datenfehler, match="Hebel-Set unvollständig"):
        lade_kalibrierung("TK", 2023, basis=tmp_path)


def test_fehlende_quelle_je_hebel_bricht_ab(tmp_path: Path) -> None:
    inhalt = _inhalt()
    hebel = _hebel("einkommensverteilung")
    del hebel["quelle"]
    inhalt["hebel"] = [hebel, *[_hebel(name) for name in KALIBRIERUNGSHEBEL[1:]]]
    _schreibe(_pfad(tmp_path), inhalt)

    with pytest.raises(Datenfehler, match="quelle"):
        lade_kalibrierung("TK", 2023, basis=tmp_path)


def test_fehlender_startwert_bricht_ab(tmp_path: Path) -> None:
    inhalt = _inhalt()
    hebel = _hebel("einkommensverteilung")
    del hebel["start"]
    inhalt["hebel"] = [hebel, *[_hebel(name) for name in KALIBRIERUNGSHEBEL[1:]]]
    _schreibe(_pfad(tmp_path), inhalt)

    with pytest.raises(Datenfehler, match="start"):
        lade_kalibrierung("TK", 2023, basis=tmp_path)


def test_falscher_kanton_bricht_ab(tmp_path: Path) -> None:
    _schreibe(_pfad(tmp_path), _inhalt(kanton="ZH"))

    with pytest.raises(Datenfehler, match="Kanton"):
        lade_kalibrierung("TK", 2023, basis=tmp_path)


def test_schreiben_und_lesen_ist_ein_roundtrip(tmp_path: Path) -> None:
    kalibrierung = Kalibrierung(
        quelle="Test",
        referenzjahr=2023,
        stand=date(2023, 1, 1),
        kanton="TK",
        verfahren="Testverfahren",
        dauer_sekunden=2.0,
        hebel=tuple(
            Hebel(
                id=hebel,
                quelle="Test#feld",
                anker=("a",),
                start=1.0,
                wert=1.01,
                schritte=1,
            )
            for hebel in KALIBRIERUNGSHEBEL
        ),
        protokoll=(),
        befund=(),
    )
    pfad = _pfad(tmp_path)

    schreibe_kalibrierung(pfad, kalibrierung)
    gelesen = lade_kalibrierung("TK", 2023, basis=tmp_path)

    assert gelesen == kalibrierung
