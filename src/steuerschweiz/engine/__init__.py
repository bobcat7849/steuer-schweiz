"""Steuer-/Abzugs-/Sozialabgaben-Engine (FR-001–FR-008, FR-019).

Reine, IO-freie Numpy-Funktionen: der geprüfte Datenstand und die Bevölkerung
kommen als Argumente herein, der Bericht geht als Datenobjekt hinaus. Die
Engine kennt keine Datei und lädt nichts; Schemas und Lader liegen in
:mod:`steuerschweiz.daten`.

Die Status-Codes ``ANGESTELLT``/``NICHTERWERBSTATIG``/``SELBSTSTAENDIG`` sind
hier die Einstiegs-Facade für Aufrufer der Engine; der Owner der Werte ist
:mod:`steuerschweiz.erwerbsstatus`.
"""

from .bericht import Abzuege, Bericht, Haushaltsbelastung, Totale
from .eingabe import ANGESTELLT, NICHTERWERBSTATIG, SELBSTSTAENDIG, Bevoelkerung
from .invarianten import Invarianten, InvariantenCache, berechne_invarianten
from .simulation import Szenario, markierungen, simuliere

__all__ = [
    "ANGESTELLT",
    "NICHTERWERBSTATIG",
    "SELBSTSTAENDIG",
    "Abzuege",
    "Bericht",
    "Bevoelkerung",
    "Haushaltsbelastung",
    "Invarianten",
    "InvariantenCache",
    "Szenario",
    "Totale",
    "berechne_invarianten",
    "markierungen",
    "simuliere",
]
