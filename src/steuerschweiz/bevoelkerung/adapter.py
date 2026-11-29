"""Adapter Generator → Engine: Haushaltsbevölkerung als Engine-Eingabe (FR-007).

Der Generator erzeugt Haushalte mit einem Haushaltseinkommen; die Engine will
Erwerbs- und übrige Einkünfte je Erwachsenem ``(n, 2)``. Dieses Modul ist die
einzige Stelle, die den Split vornimmt; die Engine kennt den Generator nicht.

Das gezogene Haushaltseinkommen bleibt die kalibrierte Gesamtgrösse: die
übrigen Einkünfte (A-011) sind ein *Teil* davon, nicht ein Zuschlag. Erwerbs-
und übrige Einkünfte werden je Erwachsenem mit derselben Split-Regel verteilt
(A-022, Ticket #3/#4):

* Ein-Erwachsenen-Haushalt: 100 % auf Platz 0.
* Zwei Erwachsene, genau eine erwerbstätige Person: 100 % auf diese Person.
* Zwei Erwachsene ohne genau eine erwerbstätige Person (beide erwerbstätig oder
  beide nicht): 60 % auf Platz 0, 40 % auf Platz 1.

Zwei Erwachsene gelten als gemeinsam veranlagt (Ehepaarhaushalt, A-020). Das
Vermögen bleibt ``None``: der Generator modelliert kein Vermögen, die Engine
zieht ihr Interim aus der Verteilungsdatei (Q9).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from ..engine import Bevoelkerung as EngineBevoelkerung
from ..erwerbsstatus import NICHTERWERBSTATIG
from .generator import Bevoelkerung

ANNAHME_SPLIT = (
    "Erwachsenen-Split (A-022): Ein-Erwachsenen-Haushalt 100 % auf Platz 0; bei zwei "
    "Erwachsenen mit genau einer erwerbstätigen Person 100 % auf diese, sonst 60/40; "
    "die übrigen Einkünfte sind Teil des Haushaltseinkommens (A-011), der Rest ist "
    "Erwerbseinkommen"
)
"""Die Split-Annahme im Klartext; der Bericht weist sie aus."""


def _erwachsenenanteile(
    erwachsene: npt.NDArray[np.int64], erwerbsstatus: npt.NDArray[np.int64]
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Anteile der beiden Erwachsenen am Haushaltseinkommen (``ANNAHME_SPLIT``)."""

    anzahl = len(erwachsene)
    erste = np.full(anzahl, 0.6, dtype=np.float64)
    zweite = np.full(anzahl, 0.4, dtype=np.float64)

    allein = erwachsene == 1
    erste[allein] = 1.0
    zweite[allein] = 0.0

    aktiv = erwerbsstatus != NICHTERWERBSTATIG
    genau_eine = (erwachsene == 2) & (aktiv.sum(axis=1) == 1)
    erste[genau_eine] = np.where(aktiv[genau_eine, 0], 1.0, 0.0)
    zweite[genau_eine] = 1.0 - erste[genau_eine]
    return erste, zweite


def _erwachsenen_reihenfolge(
    ist_kind: npt.NDArray[np.bool_],
    erwachsene: npt.NDArray[np.int64],
    erwerbsstatus: npt.NDArray[np.int64],
) -> npt.NDArray[np.int64]:
    """Erwerbsstatus der beiden Erwachsenen als ``(n, 2)``.

    Die Personenliste führt je Haushalt zuerst die Erwachsenen; ein Haushalt mit
    einem Erwachsenen hat auf Platz 1 den Code ``NICHTERWERBSTATIG``.
    """

    status = np.full((len(erwachsene), 2), NICHTERWERBSTATIG, dtype=np.int64)
    erwachsenen_index = np.flatnonzero(~ist_kind)
    beginn = np.concatenate(([0], np.cumsum(erwachsene)[:-1]))
    status[:, 0] = erwerbsstatus[erwachsenen_index[beginn]]
    zwei = erwachsene == 2
    status[zwei, 1] = erwerbsstatus[erwachsenen_index[beginn[zwei] + 1]]
    return status


def als_engine_eingabe(bevoelkerung: Bevoelkerung) -> EngineBevoelkerung:
    """Baut die Engine-Eingabe aus der erzeugten Bevölkerung (FR-007, A-022)."""

    haushalte = bevoelkerung.haushalte
    personen = bevoelkerung.personen
    erwerbsstatus = _erwachsenen_reihenfolge(
        personen.kind, haushalte.erwachsene, personen.erwerbsstatus
    )
    erste, zweite = _erwachsenenanteile(haushalte.erwachsene, erwerbsstatus)
    # Erwerbseinkommen ist der Rest des gezogenen Haushaltseinkommens nach den
    # übrigen Einkünften; beide Teile werden mit derselben Regel verteilt.
    erwerb = haushalte.einkommen - haushalte.uebrige_einkuenfte
    einkommen = np.stack([erwerb * erste, erwerb * zweite], axis=1)
    uebrige = np.stack(
        [haushalte.uebrige_einkuenfte * erste, haushalte.uebrige_einkuenfte * zweite],
        axis=1,
    )
    return EngineBevoelkerung(
        einkommen=einkommen,
        uebrige_einkuenfte=uebrige,
        erwerbsstatus=erwerbsstatus,
        verheiratet=haushalte.erwachsene == 2,
        kinder=haushalte.kinder,
        gemeinde=haushalte.gemeinde,
        dezil=haushalte.dezil,
        vermoegen=None,
    )
