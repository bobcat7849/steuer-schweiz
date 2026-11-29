"""Berichtsstruktur der Engine: je Haushalt und als Totale je Ebene/Abgabeart.

Jede Zahl nennt ihre Bezugsbasis (FR-001(e)): die Totalbelastung enthält den
Arbeitgeberanteil der Sozialabgaben, das verfügbare Einkommen nicht. Die
Kennzeichnungen tragen die Unsicherheit der Vermögenssäule (Q9) und das
Interim der Verteilung.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]

BEZUGSBASIS = (
    "Totalbelastung: Steuern plus Arbeitnehmer- und Arbeitgeberanteil der "
    "Sozialabgaben, ohne MWST und ohne Bundesaggregate",
    "Bruttoeinkommen: Erwerbseinkommen plus übrige Einkünfte (Kapitalerträge, A-011)",
    "Verfügbares Einkommen: Bruttoeinkommen minus Arbeitnehmeranteil minus Steuern, "
    "ohne Arbeitgeberanteil",
    "Durchschnittsbelastungssatz: Totalbelastung geteilt durch Bruttoeinkommen",
    "Grenzbelastungssatz: Belastung einer zusätzlichen Einheit Erwerbseinkommen aus "
    "Steuern und Sozialabgaben; Grenzsteuersatz: nur die Steuern, und zugleich die "
    "Belastung einer zusätzlichen Einheit übriger Einkünfte (keine Sozialabgaben, "
    "keine Berufskosten)",
)


@dataclass(frozen=True)
class Abzuege:
    """Angewendete Abzugspositionen eines Haushalts (FR-003(c))."""

    berufskosten: Array
    versicherung: Array
    verheiratet: Array
    kinder: Array
    sozialabgaben: Array
    total: Array

    def positionen(self) -> dict[str, Array]:
        """Benannte Positionen für die Belastungsaufstellung."""

        return {
            "berufskosten": self.berufskosten,
            "versicherung": self.versicherung,
            "verheiratet": self.verheiratet,
            "kinder": self.kinder,
            "sozialabgaben": self.sozialabgaben,
        }


@dataclass(frozen=True)
class Haushaltsbelastung:
    """Belastung je Haushalt, alle Beträge in CHF je Jahr."""

    brutto: Array
    uebrige: Array
    steuerbar_kanton: Array
    steuerbar_bund: Array
    abzuege_kanton: Abzuege
    abzuege_bund: Abzuege
    ahv_an: Array
    ahv_ag: Array
    alv_an: Array
    alv_ag: Array
    uvg_an: Array
    uvg_ag: Array
    ktg_an: Array
    ktg_ag: Array
    kanton_einkommen: Array
    gemeinde_einkommen: Array
    bund_dbst: Array
    kanton_vermoegen: Array
    gemeinde_vermoegen: Array
    steuern: Array
    sozial_an: Array
    sozial_ag: Array
    belastung: Array
    verfuegbar: Array
    durchschnittssatz: Array
    grenz_steuersatz: Array
    grenz_belastungssatz: Array

    def __len__(self) -> int:
        return int(self.brutto.shape[0])


@dataclass(frozen=True)
class Totale:
    """Summen je Ebene und Abgabeart (FR-001(a), FR-014)."""

    bund_dbst: float
    kanton_einkommen: float
    gemeinde_einkommen: float
    kanton_vermoegen: float
    gemeinde_vermoegen: float
    ahv_an: float
    ahv_ag: float
    alv_an: float
    alv_ag: float
    uvg_an: float
    uvg_ag: float
    ktg_an: float
    ktg_ag: float
    steuern: float
    sozial_an: float
    sozial_ag: float
    belastung: float

    @classmethod
    def aus(cls, haushalte: Haushaltsbelastung, gewichte: Array | None = None) -> Totale:
        """Summen je Ebene und Abgabeart; ``gewichte`` rechnet auf die Bevölkerung hoch.

        Ohne Gewichte sind die Summen die Modellstichprobe; mit Gewichten
        (FR-015) ist jede Haushaltsgrösse mit ihrem Hochrechnungsgewicht
        multipliziert.
        """

        def summe(feld: Array) -> float:
            if gewichte is None:
                return float(np.sum(feld))
            return float(np.sum(feld * gewichte))

        steuern = summe(haushalte.steuern)
        sozial_an = summe(haushalte.sozial_an)
        sozial_ag = summe(haushalte.sozial_ag)
        return cls(
            bund_dbst=summe(haushalte.bund_dbst),
            kanton_einkommen=summe(haushalte.kanton_einkommen),
            gemeinde_einkommen=summe(haushalte.gemeinde_einkommen),
            kanton_vermoegen=summe(haushalte.kanton_vermoegen),
            gemeinde_vermoegen=summe(haushalte.gemeinde_vermoegen),
            ahv_an=summe(haushalte.ahv_an),
            ahv_ag=summe(haushalte.ahv_ag),
            alv_an=summe(haushalte.alv_an),
            alv_ag=summe(haushalte.alv_ag),
            uvg_an=summe(haushalte.uvg_an),
            uvg_ag=summe(haushalte.uvg_ag),
            ktg_an=summe(haushalte.ktg_an),
            ktg_ag=summe(haushalte.ktg_ag),
            steuern=steuern,
            sozial_an=sozial_an,
            sozial_ag=sozial_ag,
            belastung=steuern + sozial_an + sozial_ag,
        )

    def je_ebene(self) -> dict[str, float]:
        """Aufkommen je Empfänger (FR-017)."""

        return {
            "bund": self.bund_dbst,
            "kanton": self.kanton_einkommen + self.kanton_vermoegen,
            "gemeinde": self.gemeinde_einkommen + self.gemeinde_vermoegen,
            "sozialwerk": self.ahv_an + self.ahv_ag + self.alv_an + self.alv_ag,
            "versicherer": self.uvg_an + self.uvg_ag + self.ktg_an + self.ktg_ag,
        }

    def je_abgabeart(self) -> dict[str, float]:
        """Aufkommen je Abgabeart mit getrenntem AN/AG-Anteil (FR-001(d))."""

        return {
            "direkte_bundessteuer": self.bund_dbst,
            "kanton_einkommen": self.kanton_einkommen,
            "gemeinde_einkommen": self.gemeinde_einkommen,
            "kanton_vermoegen": self.kanton_vermoegen,
            "gemeinde_vermoegen": self.gemeinde_vermoegen,
            "ahv_an": self.ahv_an,
            "ahv_ag": self.ahv_ag,
            "alv_an": self.alv_an,
            "alv_ag": self.alv_ag,
            "uvg_an": self.uvg_an,
            "uvg_ag": self.uvg_ag,
            "ktg_an": self.ktg_an,
            "ktg_ag": self.ktg_ag,
        }


@dataclass(frozen=True)
class Bericht:
    """Ergebnis eines Engine-Laufs auf einer Bevölkerung."""

    haushalte: Haushaltsbelastung
    totale: Totale
    markierungen: tuple[str, ...]
    bezugsbasis: tuple[str, ...] = BEZUGSBASIS

    @property
    def anzahl_haushalte(self) -> int:
        return len(self.haushalte)
