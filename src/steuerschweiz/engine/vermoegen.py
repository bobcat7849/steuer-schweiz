"""Vermögenssteuer und Verteilungs-Interim (FR-002(e), Q9, A-010).

Die Vermögenssteuer folgt dem Faktormodell (C-006): einfacher Vermögenstarif
mal Kantonssteuerfuss plus einfacher Vermögenstarif mal Gemeindesteuerfuss.
Vermögen null oder negativ ergibt eine Belastung von null (FR-008, E-001).

Die Verteilung ist die unsicherste Säule des Modells: die ESTV-Verteilung
liegt noch nicht importiert vor. ``verteile_vermoegen`` ordnet deshalb jeder
Haushalt einen Klassenmittelwert zu — Vermögensklasse nach Rang des
Haushaltseinkommens — und ist ausdrücklich ein Interim, das der
Bevölkerungsgenerator später durch eine echte Ziehung aus der
ESTV-Verteilungsstatistik ersetzt. Die Kennzeichnung kommt aus dem
``status``-Feld der Datendatei.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

from steuerschweiz.daten.schema import VermoegensverteilungDatei

from .tarif import Tarifstufen, einfacher_tarif

Array = NDArray[np.float64]


def einfache_vermoegenssteuer(vermoegen: ArrayLike, tarif: Tarifstufen) -> Array:
    """Einfache Vermögenssteuer vor Steuerfüssen (Null bei Vermögen ≤ 0)."""

    return einfacher_tarif(np.maximum(np.asarray(vermoegen, dtype=np.float64), 0.0), tarif)


def verteile_vermoegen(einkommen: ArrayLike, verteilung: VermoegensverteilungDatei) -> Array:
    """Interim: Vermögen je Haushalt aus Klassenanteilen und Klassenmitteln.

    Die Zuordnung ist deterministisch: die Haushalte werden nach Einkommen
    sortiert und in der Reihenfolge ihres Rangs auf die kumulierten
    Klassenanteile verteilt. Jeder Haushalt erhält das Klassenmittel.
    """

    eink = np.asarray(einkommen, dtype=np.float64)
    anzahl = len(eink)
    if anzahl == 0:
        return np.zeros(0, dtype=np.float64)

    anteile = np.array([zeile.anteil for zeile in verteilung.zeilen], dtype=np.float64)
    mittel = np.array([zeile.mittel_chf for zeile in verteilung.zeilen], dtype=np.float64)
    kumuliert = np.cumsum(anteile)

    reihenfolge = np.argsort(eink, kind="stable")
    rang = np.empty(anzahl, dtype=np.float64)
    rang[reihenfolge] = (np.arange(anzahl, dtype=np.float64) + 0.5) / anzahl
    klasse = np.minimum(np.searchsorted(kumuliert, rang, side="right"), len(mittel) - 1)
    return mittel[klasse]
