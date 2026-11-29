"""Markdown-Bericht: Kopf, Pflichtabschnitte, Änderungsliste, E-007 (FR-021, FR-023).

Der Bericht ist die persistierte Fassung des Laufs; die Tests prüfen die
Struktur und die pflichtigen Aussagen, nicht die Werte der Fixture-Daten. Ein
Entfernen eines Kopffelds, einer Metrik oder der Änderungsliste lässt die Tests
scheitern (Revert-Sicherheit).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from steuerschweiz.aggregation import (
    als_markdown,
    erstelle_szenario,
    fuehre_aus,
    vergleiche,
)
from steuerschweiz.aggregation.format import gerundete_prozente
from steuerschweiz.daten.schema import Datenstand, SzenarioVorgabe

ERSTELLT = datetime(2026, 11, 29, 12, 0)


def _vorlage(datenstand: Datenstand) -> SzenarioVorgabe:
    tarife = [tarif.model_dump(mode="json") for tarif in datenstand.tarife.tarife]
    stufen = tarife[0]["stufen"]
    assert isinstance(stufen, list)
    stufen[1]["satz"] = 4.5
    return SzenarioVorgabe.model_validate(
        {
            "beschreibung": "Teständerung: Grundtarif ab 10'000 auf 4.5 %",
            "tarife": tarife,
            "kantonssteuerfuss": {"einkommen": 110.0, "vermoegen": 100.0},
        }
    )


@pytest.fixture
def berichte(fixture_basis: Path) -> tuple[str, str]:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    vorgabe = _vorlage(lauf.datenstand)
    datei = erstelle_szenario("reform", vorgabe, lauf, erstellt_am=ERSTELLT)
    ergebnis = vergleiche(lauf, datei)
    return (
        als_markdown(lauf),
        als_markdown(lauf, ergebnis=ergebnis),
    )


def test_baseline_bericht_hat_kopf_und_pflichtabschnitte(berichte: tuple[str, str]) -> None:
    text, _ = berichte

    assert "# Steuerbelastung und Steueraufkommen — Kanton TK 2023" in text
    for zeile in (
        "**Bericht:** Baseline",
        "**Datenstand:** Kanton TK, Referenzjahr 2023",
        "**Datenstand-Hash:** `",
        "**Kalibrierungsstand:**",
        "**Parameterstand:** Baseline (unverändert)",
        "**Startwert (Seed):** 7",
        "**Hochrechnung:**",
    ):
        assert zeile in text
    for abschnitt in (
        "## Bezugsbasis (FR-001(e))",
        "## Datenstand (FR-027, FR-030)",
        "## Metrik (a) — Einnahmen je Ebene und Abgabeart (FR-023(a))",
        "## Aufkommen je Dezil (FR-023(a))",
        "## Metrik (b) — Effektive Durchschnittsbelastung je Dezil (FR-023(b))",
        "## Metrik (c) — Gewinner und Verlierer (FR-023(c))",
        "## Anker-Tafel (FR-016, NFR-012)",
        "## Änderungsliste gegenüber Baseline (FR-019, FR-021)",
        "## Inzidenz je Abgabeart (FR-018)",
        "## Rundung und Rückführbarkeit (NFR-004, NFR-007, E-007)",
        "## Einschränkung (FR-021(a), Q4)",
    ):
        assert abschnitt in text
    assert "Baseline — keine Änderung (Referenzfall)." in text
    assert "Kein Szenario: Die Gewinner-/Verliereranalyse" in text
    assert "Statische Mikrosimulation" in text
    assert "keine Verhaltensreaktionen" in text
    assert "NFR-007" in text
    assert "E-007" in text
    assert "**Erstellt am:**" not in text
    assert "**Laufzeit:**" not in text


def test_bericht_ist_deterministisch(fixture_basis: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    datei = erstelle_szenario("reform", _vorlage(lauf.datenstand), lauf, erstellt_am=ERSTELLT)
    ergebnis = vergleiche(lauf, datei)

    links = als_markdown(lauf, ergebnis=ergebnis)
    rechts = als_markdown(lauf, ergebnis=ergebnis)

    assert links == rechts
    assert "Erstellt am:" not in links
    assert "Laufzeit:" not in links


def test_szenario_bericht_nennt_kopf_metriken_und_aenderungsliste(
    berichte: tuple[str, str],
) -> None:
    _, text = berichte

    assert "**Bericht:** Szenario `reform` (Version 1)" in text
    assert "**Parameterstand:** Szenario `reform` Version 1, Hash `" in text
    assert "**Datenstand-Hash:** `" in text
    assert "**Startwert (Seed):** 7" in text
    assert "## Metrik (a)" in text
    assert "## Metrik (b)" in text
    assert "## Metrik (c)" in text
    assert "## Aufkommen je Dezil" in text
    assert "## Änderungsliste gegenüber Baseline" in text
    assert "Gewinner" in text
    assert "Verlierer" in text
    assert "Δ CHF" in text

    # Änderungsliste: die geänderte Stufe und der Kantonsfuss stehen drin,
    # die unveränderte Stufe nicht.
    assert "ab CHF 10'000" in text
    assert "5.00 %" in text
    assert "4.50 %" in text
    assert "Kantonssteuerfuss" in text
    assert "ab CHF 50'000" not in text


def test_bericht_weist_bezugsbasis_gruppierung_und_inzidenz_aus(
    berichte: tuple[str, str],
) -> None:
    _, text = berichte

    assert "Totalbelastung / Bruttoeinkommen" in text
    assert "Nettoänderung des verfügbaren Einkommens" in text
    assert "FR-022(b)" in text
    assert "Äquivalenzskala OECD-modifiziert" in text
    assert "vollständige Überwälzung auf den Konsumenten" in text
    assert "nicht pro Person verteilt" in text
    assert "Verrechnungssteuer" in text


def test_dezilanteile_sind_exakt_hundert_prozent(berichte: tuple[str, str]) -> None:
    _, text = berichte

    assert "**100.00 %**" in text
    # Die Rechengrundlage der Anzeige ist ebenfalls exakt.
    from steuerschweiz.aggregation.metriken import aufkommen_je_dezil

    anteile = [eintrag.anteil for eintrag in aufkommen_je_dezil([1.0] * 10)]
    assert sum(gerundete_prozente(anteile)) == pytest.approx(100.0)
    assert all(anzeige == 10.0 for anzeige in gerundete_prozente(anteile))


def test_e007_wird_je_gerundeter_summe_ausgewiesen(berichte: tuple[str, str]) -> None:
    _, text = berichte

    assert text.count("E-007") >= 6
    assert "Rundung (NFR-007, E-007), Baseline: Summe roh" in text
    assert "Rundung (NFR-007, E-007), Szenario: Summe roh" in text
    assert "Rundung (NFR-007, E-007), Δ: Summe roh" in text
    assert "gerundete Zeilen CHF" in text
    assert "Differenz CHF" in text


def test_szenario_bericht_ist_nicht_der_baseline_bericht(berichte: tuple[str, str]) -> None:
    basis, szenario = berichte

    assert basis != szenario
    assert "Parameterstand:** Baseline" in basis
    assert "Parameterstand:** Szenario" in szenario
    # Der geänderte Kantonsfuss erzeugt eine sichtbare Änderung in Metrik (a).
    assert "**Summe Block**" in szenario
    assert "**Total Aufkommen**" in szenario
