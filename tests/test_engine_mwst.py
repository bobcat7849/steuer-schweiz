"""MWST und Verrechnungssteuer (FR-005, FR-006, FR-018, E-006, Q15).

Die MWST-Erwartungen sind von Hand aus den Fixture-Quoten und den Sätzen
8,1 / 2,6 / 3,8 % gerechnet; ``data/`` wird nie gelesen.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields

import numpy as np
import pytest

from steuerschweiz.daten.schema import Datenstand
from steuerschweiz.engine import Bevoelkerung, Szenario, simuliere

Bauen = Callable[..., Bevoelkerung]


def test_mwst_ist_von_hand_nachgerechnet(datenstand: Datenstand, bevoelkerung_bauen: Bauen) -> None:
    """120 000 CHF, Dezil 5: 30 % normal, 10 % Reduktion, 2 % Sonder."""

    bericht = simuliere(
        Szenario.baseline(),
        datenstand,
        bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)], dezil=[5]),
    )
    haushalt = bericht.haushalte

    assert haushalt.konsum[0] == pytest.approx(50_400.0)
    assert haushalt.mwst_normal[0] == pytest.approx(36_000.0 * 8.1 / 108.1)
    assert haushalt.mwst_reduktion[0] == pytest.approx(12_000.0 * 2.6 / 102.6)
    assert haushalt.mwst_sonder[0] == pytest.approx(2_400.0 * 3.8 / 103.8)
    assert haushalt.mwst[0] == pytest.approx(3_089.457151601213)


def test_mwst_sinkt_mit_dem_dezil_bei_gleichem_einkommen(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """Das fixierte Baseline-Dezil steuert die Konsumquote (FR-005, FR-022)."""

    bevoelkerung = bevoelkerung_bauen(
        einkommen=[(100_000.0, 0.0)] * 2,
        dezil=[1, 10],
    )
    haushalt = simuliere(Szenario.baseline(), datenstand, bevoelkerung).haushalte

    assert haushalt.konsum[0] > haushalt.konsum[1]
    assert haushalt.mwst[0] > haushalt.mwst[1]


def test_konsum_ueber_einkommen_ist_entsparen_ohne_deckel(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """E-006: Dezil 1 der Fixture konsumiert 102 % des Einkommens."""

    bericht = simuliere(
        Szenario.baseline(),
        datenstand,
        bevoelkerung_bauen(einkommen=[(10_000.0, 0.0)], dezil=[1]),
    )
    haushalt = bericht.haushalte

    assert haushalt.konsum[0] == pytest.approx(10_200.0)
    assert haushalt.konsum[0] > haushalt.brutto[0]
    # Entsparen heisst: Konsum plus Steuern und Sozialabgaben über dem Einkommen.
    rest = (
        haushalt.brutto[0]
        - haushalt.konsum[0]
        - haushalt.steuern[0]
        - haushalt.sozial_an[0]
        - haushalt.mwst[0]
    )
    assert rest < 0


def test_verrechnungssteuer_ist_kein_personenposten_und_netto_null(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """Q15/FR-006: Bundes-Bruttozeile mit gleich hohem Rückfluss, kein Personenposten."""

    bericht = simuliere(
        Szenario.baseline(),
        datenstand,
        bevoelkerung_bauen(einkommen=[(90_000.0, 0.0)], uebrige_einkuenfte=[(10_000.0, 0.0)]),
    )
    totale = bericht.totale

    assert not any("verrechnung" in feld.name for feld in fields(type(bericht.haushalte)))
    assert totale.verrechnungssteuer_brutto == pytest.approx(10_000.0 * 0.35)
    assert totale.verrechnungssteuer_rueckfluss == pytest.approx(-3_500.0)
    assert (
        totale.verrechnungssteuer_brutto + totale.verrechnungssteuer_rueckfluss
    ) == pytest.approx(0.0)
    assert totale.je_abgabeart()["verrechnungssteuer_brutto"] == pytest.approx(3_500.0)
    assert totale.je_abgabeart()["verrechnungssteuer_rueckfluss"] == pytest.approx(-3_500.0)
    assert totale.je_ebene()["bund"] == pytest.approx(totale.bund_dbst + totale.mwst)


def test_verfuegbar_ist_unabhaengig_von_der_mwst(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """Glossar: nur die Belastung, nicht das verfügbare Einkommen, enthält MWST."""

    bevoelkerung = bevoelkerung_bauen(
        einkommen=[(100_000.0, 0.0)] * 2,
        dezil=[1, 10],
    )
    haushalt = simuliere(Szenario.baseline(), datenstand, bevoelkerung).haushalte

    assert haushalt.mwst[0] > haushalt.mwst[1]
    assert haushalt.verfuegbar[0] == pytest.approx(haushalt.verfuegbar[1])
    assert haushalt.belastung[0] > haushalt.belastung[1]


def test_mwst_geht_in_belastung_nicht_in_verfuegbares_einkommen(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """Glossar: verfügbar = Brutto − Arbeitnehmeranteil − Steuern, ohne MWST."""

    bericht = simuliere(
        Szenario.baseline(), datenstand, bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)])
    )
    haushalt = bericht.haushalte

    assert haushalt.belastung[0] == pytest.approx(
        haushalt.steuern[0] + haushalt.sozial_an[0] + haushalt.sozial_ag[0] + haushalt.mwst[0]
    )
    assert haushalt.verfuegbar[0] == pytest.approx(
        haushalt.brutto[0] - haushalt.sozial_an[0] - haushalt.steuern[0]
    )
    assert haushalt.verfuegbar[0] == pytest.approx(93_405.011)
    assert np.all(np.isfinite(haushalt.belastung))
