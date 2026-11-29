"""Voller Lauf: Hochrechnung, Determinismus, Anker-Tafel und CLI (FR-015, FR-016, FR-032)."""

from __future__ import annotations

import re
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
    totale = Totale.aus(bericht.haushalte, gewichte, verrechnungssteuer_satz=0.35)

    haushaltsfelder = {feld.name for feld in fields(type(bericht.haushalte))}
    for feld in fields(Totale):
        if feld.name not in haushaltsfelder:
            continue
        erwartet = float(np.sum(getattr(bericht.haushalte, feld.name) * gewichte))
        assert getattr(totale, feld.name) == pytest.approx(erwartet), feld.name
    assert totale.belastung == pytest.approx(
        totale.steuern + totale.sozial_an + totale.sozial_ag + totale.mwst
    )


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
    assert lauf.totale.mwst > 0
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
    assert "Konsum und MWST" in text
    assert "Inzidenz je Abgabeart (FR-018)" in text
    assert "MWST: vollständige Überwälzung auf den Konsumenten" in text
    assert "MWST-Verteilungswirkung" in text
    assert "Verrechnungssteuer (Q15, FR-006)" in text
    assert "Entsparen, E-006" in text
    assert "E-007" not in text
    assert "Anzeige auf CHF 1'000 gerundet" in text
    assert "Einnahmen (FR-023(a), FR-033, FR-034) — Fortsetzung:" in text
    assert "Block 2 — JP-Aggregatblock" in text
    assert "Block 3 — Bundesaggregate" in text
    assert "Je Ebene, Kategorie getrennt" in text
    assert "==> Total Aufkommen" in text
    assert "Mineralölsteuer inkl. LSVA" in text
    assert "Zölle" in text
    assert "Übrige Bundesabgaben" in text
    assert "JP total: CHF 66'000" in text
    assert re.search(r"Summe Bundesaggregate\s+CHF\s+180'000", text) is not None
    assert (
        re.search(
            r"Total CHF [\d']+ = NP pro Person CHF [\d']+ \+ JP CHF 66'000 "
            r"\+ Bundesaggregate CHF 180'000",
            text,
        )
        is not None
    )
    assert lauf.jp.kanton_gewinn == pytest.approx(40_000.0)
    assert lauf.jp.kanton_kapital == pytest.approx(4_000.0)
    assert lauf.jp.gemeinde_gewinn == pytest.approx(20_000.0)
    assert lauf.jp.gemeinde_kapital == pytest.approx(2_000.0)
    assert lauf.jp.total == pytest.approx(66_000.0)
    assert lauf.bundesaggregate.je_abgabeart() == {
        "mineraloelsteuer_lsva": 100_000.0,
        "zoelle": 50_000.0,
        "uebrige_bundesabgaben": 30_000.0,
    }
    assert lauf.bundesaggregate.total == pytest.approx(180_000.0)
    assert lauf.kennzahlen.summe_aggregate == pytest.approx(246_000.0)
    assert lauf.total_aufkommen == pytest.approx(lauf.summe_pro_person + 246_000.0)
    assert lauf.kennzahlen.total == pytest.approx(lauf.total_aufkommen)
    for abgleich in lauf.abgleich:
        if abgleich.anker.status == "belegt":
            assert abgleich.modellwert is not None
            assert abgleich.abweichung is not None
            assert abgleich.anker.wert_chf is not None


def test_entsparen_zaehler_ist_handgerechnet(fixture_basis: Path) -> None:
    """Dezil 1 mit Quote 1,02: drei Haushalte à 25'641 ergeben 76'923 (E-006)."""

    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)

    assert "Haushalte mit Konsum über Einkommen (Entsparen, E-006): 76'923" in lauf.als_text()


def test_entsparen_zaehler_ist_null_bei_quote_eins(fixture_kopie: Path) -> None:
    """Kein falsch-positiver Zähler, wenn die Konsumquote eins nicht übersteigt."""

    pfad = fixture_kopie / "tk" / "2023" / "konsumquoten.csv"
    pfad.write_text(
        pfad.read_text(encoding="utf-8").replace("1,normal,0.72", "1,normal,0.70", 1),
        encoding="utf-8",
    )

    lauf = fuehre_aus("TK", 2023, basis=fixture_kopie, haushalte=20, seed=3)

    assert "Haushalte mit Konsum über Einkommen (Entsparen, E-006): 0" in lauf.als_text()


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
