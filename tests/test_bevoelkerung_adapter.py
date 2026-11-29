"""Adapter Generator → Engine: Split-Regel, Gemeinde-Index-Vertrag, Integration.

FR-007, FR-009(a), A-011, A-018.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from steuerschweiz.bevoelkerung import (
    ANNAHME_SPLIT,
    GeneratorDaten,
    als_engine_eingabe,
    erzeuge,
)
from steuerschweiz.bevoelkerung import (
    Bevoelkerung as GeneratorBevoelkerung,
)
from steuerschweiz.bevoelkerung.generator import Haushalte, Personen
from steuerschweiz.daten import lade_daten
from steuerschweiz.daten.schema import Datenstand
from steuerschweiz.engine import ANGESTELLT, NICHTERWERBSTATIG, Szenario, simuliere


def baue_generator_bevoelkerung(
    *,
    einkommen: list[float],
    uebrige: list[float],
    erwachsene: list[int],
    status: list[list[int]],
    kinder: list[int] | None = None,
    gemeinde: list[int] | None = None,
) -> GeneratorBevoelkerung:
    """Baut eine Generator-Bevölkerung aus lesbaren Haushaltslisten."""

    anzahl = len(einkommen)
    kinder_arr = np.array(kinder if kinder is not None else [0] * anzahl, dtype=np.int64)
    erwachsene_arr = np.array(erwachsene, dtype=np.int64)
    personenzahl = erwachsene_arr + kinder_arr
    haushalt = np.repeat(np.arange(anzahl, dtype=np.int64), personenzahl)
    beginn = np.repeat(np.cumsum(personenzahl) - personenzahl, personenzahl)
    position = np.arange(int(personenzahl.sum()), dtype=np.int64) - beginn
    ist_kind = position >= erwachsene_arr[haushalt]
    erwerbsstatus = np.zeros(len(haushalt), dtype=np.int64)
    erwerbsstatus[np.flatnonzero(~ist_kind)] = np.array(
        [eintrag for zeile in status for eintrag in zeile], dtype=np.int64
    )
    return GeneratorBevoelkerung(
        kanton="TK",
        referenzjahr=2023,
        seed=0,
        haushalte=Haushalte(
            typ=np.zeros(anzahl, dtype=np.int64),
            gemeinde=np.array(gemeinde if gemeinde is not None else [0] * anzahl, dtype=np.int64),
            ziel_dezil=np.ones(anzahl, dtype=np.int64),
            dezil=np.ones(anzahl, dtype=np.int64),
            erwachsene=erwachsene_arr,
            kinder=kinder_arr,
            aequivalenzeinkommen=np.array(einkommen, dtype=np.float64),
            einkommen=np.array(einkommen, dtype=np.float64),
            uebrige_einkuenfte=np.array(uebrige, dtype=np.float64),
            spitzenschwanz=np.zeros(anzahl, dtype=np.bool_),
            gewicht=np.ones(anzahl, dtype=np.float64),
        ),
        personen=Personen(
            haushalt=haushalt,
            alter=np.full(len(haushalt), 40, dtype=np.int64),
            erwerbsstatus=erwerbsstatus,
            zivilstand=np.zeros(len(haushalt), dtype=np.int64),
            kind=ist_kind,
        ),
        dezilgrenzen=(),
        gewicht=1.0,
        hochrechnung_personen=anzahl,
        gemeinde_quelle="platzhalter",
    )


def test_gemeinde_index_ist_die_position_in_den_steuerfuessen(
    daten: GeneratorDaten, fixture_basis: Path
) -> None:
    """Der Generator-Index ist die Position in ``steuerfuesse.gemeinden`` (FR-009(a))."""

    stand = lade_daten("TK", 2023, basis=fixture_basis)

    assert [gemeinde.bfs_id for gemeinde in daten.gemeinden] == [
        gemeinde.bfs_id for gemeinde in stand.steuerfuesse.gemeinden
    ]
    bev = erzeuge(daten, haushalte=300, seed=1)
    eingabe = als_engine_eingabe(bev)
    np.testing.assert_array_equal(eingabe.gemeinde, bev.haushalte.gemeinde)


def test_umgeordnete_gemeinde_einkommensdatei_aendert_nichts(
    daten: GeneratorDaten, fixture_kopie: Path, daten_laden
) -> None:
    """S3: der Index folgt den Steuerfüssen, nicht der Zeilenordnung der Datei."""

    pfad = fixture_kopie / "tk" / "2023" / "gemeinden_einkommen.csv"
    zeilen = pfad.read_text(encoding="utf-8").splitlines()
    kopf = [zeile for zeile in zeilen if zeile.startswith("#")]
    rumpf = [zeile for zeile in zeilen if not zeile.startswith("#") and zeile.strip()]
    pfad.write_text("\n".join([*kopf, rumpf[0], *reversed(rumpf[1:])]) + "\n", encoding="utf-8")

    umgeordnet = daten_laden(fixture_kopie)

    assert [gemeinde.bfs_id for gemeinde in umgeordnet.gemeinden] == [
        gemeinde.bfs_id for gemeinde in daten.gemeinden
    ]
    assert umgeordnet.gemeinden == daten.gemeinden
    links = erzeuge(umgeordnet, haushalte=300, seed=6)
    rechts = erzeuge(daten, haushalte=300, seed=6)
    np.testing.assert_array_equal(links.haushalte.gemeinde, rechts.haushalte.gemeinde)


def test_ein_erwachsener_erhaelt_alle_einkuenfte() -> None:
    bev = baue_generator_bevoelkerung(
        einkommen=[100_000.0],
        uebrige=[10_000.0],
        erwachsene=[1],
        status=[[ANGESTELLT]],
    )

    eingabe = als_engine_eingabe(bev)

    # Haushaltseinkommen 100 000, davon 10 000 übrige (A-011); Erwerb ist der
    # Rest, beides auf dem einzigen Erwachsenen.
    assert eingabe.einkommen.tolist() == [[90_000.0, 0.0]]
    assert eingabe.uebrige_einkuenfte.tolist() == [[10_000.0, 0.0]]
    assert eingabe.erwerbsstatus.tolist() == [[ANGESTELLT, NICHTERWERBSTATIG]]
    assert eingabe.verheiratet.tolist() == [False]
    assert eingabe.dezil.tolist() == bev.haushalte.dezil.tolist()


def test_genau_eine_erwerbstaetige_person_traegt_das_ganze_einkommen() -> None:
    """Split-Regel: die erwerbstätige Person, auch wenn sie auf Platz 1 steht."""

    bev = baue_generator_bevoelkerung(
        einkommen=[100_000.0],
        uebrige=[10_000.0],
        erwachsene=[2],
        status=[[NICHTERWERBSTATIG, ANGESTELLT]],
    )

    eingabe = als_engine_eingabe(bev)

    assert eingabe.einkommen.tolist() == [[0.0, 90_000.0]]
    assert eingabe.uebrige_einkuenfte.tolist() == [[0.0, 10_000.0]]
    assert eingabe.verheiratet.tolist() == [True]


def test_zwei_erwerbstaetige_teilen_sich_60_40() -> None:
    """100 000 total, 10 000 übrige: Erwerb 90 000 → 54 000/36 000, übrige 6 000/4 000."""

    bev = baue_generator_bevoelkerung(
        einkommen=[100_000.0],
        uebrige=[10_000.0],
        erwachsene=[2],
        status=[[ANGESTELLT, ANGESTELLT]],
    )

    eingabe = als_engine_eingabe(bev)

    assert eingabe.einkommen.tolist() == [[54_000.0, 36_000.0]]
    assert eingabe.uebrige_einkuenfte.tolist() == [[6_000.0, 4_000.0]]


def test_erwerb_plus_uebrige_ist_das_gezogene_haushaltseinkommen() -> None:
    """B1: brutto in der Engine ist exakt die kalibrierte Gesamtgrösse."""

    bev = baue_generator_bevoelkerung(
        einkommen=[100_000.0, 40_000.0],
        uebrige=[10_000.0, 0.0],
        erwachsene=[2, 1],
        status=[[ANGESTELLT, ANGESTELLT], [ANGESTELLT]],
    )

    eingabe = als_engine_eingabe(bev)

    brutto = eingabe.einkommen.sum(axis=1) + eingabe.uebrige_einkuenfte.sum(axis=1)
    assert brutto.tolist() == bev.haushalte.einkommen.tolist()
    assert eingabe.erwerbsstatus.tolist() == [
        [ANGESTELLT, ANGESTELLT],
        [ANGESTELLT, NICHTERWERBSTATIG],
    ]


def test_die_split_annahme_ist_benannt() -> None:
    assert "60/40" in ANNAHME_SPLIT
    assert "100 %" in ANNAHME_SPLIT


def test_adapter_uebernimmt_kinder_und_gibt_kein_vermoegen_vor() -> None:
    bev = baue_generator_bevoelkerung(
        einkommen=[100_000.0],
        uebrige=[0.0],
        erwachsene=[2],
        status=[[ANGESTELLT, NICHTERWERBSTATIG]],
        kinder=[2],
    )

    eingabe = als_engine_eingabe(bev)

    assert eingabe.kinder.tolist() == [2]
    assert eingabe.vermoegen is None


def test_adapter_ist_mit_der_engine_rechenbar(daten: GeneratorDaten, fixture_basis: Path) -> None:
    """Der Adapter füllt die Schnittstelle so, dass ``pruefe`` sie annimmt."""

    stand = lade_daten("TK", 2023, basis=fixture_basis)
    bev = erzeuge(daten, haushalte=400, seed=2)

    bericht = simuliere(Szenario.baseline(), stand, als_engine_eingabe(bev))

    assert bericht.anzahl_haushalte == 400
    assert all(np.isfinite(wert) for wert in bericht.totale.je_ebene().values())


def test_volle_summe_gleich_summe_der_einzelaufrufe(
    daten: GeneratorDaten, fixture_basis: Path
) -> None:
    """C4: derselbe Lauf in Teilen ergibt dieselben Totale wie in einem Zug.

    Das Vermögen wird fest mitgegeben: das Interim der Verteilungsdatei ordnet
    nach dem Rang in der übergebenen Menge zu und wäre je Teilmenge anders.
    """

    stand: Datenstand = lade_daten("TK", 2023, basis=fixture_basis)
    eingabe = als_engine_eingabe(erzeuge(daten, haushalte=300, seed=3))
    vermoegen = np.zeros(eingabe.anzahl, dtype=np.float64)
    eingabe = replace(eingabe, vermoegen=vermoegen)

    voll = simuliere(Szenario.baseline(), stand, eingabe)
    teile = [
        simuliere(
            Szenario.baseline(),
            stand,
            type(eingabe)(
                einkommen=eingabe.einkommen[teil],
                uebrige_einkuenfte=eingabe.uebrige_einkuenfte[teil],
                erwerbsstatus=eingabe.erwerbsstatus[teil],
                verheiratet=eingabe.verheiratet[teil],
                kinder=eingabe.kinder[teil],
                gemeinde=eingabe.gemeinde[teil],
                dezil=eingabe.dezil[teil],
                vermoegen=vermoegen[teil],
            ),
        )
        for teil in (slice(0, 100), slice(100, 200), slice(200, 300))
    ]

    for name, wert in voll.totale.je_abgabeart().items():
        summe = sum(bericht.totale.je_abgabeart()[name] for bericht in teile)
        assert summe == pytest.approx(wert, rel=1e-12, abs=1e-9)


def test_integrationslauf_ist_deterministisch(daten: GeneratorDaten, fixture_basis: Path) -> None:
    stand = lade_daten("TK", 2023, basis=fixture_basis)
    eingabe = als_engine_eingabe(erzeuge(daten, haushalte=200, seed=4))

    links = simuliere(Szenario.baseline(), stand, eingabe)
    rechts = simuliere(Szenario.baseline(), stand, eingabe)

    np.testing.assert_array_equal(links.haushalte.belastung, rechts.haushalte.belastung)
    assert links.totale == rechts.totale


def test_adapter_helfer_teilt_nur_auf_die_erwachsenen(
    daten: GeneratorDaten,
) -> None:
    """Erwerb plus übrige ergeben je Haushalt das gezogene Einkommen."""

    bev = erzeuge(daten, haushalte=500, seed=5)
    eingabe = als_engine_eingabe(bev)

    np.testing.assert_allclose(
        eingabe.einkommen.sum(axis=1) + eingabe.uebrige_einkuenfte.sum(axis=1),
        bev.haushalte.einkommen,
        rtol=1e-12,
    )
    np.testing.assert_allclose(
        eingabe.uebrige_einkuenfte.sum(axis=1), bev.haushalte.uebrige_einkuenfte, rtol=1e-12
    )
    assert np.all(eingabe.erwerbsstatus[:, 1][bev.haushalte.erwachsene == 1] == NICHTERWERBSTATIG)
