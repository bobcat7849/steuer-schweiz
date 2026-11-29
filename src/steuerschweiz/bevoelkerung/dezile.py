"""Äquivalenzskalierte, personengewichtete Baseline-Dezile (FR-022).

Die Dezile werden genau einmal auf der Baseline gebildet: die Grenzen sind
danach fest und werden für jedes Szenario unverändert wieder verwendet
(FR-022(a)). Gezählt wird pro Person, nicht pro Haushalt (FR-022).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

DEZILE = 10
"""Zahl der Dezile (FR-022)."""


def gewichtetes_quantil(
    werte: npt.NDArray[np.float64],
    gewichte: npt.NDArray[np.float64],
    quantil: float,
) -> float:
    """Quantil der gewichteten Stichprobe; ``quantil`` in (0, 1)."""

    if not 0 < quantil < 1:
        raise ValueError("quantil muss zwischen 0 und 1 liegen")
    ordnung = np.argsort(werte, kind="stable")
    sortiert = werte[ordnung]
    kumuliert = np.cumsum(gewichte[ordnung])
    ziel = quantil * kumuliert[-1]
    index = int(np.searchsorted(kumuliert, ziel, side="left"))
    return float(sortiert[min(index, len(sortiert) - 1)])


def baseline_dezilgrenzen(
    aequivalenzeinkommen: npt.NDArray[np.float64],
    gewichte: npt.NDArray[np.float64],
) -> tuple[float, ...]:
    """Die neun Grenzen der personengewichteten Baseline-Dezile."""

    return tuple(
        gewichtetes_quantil(aequivalenzeinkommen, gewichte, dezil / DEZILE)
        for dezil in range(1, DEZILE)
    )


def weise_dezile_zu(
    aequivalenzeinkommen: npt.NDArray[np.float64],
    grenzen: tuple[float, ...],
) -> npt.NDArray[np.int64]:
    """Ordnet Werte den fixierten Dezilgrenzen zu (1–10).

    Dieselbe Funktion dient Baseline und Szenarien; sie ordnet nie neu, weil
    sie ausschliesslich die übergebenen Grenzen verwendet (FR-022(a)).
    """

    if len(grenzen) != DEZILE - 1:
        raise ValueError("es müssen neun Dezilgrenzen übergeben werden")
    dezile = np.searchsorted(np.asarray(grenzen, dtype=np.float64), aequivalenzeinkommen)
    return (dezile + 1).astype(np.int64)


def baseline_dezile(
    aequivalenzeinkommen: npt.NDArray[np.float64],
    gewichte: npt.NDArray[np.float64],
) -> tuple[tuple[float, ...], npt.NDArray[np.int64]]:
    """Bildet die Baseline-Dezile einmal und liefert Grenzen und Zuordnung."""

    grenzen = baseline_dezilgrenzen(aequivalenzeinkommen, gewichte)
    return grenzen, weise_dezile_zu(aequivalenzeinkommen, grenzen)
