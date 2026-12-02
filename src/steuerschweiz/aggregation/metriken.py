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


def _gewichtet(werte: Array, personen: Array, dezile: IntArray) -> Array:
    summen = np.bincount(dezile, weights=werte * personen, minlength=DEZILE + 1)
    return summen.astype(np.float64, copy=False)


@dataclass(frozen=True)
class DezilSummen:
    """Additive Summen je Dezil; Grundlage von Metrik (b) und des Worker-Merges.

    Alle Felder sind Summen über Haushalte des jeweiligen Dezils (Index 0 bleibt
    leer). Die Summe zweier Bevölkerungs-Segmente ist damit die Summe der
    Felder; der verteilte Browser-Lauf überträgt nur diese Rohsummen und rechnet
    die Quotienten im Haupt-Thread mit :func:`dezile_aus_summen`.
    """

    haushalte: IntArray
    personen: Array
    brutto: Array
    belastung_baseline: Array
    belastung_szenario: Array
    steuern_baseline: Array
    steuern_szenario: Array
    verfuegbar_baseline: Array
    verfuegbar_szenario: Array
    grenz_baseline: Array
    grenz_szenario: Array


def dezil_summen(
    baseline: Haushaltszahlen,
    szenario: Haushaltszahlen,
    dezile: IntArray,
    personen: Array,
) -> DezilSummen:
    """Summiert die personengewichteten Grössen je Dezil (additiv)."""

    return DezilSummen(
        haushalte=np.bincount(dezile, minlength=DEZILE + 1).astype(np.int64),
        personen=np.bincount(dezile, weights=personen, minlength=DEZILE + 1).astype(np.float64),
        brutto=_gewichtet(baseline.brutto, personen, dezile),
        belastung_baseline=_gewichtet(baseline.belastung, personen, dezile),
        belastung_szenario=_gewichtet(szenario.belastung, personen, dezile),
        steuern_baseline=_gewichtet(baseline.steuern, personen, dezile),
        steuern_szenario=_gewichtet(szenario.steuern, personen, dezile),
        verfuegbar_baseline=_gewichtet(baseline.verfuegbar, personen, dezile),
        verfuegbar_szenario=_gewichtet(szenario.verfuegbar, personen, dezile),
        grenz_baseline=_gewichtet(baseline.grenz_belastungssatz, personen, dezile),
        grenz_szenario=_gewichtet(szenario.grenz_belastungssatz, personen, dezile),
    )


def summiere_dezil_summen(teile: Sequence[DezilSummen]) -> DezilSummen:
    """Summiert die Teilaggregate mehrerer Bevölkerungs-Segmente."""

    if not teile:
        leere = np.zeros(DEZILE + 1, dtype=np.int64)
        return DezilSummen(
            haushalte=leere,
            **{
                name: np.zeros(DEZILE + 1, dtype=np.float64)
                for name in (
                    "personen",
                    "brutto",
                    "belastung_baseline",
                    "belastung_szenario",
                    "steuern_baseline",
                    "steuern_szenario",
                    "verfuegbar_baseline",
                    "verfuegbar_szenario",
                    "grenz_baseline",
                    "grenz_szenario",
                )
            },
        )
    erstes = teile[0]
    return DezilSummen(
        haushalte=sum((teil.haushalte for teil in teile), np.zeros_like(erstes.haushalte)),
        personen=sum((teil.personen for teil in teile), np.zeros_like(erstes.personen)),
        brutto=sum((teil.brutto for teil in teile), np.zeros_like(erstes.brutto)),
        belastung_baseline=sum(
            (teil.belastung_baseline for teil in teile), np.zeros_like(erstes.belastung_baseline)
        ),
        belastung_szenario=sum(
            (teil.belastung_szenario for teil in teile), np.zeros_like(erstes.belastung_szenario)
        ),
        steuern_baseline=sum(
            (teil.steuern_baseline for teil in teile), np.zeros_like(erstes.steuern_baseline)
        ),
        steuern_szenario=sum(
            (teil.steuern_szenario for teil in teile), np.zeros_like(erstes.steuern_szenario)
        ),
        verfuegbar_baseline=sum(
            (teil.verfuegbar_baseline for teil in teile), np.zeros_like(erstes.verfuegbar_baseline)
        ),
        verfuegbar_szenario=sum(
            (teil.verfuegbar_szenario for teil in teile), np.zeros_like(erstes.verfuegbar_szenario)
        ),
        grenz_baseline=sum(
            (teil.grenz_baseline for teil in teile), np.zeros_like(erstes.grenz_baseline)
        ),
        grenz_szenario=sum(
            (teil.grenz_szenario for teil in teile), np.zeros_like(erstes.grenz_szenario)
        ),
    )


def dezile_aus_summen(summen: DezilSummen) -> tuple[DezilBelastung, ...]:
    """Bildet Metrik (b) aus den Dezilsummen (identisch zum Volllauf)."""

    ergebnis: list[DezilBelastung] = []
    for dezil in range(1, DEZILE + 1):
        anzahl = int(summen.haushalte[dezil])
        personen_summe = float(summen.personen[dezil])
        brutto_summe = float(summen.brutto[dezil])
        belastung_basis = float(summen.belastung_baseline[dezil])
        belastung_szenario = float(summen.belastung_szenario[dezil])
        steuern_basis = float(summen.steuern_baseline[dezil])
        steuern_szenario = float(summen.steuern_szenario[dezil])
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
                grenz_satz_baseline=(
                    float(summen.grenz_baseline[dezil]) / personen_summe if personen_summe else 0.0
                ),
                grenz_satz_szenario=(
                    float(summen.grenz_szenario[dezil]) / personen_summe if personen_summe else 0.0
                ),
                verfuegbar_pro_person_baseline=(
                    float(summen.verfuegbar_baseline[dezil]) / personen_summe
                    if personen_summe
                    else 0.0
                ),
                verfuegbar_pro_person_szenario=(
                    float(summen.verfuegbar_szenario[dezil]) / personen_summe
                    if personen_summe
                    else 0.0
                ),
            )
        )
    return tuple(ergebnis)


def dezilbelastung(
    baseline: Haushaltszahlen,
    szenario: Haushaltszahlen,
    dezile: IntArray,
    personen: Array,
) -> tuple[DezilBelastung, ...]:
    """Metrik (b): personengewichtete Durchschnitts- und Grenzbelastung je Dezil."""

    return dezile_aus_summen(dezil_summen(baseline, szenario, dezile, personen))


@dataclass(frozen=True)
class GruppenSummen:
    """Additive Summen und Zähler der Gewinner/Verlierer-Gruppen.

    Reihenfolge: Index 0 = Gesamt, 1–10 = Dezile, danach je Haushaltstyp.
    Grundlage von Metrik (c) und des Worker-Merges.
    """

    schwelle: float
    anzahl: IntArray
    delta_summe: Array
    basis_summe: Array
    gewinner: IntArray
    verlierer: IntArray
    neutral: IntArray


def gruppen_summen(
    delta: Array,
    basis: Array,
    dezile: IntArray,
    typen: IntArray,
    typ_anzahl: int,
    *,
    schwelle: float,
) -> GruppenSummen:
    """Summiert Nettoänderung und Zähler je Gruppe (Gesamt, Dezil, Typ)."""

    masken = [np.ones(delta.shape[0], dtype=np.bool_)]
    masken.extend(dezile == dezil for dezil in range(1, DEZILE + 1))
    masken.extend(typen == index for index in range(typ_anzahl))
    anzahl = np.array([int(maske.sum()) for maske in masken], dtype=np.int64)
    return GruppenSummen(
        schwelle=schwelle,
        anzahl=anzahl,
        delta_summe=np.array([float(np.sum(delta[maske])) for maske in masken], dtype=np.float64),
        basis_summe=np.array([float(np.sum(basis[maske])) for maske in masken], dtype=np.float64),
        gewinner=np.array(
            [int(np.sum(delta[maske] > schwelle)) for maske in masken], dtype=np.int64
        ),
        verlierer=np.array(
            [int(np.sum(delta[maske] < -schwelle)) for maske in masken], dtype=np.int64
        ),
        neutral=np.array(
            [int(np.sum(np.abs(delta[maske]) <= schwelle)) for maske in masken], dtype=np.int64
        ),
    )


def summiere_gruppen_summen(teile: Sequence[GruppenSummen]) -> GruppenSummen:
    """Summiert die Gruppen-Teilaggregate mehrerer Bevölkerungs-Segmente."""

    if not teile:
        raise ValueError("Gruppen-Summen: mindestens ein Teilaggregat erwartet")
    schwellen = {teil.schwelle for teil in teile}
    if len(schwellen) != 1:
        raise ValueError("Gruppen-Summen: Teile haben verschiedene Schwellen")
    erstes = teile[0]
    return GruppenSummen(
        schwelle=erstes.schwelle,
        anzahl=sum((teil.anzahl for teil in teile), np.zeros_like(erstes.anzahl)),
        delta_summe=sum((teil.delta_summe for teil in teile), np.zeros_like(erstes.delta_summe)),
        basis_summe=sum((teil.basis_summe for teil in teile), np.zeros_like(erstes.basis_summe)),
        gewinner=sum((teil.gewinner for teil in teile), np.zeros_like(erstes.gewinner)),
        verlierer=sum((teil.verlierer for teil in teile), np.zeros_like(erstes.verlierer)),
        neutral=sum((teil.neutral for teil in teile), np.zeros_like(erstes.neutral)),
    )


def _gruppe_aus_summen(
    schluessel: str,
    index: int,
    summen: GruppenSummen,
) -> Gruppe:
    anzahl = int(summen.anzahl[index])
    delta_summe = float(summen.delta_summe[index])
    basis_summe = float(summen.basis_summe[index])
    return Gruppe(
        schluessel=schluessel,
        anzahl=anzahl,
        delta_summe=delta_summe,
        delta_mittel=delta_summe / anzahl if anzahl else 0.0,
        basis_verfuegbar_summe=basis_summe,
        delta_prozent=delta_summe / basis_summe if abs(basis_summe) > 1e-9 else 0.0,
        gewinner=int(summen.gewinner[index]),
        verlierer=int(summen.verlierer[index]),
        neutral=int(summen.neutral[index]),
    )


def gruppen_aus_summen(summen: GruppenSummen, typ_namen: Sequence[str]) -> GewinnVerlierer:
    """Bildet Metrik (c) aus den Gruppensummen (identisch zum Volllauf)."""

    return GewinnVerlierer(
        gesamt=_gruppe_aus_summen("gesamt", 0, summen),
        nach_dezil=tuple(
            _gruppe_aus_summen(f"dezil_{dezil}", dezil, summen) for dezil in range(1, DEZILE + 1)
        ),
        nach_typ=tuple(
            _gruppe_aus_summen(name, DEZILE + 1 + index, summen)
            for index, name in enumerate(typ_namen)
        ),
        schwelle=summen.schwelle,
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
    return gruppen_aus_summen(
        gruppen_summen(delta, basis, dezile, typen, len(typ_namen), schwelle=schwelle),
        typ_namen,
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
