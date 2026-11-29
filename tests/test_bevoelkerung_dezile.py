"""Dezilbildung: äquivalenzskaliert, personengewichtet, einmal fixiert (FR-022)."""

from __future__ import annotations

import numpy as np

from steuerschweiz.bevoelkerung import (
    GeneratorDaten,
    baseline_dezile,
    baseline_dezilgrenzen,
    erzeuge,
    gewichtetes_quantil,
    weise_dezile_zu,
)


def test_gewichtetes_quantil_ohne_gewichte() -> None:
    werte = np.array([10.0, 20.0, 30.0, 40.0])

    assert gewichtetes_quantil(werte, np.ones(4), 0.5) == 20.0
    assert gewichtetes_quantil(werte, np.ones(4), 0.1) == 10.0
    assert gewichtetes_quantil(werte, np.ones(4), 0.9) == 40.0


def test_gewichtetes_quantil_respektiert_die_gewichte() -> None:
    werte = np.array([10.0, 20.0, 30.0, 40.0])

    assert gewichtetes_quantil(werte, np.array([1.0, 1.0, 5.0, 1.0]), 0.5) == 30.0


def test_gewichtung_verschiebt_die_dezilgrenzen() -> None:
    werte = np.array([10.0, 20.0, 30.0, 40.0])

    gleich = baseline_dezilgrenzen(werte, np.ones(4))
    gewichtet = baseline_dezilgrenzen(werte, np.array([10.0, 1.0, 1.0, 1.0]))

    assert gewichtet[4] < gleich[4]


def test_weise_dezile_zu_nutzt_ausschliesslich_die_uebergebenen_grenzen() -> None:
    grenzen = (2.0, 3.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0)

    assert list(weise_dezile_zu(np.array([1.0, 2.0, 2.5, 3.0, 4.0]), grenzen)) == [
        1,
        1,
        2,
        2,
        3,
    ]


def test_baseline_dezile_sind_personengewichtet_und_zehn_prozent(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten)
    personen_gewicht = bev.haushalte.gewicht[bev.personen.haushalt]
    dezile = bev.haushalte.dezil[bev.personen.haushalt]
    anteile = np.bincount(dezile, weights=personen_gewicht, minlength=11)[1:]

    assert sorted(np.unique(dezile)) == list(range(1, 11))
    assert np.allclose(anteile / anteile.sum(), 0.1, atol=0.011)


def test_baseline_ist_einmalig_gleich(daten: GeneratorDaten) -> None:
    links = erzeuge(daten, seed=5)
    aequivalenz = links.haushalte.aequivalenzeinkommen[links.personen.haushalt]
    gewicht = links.haushalte.gewicht[links.personen.haushalt]

    grenzen_links, dezile_links = baseline_dezile(aequivalenz, gewicht)
    grenzen_rechts, dezile_rechts = baseline_dezile(aequivalenz, gewicht)

    assert grenzen_links == grenzen_rechts == links.dezilgrenzen
    np.testing.assert_array_equal(dezile_links, dezile_rechts)


def test_hoeheres_einkommen_ordnet_sich_nicht_neu(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten)
    grenzen = bev.dezilgrenzen

    # Ein Szenario ändert das Einkommen, nicht die fixierten Grenzen (FR-022(a)).
    assert list(weise_dezile_zu(np.array([0.0, 1e9]), grenzen)) == [1, 10]
