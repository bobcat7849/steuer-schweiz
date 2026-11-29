"""Gesamtaufkommen: NP-Mikrosimulation, JP-Block und Bundesaggregate getrennt (FR-033, FR-034).

Die drei Blöcke bleiben im Bericht getrennt und werden nur für den Total
addiert. Bundesaggregate sind Jahreswerte des Bundes und werden weder pro
Person verteilt noch in die Haushaltsbelastung eingerechnet (FR-034(a),(c)).
"""

from __future__ import annotations

from dataclasses import dataclass

from steuerschweiz.daten.schema import BundesaggregateDatei, BundesaggregatZeile
from steuerschweiz.engine import Totale

from .jp import JpTotale


@dataclass(frozen=True)
class Bundesaggregate:
    """Mineralölsteuer inkl. LSVA, Zölle und übrige Bundesabgaben (FR-034)."""

    zeilen: tuple[BundesaggregatZeile, ...]

    @classmethod
    def aus(cls, datei: BundesaggregateDatei) -> Bundesaggregate:
        return cls(zeilen=datei.zeilen)

    @property
    def total(self) -> float:
        return sum(zeile.betrag_chf for zeile in self.zeilen)

    def je_abgabeart(self) -> dict[str, float]:
        """Schlüssel für die Anker-Tafel (FR-016(c))."""

        return {zeile.abgabeart: zeile.betrag_chf for zeile in self.zeilen}

    def je_ebene(self) -> dict[str, float]:
        """Bundesaggregate gehören ausschliesslich dem Bund (FR-017)."""

        return {"bund": self.total}


@dataclass(frozen=True)
class Kennzahlen:
    """Aufkommen der drei Blöcke plus Total (FR-033(a), FR-023(a))."""

    pro_person: Totale
    jp: JpTotale
    bund: Bundesaggregate

    @property
    def summe_pro_person(self) -> float:
        """Nur NP-Mikrosimulation und Beitragsaufkommen; unverändert seit #1.5."""

        return self.pro_person.belastung

    @property
    def summe_aggregate(self) -> float:
        return self.jp.total + self.bund.total

    @property
    def total(self) -> float:
        return self.summe_pro_person + self.summe_aggregate

    def je_abgabeart(self) -> dict[str, float]:
        """Alle Abgabearten für den Anker-Abgleich (FR-016(d))."""

        return {
            **self.pro_person.je_abgabeart(),
            **self.jp.je_abgabeart(),
            **self.bund.je_abgabeart(),
        }

    def je_ebene(self) -> dict[str, float]:
        """Aufkommen je Empfänger inklusive JP und Bundesaggregaten (FR-017)."""

        np = self.pro_person.je_ebene()
        return {
            "bund": np["bund"] + self.bund.total,
            "kanton": np["kanton"] + self.jp.kanton,
            "gemeinde": np["gemeinde"] + self.jp.gemeinde,
            "sozialwerk": np["sozialwerk"],
            "versicherer": np["versicherer"],
        }

    def je_ebene_kategorie(self) -> dict[str, dict[str, float]]:
        """Je Ebene getrennt nach NP, JP und Bundesaggregat (FR-033(a))."""

        np = self.pro_person.je_ebene()
        return {
            "bund": {"np": np["bund"], "bundesaggregat": self.bund.total},
            "kanton": {"np": np["kanton"], "jp": self.jp.kanton},
            "gemeinde": {"np": np["gemeinde"], "jp": self.jp.gemeinde},
            "sozialwerk": {"np": np["sozialwerk"]},
            "versicherer": {"np": np["versicherer"]},
        }
