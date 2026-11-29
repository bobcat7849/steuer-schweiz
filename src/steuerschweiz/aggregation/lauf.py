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

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from steuerschweiz.bevoelkerung import (
    Bevoelkerung as GeneratorBevoelkerung,
)
from steuerschweiz.bevoelkerung import (
    als_engine_eingabe,
    erzeuge,
    lade_generator_daten,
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
from steuerschweiz.engine import Szenario, Totale, simuliere
from steuerschweiz.kalibrierung import AnkerAbgleich, wende_an

from .bericht import als_text
from .jp import JpTotale
from .kennzahlen import Bundesaggregate, Kennzahlen
from .messung import messe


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

    datenstand = lade_daten(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    generator_daten = lade_generator_daten(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    kalibrierung = lade_kalibrierung(kanton, referenzjahr, basis=basis, pflicht=False)
    if kalibrierung is not None:
        datenstand, generator_daten = wende_an(kalibrierung, datenstand, generator_daten)
    bevoelkerung = erzeuge(generator_daten, haushalte=haushalte, seed=seed)
    engine_eingabe = als_engine_eingabe(bevoelkerung)
    engine_bericht = simuliere(Szenario.baseline(), datenstand, engine_eingabe)

    anker = lade_anker(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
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
        gewinn_schwelle_chf=generator_daten.konfiguration.gewinn_schwelle_chf,
        kalibrierung=kalibrierung,
        haushaltstypen=tuple(typ.name for typ in generator_daten.konfiguration.haushaltstypen),
    )
