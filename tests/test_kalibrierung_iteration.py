"""Faktor-Iteration in 1-%-Schritten: deterministisch, ohne Faktor-Gewalt (FR-016(f))."""

from __future__ import annotations

import pytest

from steuerschweiz.daten.schema import HebelId
from steuerschweiz.kalibrierung.iteration import HebelZiel, iteriere


def _ziel(hebel: HebelId = "einkommensverteilung") -> HebelZiel:
    return HebelZiel(hebel=hebel, anker=("a",), start=1.0)


def _messe(hebel: HebelId, faktoren: dict[str, float]) -> dict[str, float]:
    return {
        "a": 0.9 * faktoren.get("einkommensverteilung", 1.0) - 1.0,
        "b": 0.9 * faktoren.get("konsumquote_normal", 1.0) - 1.0,
    }


def test_iteration_konvergiert_in_eins_prozent_schritten() -> None:
    """Modell 0,9 × Faktor: Start −10 %, sechs Schritte bis innerhalb ±5 %."""

    ergebnis = iteriere([_ziel()], _messe)

    faktor = 1.01**6
    assert ergebnis.faktoren["einkommensverteilung"] == pytest.approx(faktor)
    assert ergebnis.schritte["einkommensverteilung"] == 6
    # Startstufe plus sechs übernommene Schritte.
    assert len(ergebnis.protokoll) == 7
    assert ergebnis.protokoll[0].faktor == 1.0
    assert [eintrag.faktor for eintrag in ergebnis.protokoll[1:]] == pytest.approx(
        [1.01**k for k in range(1, 7)]
    )
    assert abs(ergebnis.protokoll[-1].abweichungen["a"]) <= 0.05


def test_iteration_ist_deterministisch() -> None:
    links = iteriere([_ziel()], _messe)
    rechts = iteriere([_ziel()], _messe)

    assert links == rechts


def test_kein_schritt_ohne_verbesserung() -> None:
    """Bleibt die Abweichung konstant, wird kein Faktor verschoben (keine Gewalt)."""

    def messe(hebel: HebelId, faktoren: dict[str, float]) -> dict[str, float]:
        return {"a": -0.10}

    ergebnis = iteriere([_ziel()], messe)

    assert ergebnis.faktoren["einkommensverteilung"] == 1.0
    assert ergebnis.schritte["einkommensverteilung"] == 0
    assert len(ergebnis.protokoll) == 1


def test_schrittgrenze_begrenzt_die_iteration() -> None:
    def messe(hebel: HebelId, faktoren: dict[str, float]) -> dict[str, float]:
        return {"a": 0.5 * faktoren[hebel] - 1.0}

    ergebnis = iteriere([_ziel()], messe, max_schritte=3)

    assert ergebnis.schritte["einkommensverteilung"] == 3
    assert ergebnis.faktoren["einkommensverteilung"] == pytest.approx(1.01**3)


def test_faktoruntergrenze_begrenzt_die_iteration() -> None:
    def messe(hebel: HebelId, faktoren: dict[str, float]) -> dict[str, float]:
        return {"a": 2.0 * faktoren[hebel] - 1.0}

    ergebnis = iteriere([_ziel()], messe, faktor_min=0.98, max_schritte=100)

    assert ergebnis.faktoren["einkommensverteilung"] >= 0.98
    assert ergebnis.faktoren["einkommensverteilung"] == pytest.approx(0.98, abs=1e-3)


def test_mehrere_hebeln_werden_in_fester_reihenfolge_iteriert() -> None:
    ziele = [
        HebelZiel(hebel="einkommensverteilung", anker=("a",)),
        HebelZiel(hebel="konsumquote_normal", anker=("b",)),
    ]
    ergebnis = iteriere(ziele, _messe)

    assert ergebnis.schritte == {"einkommensverteilung": 6, "konsumquote_normal": 6}
    erste: dict[str, float] = {}
    for eintrag in ergebnis.protokoll:
        erste.setdefault(eintrag.hebel, eintrag.faktor)
    assert erste == {"einkommensverteilung": 1.0, "konsumquote_normal": 1.0}
