"""Der Test-Seam ``simuliere``: Bericht, Totale, Szenario und Meldungen.

FR-001, FR-019, FR-020, FR-029, FR-032.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields

import numpy as np
import pytest

from steuerschweiz.daten.schema import Datenstand, Steuerfuss, Tarifstufe
from steuerschweiz.engine import Bevoelkerung, Szenario, simuliere

Bauen = Callable[..., Bevoelkerung]


def test_totale_sind_die_summe_der_haushalte(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    bericht = simuliere(
        Szenario.baseline(),
        datenstand,
        bevoelkerung_bauen(
            einkommen=[(120_000.0, 0.0), (60_000.0, 0.0), (30_000.0, 20_000.0)],
            verheiratet=[False, True, True],
            kinder=[0, 2, 1],
        ),
    )
    haushalte = bericht.haushalte

    assert bericht.anzahl_haushalte == 3
    assert bericht.totale.belastung == pytest.approx(float(np.sum(haushalte.belastung)))
    assert bericht.totale.steuern == pytest.approx(float(np.sum(haushalte.steuern)))
    assert bericht.totale.sozial_an == pytest.approx(float(np.sum(haushalte.sozial_an)))
    assert bericht.totale.sozial_ag == pytest.approx(float(np.sum(haushalte.sozial_ag)))
    assert bericht.totale.belastung == pytest.approx(
        bericht.totale.steuern
        + bericht.totale.sozial_an
        + bericht.totale.sozial_ag
        + bericht.totale.mwst
    )
    assert sum(bericht.totale.je_ebene().values()) == pytest.approx(bericht.totale.belastung)


def test_jede_abgabeart_ist_auch_bei_null_ausgewiesen(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """NFR-005: die Aufstellung nennt jede Abgabeart, auch mit Betrag null."""

    bericht = simuliere(Szenario.baseline(), datenstand, bevoelkerung_bauen(einkommen=[(0.0, 0.0)]))

    abgabearten = bericht.totale.je_abgabeart()
    assert len(abgabearten) == 18
    assert all(wert == 0.0 for wert in abgabearten.values())
    assert set(bericht.totale.je_ebene()) == {
        "bund",
        "kanton",
        "gemeinde",
        "sozialwerk",
        "versicherer",
    }


def test_direkte_bundessteuer_ist_kein_szenario_parameter() -> None:
    """Q3/FR-002(c): der Bundestarif ist in Version 1 nicht drehbar."""

    assert [feld.name for feld in fields(Szenario)] == [
        "tarife",
        "kantonssteuerfuss",
        "gemeindesteuerfuesse",
    ]


def test_szenario_nulltarif_setzt_kanton_und_gemeinde_auf_null(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    baseline = simuliere(
        Szenario.baseline(), datenstand, bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)])
    )
    kantonstarife = datenstand.tarife.tarife
    nulltarif = tuple(
        tarif.model_copy(
            update={"stufen": tuple(Tarifstufe(ab=stufe.ab, satz=0.0) for stufe in tarif.stufen)}
        )
        for tarif in kantonstarife
    )

    szenario = simuliere(
        Szenario(tarife=nulltarif),
        datenstand,
        bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)]),
    )

    assert szenario.haushalte.kanton_einkommen[0] == pytest.approx(0.0)
    assert szenario.haushalte.gemeinde_einkommen[0] == pytest.approx(0.0)
    # Die direkte Bundessteuer läuft unverändert weiter.
    assert szenario.haushalte.bund_dbst[0] == pytest.approx(baseline.haushalte.bund_dbst[0])
    assert szenario.haushalte.sozial_an[0] == pytest.approx(baseline.haushalte.sozial_an[0])


def test_szenario_steuerfuss_wirkt_proportional(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    baseline = simuliere(
        Szenario.baseline(), datenstand, bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)])
    )
    verdoppelt = simuliere(
        Szenario(kantonssteuerfuss=Steuerfuss(einkommen=196.0, vermoegen=98.0)),
        datenstand,
        bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)]),
    )

    assert verdoppelt.haushalte.kanton_einkommen[0] == pytest.approx(
        2.0 * baseline.haushalte.kanton_einkommen[0]
    )
    assert verdoppelt.haushalte.gemeinde_einkommen[0] == pytest.approx(
        baseline.haushalte.gemeinde_einkommen[0]
    )


def test_szenario_mit_fehlendem_gemeindesteuerfuss_bricht_ab(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """FR-029: kein Ersatzwert für einen fehlenden Steuerfuss."""

    unvollstaendig = datenstand.steuerfuesse.gemeinden[:1]

    with pytest.raises(ValueError, match="Steuerfussliste"):
        simuliere(
            Szenario(gemeindesteuerfuesse=unvollstaendig),
            datenstand,
            bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)]),
        )


def test_szenario_ohne_verheiratetentarif_bricht_ab(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    nur_grundtarif = datenstand.tarife.tarife[:1]

    with pytest.raises(ValueError, match="Verheiratetentarif"):
        simuliere(
            Szenario(tarife=nur_grundtarif),
            datenstand,
            bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)]),
        )


def test_unvollstaendige_bevoelkerung_wird_mit_meldung_abgelehnt(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen
) -> None:
    """FR-007(a): ein fehlendes Pflichtmerkmal bricht die Rechnung ab."""

    with pytest.raises(ValueError, match="Gemeindezuordnung"):
        simuliere(
            Szenario.baseline(),
            datenstand,
            bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)], gemeinde=[99]),
        )

    with pytest.raises(ValueError, match="Erwerbsstatus"):
        simuliere(
            Szenario.baseline(),
            datenstand,
            bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)], erwerbsstatus=[(7, 0)]),
        )

    with pytest.raises(ValueError, match="zweites erwachsenes Mitglied"):
        simuliere(
            Szenario.baseline(),
            datenstand,
            bevoelkerung_bauen(einkommen=[(120_000.0, 50_000.0)]),
        )


def test_bezugsbasis_ist_je_zahl_genannt(datenstand: Datenstand, bevoelkerung_bauen: Bauen) -> None:
    """FR-001(e): Totalbelastung mit Arbeitgeberanteil, verfügbares Einkommen ohne."""

    bericht = simuliere(
        Szenario.baseline(), datenstand, bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)])
    )
    haushalt = bericht.haushalte

    assert any("Arbeitgeberanteil" in eintrag for eintrag in bericht.bezugsbasis)
    assert haushalt.belastung[0] == pytest.approx(
        haushalt.steuern[0] + haushalt.sozial_an[0] + haushalt.sozial_ag[0] + haushalt.mwst[0]
    )
    assert haushalt.verfuegbar[0] == pytest.approx(
        haushalt.brutto[0] - haushalt.sozial_an[0] - haushalt.steuern[0]
    )
    assert haushalt.mwst[0] > 0
