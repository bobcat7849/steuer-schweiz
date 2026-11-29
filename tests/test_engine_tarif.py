"""Stufen-Semantik und Grenzsatz des einfachen Tarifs (FR-002, FR-026)."""

from __future__ import annotations

import numpy as np
import pytest

from steuerschweiz.daten.schema import Tarifstufe
from steuerschweiz.engine.tarif import Tarifstufen, einfacher_tarif, grenzsatz


def stufen(*paare: tuple[int, float]) -> Tarifstufen:
    return Tarifstufen.aus_stufen(tuple(Tarifstufe(ab=ab, satz=satz) for ab, satz in paare))


def test_satz_gilt_ab_grenze_bis_zur_naechsten() -> None:
    tarif = stufen((0, 0.0), (10000, 5.0), (50000, 10.0))

    steuer = einfacher_tarif(np.array([0.0, 9999.0, 10000.0, 50000.0, 60000.0]), tarif)

    assert steuer[0] == pytest.approx(0.0)
    assert steuer[1] == pytest.approx(0.0)
    assert steuer[2] == pytest.approx(0.0)
    assert steuer[3] == pytest.approx(2000.0)  # 40 000 × 5 %
    assert steuer[4] == pytest.approx(3000.0)  # 40 000 × 5 % + 10 000 × 10 %


def test_letzte_stufe_laeuft_ohne_obergrenze() -> None:
    tarif = stufen((0, 0.0), (10000, 10.0))

    assert einfacher_tarif(np.array([10_000_000.0]), tarif)[0] == pytest.approx(999_000.0)


def test_ueberlappende_grenzen_werden_geklemmt() -> None:
    # Grenze sinkt: die Stufe ohne Breite zählt nicht, doppelt besteuert wird nicht.
    tarif = stufen((0, 0.0), (10000, 10.0), (5000, 20.0))

    steuer = einfacher_tarif(np.array([5000.0, 10000.0, 20000.0]), tarif)

    assert steuer[0] == pytest.approx(0.0)
    assert steuer[1] == pytest.approx(0.0)  # keine 10-%-Stufe, keine Doppelbesteuerung
    assert steuer[2] == pytest.approx(2000.0)  # erst ab 10 000 gilt 20 %


def test_fallender_satz_rechnet_ohne_pruefung() -> None:
    # Keine Monotonieprüfung (FR-026): der Bundestarif fällt am oberen Rand.
    tarif = stufen((0, 0.0), (100, 30.0), (200, 20.0))

    assert einfacher_tarif(np.array([300.0]), tarif)[0] == pytest.approx(50.0)


def test_negative_einkommen_ergeben_keine_negative_steuer() -> None:
    tarif = stufen((0, 0.0), (10000, 10.0))

    assert einfacher_tarif(np.array([-50_000.0]), tarif)[0] == pytest.approx(0.0)


def test_erste_stufe_ueber_null_laesst_darunter_steuerfrei() -> None:
    tarif = stufen((100, 10.0), (200, 20.0))

    steuer = einfacher_tarif(np.array([50.0, 150.0]), tarif)

    assert steuer[0] == pytest.approx(0.0)
    assert steuer[1] == pytest.approx(5.0)


def test_grenzsatz_ist_der_stufensatz_am_steuerbaren_einkommen() -> None:
    tarif = stufen((0, 0.0), (100, 10.0), (200, 25.0))

    satz = grenzsatz(np.array([50.0, 150.0, 250.0, 100.0]), tarif)

    assert satz[0] == pytest.approx(0.0)
    assert satz[1] == pytest.approx(0.10)
    assert satz[2] == pytest.approx(0.25)
    assert satz[3] == pytest.approx(0.10)  # Grenze gehört zur nächsten Stufe


def test_stufensatz_bleibt_bei_geklemmter_grenze_eindeutig() -> None:
    tarif = stufen((0, 0.0), (10000, 10.0), (5000, 20.0))

    satz = grenzsatz(np.array([2500.0, 5000.0, 7500.0]), tarif)

    assert satz[0] == pytest.approx(0.0)
    assert satz[1] == pytest.approx(0.0)
    assert satz[2] == pytest.approx(0.0)
