"""Vermögenssteuer und Verteilungs-Interim (FR-002(e), FR-008, Q9)."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pytest

from steuerschweiz.daten.schema import Datenstand
from steuerschweiz.engine import Bevoelkerung
from steuerschweiz.engine.bericht import Bericht
from steuerschweiz.engine.vermoegen import verteile_vermoegen

Bauen = Callable[..., Bevoelkerung]
Rechnen = Callable[[Datenstand, Bevoelkerung], Bericht]


def test_vermoegenssteuer_folgt_dem_faktormodell(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """1 000 000 CHF Vermögen: 1 ‰ einfache Steuer, × 0,98 Kanton, × 1,19 Stadt."""

    bericht = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(0.0, 0.0)], vermoegen=[1_000_000.0]),
    )
    haushalt = bericht.haushalte

    assert haushalt.kanton_vermoegen[0] == pytest.approx(980.0)
    assert haushalt.gemeinde_vermoegen[0] == pytest.approx(1_190.0)
    assert haushalt.steuern[0] == pytest.approx(2_170.0)
    assert haushalt.belastung[0] == pytest.approx(2_170.0)
    # Kanton und Gemeinde skalieren mit ihrem eigenen Vermögenssteuerfuss.
    assert haushalt.gemeinde_vermoegen[0] / haushalt.kanton_vermoegen[0] == pytest.approx(
        119.0 / 98.0
    )


def test_vermoegen_null_oder_negativ_ergibt_null(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    bericht = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(0.0, 0.0), (0.0, 0.0)], vermoegen=[0.0, -250_000.0]),
    )

    assert np.all(bericht.haushalte.kanton_vermoegen == 0.0)
    assert np.all(bericht.haushalte.gemeinde_vermoegen == 0.0)


def test_vermoegenssaeule_ist_als_unsicherste_markiert(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    bericht = rechnen(datenstand, bevoelkerung_bauen(einkommen=[(90_000.0, 0.0)]))

    assert any("unsicherste Säule" in eintrag for eintrag in bericht.markierungen)
    assert any("Vermögenstarif" in eintrag for eintrag in bericht.markierungen)
    assert any("Vermögensverteilung" in eintrag for eintrag in bericht.markierungen)


def test_ohne_vermoegen_ordnet_die_interim_verteilung_nach_einkommensrang_zu(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """Fixture-Verteilung: 50 % ohne Vermögen, 30 % mit 100 000, 20 % mit 500 000."""

    bericht = rechnen(
        datenstand,
        bevoelkerung_bauen(
            einkommen=[(float(wert), 0.0) for wert in range(10)], ohne_vermoegen=True
        ),
    )

    assert any("Interim-Verteilung" in eintrag for eintrag in bericht.markierungen)
    # 10 Haushalte: 5 × Klasse 0, 3 × 100 000, 2 × 500 000.
    assert np.allclose(bericht.haushalte.kanton_vermoegen[:5], 0.0)
    assert np.allclose(bericht.haushalte.kanton_vermoegen[5:8], 98.0)
    assert np.allclose(bericht.haushalte.kanton_vermoegen[8:], 490.0)


def test_verteile_vermoegen_ist_deterministisch_und_vollstaendig(
    datenstand: Datenstand,
) -> None:
    verteilung = datenstand.vermoegensverteilung
    einkommen = np.array([50_000.0, 20_000.0, 90_000.0], dtype=np.float64)

    einmal = verteile_vermoegen(einkommen, verteilung)
    zweimal = verteile_vermoegen(einkommen, verteilung)

    assert np.array_equal(einmal, zweimal)
    # Aufsteigendes Einkommen erhält nie weniger Vermögen (Interim-Annahme).
    assert einmal[1] <= einmal[0] <= einmal[2]
    assert np.all(np.isin(einmal, [zeile.mittel_chf for zeile in verteilung.zeilen]))
