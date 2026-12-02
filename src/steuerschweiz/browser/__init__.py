"""Browser-Layer: Pyodide-Worker, Slice-Transfer und Merge (Ticket #11.4).

Das Paket ist die Python-Seite des Pages-Fork: der Haupt-Thread lädt NPZ und
Datendateien in das Pyodide-Dateisystem, segmentiert die Bevölkerung und
übergibt je Segment nur die ArrayBuffers an einen Web-Worker. Jeder Worker
rechnet ``vergleiche``-Äquivalent auf seinem Segment und liefert additive
Teilaggregate; der Haupt-Thread merged sie mit denselben Python-Funktionen wie
der Volllauf. Es gibt keine JS-Rechenlogik und kein zweites Orakel (ADR-002).
"""

from .arbeiter import Arbeiter, Haupt, lade_haupt
from .manifest import Manifest, ManifestFehler, lade_manifest
from .protokoll import (
    ProtokollFehler,
    Segment,
    anfrage,
    pruefe_anfrage,
    segment_nachricht,
    segment_transfer,
    segmentiere,
    transfer_liste,
)

__all__ = [
    "Arbeiter",
    "Haupt",
    "Manifest",
    "ManifestFehler",
    "ProtokollFehler",
    "Segment",
    "anfrage",
    "lade_haupt",
    "lade_manifest",
    "pruefe_anfrage",
    "segment_nachricht",
    "segment_transfer",
    "segmentiere",
    "transfer_liste",
]
