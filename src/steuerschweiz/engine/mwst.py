"""MWST-Belastung je Haushalt aus Konsumquoten und Satzgruppen (FR-005, A-005).

Die Konsumquote je Dezil und Satzgruppe ist der Anteil des Bruttoeinkommens,
der in dieser Satzgruppe konsumiert wird. Auf den Konsum wird der im Preis
enthaltene Steueranteil ``satz / (100 + satz)`` angewendet (A-005): der Konsum
ist brutto, die Steuer steckt im Preis. Die Engine deckelt den Konsum nicht;
Konsum über dem Einkommen ist Entsparen und zulässig (E-006).

Das Dezil kommt fixiert aus der Baseline-Bevölkerung (FR-022) und wird aus dem
äquivalenzskalierten Einkommen gebildet. Die Quote wird auf das tatsächliche
Bruttoeinkommen des Haushalts angewendet, nicht auf das äquivalenzskalierte
Einkommen: sie ist ein Anteil des Einkommens, die Skalierung dient nur der
Dezilbildung. Die Satzgruppen-Skalierungsfaktoren der Datei werden hier bewusst
noch nicht angewendet; das ist die Kalibrierung in #1.8 (A-006).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.daten.schema import SATZGRUPPEN, KonsumquotenDatei

Array = NDArray[np.float64]


@dataclass(frozen=True)
class MwstBelastung:
    """Konsum und MWST je Haushalt, getrennt nach Satzgruppe."""

    konsum: Array
    normal: Array
    reduktion: Array
    sonder: Array
    total: Array
    grenzsatz: Array
    """Anteil des zusätzlichen Bruttoeinkommens, der als MWST anfällt."""


def _tabellen(datei: KonsumquotenDatei) -> dict[str, Array]:
    """Konsumquote je Satzgruppe in Dezilreihenfolge (Index 0 = Dezil 1)."""

    tabellen = {gruppe: np.zeros(10, dtype=np.float64) for gruppe in SATZGRUPPEN}
    for zeile in datei.zeilen:
        tabellen[zeile.satzgruppe][zeile.dezil - 1] = zeile.quote
    return tabellen


def _steueranteil(satz_prozent: float) -> float:
    """Im Preis enthaltener Steueranteil bei gegebenem MWST-Satz (A-005)."""

    satz = satz_prozent / 100.0
    return satz / (1.0 + satz)


def berechne_mwst(
    brutto: Array, dezil: NDArray[np.int64], datei: KonsumquotenDatei
) -> MwstBelastung:
    """Rechnet die MWST je Haushalt aus Bruttoeinkommen und fixiertem Dezil."""

    if brutto.shape != dezil.shape:
        raise ValueError("MWST: Bruttoeinkommen und Dezil müssen gleich lang sein")
    if np.any(dezil < 1) or np.any(dezil > 10):
        raise ValueError("MWST: Dezil muss zwischen 1 und 10 liegen")

    tabellen = _tabellen(datei)
    index = dezil - 1
    basis = np.maximum(brutto, 0.0)
    saetze = {
        "normal": datei.mwst_satz_normal,
        "reduktion": datei.mwst_satz_reduktion,
        "sonder": datei.mwst_satz_sonder,
    }
    konsum = {gruppe: basis * tabellen[gruppe][index] for gruppe in SATZGRUPPEN}
    steuern = {gruppe: konsum[gruppe] * _steueranteil(saetze[gruppe]) for gruppe in SATZGRUPPEN}
    grenzsatz = sum(
        tabellen[gruppe][index] * _steueranteil(saetze[gruppe]) for gruppe in SATZGRUPPEN
    )
    return MwstBelastung(
        konsum=konsum["normal"] + konsum["reduktion"] + konsum["sonder"],
        normal=steuern["normal"],
        reduktion=steuern["reduktion"],
        sonder=steuern["sonder"],
        total=steuern["normal"] + steuern["reduktion"] + steuern["sonder"],
        grenzsatz=np.asarray(grenzsatz, dtype=np.float64),
    )
