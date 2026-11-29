"""Kalibrierung gegen die Anker-Tafel (FR-016, NFR-012).

Der Abgleich ist eine reine Funktion über Anker und Engine-Totale: der
Modellwert eines Ankers ist die Summe der genannten Abgabearten, die
Abweichung ist relativ zum Ankerwert, und die Toleranz gilt je Anker
(NFR-012). Die Iteration der Kalibrierungsfaktoren folgt in #1.8; hier
steht der Abgleich, den der volle Lauf ausweist.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from steuerschweiz.daten.schema import Anker, AnkerDatei


class AnkerFehler(ValueError):
    """Anker-Tafel passt nicht zur Engine (unbekanntes Modellfeld, fehlender Wert)."""


class Aufkommen(Protocol):
    """Minimalschnitt der Totale für den Anker-Abgleich (FR-016)."""

    def je_abgabeart(self) -> dict[str, float]:
        """Aufkommen je Abgabeart; Schlüssel der Modellfelder."""
        ...


@dataclass(frozen=True)
class AnkerAbgleich:
    """Ergebnis je Anker: Modellwert, relative Abweichung und Toleranzurteil."""

    anker: Anker
    modellwert: float | None
    abweichung: float | None
    """Relative Abweichung als Anteil (0.05 = 5 %); ``None`` bei Lücke/kommend."""

    ausserhalb: bool

    @property
    def status(self) -> str:
        if self.anker.status == "luecke":
            return "Lücke"
        if self.anker.status == "kommend":
            return "kommend"
        return "AUSSERHALB" if self.ausserhalb else "ok"


def modellwert(anker: Anker, totale: Aufkommen) -> float:
    """Summe der im Anker genannten Abgabearten (FR-016(a), FR-016(d))."""

    if not anker.modell:
        raise AnkerFehler(f"Anker {anker.id}: modell fehlt")
    werte = totale.je_abgabeart()
    felder = [feld.strip() for feld in anker.modell.split("+") if feld.strip()]
    unbekannt = [feld for feld in felder if feld not in werte]
    if unbekannt:
        erlaubt = ", ".join(sorted(werte))
        raise AnkerFehler(
            f"Anker {anker.id}: unbekannte Modellfelder {unbekannt} (erlaubt: {erlaubt})"
        )
    return float(sum(werte[feld] for feld in felder))


def abweichung(wert: float, ankerwert: float) -> float:
    """Relative Abweichung des Modellwerts vom Ankerwert."""

    if ankerwert == 0:
        raise ValueError("Ankerwert darf nicht null sein")
    return (wert - ankerwert) / ankerwert


def gleiche_ab(anker_datei: AnkerDatei, totale: Aufkommen) -> tuple[AnkerAbgleich, ...]:
    """Vergleicht alle Anker mit den Modelltotalen (FR-016, NFR-012)."""

    ergebnisse: list[AnkerAbgleich] = []
    for anker in anker_datei.zeilen:
        if anker.modell:
            # Auch Lücken und kommende Posten nennen ihre geplante Modellabbildung;
            # ein Tippfehler dort soll sofort auffallen.
            modellwert(anker, totale)
        if anker.status != "belegt":
            ergebnisse.append(
                AnkerAbgleich(anker=anker, modellwert=None, abweichung=None, ausserhalb=False)
            )
            continue
        wert = modellwert(anker, totale)
        if anker.wert_chf is None:  # vom Schema ausgeschlossen; defensiv für Typen
            raise AnkerFehler(f"Anker {anker.id}: belegt ohne wert_chf")
        relativ = abweichung(wert, anker.wert_chf)
        ergebnisse.append(
            AnkerAbgleich(
                anker=anker,
                modellwert=wert,
                abweichung=relativ,
                ausserhalb=abs(relativ) > anker.toleranz + 1e-12,
            )
        )
    return tuple(ergebnisse)
