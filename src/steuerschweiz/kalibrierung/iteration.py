"""Faktor-Iteration in 1-%-Schritten (FR-016(f), NFR-012).

Der Algorithmus ist eine reine, deterministische Schleife über die Hebel in
fester Reihenfolge. Je Hebel wird der Faktor ausgehend vom Startwert (1.0) um
je ein Prozent verändert, bis die Zielanker innerhalb der Toleranz liegen oder
kein Schritt mehr eine Verbesserung bringt (Hebel erschöpft). Ein Schritt wird
nur übernommen, wenn er die grösste relative Abweichung der Zielanker senkt;
so entsteht kein Faktor-Gewalt-Pfad. ``messe`` liefert zu einer Faktorkombination
die relativen Abweichungen je Anker.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from steuerschweiz.daten.schema import HebelId

TOLERANZ_NFR012 = 0.05
"""Höchste zulässige Abweichung je Anker (NFR-012)."""

SCHRITT = 1.01
"""Multiplikativer 1-%-Schritt (FR-016(f)); abwärts 1 / SCHRITT."""

Messer = Callable[[HebelId, dict[str, float]], dict[str, float]]
"""``messe(hebel, faktoren)`` liefert relative Abweichungen je Anker."""


@dataclass(frozen=True)
class HebelZiel:
    """Ein Hebel mit seinen Zielankern und dem Startwert der Iteration."""

    hebel: HebelId
    anker: tuple[str, ...]
    start: float = 1.0


@dataclass(frozen=True)
class IterationsSchritt:
    """Eine ausgewertete Faktorstufe; ``schritt`` zählt über alle Hebel."""

    schritt: int
    hebel: HebelId
    faktor: float
    abweichungen: dict[str, float]


@dataclass(frozen=True)
class IterationsErgebnis:
    """Endfaktoren, Schrittzahl je Hebel und das vollständige Protokoll."""

    faktoren: dict[str, float]
    schritte: dict[str, int]
    protokoll: tuple[IterationsSchritt, ...]


def _kosten(abweichungen: dict[str, float], anker: tuple[str, ...]) -> float:
    """Grösste relative Abweichung der Zielanker; fehlende Messung ist ein Fehler."""
    fehlend = [name for name in anker if name not in abweichungen]
    if fehlend:
        raise ValueError(f"Iteration: Messung nennt Anker {fehlend} nicht")
    return max(abs(abweichungen[name]) for name in anker)


def _richtung(abweichungen: dict[str, float], anker: tuple[str, ...]) -> tuple[int, ...]:
    """Schrittrichtungen in fester Reihenfolge: aufwärts zuerst, dann abwärts."""

    werte = [abweichungen[name] for name in anker]
    if all(wert > 0 for wert in werte):
        return (-1,)
    if all(wert < 0 for wert in werte):
        return (1,)
    return (1, -1)


def iteriere(
    ziele: Sequence[HebelZiel],
    messe: Messer,
    *,
    toleranz: float = TOLERANZ_NFR012,
    max_schritte: int = 1000,
    faktor_min: float = 0.1,
    faktor_max: float = 10.0,
    schritt_start: int = 0,
) -> IterationsErgebnis:
    """Iteriert die Hebel in 1-%-Schritten bis zur Toleranz oder Sättigung.

    ``schritt_start`` setzt die globale Schrittnummer fort, wenn mehrere
    Iterationsblöcke ein gemeinsames Protokoll bilden.
    """

    faktoren = {ziel.hebel: ziel.start for ziel in ziele}
    schrittzahlen = {ziel.hebel: 0 for ziel in ziele}
    protokoll: list[IterationsSchritt] = []
    zaehler = schritt_start

    def bewerte(hebel: HebelId, faktor: float) -> tuple[dict[str, float], float]:
        abweichungen = messe(hebel, {**faktoren, hebel: faktor})
        return abweichungen, _kosten(abweichungen, _zielanker(ziele, hebel))

    def protokolliere(hebel: HebelId, faktor: float, abweichungen: dict[str, float]) -> None:
        nonlocal zaehler
        protokoll.append(
            IterationsSchritt(
                schritt=zaehler, hebel=hebel, faktor=faktor, abweichungen=dict(abweichungen)
            )
        )
        zaehler += 1

    for ziel in ziele:
        faktor = faktoren[ziel.hebel]
        abweichungen, kosten = bewerte(ziel.hebel, faktor)
        protokolliere(ziel.hebel, faktor, abweichungen)
        while kosten > toleranz and schrittzahlen[ziel.hebel] < max_schritte:
            bester: tuple[float, dict[str, float], float] | None = None
            for richtung in _richtung(abweichungen, ziel.anker):
                kandidat = faktor * (SCHRITT if richtung > 0 else 1.0 / SCHRITT)
                if not faktor_min <= kandidat <= faktor_max:
                    continue
                kandidat_abweichungen, kandidat_kosten = bewerte(ziel.hebel, kandidat)
                if bester is None or kandidat_kosten < bester[2] - 1e-12:
                    bester = (kandidat, kandidat_abweichungen, kandidat_kosten)
            if bester is None or bester[2] >= kosten - 1e-12:
                break  # Hebel erschöpft: kein Schritt senkt die Abweichung weiter
            faktor, abweichungen, kosten = bester
            faktoren[ziel.hebel] = faktor
            schrittzahlen[ziel.hebel] += 1
            protokolliere(ziel.hebel, faktor, abweichungen)

    return IterationsErgebnis(faktoren=faktoren, schritte=schrittzahlen, protokoll=tuple(protokoll))


def _zielanker(ziele: Sequence[HebelZiel], hebel: HebelId) -> tuple[str, ...]:
    return next(ziel.anker for ziel in ziele if ziel.hebel == hebel)


__all__ = [
    "SCHRITT",
    "TOLERANZ_NFR012",
    "HebelZiel",
    "IterationsErgebnis",
    "IterationsSchritt",
    "Messer",
    "iteriere",
]
