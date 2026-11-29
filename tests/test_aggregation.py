"""Voller Lauf: Hochrechnung, Determinismus, Anker-Tafel und CLI (FR-015, FR-016, FR-032)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields
from pathlib import Path

import numpy as np
import pytest

from steuerschweiz.aggregation import fuehre_aus
from steuerschweiz.cli import main
from steuerschweiz.daten.schema import Datenstand
from steuerschweiz.engine import Bevoelkerung, Szenario, Totale, simuliere

Bauen = Callable[..., Bevoelkerung]


def test_gewichtete_totale_sind_summe_mal_gewicht(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    bevoelkerung = bevoelkerung_bauen(
        einkommen=[(120_000.0, 0.0), (0.0, 0.0), (60_000.0, 40_000.0)],
        verheiratet=[False, False, True],
        kinder=[0, 0, 1],
    )
    bericht = simuliere(Szenario.baseline(), datenstand, bevoelkerung)
    gewichte = np.array([1.5, 2.0, 0.5])
    totale = Totale.aus(bericht.haushalte, gewichte)

    for feld in fields(Totale):
        erwartet = float(np.sum(getattr(bericht.haushalte, feld.name) * gewichte))
        assert getattr(totale, feld.name) == pytest.approx(erwartet), feld.name
    assert totale.belastung == pytest.approx(totale.steuern + totale.sozial_an + totale.sozial_ag)


def test_lauf_ist_deterministisch(fixture_basis: Path) -> None:
    links = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    rechts = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)

    assert links.anzahl_haushalte == rechts.anzahl_haushalte
    assert links.anzahl_personen == rechts.anzahl_personen
    assert links.totale == rechts.totale
    assert links.summe_pro_person == pytest.approx(rechts.summe_pro_person)
    assert links.dezile == pytest.approx(rechts.dezile)


def test_summe_pro_person_gleich_dezilaufkommen(fixture_basis: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)

    assert len(lauf.dezile) == 10
    assert lauf.summe_pro_person == pytest.approx(sum(lauf.dezile))
    assert lauf.differenz_dezile == pytest.approx(0.0, abs=1e-6)


def test_bericht_zeigt_totale_hochrechnung_und_anker(fixture_basis: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    text = lauf.als_text()

    assert "Hochgerechnet" in text
    assert "Summe pro-Person-Aufkommen" in text
    assert "Anker-Tafel" in text
    assert "Abweichung" in text
    assert "Lücken (FR-016(g)" in text
    assert "kommend" in text
    assert "tk_dbst" in text
    assert "Differenz (interne Prüfung)" in text
    assert "E-007" not in text
    assert "Anzeige auf CHF 1'000 gerundet" in text
    for abgleich in lauf.abgleich:
        if abgleich.anker.status == "belegt":
            assert abgleich.modellwert is not None
            assert abgleich.abweichung is not None
            assert abgleich.anker.wert_chf is not None


def test_cli_exit_codes(
    fixture_basis: Path, fixture_kopie: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        main(
            [
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_basis),
                "--haushalte",
                "20",
                "--seed",
                "5",
            ]
        )
        == 0
    )
    assert "Anker-Tafel" in capsys.readouterr().out
    assert (
        main(
            [
                "--kanton",
                "TK",
                "--basis",
                str(fixture_basis),
                "--haushalte",
                "20",
                "--seed",
                "5",
            ]
        )
        == 0
    )
    ausgabe = capsys.readouterr().out
    assert "3 von 3 Ankern ausserhalb der Toleranz" in ausgabe

    with pytest.raises(SystemExit) as negativer_seed:
        main(
            [
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_basis),
                "--seed=-1",
            ]
        )
    assert negativer_seed.value.code == 2
    assert "--seed darf nicht negativ sein" in capsys.readouterr().err

    with pytest.raises(SystemExit) as leere_haushalte:
        main(
            [
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_basis),
                "--haushalte",
                "0",
            ]
        )
    assert leere_haushalte.value.code == 2
    assert "--haushalte muss grösser als null sein" in capsys.readouterr().err

    ordner = fixture_kopie / "tk" / "2023"
    (ordner / "anker.csv").unlink()
    assert (
        main(
            [
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_kopie),
                "--haushalte",
                "20",
            ]
        )
        == 1
    )
    assert "anker.csv" in capsys.readouterr().err


def test_cli_unterbefehl_lauf(fixture_basis: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "lauf",
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_basis),
                "--haushalte",
                "20",
                "--seed",
                "5",
            ]
        )
        == 0
    )
    assert "Lauf: Kanton TK" in capsys.readouterr().out
