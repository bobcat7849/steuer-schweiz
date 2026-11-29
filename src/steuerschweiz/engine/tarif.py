"""Einfacher Tarif mit Stufen-Semantik ``{ab, satz}`` (FR-002, FR-026, C-006).

Jede Stufe gilt ab ihrer Grenze ``ab`` bis zur nächsten Grenze; der Satz ist
der Grenzsteuersatz in diesem Intervall, die letzte Stufe läuft bis unendlich.
Überlappende Grenzen werden geklemmt: eine Stufe ohne Breite zählt nicht,
doppelt besteuert wird nicht. Es gibt keine Monotonieprüfung — der amtliche
Bundestarif fällt am oberen Rand (13,2 % → 11,5 %).

Der Verheiratetentarif ist eine eigene Stufentabelle aus der Datendatei
(A-016, FR-002(a)); einen Splitting-Faktor gibt es nicht.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from steuerschweiz.daten.schema import Tarif, Tarifstufe

Array = NDArray[np.float64]


@dataclass(frozen=True)
class Stufe:
    """Eine geklemmte Stufe: gilt von ``von`` bis ``bis`` mit ``satz``."""

    von: float
    bis: float
    satz: float


@dataclass(frozen=True)
class Tarifstufen:
    """Stufen eines einfachen Tarifs; ``satz`` als Bruchteil (0.02 = 2 %)."""

    ab: Array
    satz: Array

    @classmethod
    def aus(cls, tarif: Tarif) -> Tarifstufen:
        """Baut die Stufen aus einer Tarif-Datendatei."""

        return cls.aus_stufen(tarif.stufen)

    @classmethod
    def aus_stufen(cls, stufen: tuple[Tarifstufe, ...]) -> Tarifstufen:
        """Baut die Stufen aus ``{ab, satz}``-Einträgen (Prozent → Bruchteil)."""

        return cls(
            ab=np.array([stufe.ab for stufe in stufen], dtype=np.float64),
            satz=np.array([stufe.satz / 100 for stufe in stufen], dtype=np.float64),
        )

    def intervalle(self) -> Iterator[Stufe]:
        """Die Stufen als geklemmte Intervalle in aufsteigender Reihenfolge.

        Eine Grenze unter der vorangehenden Stufe wird geklemmt: die Stufe
        beginnt dann erst an der letzten erreichten Grenze; bleibt keine Breite,
        entfällt sie. Beide Rechenarten (Steuer und Grenzsatz) lesen dieselbe
        Folge und können nicht auseinanderlaufen.
        """

        untere = 0.0
        anzahl = len(self.ab)
        for index in range(anzahl):
            von = max(float(self.ab[index]), untere)
            bis = float(self.ab[index + 1]) if index + 1 < anzahl else np.inf
            if bis > von:
                yield Stufe(von=von, bis=bis, satz=float(self.satz[index]))
                untere = bis


def tarif_der_art(tarife: tuple[Tarif, ...], tarifart: str) -> Tarif:
    """Sucht die Stufentabelle einer Veranlagungsart (grundtarif/verheiratetentarif)."""

    for tarif in tarife:
        if tarif.tarifart == tarifart:
            return tarif
    raise ValueError(f"Tarifart {tarifart} fehlt")


def einfacher_tarif(steuerbar: ArrayLike, tarif: Tarifstufen) -> Array:
    """Einfache Staatssteuer vor Steuerfüssen, vektorisiert über Haushalte."""

    x = np.maximum(np.asarray(steuerbar, dtype=np.float64), 0.0)
    steuer = np.zeros_like(x)
    for stufe in tarif.intervalle():
        oben = np.minimum(x, stufe.bis)
        steuer = steuer + np.maximum(oben - stufe.von, 0.0) * stufe.satz
    return steuer


def grenzsatz(steuerbar: ArrayLike, tarif: Tarifstufen) -> Array:
    """Stufensatz am steuerbaren Einkommen (Bruchteil, z. B. 0.10 für 10 %)."""

    x = np.maximum(np.asarray(steuerbar, dtype=np.float64), 0.0)
    satz = np.zeros_like(x)
    for stufe in tarif.intervalle():
        satz = np.where((x >= stufe.von) & (x < stufe.bis), stufe.satz, satz)
    return satz
