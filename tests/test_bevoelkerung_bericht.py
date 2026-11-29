"""Soll/Ist-Bericht: Toleranzen, Kalibrierungsziele, Spitzenschwanz (FR-011, FR-013)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml

from steuerschweiz.bevoelkerung import (
    Bericht,
    GeneratorDaten,
    erzeuge,
    erzeuge_bericht,
    kalibrierungsziele,
)


def konfig_pfad(basis: Path) -> Path:
    return basis / "tk" / "2023" / "bevoelkerung.yaml"


@pytest.fixture
def bericht(daten: GeneratorDaten) -> Bericht:
    return erzeuge_bericht(daten, erzeuge(daten))


def test_fixture_lauf_ist_validiert(bericht: Bericht) -> None:
    assert bericht.validiert
    assert all(zeile.status == "ok" for zeile in bericht.zeilen)
    assert len(bericht.zeilen) == 41


def test_wiederholungslauf_liefert_dieselben_aggregate(daten: GeneratorDaten) -> None:
    links = erzeuge_bericht(daten, erzeuge(daten))
    rechts = erzeuge_bericht(daten, erzeuge(daten))

    assert links.zeilen == rechts.zeilen


def test_kalibrierungsziele_decken_alle_fuenf_merkmale(daten: GeneratorDaten) -> None:
    arten = {ziel.art for ziel in kalibrierungsziele(daten)}

    assert arten == {
        "dezil_anteil",
        "dezil_mittel",
        "dezil_median",
        "spitzenschwanz",
        "haushaltstyp",
        "alter_mittel",
        "erwerbsstatus",
        "gemeinde",
    }
    dezil_eins = next(
        ziel
        for ziel in kalibrierungsziele(daten)
        if ziel.art == "dezil_mittel" and ziel.schluessel == 1
    )
    assert dezil_eins.soll == 20000


def test_toleranzueberschreitung_markiert_nicht_validiert(fixture_kopie: Path, daten_laden) -> None:
    pfad = konfig_pfad(fixture_kopie)
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    inhalt["toleranz"]["dezil_anteil"] = 0.0001
    pfad.write_text(yaml.safe_dump(inhalt, allow_unicode=True), encoding="utf-8")

    daten = daten_laden(fixture_kopie)
    bericht = erzeuge_bericht(daten, erzeuge(daten))

    assert not bericht.validiert
    assert any(zeile.status == "ueberschritten" for zeile in bericht.zeilen)
    assert "NICHT VALIDIERT" in bericht.als_text()


def test_engere_einkommenstoleranz_wird_erkannt(fixture_kopie: Path, daten_laden) -> None:
    pfad = konfig_pfad(fixture_kopie)
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    inhalt["toleranz"]["einkommen_relativ"] = 0.0001
    pfad.write_text(yaml.safe_dump(inhalt, allow_unicode=True), encoding="utf-8")

    daten = daten_laden(fixture_kopie)
    bericht = erzeuge_bericht(daten, erzeuge(daten))

    assert not bericht.validiert
    assert any(
        zeile.art in ("dezil_mittel", "dezil_median") and zeile.status == "ueberschritten"
        for zeile in bericht.zeilen
    )


def test_bericht_zeigt_den_spitzenschwanz(bericht: Bericht) -> None:
    zeile = next(zeile for zeile in bericht.zeilen if zeile.art == "spitzenschwanz")

    assert zeile.soll == pytest.approx(3.0 * 160000)
    assert zeile.ist == pytest.approx(zeile.soll, rel=0.10)
    assert "Spitzenschwanz" in bericht.als_text()
    assert "Äquivalenzskala" in bericht.als_text()


def test_text_nennt_dezile_und_status(bericht: Bericht) -> None:
    text = bericht.als_text()

    assert "Dezil 1" in text
    assert "Dezil 10" in text
    assert "Haushaltstyp alleinstehend" in text
    assert "Erwerbsstatus angestellt (Erwachsene)" in text
    assert "Alter: Soll 42.0 Jahre" in text
    assert "Status: validiert" in text


def test_platzhalter_gemeindehinweis_im_bericht(fixture_kopie: Path, daten_laden) -> None:
    (fixture_kopie / "tk" / "2023" / "gemeinden_einkommen.csv").unlink()
    daten = daten_laden(fixture_kopie)
    bericht = erzeuge_bericht(daten, erzeuge(daten, seed=11))

    assert any("gemeinden_einkommen.csv fehlt" in hinweis for hinweis in bericht.hinweise)
    assert "Hinweis:" in bericht.als_text()


def test_bericht_ist_bei_fixture_daten_ohne_ausreisser(bericht: Bericht) -> None:
    soll = {zeile.merkmal: zeile.soll for zeile in bericht.zeilen}
    ist = {zeile.merkmal: zeile.ist for zeile in bericht.zeilen}

    assert np.isclose(ist["Dezil 1 Anteil"], soll["Dezil 1 Anteil"], atol=0.01)
    assert ist["Gemeinde Testwil"] == pytest.approx(soll["Gemeinde Testwil"], abs=0.02)


def test_bericht_nennt_die_split_annahme(bericht: Bericht) -> None:
    """C2: der Bericht nennt die Annahme, mit der die Engine je Erwachsenem rechnet."""

    assert "60/40" in bericht.als_text()


def test_dezil_zehn_wird_ohne_den_spitzenschwanz_verglichen(bericht: Bericht) -> None:
    """D6: der Sollwert stammt aus einer Verteilung ohne den Spitzenschwanz."""

    bev = bericht.bevoelkerung
    haushalte = bev.haushalte
    personen = bev.personen
    personen_gewicht = haushalte.gewicht[personen.haushalt]
    maske = (haushalte.ziel_dezil[personen.haushalt] == 10) & ~haushalte.spitzenschwanz[
        personen.haushalt
    ]
    pre_tail = float(
        np.average(
            haushalte.aequivalenzeinkommen[personen.haushalt][maske],
            weights=personen_gewicht[maske],
        )
    )
    mittel = next(
        zeile for zeile in bericht.zeilen if zeile.art == "dezil_mittel" and zeile.schluessel == 10
    )

    assert mittel.ist == pytest.approx(pre_tail)
    assert "pre-tail" in bericht.als_text()
    # Der Schwanz wird getrennt gegen sein eigenes Ziel geprüft.
    assert any(zeile.art == "spitzenschwanz" for zeile in bericht.zeilen)
