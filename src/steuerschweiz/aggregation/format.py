"""Schweizer Zahlenformate für Text- und Markdown-Berichte (NFR-007).

Eine Stelle für Tausendertrennzeichen, Dezimalpunkt, Prozent- und
Mrd-Darstellung. Aggregatwerte werden auf CHF 1'000, Einzelbeträge auf
CHF 0.01 gerundet; die Anzeige-Rundung der Dezilanteile verteilt den Rest so,
dass die Summe exakt 100.00 % beträgt (E-007).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

TAUSENDER = "'"


def zahl(wert: int) -> str:
    """Ganze Zahl mit Apostroph als Tausendertrennzeichen."""

    return f"{wert:,}".replace(",", TAUSENDER)


def chf_aggregat(wert: float) -> str:
    """Aggregat auf CHF 1'000 gerundet, ohne Nachkommastellen (NFR-007)."""

    gerundet = float(round(wert / 1000.0) * 1000)
    return f"{gerundet:,.0f}".replace(",", TAUSENDER)


def chf_genau(wert: float) -> str:
    """Einzelbetrag auf CHF 0.01 gerundet (NFR-007)."""

    return f"{wert:,.2f}".replace(",", TAUSENDER)


def chf_vorzeichen(wert: float) -> str:
    """Einzelbetrag mit ausdrücklichem Vorzeichen."""

    return f"{wert:+,.2f}".replace(",", TAUSENDER)


def mrd(wert: float, *, stellen: int = 3) -> str:
    """Betrag in Milliarden CHF mit Dezimalpunkt und Apostroph."""

    return f"{wert / 1e9:,.{stellen}f}".replace(",", TAUSENDER)


def satz(wert: float) -> str:
    """Steuersatz oder Steuerfuss in Prozent ohne Vorzeichen."""

    return f"{wert:.2f} %"


def prozent(wert: float) -> str:
    """Anteil als Prozent mit ausdrücklichem Vorzeichen; Null ohne Vorzeichen."""

    gerundet = round(wert * 100, 2)
    if gerundet == 0:
        return "0.00 %"
    return f"{gerundet:+.2f} %"


def gerundete_summe(werte: Iterable[float]) -> float:
    """Summe der auf CHF 1'000 gerundeten Anzeigewerte (NFR-007, E-007)."""

    return sum(float(round(wert / 1000.0) * 1000) for wert in werte)


def balken(anteil: float, maximum: float, *, breite: int = 24) -> str:
    """Textbalken relativ zum grössten Anteil (bestehendes Berichtsmuster)."""

    if maximum <= 0:
        return ""
    laenge = int(round(max(0.0, anteil) / maximum * breite))
    return "█" * laenge


def gerundete_prozente(anteile: Sequence[float], *, stellen: int = 2) -> tuple[float, ...]:
    """Rundet Anteile so, dass die Anzeige-Summe exakt 100.00 % ergibt (E-007).

    Grösster-Rest-Verfahren: die ganzzahligen Anzeige-Einheiten werden
    abgerundet und der verbleibende Rest nach der Grösse des Restbruchteils
    verteilt. Die Rohwerte bleiben unverändert die Rechengrundlage; nur die
    Anzeige wird ausgeglichen.
    """

    if not anteile:
        return ()
    ziel = 100 * 10**stellen
    roh = [max(0.0, anteil) * ziel for anteil in anteile]
    ganz = [int(wert) for wert in roh]
    rest = ziel - sum(ganz)
    reihenfolge = sorted(range(len(roh)), key=lambda index: roh[index] - ganz[index], reverse=True)
    for index in reihenfolge[: max(0, rest)]:
        ganz[index] += 1
    return tuple(wert / 10**stellen for wert in ganz)
