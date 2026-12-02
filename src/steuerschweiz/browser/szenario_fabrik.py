"""Gemeinsame Szenario-Fabrik für CI-Gate und Invarianten-Cache (Testdesign #14).

Die Tarifänderungen des Gate-Satzes und des Cache-Tests waren doppelt
implementiert. Hier liegen die Bausteine einmal: beide Aufrufer bauen daraus
ihren eigenen, dokumentierten Satz; die Szenario-Zusammensetzung bleibt bei
ihnen. Reine Datenkopien ohne Engine-Lauf, damit der Test-Layer sie ohne
Browser-Pfad importieren kann.
"""

from __future__ import annotations

from collections.abc import Sequence

from steuerschweiz.daten.schema import Tarif

__all__ = [
    "tarife_mit_geklemmter_grenze",
    "tarife_mit_stufe",
    "tarife_mit_verschobener_grenze",
]


def tarife_mit_stufe(
    tarife: Sequence[Tarif],
    tarifart: str,
    index: int,
    *,
    ab: int | None = None,
    satz: float | None = None,
) -> tuple[Tarif, ...]:
    """Kopiert die Tarife und setzt an einer Stufe ``ab`` und/oder ``satz``."""

    aktualisiert: dict[str, float | int] = {}
    if ab is not None:
        aktualisiert["ab"] = ab
    if satz is not None:
        aktualisiert["satz"] = satz
    ergebnis: list[Tarif] = []
    for tarif in tarife:
        if tarif.tarifart != tarifart:
            ergebnis.append(tarif)
            continue
        stufen = list(tarif.stufen)
        stufen[index] = stufen[index].model_copy(update=aktualisiert)
        ergebnis.append(tarif.model_copy(update={"stufen": tuple(stufen)}))
    return tuple(ergebnis)


def tarife_mit_verschobener_grenze(
    tarife: Sequence[Tarif], tarifart: str, index: int, delta: int
) -> tuple[Tarif, ...]:
    """Verschiebt eine Tarifgrenze um ``delta`` CHF, nie unter null."""

    ziel = next((tarif for tarif in tarife if tarif.tarifart == tarifart), None)
    if ziel is None:
        return tuple(tarife)
    return tarife_mit_stufe(tarife, tarifart, index, ab=max(0, ziel.stufen[index].ab + delta))


def tarife_mit_geklemmter_grenze(
    tarife: Sequence[Tarif], tarifart: str, index: int
) -> tuple[Tarif, ...]:
    """Setzt eine Grenze absichtlich auf 0; die Engine klemmt die Überlappung."""

    return tarife_mit_stufe(tarife, tarifart, index, ab=0)
