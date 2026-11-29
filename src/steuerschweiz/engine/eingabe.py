"""Schnittstelle Bevölkerung → Engine (FR-007, FR-004(c), A-011, A-013).

Der Bevölkerungsgenerator übergibt seine Haushalte als Numpy-Arrays. Die
Engine verlangt nichts weiter als dieses Datenobjekt: keine Datei, keinen
Generator, keinen Zustand. Die Schnittstelle ist bewusst schmal und
strukturell; ein Generator kann sie direkt füllen.

Ein Haushalt hat ein oder zwei Erwachsene (Spalte 0 und 1) und Kinder. Das
Erwerbseinkommen steht je Erwachsenem, damit Berufskosten und Sozialabgaben
personenweise rechnen (FR-007); die übrigen Einkünfte (Kapitalerträge, A-011)
stehen ebenfalls je Erwachsenem, zählen aber nur zum steuerbaren Einkommen.
Die Steuer rechnet auf dem Haushaltseinkommen (E-008). Der Erwerbsstatus je
Erwachsenem steuert die Beiträge (FR-004(c)).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.erwerbsstatus import (
    ANGESTELLT,
    NICHTERWERBSTATIG,
    SELBSTSTAENDIG,
    STATUS_CODE,
    STATUS_NAMEN,
)

Array = NDArray[np.float64]

__all__ = [
    "ANGESTELLT",
    "NICHTERWERBSTATIG",
    "SELBSTSTAENDIG",
    "STATUS_CODE",
    "STATUS_NAMEN",
    "Bevoelkerung",
]


@dataclass(frozen=True)
class Bevoelkerung:
    """Haushalts-Arrays; Zeilen sind Haushalte, Spalten die beiden Erwachsenen."""

    einkommen: Array  # (n, 2) Erwerbseinkommen je Erwachsenem in CHF
    uebrige_einkuenfte: Array  # (n, 2) übrige Einkünfte je Erwachsenem in CHF
    erwerbsstatus: NDArray[np.int64]  # (n, 2) Statuscode je Erwachsenem
    verheiratet: NDArray[np.bool_]  # (n,) gemeinsam veranlagt
    kinder: NDArray[np.int64]  # (n,) Anzahl Kinder
    gemeinde: NDArray[np.int64]
    """(n,) Position in ``steuerfuesse.gemeinden`` (Index-Vertrag mit dem Generator)."""

    dezil: NDArray[np.int64]
    """(n,) fixiertes Baseline-Dezil 1–10 (FR-022); Grundlage der MWST-Konsumquote."""

    vermoegen: Array | None = None  # (n,) steuerbares Vermögen; None = Interim

    @property
    def anzahl(self) -> int:
        return int(self.einkommen.shape[0])

    @property
    def personen(self) -> Array:
        """Personenzahl je Haushalt für die personengewichtete Hochrechnung."""

        erwachsene = np.where(self.verheiratet, 2.0, 1.0)
        return erwachsene + self.kinder.astype(np.float64)

    def pruefe(self, anzahl_gemeinden: int) -> None:
        """Lehnt unvollständige Merkmale mit Meldung ab (FR-007(a))."""

        for name, feld in (
            ("einkommen", self.einkommen),
            ("uebrige_einkuenfte", self.uebrige_einkuenfte),
            ("erwerbsstatus", self.erwerbsstatus),
        ):
            if feld.ndim != 2 or feld.shape[1] != 2:
                raise ValueError(f"Bevölkerung: {name} muss die Form (n, 2) haben")
        for name, feld in (
            ("verheiratet", self.verheiratet),
            ("kinder", self.kinder),
            ("gemeinde", self.gemeinde),
            ("dezil", self.dezil),
        ):
            if feld.ndim != 1:
                raise ValueError(f"Bevölkerung: {name} muss eindimensional sein")

        anzahl = self.anzahl
        if anzahl == 0:
            return
        for name, feld in (
            ("einkommen", self.einkommen),
            ("uebrige_einkuenfte", self.uebrige_einkuenfte),
            ("erwerbsstatus", self.erwerbsstatus),
        ):
            if len(feld) != anzahl:
                raise ValueError(f"Bevölkerung: {name} hat {len(feld)} statt {anzahl} Zeilen")
        for name, feld in (
            ("verheiratet", self.verheiratet),
            ("kinder", self.kinder),
            ("gemeinde", self.gemeinde),
            ("dezil", self.dezil),
        ):
            if len(feld) != anzahl:
                raise ValueError(f"Bevölkerung: {name} hat {len(feld)} statt {anzahl} Zeilen")
        if self.vermoegen is not None and len(self.vermoegen) != anzahl:
            raise ValueError(
                f"Bevölkerung: vermoegen hat {len(self.vermoegen)} statt {anzahl} Zeilen"
            )

        if not np.all(np.isfinite(self.einkommen)):
            raise ValueError("Bevölkerung: Einkommen enthält keinen gültigen Wert")
        if not np.all(np.isfinite(self.uebrige_einkuenfte)):
            raise ValueError("Bevölkerung: übrige Einkünfte enthalten keinen gültigen Wert")
        if not np.isin(self.erwerbsstatus, list(STATUS_NAMEN)).all():
            erlaubt = ", ".join(f"{code} = {name}" for code, name in sorted(STATUS_NAMEN.items()))
            raise ValueError(f"Bevölkerung: unbekannter Erwerbsstatus (erlaubt: {erlaubt})")
        if np.any(self.kinder < 0) or not np.all(np.equal(np.mod(self.kinder, 1), 0)):
            raise ValueError("Bevölkerung: Kinder müssen ganze Zahlen ab 0 sein")
        if np.any(self.gemeinde < 0) or np.any(self.gemeinde >= anzahl_gemeinden):
            raise ValueError(f"Bevölkerung: Gemeindezuordnung ausserhalb 0..{anzahl_gemeinden - 1}")
        if np.any(self.dezil < 1) or np.any(self.dezil > 10):
            raise ValueError("Bevölkerung: Dezil muss zwischen 1 und 10 liegen")
        if self.vermoegen is not None and not np.all(np.isfinite(self.vermoegen)):
            raise ValueError("Bevölkerung: Vermögen enthält keinen gültigen Wert")

        alleinstehend = np.logical_not(self.verheiratet)
        if np.any(self.einkommen[alleinstehend, 1] != 0) or np.any(
            self.uebrige_einkuenfte[alleinstehend, 1] != 0
        ):
            raise ValueError(
                "Bevölkerung: alleinstehender Haushalt hat ein zweites erwachsenes Mitglied"
            )
        if np.any(self.erwerbsstatus[alleinstehend, 1] != NICHTERWERBSTATIG):
            raise ValueError(
                "Bevölkerung: alleinstehender Haushalt muss in Spalte 1 den Status "
                f"{NICHTERWERBSTATIG} (nichterwerbstaetig) tragen"
            )
