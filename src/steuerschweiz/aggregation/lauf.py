"""Voller Lauf: Daten → Bevölkerung → Engine → Hochrechnung → Anker-Tafel (FR-014–FR-016).

Der Lauf ist die CLI-Seite der Engine: er lädt den geprüften Datenstand und
die Generator-Daten, wendet die Kalibrierungsfaktoren aus
``kalibrierung.yaml`` an (falls vorhanden, FR-016(f)), erzeugt die Bevölkerung
mit dem Seed aus ``bevoelkerung.yaml``, rechnet die Baseline und rechnet die
Modellstichprobe mit den personengewichteten Hochrechnungsgewichten auf die
Gesamtbevölkerung hoch (FR-015). Die Anker-Tafel wird je Anker gegen die
gewichteten Totale verglichen (FR-016, NFR-012).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter

import numpy as np

from steuerschweiz.bevoelkerung import (
    Bevoelkerung as GeneratorBevoelkerung,
)
from steuerschweiz.bevoelkerung import (
    GeneratorDaten,
    als_engine_eingabe,
    erzeuge,
    lade_generator_daten,
    lade_sidecar,
)
from steuerschweiz.bevoelkerung import (
    lade as lade_npz,
)
from steuerschweiz.daten import (
    AnkerDatei,
    Datenstand,
    lade_anker,
    lade_daten,
    lade_kalibrierung,
)
from steuerschweiz.daten.schema import Kalibrierung
from steuerschweiz.engine import Bericht as EngineBericht
from steuerschweiz.engine import InvariantenCache, Szenario, Totale, simuliere
from steuerschweiz.kalibrierung import AnkerAbgleich, wende_an

from .bericht import als_text
from .jp import JpTotale
from .kennzahlen import Bundesaggregate, Kennzahlen
from .messung import messe


@dataclass(frozen=True)
class Quelle:
    """Geprüfte Eingaben eines Laufs vor Engine und Messung (Browser-Loader).

    Der verteilte Browser-Lauf (Ticket #11.4) braucht Datenstand, Bevölkerung,
    Anker und Generator-Metadaten, aber keinen vollen Engine-Lauf im
    Haupt-Thread. :func:`lade_quelle_aus_npz` liefert genau diese Eingaben.
    """

    datenstand: Datenstand
    bevoelkerung: GeneratorBevoelkerung
    anker: AnkerDatei
    kalibrierung: Kalibrierung | None
    gewinn_schwelle_chf: float
    haushaltstypen: tuple[str, ...]

    @property
    def anzahl_haushalte(self) -> int:
        return len(self.bevoelkerung.haushalte.typ)

    @property
    def anzahl_personen(self) -> int:
        return len(self.bevoelkerung.personen.alter)


def gemeinde_anteile(lauf: Lauf | Quelle) -> tuple[float, ...]:
    """Haushaltsanteil je Gemeinde in der Reihenfolge der Steuerfussdatei.

    Dieselbe Verteilung zeigt der Regler der Weboberfläche und der
    Browser-Fork; die Summe ist über alle Haushalte eins.
    """

    haushalte = lauf.bevoelkerung.haushalte
    anzahl = len(lauf.datenstand.steuerfuesse.gemeinden)
    zaehler = np.bincount(haushalte.gemeinde, minlength=anzahl).astype(np.float64)
    gesamt = float(zaehler.sum())
    return tuple(float(wert / gesamt) if gesamt else 0.0 for wert in zaehler)


@dataclass(frozen=True)
class Lauf:
    """Ergebnis eines vollen Baseline-Laufs samt Anker-Abgleich."""

    datenstand: Datenstand
    bevoelkerung: GeneratorBevoelkerung
    engine_bericht: EngineBericht

    totale: Totale
    """Auf die Gesamtbevölkerung hochgerechnete Totale (FR-015)."""

    roh_totale: Totale
    """Totale der Modellstichprobe ohne Hochrechnung."""

    jp: JpTotale
    """JP-Aggregatblock der Baseline (FR-033)."""

    bundesaggregate: Bundesaggregate
    """Bundesaggregate als Jahreswerte (FR-034)."""

    kennzahlen: Kennzahlen
    """NP-, JP-Block und Bundesaggregate plus Total (FR-023(a), FR-033(a))."""

    anker: AnkerDatei
    abgleich: tuple[AnkerAbgleich, ...]
    dezile: tuple[float, ...]
    """Pro-Person-Aufkommen je Dezil, personengewichtet (FR-022, FR-023)."""

    summe_pro_person: float
    differenz_dezile: float
    dauer_sekunden: float
    gewinn_schwelle_chf: float
    """Schwelle der Gewinner-/Verlierer-Metrik aus ``bevoelkerung.yaml`` (FR-025)."""

    kalibrierung: Kalibrierung | None = None
    """Angewendete Kalibrierungsfaktoren; ``None`` = unkalibriert (FR-016(f))."""

    haushaltstypen: tuple[str, ...] = ()
    """Namen der Haushaltstypen in Ziehungsreihenfolge (FR-023(c))."""

    invarianten: InvariantenCache = field(
        default_factory=InvariantenCache, compare=False, repr=False
    )
    """Szenario-invariante Engine-Ausgaben der Baseline (ADR-002-Amendment).

    Mutable, aber an diesen Lauf gebunden; ``vergleiche`` reicht sie an
    ``simuliere`` weiter. Der Schlüssel prüft Datenstand und Bevölkerung. Das
    Objekt wird nicht serialisiert und nicht mit dem Lauf verglichen.
    """

    @property
    def total_aufkommen(self) -> float:
        """NP-Mikrosimulation + JP-Block + Bundesaggregate (FR-033(a))."""

        return self.kennzahlen.total

    @property
    def anzahl_haushalte(self) -> int:
        return len(self.bevoelkerung.haushalte.typ)

    @property
    def anzahl_personen(self) -> int:
        return len(self.bevoelkerung.personen.alter)

    def als_text(self) -> str:
        """Deutsche Textfassung des Laufs (NFR-008)."""

        return als_text(self)


def _lauf_aus(
    datenstand: Datenstand,
    bevoelkerung: GeneratorBevoelkerung,
    anker: AnkerDatei,
    kalibrierung: Kalibrierung | None,
    *,
    gewinn_schwelle_chf: float,
    haushaltstypen: tuple[str, ...],
    start: float,
) -> Lauf:
    """Rechnet Engine und Messung und baut den Lauf (gemeinsam für Start und Cache)."""

    invarianten = InvariantenCache()
    engine_eingabe = als_engine_eingabe(bevoelkerung)
    engine_bericht = simuliere(Szenario.baseline(), datenstand, engine_eingabe, cache=invarianten)
    messung = messe(datenstand, bevoelkerung, engine_bericht, anker)

    return Lauf(
        datenstand=datenstand,
        bevoelkerung=bevoelkerung,
        engine_bericht=engine_bericht,
        totale=messung.totale,
        roh_totale=engine_bericht.totale,
        jp=messung.jp,
        bundesaggregate=messung.bundesaggregate,
        kennzahlen=messung.kennzahlen,
        anker=anker,
        abgleich=messung.abgleich,
        dezile=messung.dezile,
        summe_pro_person=messung.summe_pro_person,
        differenz_dezile=messung.differenz_dezile,
        dauer_sekunden=perf_counter() - start,
        gewinn_schwelle_chf=gewinn_schwelle_chf,
        kalibrierung=kalibrierung,
        haushaltstypen=haushaltstypen,
        invarianten=invarianten,
    )


def lade_datenstand(
    kanton: str, referenzjahr: int, *, basis: Path | str = Path("data")
) -> tuple[Datenstand, GeneratorDaten, Kalibrierung | None]:
    """Lädt Datenstand und Generator-Daten und wendet die Kalibrierung an.

    Gemeinsamer Start von Volllauf, NPZ-Lader und Browser-Worker.
    """

    datenstand = lade_daten(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    generator_daten = lade_generator_daten(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    kalibrierung = lade_kalibrierung(kanton, referenzjahr, basis=basis, pflicht=False)
    if kalibrierung is not None:
        datenstand, generator_daten = wende_an(kalibrierung, datenstand, generator_daten)
    return datenstand, generator_daten, kalibrierung


def fuehre_aus(
    kanton: str,
    referenzjahr: int,
    *,
    basis: Path | str = Path("data"),
    haushalte: int | None = None,
    seed: int | None = None,
) -> Lauf:
    """Führt den vollen Baseline-Lauf aus und misst seine Dauer (NFR-003)."""

    start = perf_counter()

    datenstand, generator_daten, kalibrierung = lade_datenstand(kanton, referenzjahr, basis=basis)
    bevoelkerung = erzeuge(generator_daten, haushalte=haushalte, seed=seed)
    anker = lade_anker(kanton=kanton, referenzjahr=referenzjahr, basis=basis)

    return _lauf_aus(
        datenstand,
        bevoelkerung,
        anker,
        kalibrierung,
        gewinn_schwelle_chf=generator_daten.konfiguration.gewinn_schwelle_chf,
        haushaltstypen=tuple(typ.name for typ in generator_daten.konfiguration.haushaltstypen),
        start=start,
    )


def lade_quelle_aus_npz(
    pfad: Path | str = Path("artefakte/bevoelkerung_zh_2025.npz"),
    *,
    basis: Path | str = Path("data"),
    sidecar_pfad: Path | str | None = None,
) -> Quelle:
    """Lädt Datenstand, Bevölkerung, Anker und Metadaten ohne Engine-Lauf.

    Der Sidecar liefert Kanton und Referenzjahr; der Datenstand wird wie beim
    Start geladen und kalibriert, damit der Hash passt. Der verteilte
    Browser-Lauf segmentiert die Bevölkerung danach im Haupt-Thread
    (Ticket #11.4); :func:`lade_aus_npz` baut daraus den vollen Lauf.
    """

    from .szenario import datenstand_hash

    sidecar = lade_sidecar(pfad, sidecar_pfad)
    kanton = sidecar.kanton
    referenzjahr = sidecar.referenzjahr
    datenstand, generator_daten, kalibrierung = lade_datenstand(kanton, referenzjahr, basis=basis)
    erwartet = datenstand_hash(datenstand, kalibrierung)
    artefakt = lade_npz(pfad, sidecar_pfad=sidecar_pfad, erwarteter_datenstand_hash=erwartet)
    anker = lade_anker(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    return Quelle(
        datenstand=datenstand,
        bevoelkerung=artefakt.bevoelkerung,
        anker=anker,
        kalibrierung=kalibrierung,
        gewinn_schwelle_chf=generator_daten.konfiguration.gewinn_schwelle_chf,
        haushaltstypen=tuple(typ.name for typ in generator_daten.konfiguration.haushaltstypen),
    )


def lade_aus_npz(
    pfad: Path | str = Path("artefakte/bevoelkerung_zh_2025.npz"),
    *,
    basis: Path | str = Path("data"),
    sidecar_pfad: Path | str | None = None,
) -> Lauf:
    """Lädt einen Bevölkerungs-Cache ohne ``erzeuge()`` in Lauf-Form (OD-08).

    Der Sidecar liefert Kanton und Referenzjahr; der Datenstand wird wie beim
    Start geladen und kalibriert, damit der Hash passt. Die Engine rechnet auf
    den geladenen Arrays, die Erzeugung entfällt (gh-pages-vorschlag.md §9.1).
    """

    start = perf_counter()
    quelle = lade_quelle_aus_npz(pfad, basis=basis, sidecar_pfad=sidecar_pfad)
    return _lauf_aus(
        quelle.datenstand,
        quelle.bevoelkerung,
        quelle.anker,
        quelle.kalibrierung,
        gewinn_schwelle_chf=quelle.gewinn_schwelle_chf,
        haushaltstypen=quelle.haushaltstypen,
        start=start,
    )
