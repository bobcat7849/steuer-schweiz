"""Kalibrierungsverfahren und CLI auf der Testkanton-Fixture (FR-016(f), NFR-012)."""

from __future__ import annotations

from pathlib import Path

import pytest

from steuerschweiz.aggregation import fuehre_aus
from steuerschweiz.daten import (
    kalibrierung_pfad,
    lade_kalibrierung,
    schreibe_kalibrierung,
)
from steuerschweiz.kalibrierung.cli import main as kalibriere_main
from steuerschweiz.kalibrierung.verfahren import kalibriere

HAUSHALTE = 1500
SEED = 42


def _vorbereitete_kopie(basis: Path) -> Path:
    """Fixture-Kopie mit Ankerwerten, die eine Iteration erzwingen.

    Die Werte werden aus dem unkalibrierten Modelllauf der Kopie abgeleitet
    (keine shipped-data-Assertion): DBST 8 % über dem Modell, MWST-Satzgruppen
    mit je anderem Vorzeichen der Abweichung.
    """

    lauf = fuehre_aus("TK", 2023, basis=basis, haushalte=HAUSHALTE, seed=SEED)
    arten = lauf.totale.je_abgabeart()
    pfad = basis / "tk" / "2023" / "anker.csv"
    text = pfad.read_text(encoding="utf-8")
    text = text.replace(",80000,0.05,", f",{arten['direkte_bundessteuer'] * 1.08:.2f},0.05,", 1)
    zeilen = []
    for name, faktor in (
        ("mwst_normal", 0.90),
        ("mwst_reduktion", 1.10),
        ("mwst_sonder", 0.80),
    ):
        wert = arten[name] * faktor
        zeilen.append(
            f"tk_{name},np,bund,{name},{name},{wert:.2f},0.05,"
            f"Testfixture MWST,2023,,2023-01-01,belegt,"
        )
    pfad.write_text(text + "\n" + "\n".join(zeilen) + "\n", encoding="utf-8")
    return basis


def _kalibriere(basis: Path):
    return kalibriere("TK", 2023, basis=basis, haushalte=HAUSHALTE, seed=SEED)


def test_kalibrierung_konvergiert_auf_der_fixture(fixture_kopie: Path) -> None:
    basis = _vorbereitete_kopie(fixture_kopie)

    lauf = _kalibriere(basis)

    hebel = {eintrag.id: eintrag for eintrag in lauf.kalibrierung.hebel}
    assert set(hebel) == {
        "einkommensverteilung",
        "konsumquote_normal",
        "konsumquote_reduktion",
        "konsumquote_sonder",
    }
    assert all(eintrag.start == 1.0 for eintrag in hebel.values())
    assert all(eintrag.schritte > 0 for eintrag in hebel.values())
    # Zielwerte der Vorbereitung: normal 0.90 und sonder 0.80 (Faktor senken),
    # reduktion 1.10 (Faktor heben).
    assert hebel["konsumquote_normal"].wert < 1.0
    assert hebel["konsumquote_reduktion"].wert > 1.0
    assert hebel["konsumquote_sonder"].wert < 1.0
    assert hebel["einkommensverteilung"].wert > 1.0
    assert hebel["einkommensverteilung"].mitbewegte_anker == ("tk_kanton", "tk_gemeinde")

    ziele = {"tk_dbst", "tk_mwst_normal", "tk_mwst_reduktion", "tk_mwst_sonder"}
    for abgleich in lauf.messung.abgleich:
        if abgleich.anker.id in ziele:
            assert not abgleich.ausserhalb, abgleich.anker.id
    tk_befund = [eintrag for eintrag in lauf.kalibrierung.befund if eintrag.anker == "tk_kanton"]
    assert tk_befund[0].bemerkung.startswith("Struktur-Offset, Hebel erschöpft")
    # Der Code trägt keine ZH-Begründung mehr; sie steht in der Anker-Datei.
    assert "Quellensteuern" not in tk_befund[0].bemerkung
    assert "4'847" not in tk_befund[0].bemerkung
    assert lauf.kalibrierung.dauer_sekunden == round(lauf.dauer_sekunden, 1)
    assert lauf.dauer_sekunden >= lauf.kalibrierung.dauer_sekunden


def test_protokoll_zeigt_jeden_eins_prozent_schritt(fixture_kopie: Path) -> None:
    lauf = _kalibriere(_vorbereitete_kopie(fixture_kopie))

    assert [eintrag.schritt for eintrag in lauf.kalibrierung.protokoll] == list(
        range(len(lauf.kalibrierung.protokoll))
    )
    je_hebel: dict[str, list[float]] = {}
    for eintrag in lauf.kalibrierung.protokoll:
        je_hebel.setdefault(eintrag.hebel, []).append(eintrag.faktor)
    assert set(je_hebel) == {
        "einkommensverteilung",
        "konsumquote_normal",
        "konsumquote_reduktion",
        "konsumquote_sonder",
    }
    for faktoren in je_hebel.values():
        assert faktoren[0] == 1.0
        for vorher, nachher in zip(faktoren, faktoren[1:], strict=False):
            schritt = nachher / vorher
            assert schritt == pytest.approx(1.01) or schritt == pytest.approx(1 / 1.01)


def test_kalibrierung_ist_deterministisch(fixture_kopie: Path) -> None:
    basis = _vorbereitete_kopie(fixture_kopie)

    links = _kalibriere(basis)
    rechts = _kalibriere(basis)

    assert links.kalibrierung.faktoren() == rechts.kalibrierung.faktoren()
    assert [
        (eintrag.hebel, eintrag.faktor, eintrag.abweichungen)
        for eintrag in links.kalibrierung.protokoll
    ] == [
        (eintrag.hebel, eintrag.faktor, eintrag.abweichungen)
        for eintrag in rechts.kalibrierung.protokoll
    ]


def test_simuliere_wendet_geschriebene_faktoren_an(fixture_kopie: Path) -> None:
    basis = _vorbereitete_kopie(fixture_kopie)
    kalibrierlauf = _kalibriere(basis)

    pfad = kalibrierung_pfad("TK", 2023, basis)
    schreibe_kalibrierung(pfad, kalibrierlauf.kalibrierung)
    gelesen = lade_kalibrierung("TK", 2023, basis=basis)
    assert gelesen is not None
    assert gelesen.faktoren() == kalibrierlauf.kalibrierung.faktoren()

    lauf = fuehre_aus("TK", 2023, basis=basis, haushalte=HAUSHALTE, seed=SEED)
    assert lauf.kalibrierung is not None
    text = lauf.als_text()
    assert "Kalibrierung (FR-016(f)" in text
    assert "unkalibriert" not in text
    soll = {abgleich.anker.id: abgleich.abweichung for abgleich in kalibrierlauf.messung.abgleich}
    for abgleich in lauf.abgleich:
        if abgleich.anker.id in soll and soll[abgleich.anker.id] is not None:
            assert abgleich.abweichung == pytest.approx(soll[abgleich.anker.id], abs=1e-12)


def test_simuliere_berichtet_unkalibriert(fixture_basis: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=400, seed=1)

    assert lauf.kalibrierung is None
    assert "Kalibrierung: unkalibriert (keine kalibrierung.yaml)." in lauf.als_text()


def test_cli_kalibriere_schreibt_und_berichtet(
    fixture_kopie: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    basis = _vorbereitete_kopie(fixture_kopie)

    code = kalibriere_main(
        [
            "--kanton",
            "TK",
            "--jahr",
            "2023",
            "--basis",
            str(basis),
            "--haushalte",
            str(HAUSHALTE),
            "--seed",
            str(SEED),
        ]
    )

    ausgabe = capsys.readouterr().out
    assert code == 0
    assert "Anker-Tafel (Endzustand" in ausgabe
    assert "Faktoren geschrieben nach" in ausgabe
    assert (basis / "tk" / "2023" / "kalibrierung.yaml").is_file()
    assert lade_kalibrierung("TK", 2023, basis=basis) is not None
