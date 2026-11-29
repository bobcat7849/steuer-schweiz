"""Die drei Vergleichsmetriken aus FR-023 (Q6).

* (a) Einnahmen je Ebene und Abgabeart, NP-Mikrosimulation, JP-Aggregatblock
  und Bundesaggregate getrennt plus Total (FR-023(a), FR-033, FR-034).
* (b) Effektive Durchschnittsbelastung je Baseline-Dezil, zusätzlich die
  Sicht "nur direkte Steuern" (FR-023(b)). Die Dezile sind einmal auf der
  Baseline fixiert und personengewichtet (FR-022); die Sätze sind Quotienten
  aus personengewichteten Summen, damit Zähler und Nenner dieselbe
  Bevölkerung betreffen.
* (c) Gewinner/Verlierer je Dezil und Haushaltstyp, absolut (Ø je Haushalt)
  und in Prozent des verfügbaren Baseline-Einkommens (FR-023(c)). Die
  Prozent-Spalte ist die aggregierte Nettoänderung geteilt durch das
  aggregierte verfügbare Baseline-Einkommen derselben Gruppe. Ø-Δ und
  Gewinner-/Verlierer-Zähler sind ungewichtet über die Modell-Haushalte
  gerechnet; der Bericht markiert sie als «Modellstichprobe».

Die Gruppierung wird nie neu sortiert: die Dezilzuordnung kommt aus der
Baseline-Bevölkerung (FR-022(a)). Die Gewinnschwelle kommt aus der
Datendatei (FR-025), nicht aus dem Code.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np
import numpy.typing as npt

from steuerschweiz.daten.schema import ANKER_EBENEN

from .kennzahlen import Kennzahlen

Array = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

DEZILE = 10
"""Zahl der Einkommensdezile (FR-022)."""

EinnahmeKategorie = Literal["np", "jp", "bundesaggregat"]


class Haushaltszahlen(Protocol):
    """Die Felder einer Haushaltsbelastung, die die Metriken lesen."""

    @property
    def brutto(self) -> Array: ...

    @property
    def steuern(self) -> Array: ...

    @property
    def belastung(self) -> Array: ...

    @property
    def verfuegbar(self) -> Array: ...

    @property
    def grenz_belastungssatz(self) -> Array: ...


@dataclass(frozen=True)
class DezilBelastung:
    """Effektive Belastung eines Baseline-Dezils (FR-023(b), FR-001(c))."""

    dezil: int
    haushalte: int
    personen: float
    brutto_pro_person: float
    belastung_pro_person_baseline: float
    belastung_pro_person_szenario: float
    satz_baseline: float
    satz_szenario: float
    direkt_satz_baseline: float
    direkt_satz_szenario: float
    grenz_satz_baseline: float
    grenz_satz_szenario: float
    verfuegbar_pro_person_baseline: float
    verfuegbar_pro_person_szenario: float


@dataclass(frozen=True)
class Gruppe:
    """Gewinner/Verlierer einer Gruppe (FR-023(c))."""

    schluessel: str
    anzahl: int
    delta_summe: float
    delta_mittel: float
    """Ø Nettoänderung je Haushalt in CHF."""
    basis_verfuegbar_summe: float
    delta_prozent: float
    """Nettoänderung geteilt durch das verfügbare Baseline-Einkommen."""
    gewinner: int
    verlierer: int
    neutral: int


@dataclass(frozen=True)
class GewinnVerlierer:
    """Gewinner/Verlierer gesamt, je Dezil und je Haushaltstyp (FR-023(c))."""

    gesamt: Gruppe
    nach_dezil: tuple[Gruppe, ...]
    nach_typ: tuple[Gruppe, ...]
    schwelle: float


@dataclass(frozen=True)
class EinnahmeZeile:
    """Eine Einnahmezeile im Baseline-Szenario-Vergleich (FR-023(a))."""

    schluessel: str
    bezeichnung: str
    ebene: str
    kategorie: EinnahmeKategorie
    baseline: float
    szenario: float

    @property
    def delta(self) -> float:
        return self.szenario - self.baseline

    @property
    def delta_prozent(self) -> float | None:
        if abs(self.baseline) < 1e-9:
            return None
        return self.delta / self.baseline


@dataclass(frozen=True)
class EinnahmenVergleich:
    """Einnahmen-Metrik (a) mit getrennten Blöcken und Total (FR-023(a))."""

    zeilen: tuple[EinnahmeZeile, ...]

    def zeile(self, schluessel: str) -> EinnahmeZeile:
        return next(zeile for zeile in self.zeilen if zeile.schluessel == schluessel)

    def summe(self, kategorie: EinnahmeKategorie) -> tuple[float, float]:
        gewaehlt = [zeile for zeile in self.zeilen if zeile.kategorie == kategorie]
        return (
            sum(zeile.baseline for zeile in gewaehlt),
            sum(zeile.szenario for zeile in gewaehlt),
        )

    @property
    def total_baseline(self) -> float:
        return sum(zeile.baseline for zeile in self.zeilen)

    @property
    def total_szenario(self) -> float:
        return sum(zeile.szenario for zeile in self.zeilen)

    def je_ebene(self) -> tuple[EinnahmeZeile, ...]:
        """Summen je Empfänger (FR-017) aus denselben Zeilen."""

        ebene: dict[str, tuple[float, float]] = {}
        for zeile in self.zeilen:
            basis, szenario = ebene.get(zeile.ebene, (0.0, 0.0))
            ebene[zeile.ebene] = (basis + zeile.baseline, szenario + zeile.szenario)
        return tuple(
            EinnahmeZeile(
                schluessel=f"ebene_{name}",
                bezeichnung=name,
                ebene=name,
                kategorie="np",
                baseline=ebene[name][0],
                szenario=ebene[name][1],
            )
            for name in ANKER_EBENEN
            if name in ebene
        )


@dataclass(frozen=True)
class DezilAufkommen:
    """Aufkommen eines Dezils mit Anteil am pro-Person-Aufkommen."""

    dezil: int
    aufkommen: float
    anteil: float


@dataclass(frozen=True)
class Metriken:
    """Alle drei Vergleichsmetriken eines Szenario-Laufs."""

    einnahmen: EinnahmenVergleich
    dezile: tuple[DezilBelastung, ...]
    gewinn_verlierer: GewinnVerlierer
    aufkommen_baseline: tuple[DezilAufkommen, ...]
    aufkommen_szenario: tuple[DezilAufkommen, ...]


_NP_ZEILEN: tuple[tuple[str, str, str], ...] = (
    ("direkte_bundessteuer", "Direkte Bundessteuer", "bund"),
    ("kanton_einkommen", "Kantonssteuer NP (Einkommen)", "kanton"),
    ("kanton_vermoegen", "Kantonssteuer NP (Vermögen)", "kanton"),
    ("gemeinde_einkommen", "Gemeindesteuer NP (Einkommen)", "gemeinde"),
    ("gemeinde_vermoegen", "Gemeindesteuer NP (Vermögen)", "gemeinde"),
    ("mwst_normal", "MWST Normalsatz", "bund"),
    ("mwst_reduktion", "MWST Reduktionssatz", "bund"),
    ("mwst_sonder", "MWST Sondersatz", "bund"),
    ("verrechnungssteuer_brutto", "Verrechnungssteuer brutto", "bund"),
    ("verrechnungssteuer_rueckfluss", "Verrechnungssteuer Rückfluss", "bund"),
    ("ahv_an", "AHV/IV/EO Arbeitnehmer", "sozialwerk"),
    ("ahv_ag", "AHV/IV/EO Arbeitgeber", "sozialwerk"),
    ("alv_an", "ALV Arbeitnehmer", "sozialwerk"),
    ("alv_ag", "ALV Arbeitgeber", "sozialwerk"),
    ("uvg_an", "UVG Arbeitnehmer", "versicherer"),
    ("uvg_ag", "UVG Arbeitgeber", "versicherer"),
    ("ktg_an", "KTG Arbeitnehmer", "versicherer"),
    ("ktg_ag", "KTG Arbeitgeber", "versicherer"),
)

_JP_ZEILEN: tuple[tuple[str, str, str], ...] = (
    ("jp_gewinn_kanton", "JP-Gewinnsteuer Kanton", "kanton"),
    ("jp_kapital_kanton", "JP-Kapitalsteuer Kanton", "kanton"),
    ("jp_gewinn_gemeinde", "JP-Gewinnsteuer Gemeinde", "gemeinde"),
    ("jp_kapital_gemeinde", "JP-Kapitalsteuer Gemeinde", "gemeinde"),
)

_BUND_ZEILEN: tuple[tuple[str, str, str], ...] = (
    ("mineraloelsteuer_lsva", "Mineralölsteuer inkl. LSVA", "bund"),
    ("zoelle", "Zölle", "bund"),
    ("uebrige_bundesabgaben", "Übrige Bundesabgaben", "bund"),
)


def _zeilen(
    definitionen: Sequence[tuple[str, str, str]],
    kategorie: EinnahmeKategorie,
    baseline: dict[str, float],
    szenario: dict[str, float],
) -> tuple[EinnahmeZeile, ...]:
    return tuple(
        EinnahmeZeile(
            schluessel=schluessel,
            bezeichnung=bezeichnung,
            ebene=ebene,
            kategorie=kategorie,
            baseline=baseline[schluessel],
            szenario=szenario[schluessel],
        )
        for schluessel, bezeichnung, ebene in definitionen
    )


def einnahmen_vergleich(baseline: Kennzahlen, szenario: Kennzahlen) -> EinnahmenVergleich:
    """Metrik (a): NP-, JP- und Bundesaggregatblock getrennt plus Total."""

    return EinnahmenVergleich(
        zeilen=(
            *_zeilen(
                _NP_ZEILEN,
                "np",
                baseline.pro_person.je_abgabeart(),
                szenario.pro_person.je_abgabeart(),
            ),
            *_zeilen(_JP_ZEILEN, "jp", baseline.jp.je_abgabeart(), szenario.jp.je_abgabeart()),
            *_zeilen(
                _BUND_ZEILEN,
                "bundesaggregat",
                baseline.bund.je_abgabeart(),
                szenario.bund.je_abgabeart(),
            ),
        )
    )


def aufkommen_je_dezil(aufkommen: Sequence[float]) -> tuple[DezilAufkommen, ...]:
    """Zerlegt das pro-Person-Aufkommen in Dezile; die Anteile summieren auf 1."""

    summe = float(sum(aufkommen))
    return tuple(
        DezilAufkommen(
            dezil=dezil,
            aufkommen=wert,
            anteil=wert / summe if summe > 0 else 0.0,
        )
        for dezil, wert in enumerate(aufkommen, start=1)
    )


def _personenmittel(werte: Array, personen: Array, maske: npt.NDArray[np.bool_]) -> float:
    gewicht = personen[maske]
    if float(gewicht.sum()) <= 0:
        return 0.0
    return float(np.sum(werte[maske] * gewicht) / gewicht.sum())


def _personensumme(werte: Array, personen: Array, maske: npt.NDArray[np.bool_]) -> float:
    return float(np.sum(werte[maske] * personen[maske]))


def dezilbelastung(
    baseline: Haushaltszahlen,
    szenario: Haushaltszahlen,
    dezile: IntArray,
    personen: Array,
) -> tuple[DezilBelastung, ...]:
    """Metrik (b): personengewichtete Durchschnitts- und Grenzbelastung je Dezil."""

    ergebnis: list[DezilBelastung] = []
    for dezil in range(1, DEZILE + 1):
        maske = dezile == dezil
        anzahl = int(maske.sum())
        personen_summe = float(personen[maske].sum())
        brutto_summe = _personensumme(baseline.brutto, personen, maske)
        belastung_basis = _personensumme(baseline.belastung, personen, maske)
        belastung_szenario = _personensumme(szenario.belastung, personen, maske)
        steuern_basis = _personensumme(baseline.steuern, personen, maske)
        steuern_szenario = _personensumme(szenario.steuern, personen, maske)
        ergebnis.append(
            DezilBelastung(
                dezil=dezil,
                haushalte=anzahl,
                personen=personen_summe,
                brutto_pro_person=brutto_summe / personen_summe if personen_summe else 0.0,
                belastung_pro_person_baseline=(
                    belastung_basis / personen_summe if personen_summe else 0.0
                ),
                belastung_pro_person_szenario=(
                    belastung_szenario / personen_summe if personen_summe else 0.0
                ),
                satz_baseline=belastung_basis / brutto_summe if brutto_summe else 0.0,
                satz_szenario=belastung_szenario / brutto_summe if brutto_summe else 0.0,
                direkt_satz_baseline=steuern_basis / brutto_summe if brutto_summe else 0.0,
                direkt_satz_szenario=steuern_szenario / brutto_summe if brutto_summe else 0.0,
                grenz_satz_baseline=_personenmittel(baseline.grenz_belastungssatz, personen, maske),
                grenz_satz_szenario=_personenmittel(szenario.grenz_belastungssatz, personen, maske),
                verfuegbar_pro_person_baseline=(
                    _personensumme(baseline.verfuegbar, personen, maske) / personen_summe
                    if personen_summe
                    else 0.0
                ),
                verfuegbar_pro_person_szenario=(
                    _personensumme(szenario.verfuegbar, personen, maske) / personen_summe
                    if personen_summe
                    else 0.0
                ),
            )
        )
    return tuple(ergebnis)


def _gruppe(
    schluessel: str,
    delta: Array,
    basis: Array,
    *,
    schwelle: float,
) -> Gruppe:
    anzahl = int(delta.shape[0])
    summe = float(np.sum(delta))
    basis_summe = float(np.sum(basis))
    return Gruppe(
        schluessel=schluessel,
        anzahl=anzahl,
        delta_summe=summe,
        delta_mittel=summe / anzahl if anzahl else 0.0,
        basis_verfuegbar_summe=basis_summe,
        delta_prozent=summe / basis_summe if abs(basis_summe) > 1e-9 else 0.0,
        gewinner=int(np.sum(delta > schwelle)),
        verlierer=int(np.sum(delta < -schwelle)),
        neutral=int(np.sum(np.abs(delta) <= schwelle)),
    )


def gewinn_verlierer(
    baseline: Haushaltszahlen,
    szenario: Haushaltszahlen,
    dezile: IntArray,
    typen: IntArray,
    typ_namen: Sequence[str],
    *,
    schwelle: float,
) -> GewinnVerlierer:
    """Metrik (c): Nettoänderung des verfügbaren Einkommens je Gruppe."""

    delta = szenario.verfuegbar - baseline.verfuegbar
    basis = baseline.verfuegbar
    gesamt = _gruppe("gesamt", delta, basis, schwelle=schwelle)
    nach_dezil = tuple(
        _gruppe(f"dezil_{dezil}", delta[dezile == dezil], basis[dezile == dezil], schwelle=schwelle)
        for dezil in range(1, DEZILE + 1)
    )
    nach_typ = tuple(
        _gruppe(typ_namen[index], delta[typen == index], basis[typen == index], schwelle=schwelle)
        for index in range(len(typ_namen))
    )
    return GewinnVerlierer(
        gesamt=gesamt,
        nach_dezil=nach_dezil,
        nach_typ=nach_typ,
        schwelle=schwelle,
    )


def berechne_metriken(
    baseline_bericht: Haushaltszahlen,
    szenario_bericht: Haushaltszahlen,
    baseline_kennzahlen: Kennzahlen,
    szenario_kennzahlen: Kennzahlen,
    dezile: IntArray,
    personen: Array,
    typen: IntArray,
    typ_namen: Sequence[str],
    *,
    aufkommen_baseline: Sequence[float],
    aufkommen_szenario: Sequence[float],
    gewinn_schwelle_chf: float,
) -> Metriken:
    """Baut alle drei Metriken aus den beiden Engine-Berichten."""

    return Metriken(
        einnahmen=einnahmen_vergleich(baseline_kennzahlen, szenario_kennzahlen),
        dezile=dezilbelastung(baseline_bericht, szenario_bericht, dezile, personen),
        gewinn_verlierer=gewinn_verlierer(
            baseline_bericht,
            szenario_bericht,
            dezile,
            typen,
            typ_namen,
            schwelle=gewinn_schwelle_chf,
        ),
        aufkommen_baseline=aufkommen_je_dezil(aufkommen_baseline),
        aufkommen_szenario=aufkommen_je_dezil(aufkommen_szenario),
    )
