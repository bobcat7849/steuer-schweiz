"""Anker-Messung eines Laufs: Totale, Kennzahlen und Abgleich (FR-014–FR-016).

Eine Stelle für den vollen Lauf und die Kalibrierung: beide messen die Anker
gegen dieselben gewichteten Totale, damit die Iteration und der Endlauf
dieselben Werte sehen (FR-032).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from steuerschweiz.bevoelkerung import Bevoelkerung as GeneratorBevoelkerung
from steuerschweiz.daten import AnkerDatei, Datenstand
from steuerschweiz.daten.schema import SteuerfuesseDatei
from steuerschweiz.engine import Bericht as EngineBericht
from steuerschweiz.engine import Totale
from steuerschweiz.kalibrierung.anker import AnkerAbgleich, gleiche_ab

from .jp import JpTotale, jp_totale
from .kennzahlen import Bundesaggregate, Kennzahlen


@dataclass(frozen=True)
class Messung:
    """Gewichtete Totale und Anker-Abgleich eines Laufs (FR-015, FR-016)."""

    totale: Totale
    jp: JpTotale
    bundesaggregate: Bundesaggregate
    kennzahlen: Kennzahlen
    abgleich: tuple[AnkerAbgleich, ...]
    dezile: tuple[float, ...]
    summe_pro_person: float
    differenz_dezile: float


def dezilaufkommen(
    engine_bericht: EngineBericht,
    dezile: npt.NDArray[np.int64],
    gewichte: npt.NDArray[np.float64],
) -> tuple[float, ...]:
    """Summe des Pro-Person-Aufkommens je Dezil (FR-023(a), FR-022)."""

    haushalte = engine_bericht.haushalte
    je_haushalt = haushalte.belastung
    summen = np.bincount(dezile, weights=je_haushalt * gewichte, minlength=11)
    return tuple(float(wert) for wert in summen[1:])


def messe_aus(
    datenstand: Datenstand,
    anker: AnkerDatei,
    totale: Totale,
    dezile: tuple[float, ...],
    *,
    szenario_steuerfuesse: SteuerfuesseDatei | None = None,
) -> Messung:
    """Baut die Messung aus bereits summierten Totalen und Dezilaufkommen.

    Der Volllauf und der verteilte Browser-Lauf rufen dieselbe Funktion: der
    eine mit den Summen über alle Haushalte, der andere mit der Summe der
    Worker-Teilaggregate (Browser-Loader, Ticket #11.4).
    """

    fuesse = datenstand.steuerfuesse if szenario_steuerfuesse is None else szenario_steuerfuesse
    jp = jp_totale(datenstand.jp_aufkommen, datenstand.steuerfuesse, fuesse)
    bundesaggregate = Bundesaggregate.aus(datenstand.bundesaggregate)
    kennzahlen = Kennzahlen(pro_person=totale, jp=jp, bund=bundesaggregate)
    summe_pro_person = totale.belastung
    return Messung(
        totale=totale,
        jp=jp,
        bundesaggregate=bundesaggregate,
        kennzahlen=kennzahlen,
        abgleich=gleiche_ab(anker, kennzahlen),
        dezile=dezile,
        summe_pro_person=summe_pro_person,
        differenz_dezile=summe_pro_person - float(sum(dezile)),
    )


def messe(
    datenstand: Datenstand,
    bevoelkerung: GeneratorBevoelkerung,
    engine_bericht: EngineBericht,
    anker: AnkerDatei,
    *,
    szenario_steuerfuesse: SteuerfuesseDatei | None = None,
) -> Messung:
    """Rechnet die hochgerechneten Totale und vergleicht sie mit der Anker-Tafel.

    ``szenario_steuerfuesse`` skaliert den JP-Aggregatblock im Szenario mit den
    geänderten Füssen (A-017); ohne Angabe rechnet der Block unverändert
    (Baseline, FR-032).
    """

    gewichte = bevoelkerung.haushalte.gewicht
    totale = Totale.aus(
        engine_bericht.haushalte,
        gewichte,
        verrechnungssteuer_satz=datenstand.verrechnungssteuer.satz_anteil,
    )
    dezile = dezilaufkommen(engine_bericht, bevoelkerung.haushalte.dezil, gewichte)
    return messe_aus(
        datenstand,
        anker,
        totale,
        dezile,
        szenario_steuerfuesse=szenario_steuerfuesse,
    )


__all__ = ["Messung", "dezilaufkommen", "messe", "messe_aus"]
