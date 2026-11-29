"""Schweizer Zahlenformate: Negativ-Null und gerundete Anzeigesumme (NFR-007)."""

from __future__ import annotations

from steuerschweiz.aggregation.format import gerundete_summe, prozent


def test_prozent_normalisiert_negativ_null() -> None:
    assert prozent(-0.0) == "0.00 %"
    assert prozent(0.0) == "0.00 %"
    assert prozent(-0.00001) == "0.00 %"
    assert prozent(0.0123) == "+1.23 %"
    assert prozent(-0.0123) == "-1.23 %"


def test_gerundete_summe_rundet_jeden_anzeigewert_auf_tausend() -> None:
    assert gerundete_summe([1400.0, 2600.0]) == 4000.0
    assert gerundete_summe([]) == 0.0
