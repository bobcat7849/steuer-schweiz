"""Bevölkerungsgenerator: synthetische Wohnbevölkerung (FR-009–FR-013)."""

from .adapter import ANNAHME_SPLIT, als_engine_eingabe
from .bericht import Bericht, Zeile, Ziel, erzeuge_bericht, kalibrierungsziele
from .daten import (
    BevoelkerungFehler,
    GemeindeZiel,
    GeneratorDaten,
    lade_generator_daten,
)
from .dezile import (
    baseline_dezile,
    baseline_dezilgrenzen,
    gewichtetes_quantil,
    weise_dezile_zu,
)
from .generator import (
    ZIVILSTAND,
    Bevoelkerung,
    Haushalte,
    Personen,
    erzeuge,
)

__all__ = [
    "ANNAHME_SPLIT",
    "ZIVILSTAND",
    "Bericht",
    "Bevoelkerung",
    "BevoelkerungFehler",
    "GeneratorDaten",
    "GemeindeZiel",
    "Haushalte",
    "Personen",
    "Zeile",
    "Ziel",
    "als_engine_eingabe",
    "baseline_dezile",
    "baseline_dezilgrenzen",
    "erzeuge",
    "erzeuge_bericht",
    "gewichtetes_quantil",
    "kalibrierungsziele",
    "lade_generator_daten",
    "weise_dezile_zu",
]
