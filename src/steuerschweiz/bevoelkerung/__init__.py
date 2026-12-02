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
from .npz_export import (
    FELDER,
    BevoelkerungSidecar,
    NpzArtefakt,
    NpzErgebnis,
    NpzFehler,
    exportiere,
    lade,
    lade_sidecar,
    seitenwagen,
)

__all__ = [
    "ANNAHME_SPLIT",
    "FELDER",
    "ZIVILSTAND",
    "Bericht",
    "Bevoelkerung",
    "BevoelkerungFehler",
    "BevoelkerungSidecar",
    "GeneratorDaten",
    "GemeindeZiel",
    "Haushalte",
    "NpzArtefakt",
    "NpzErgebnis",
    "NpzFehler",
    "Personen",
    "Zeile",
    "Ziel",
    "als_engine_eingabe",
    "baseline_dezile",
    "baseline_dezilgrenzen",
    "erzeuge",
    "erzeuge_bericht",
    "exportiere",
    "gewichtetes_quantil",
    "kalibrierungsziele",
    "lade",
    "lade_generator_daten",
    "lade_sidecar",
    "seitenwagen",
    "weise_dezile_zu",
]
