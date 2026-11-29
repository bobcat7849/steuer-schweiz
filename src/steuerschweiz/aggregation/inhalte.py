"""Gemeinsame Inhalte des Markdown- und des JSON-Berichts (eine Quelle, FR-023).

Markdown-Bericht und Weboberfläche lesen dieselben Bezeichnungen, Bezugsbasen
(FR-001(e)), Inzidenz-Hinweise (FR-018) und Rundungsausweise (NFR-007). Keine
zweite Rechenlogik und keine doppelt gepflegten Texte.
"""

from __future__ import annotations

from .format import chf_aggregat, chf_genau, chf_vorzeichen
from .metriken import EinnahmeKategorie

EINNAHME_BLOECKE: tuple[tuple[EinnahmeKategorie, str], ...] = (
    ("np", "Block 1 — NP-Mikrosimulation und Beitragsaufkommen (FR-015)"),
    ("jp", "Block 2 — JP-Aggregatblock (kalibrierte Jahreswerte, A-017)"),
    ("bundesaggregat", "Block 3 — Bundesaggregate (nationale Jahreswerte, FR-034)"),
)

BEZUGSBASIS_HINWEIS = (
    "Jede Belastungs- und Einkommenszahl nennt ihre Bezugsbasis. Es gelten folgende Definitionen:"
)

BEZUGSBASIS_ZEILEN: tuple[tuple[str, str], ...] = (
    (
        "Totalbelastung",
        "Steuern plus Arbeitnehmer- und Arbeitgeberanteil der Sozialabgaben plus MWST; "
        "ohne Bundesaggregate",
    ),
    ("Bruttoeinkommen", "Erwerbseinkommen plus übrige Einkünfte (A-011)"),
    (
        "Verfügbares Einkommen",
        "Bruttoeinkommen minus Arbeitnehmeranteil minus Steuern; ohne MWST und ohne "
        "Arbeitgeberanteil",
    ),
    ("Durchschnittsbelastung", "Totalbelastung geteilt durch Bruttoeinkommen"),
    (
        "Grenzbelastung",
        "Belastung einer zusätzlichen Einheit Erwerbseinkommen aus Steuern, Sozialabgaben "
        "und MWST auf dem Grenzkonsum",
    ),
)

INZIDENZ_HINWEISE: tuple[tuple[str, str], ...] = (
    (
        "MWST",
        "vollständige Überwälzung auf den Konsumenten (A-005); die Belastung ist der im "
        "Konsumpreis enthaltene Steueranteil.",
    ),
    ("Direkte Steuern", "volle Last beim Veranlagten (natürliche Person bzw. Haushalt)."),
    (
        "Sozialabgaben",
        "Arbeitnehmer- und Arbeitgeberanteil getrennt; der Arbeitgeberanteil zählt zur "
        "Gesamtbelastung (Q11), ist aber überwälzungsneutral ausgewiesen.",
    ),
    (
        "Bundesaggregate",
        "nicht pro Person verteilt und nicht in die Haushaltsbelastung eingerechnet (FR-034(a)).",
    ),
    (
        "Verrechnungssteuer",
        "pro Person netto null; brutto als Bundeseinnahme mit gleich hohem Rückfluss "
        "(Q15, FR-006).",
    ),
)

RUNDUNG_HINWEISE: tuple[str, ...] = (
    "Geldbeträge erscheinen im Schweizer Format: Tausendertrennzeichen Apostroph, Dezimalpunkt.",
    "Einzelbeträge sind auf CHF 0.01, Aggregate auf CHF 1'000 gerundet.",
    "Die Anzeige der Dezilanteile ist mit dem Grössten-Rest-Verfahren auf exakt 100.00 % "
    "ausgeglichen (E-007); die Rohwerte bleiben unverändert.",
    "Die Rundungsdifferenz jeder gerundeten Summe steht unter der jeweiligen Tabelle (E-007).",
    "Rückführbarkeit: Datenstand-Hash, Parameterstand (Szenario-Hash und Version) und "
    "Startwert stehen im Kopf; der Erstellungszeitpunkt steht im Szenario-Artefakt "
    "(FR-030, NFR-004).",
)

EINSCHRAENKUNG = (
    "Statische Mikrosimulation mit derselben synthetischen Bevölkerung, keine "
    "Verhaltensreaktionen wie Wegzüge, Arbeitsangebot oder Konsumanpassungen (Q4, A-015). "
    "Die Ergebnisse sind Modellrechnungen und keine Steuerveranlagung (C-004)."
)


def e007_satz(roh: float, gerundet: float, bezug: str = "Summe") -> str:
    """Rundungsausweis (NFR-007, E-007) als Satz für Bericht und Oberfläche."""

    differenz = gerundet - roh
    return (
        f"Rundung (NFR-007, E-007), {bezug}: Summe roh CHF {chf_genau(roh)}; "
        f"gerundete Zeilen CHF {chf_aggregat(gerundet)}; "
        f"Differenz CHF {chf_vorzeichen(differenz)}."
    )


__all__ = [
    "BEZUGSBASIS_HINWEIS",
    "BEZUGSBASIS_ZEILEN",
    "EINNAHME_BLOECKE",
    "EINSCHRAENKUNG",
    "INZIDENZ_HINWEISE",
    "RUNDUNG_HINWEISE",
    "e007_satz",
]
