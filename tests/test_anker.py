"""Anker-Schema, Lader und Abweichungsurteil (FR-016, NFR-012)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from steuerschweiz.daten import Datenfehler, lade_anker
from steuerschweiz.daten.cli import main as validate_main
from steuerschweiz.daten.schema import Anker, AnkerDatei
from steuerschweiz.engine import Totale
from steuerschweiz.kalibrierung import AnkerFehler, abweichung, gleiche_ab


def ordner(pfad: Path) -> Path:
    return pfad / "tk" / "2023"


def schreibe(pfad: Path, text: str) -> None:
    pfad.write_text(text, encoding="utf-8")


def lese(pfad: Path) -> str:
    return pfad.read_text(encoding="utf-8")


def test_anker_laedt_quelle_jahr_und_luecke(fixture_basis: Path) -> None:
    datei = lade_anker("TK", 2023, basis=fixture_basis)

    assert [anker.id for anker in datei.zeilen] == [
        "tk_dbst",
        "tk_kanton",
        "tk_gemeinde",
        "tk_sv_an",
        "tk_sv_ag",
        "tk_kommend",
    ]
    assert all(anker.quelle for anker in datei.zeilen)
    assert all(anker.stand == date(2023, 1, 1) for anker in datei.zeilen)
    luecke = next(anker for anker in datei.zeilen if anker.id == "tk_sv_an")
    assert luecke.status == "luecke"
    assert luecke.wert_chf is None
    assert luecke.bemerkung
    kommend = next(anker for anker in datei.zeilen if anker.id == "tk_kommend")
    assert kommend.status == "kommend"
    assert kommend.wert_chf is None


def test_belegter_anker_ohne_wert_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "anker.csv"
    schreibe(pfad, lese(pfad).replace(",80000,", ",,", 1))

    with pytest.raises(Datenfehler) as ausnahme:
        lade_anker("TK", 2023, basis=fixture_kopie)

    assert "wert_chf" in str(ausnahme.value)


def test_doppelte_anker_id_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "anker.csv"
    schreibe(pfad, lese(pfad).replace("tk_kanton", "tk_dbst"))

    with pytest.raises(Datenfehler) as ausnahme:
        lade_anker("TK", 2023, basis=fixture_kopie)

    assert "Anker-ID kommt mehrfach vor" in str(ausnahme.value)


def test_proxy_jahr_muss_zum_jahr_passen(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "anker.csv"
    schreibe(pfad, lese(pfad).replace(",2023,,2023-01-01", ",2023,2022,2023-01-01", 1))

    with pytest.raises(Datenfehler) as ausnahme:
        lade_anker("TK", 2023, basis=fixture_kopie)

    assert "proxy_jahr" in str(ausnahme.value)


def test_toleranz_ueber_5_prozent_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "anker.csv"
    schreibe(pfad, lese(pfad).replace(",0.05,", ",0.5,", 1))

    with pytest.raises(Datenfehler) as ausnahme:
        lade_anker("TK", 2023, basis=fixture_kopie)

    assert "Toleranz" in str(ausnahme.value)


def test_validate_prueft_die_anker_tafel(
    fixture_basis: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert validate_main(["--basis", str(fixture_basis), "--kanton", "TK", "--jahr", "2023"]) == 0
    assert "Anker-Tafel gültig: 6 Anker." in capsys.readouterr().out


def test_validate_bricht_bei_fehlender_anker_tafel_ab(
    fixture_kopie: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (ordner(fixture_kopie) / "anker.csv").unlink()

    assert validate_main(["--basis", str(fixture_kopie), "--kanton", "TK", "--jahr", "2023"]) == 1
    assert "anker.csv" in capsys.readouterr().err


def _totale(**werte: float) -> Totale:
    felder = {
        "bund_dbst": 0.0,
        "kanton_einkommen": 0.0,
        "gemeinde_einkommen": 0.0,
        "kanton_vermoegen": 0.0,
        "gemeinde_vermoegen": 0.0,
        "ahv_an": 0.0,
        "ahv_ag": 0.0,
        "alv_an": 0.0,
        "alv_ag": 0.0,
        "uvg_an": 0.0,
        "uvg_ag": 0.0,
        "ktg_an": 0.0,
        "ktg_ag": 0.0,
        "konsum": 0.0,
        "mwst_normal": 0.0,
        "mwst_reduktion": 0.0,
        "mwst_sonder": 0.0,
        "mwst": 0.0,
        "verrechnungssteuer_brutto": 0.0,
        "verrechnungssteuer_rueckfluss": 0.0,
        "brutto": 0.0,
        "steuern": 0.0,
        "sozial_an": 0.0,
        "sozial_ag": 0.0,
        "belastung": 0.0,
    }
    felder.update(werte)
    return Totale(**felder)


def _anker(**werte: Any) -> Anker:
    felder: dict[str, Any] = {
        "id": "a",
        "kategorie": "np",
        "ebene": "bund",
        "abgabeart": "direkte_bundessteuer",
        "modell": "direkte_bundessteuer",
        "wert_chf": 100.0,
        "toleranz": 0.05,
        "quelle": "Test",
        "jahr": 2023,
        "stand": date(2023, 1, 1),
        "status": "belegt",
    }
    felder.update(werte)
    return Anker(**felder)


def _datei(*anker: Anker) -> AnkerDatei:
    return AnkerDatei(
        quelle="Test",
        referenzjahr=2023,
        stand=date(2023, 1, 1),
        kanton="TK",
        zeilen=anker,
    )


def test_modellwert_summiert_abgabearten() -> None:
    anker = _anker(modell="direkte_bundessteuer+kanton_einkommen")
    abgleich = gleiche_ab(_datei(anker), _totale(bund_dbst=100.0, kanton_einkommen=25.0))

    assert abgleich[0].modellwert == pytest.approx(125.0)
    assert abgleich[0].abweichung == pytest.approx(0.25)


def test_toleranzgrenze_gilt_je_anker() -> None:
    abgleich = gleiche_ab(_datei(_anker()), _totale(bund_dbst=105.0))
    assert abgleich[0].abweichung == pytest.approx(0.05)
    assert not abgleich[0].ausserhalb
    assert abgleich[0].status == "ok"

    ausserhalb = gleiche_ab(_datei(_anker()), _totale(bund_dbst=106.0))
    assert ausserhalb[0].ausserhalb
    assert ausserhalb[0].status == "AUSSERHALB"


def test_relative_abweichung_ist_vorzeichenbehaftet() -> None:
    assert abweichung(90.0, 100.0) == pytest.approx(-0.10)
    assert abweichung(110.0, 100.0) == pytest.approx(0.10)


def test_unbekanntes_modellfeld_bricht_ab() -> None:
    anker = _anker(modell="gibt_es_nicht")

    with pytest.raises(AnkerFehler, match="unbekannte Modellfelder"):
        gleiche_ab(_datei(anker), _totale())


def test_mwst_satzgruppe_wird_eigen_abgeglichen() -> None:
    """FR-005(c)/NFR-012: jede Satzgruppe hat ihre eigene Ankerzeile."""

    anker = _anker(
        id="mwst_normal",
        abgabeart="mwst_normal",
        modell="mwst_normal",
        wert_chf=100.0,
    )

    abgleich = gleiche_ab(_datei(anker), _totale(mwst_normal=105.0))

    assert abgleich[0].modellwert == pytest.approx(105.0)
    assert abgleich[0].abweichung == pytest.approx(0.05)
    assert abgleich[0].status == "ok"


def test_vst_anker_ist_netto_null_abgeglichen() -> None:
    """Q15: Bruttoeinnahme plus Rückfluss ergibt im Personenmodell null."""

    anker = _anker(
        id="vst_netto",
        kategorie="bundesaggregat",
        abgabeart="verrechnungssteuer",
        modell="verrechnungssteuer_brutto+verrechnungssteuer_rueckfluss",
        status="luecke",
        wert_chf=None,
        bemerkung="keine kantonale Aufteilung",
    )

    abgleich = gleiche_ab(
        _datei(anker),
        _totale(verrechnungssteuer_brutto=900.0, verrechnungssteuer_rueckfluss=-900.0),
    )

    assert abgleich[0].status == "Lücke"
    assert abgleich[0].modellwert is None
