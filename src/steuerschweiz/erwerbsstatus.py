"""Kanonische Erwerbsstatus-Codes — der eine Owner für Generator und Engine.

Generator und Engine sprechen dieselben Codes (FR-004(c), A-013): der
Bevölkerungsgenerator schreibt sie, die Engine liest sie. ``STATUS_NAMEN`` ist
die einzige Tabelle; alles andere wird daraus abgeleitet, damit die Codes nicht
an zwei Orten gegenläufig definiert werden können.
"""

from __future__ import annotations

from typing import Final

NICHTERWERBSTATIG: Final = 0
ANGESTELLT: Final = 1
SELBSTSTAENDIG: Final = 2

STATUS_NAMEN: Final[dict[int, str]] = {
    NICHTERWERBSTATIG: "nichterwerbstaetig",
    ANGESTELLT: "angestellt",
    SELBSTSTAENDIG: "selbststaendig",
}

STATUS_CODE: Final[dict[str, int]] = {name: code for code, name in STATUS_NAMEN.items()}

# Reihenfolge der Felder in ``erwerbsstatus`` von bevoelkerung.yaml. Das Feld
# heisst dort ``nicht_erwerbstaetig`` (YAML-Konvention), der Code dazu ist
# ``NICHTERWERBSTATIG``; die Zuordnung steht deshalb explizit hier.
KONFIG_REIHENFOLGE: Final[tuple[str, ...]] = ("angestellt", "selbststaendig", "nicht_erwerbstaetig")
KONFIG_CODES: Final[tuple[int, ...]] = (ANGESTELLT, SELBSTSTAENDIG, NICHTERWERBSTATIG)
