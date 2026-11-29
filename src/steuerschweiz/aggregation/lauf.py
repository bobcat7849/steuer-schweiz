"""Voller Lauf: Daten → Bevölkerung → Engine → Hochrechnung → Anker-Tafel (FR-014–FR-016).

Der Lauf ist die CLI-Seite der Engine: er lädt den geprüften Datenstand und
die Generator-Daten, erzeugt die Bevölkerung mit dem Seed aus
``bevoelkerung.yaml``, rechnet die Baseline und rechnet die Modellstichprobe
mit den personengewichteten Hochrechnungsgewichten auf die Gesamtbevölkerung
hoch (FR-015). Die Anker-Tafel wird je Anker gegen die gewichteten Totale
verglichen (FR-016, NFR-012).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import numpy as np
import numpy.typing as npt

from steuerschweiz.bevoelkerung import (
    Bevoelkerung as GeneratorBevoelkerung,
)
from steuerschweiz.bevoelkerung import (
    als_engine_eingabe,
    erzeuge,
    lade_generator_daten,
)
from steuerschweiz.daten import AnkerDatei, Datenstand, lade_anker, lade_daten
from steuerschweiz.engine import Bericht as EngineBericht
from steuerschweiz.engine import Szenario, Totale, simuliere
from steuerschweiz.kalibrierung import AnkerAbgleich, gleiche_ab

from .bericht import als_text
from .jp import JpTotale, jp_totale
from .kennzahlen import Bundesaggregate, Kennzahlen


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


def _dezilaufkommen(
    engine_bericht: EngineBericht,
    dezile: npt.NDArray[np.int64],
    gewichte: npt.NDArray[np.float64],
) -> tuple[float, ...]:
    """Summe des Pro-Person-Aufkommens je Dezil (FR-023(a), FR-022)."""

    haushalte = engine_bericht.haushalte
    je_haushalt = haushalte.belastung
    summen = np.bincount(dezile, weights=je_haushalt * gewichte, minlength=11)
    return tuple(float(wert) for wert in summen[1:])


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
    bevoelkerung = erzeuge(generator_daten, haushalte=haushalte, seed=seed)
    engine_eingabe = als_engine_eingabe(bevoelkerung)
    engine_bericht = simuliere(Szenario.baseline(), datenstand, engine_eingabe)

    anker = lade_anker(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    gewichte = bevoelkerung.haushalte.gewicht
    totale = Totale.aus(
        engine_bericht.haushalte,
        gewichte,
        verrechnungssteuer_satz=datenstand.verrechnungssteuer.satz_anteil,
    )
    jp = jp_totale(datenstand.jp_aufkommen, datenstand.steuerfuesse, datenstand.steuerfuesse)
    bundesaggregate = Bundesaggregate.aus(datenstand.bundesaggregate)
    kennzahlen = Kennzahlen(pro_person=totale, jp=jp, bund=bundesaggregate)
    abgleich = gleiche_ab(anker, kennzahlen)

    dezile = _dezilaufkommen(engine_bericht, bevoelkerung.haushalte.dezil, gewichte)
    summe_pro_person = totale.belastung
    differenz_dezile = summe_pro_person - float(sum(dezile))

    return Lauf(
        datenstand=datenstand,
        bevoelkerung=bevoelkerung,
        engine_bericht=engine_bericht,
        totale=totale,
        roh_totale=engine_bericht.totale,
        jp=jp,
        bundesaggregate=bundesaggregate,
        kennzahlen=kennzahlen,
        anker=anker,
        abgleich=abgleich,
        dezile=dezile,
        summe_pro_person=summe_pro_person,
        differenz_dezile=differenz_dezile,
        dauer_sekunden=perf_counter() - start,
    )
