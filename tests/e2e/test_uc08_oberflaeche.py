"""Playwright-E2E der Oberfläche (UC-08, FR-031, FR-032, NFR-013).

Lokale Locators, keine CSS-Klassen, keine festen Wartezeiten. Der Test vergleicht
die Browser-Anzeige mit dem CLI-Lauf derselben Engine (FR-032) und misst die
Live-Neuberechnung; die 5-Sekunden-Grenze gilt für die Referenzhardware
(4 Kerne, 16 GB) und ist im Test als Browser-Gesamtzeit geprüft.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

WURZEL = Path(__file__).resolve().parents[2]
BUDGET_MS = 5000


def _oeffne(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/")
    expect(page.get_by_role("heading", name="Steuerbelastung und Steueraufkommen")).to_be_visible()
    status = page.get_by_test_id("rechenstatus")
    expect(status).to_have_attribute("data-status", "fertig")
    expect(page.get_by_test_id("summe-pro-person-wert")).to_contain_text("CHF")


def _naechste_berechnung(page: Page, lauf: int) -> None:
    expect(page.get_by_test_id("rechenstatus")).to_have_attribute(
        "data-lauf", str(lauf), timeout=30_000
    )


@pytest.mark.e2e
def test_oberflaeche_laedt_mit_kalibriertem_stand(page: Page, base_url: str) -> None:
    _oeffne(page, base_url)

    expect(page.get_by_test_id("stand")).to_contain_text("Kalibrierung")
    expect(page.get_by_test_id("stand")).to_contain_text("Seed")
    graph = page.get_by_role(
        "img", name=re.compile("Tarifkurve: Grenzsteuersatz über steuerbarem Einkommen")
    )
    expect(graph.get_by_role("slider")).to_have_count(13)
    expect(page.get_by_test_id("dezile").get_by_role("row")).to_have_count(10)
    expect(page.get_by_test_id("anker").get_by_role("row").first).to_be_visible()
    expect(page.get_by_role("columnheader", name="Quelle / Jahr")).to_be_visible()
    expect(page.get_by_test_id("anker").get_by_role("row").first).to_contain_text("(")
    expect(page.get_by_test_id("summe-pro-person-je")).to_contain_text("je Person")
    expect(page.get_by_text("Inzidenz je Abgabeart (FR-018)")).to_be_visible()
    expect(page.get_by_text("Bezugsbasis je Zahl (FR-001(e), FR-031(b))")).to_be_visible()
    expect(page.get_by_text("Kein Szenario:", exact=False)).to_be_visible()


@pytest.mark.e2e
def test_tarifpunkt_ziehen_aktualisiert_alle_panels(page: Page, base_url: str) -> None:
    _oeffne(page, base_url)
    summe_vorher = page.get_by_test_id("summe-pro-person-wert").inner_text()
    dezil_vorher = page.get_by_test_id("dezile").inner_text()

    punkt = page.get_by_role("slider", name=re.compile(r"^Stufe 8 "))
    box = punkt.bounding_box()
    assert box is not None
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    extern_start = time.monotonic()
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 6, y - 60, steps=8)
    page.mouse.up()
    _naechste_berechnung(page, 1)
    extern_ms = round((time.monotonic() - extern_start) * 1000)

    expect(page.get_by_test_id("summe-pro-person-wert")).not_to_have_text(summe_vorher)
    expect(page.get_by_test_id("dezile")).not_to_have_text(dezil_vorher)
    expect(page.get_by_test_id("gewinn-inhalt")).to_contain_text("Je Dezil")
    expect(page.get_by_test_id("gewinn-inhalt")).to_contain_text("Je Haushaltstyp")
    expect(page.get_by_text("Änderungsliste gegenüber Baseline (FR-019, FR-021)")).to_be_visible()

    status = page.get_by_test_id("rechenstatus")
    server_ms = int(status.get_attribute("data-server-ms") or "999999")
    gesamt_ms = int(status.get_attribute("data-gesamt-ms") or "999999")
    print(
        f"\nNFR-013: Server {server_ms} ms, Antwort+Render {gesamt_ms} ms, "
        f"externe Messung {extern_ms} ms"
    )
    assert server_ms <= BUDGET_MS
    assert gesamt_ms <= BUDGET_MS, (
        f"Live-Neuberechnung {gesamt_ms} ms über dem 5-s-Budget der Referenzhardware "
        "(4 Kerne, 16 GB); Messwert im Statusfeld"
    )
    assert extern_ms <= BUDGET_MS, (
        f"Externe Messung {extern_ms} ms über dem 5-s-Budget der Referenzhardware (4 Kerne, 16 GB)"
    )


@pytest.mark.e2e
def test_klemmung_am_nachbarn(page: Page, base_url: str) -> None:
    _oeffne(page, base_url)
    grenze = page.get_by_label("Stufe 8 Grenze (CHF)")
    nachbar = page.get_by_label("Stufe 9 Grenze (CHF)")
    vorher = int(grenze.input_value())
    nachbar_wert = int(nachbar.input_value())
    erwartet = nachbar_wert - 500

    punkt = page.get_by_role("slider", name=re.compile(r"^Stufe 8 "))
    box = punkt.bounding_box()
    assert box is not None
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 420, y, steps=10)
    page.mouse.up()

    expect(grenze).to_have_value(str(erwartet))
    expect(nachbar).to_have_value(str(nachbar_wert))
    assert erwartet > vorher
    _naechste_berechnung(page, 1)


@pytest.mark.e2e
def test_steuerfuss_regler_und_reset(page: Page, base_url: str) -> None:
    _oeffne(page, base_url)
    summe_baseline = page.get_by_test_id("summe-pro-person-wert").inner_text()

    regler = page.get_by_label("Kantonssteuerfuss Einkommen")
    regler.focus()
    regler.press("End")
    _naechste_berechnung(page, 1)
    expect(page.get_by_test_id("summe-pro-person-wert")).not_to_have_text(summe_baseline)

    page.get_by_role("button", name="Zurücksetzen auf Baseline").click()
    _naechste_berechnung(page, 2)
    expect(page.get_by_test_id("summe-pro-person-wert")).to_have_text(summe_baseline)
    expect(page.get_by_text("Baseline — keine Änderung (Referenzfall).")).to_be_visible()


@pytest.mark.e2e
def test_summe_pro_person_stimmt_mit_dem_cli_lauf_ueberein(page: Page, base_url: str) -> None:
    """FR-032: dieselben Szenario-Werte wie ``uv run simuliere`` (Baseline)."""

    _oeffne(page, base_url)
    angezeigt = page.get_by_test_id("summe-pro-person-wert").inner_text()
    je_person = page.get_by_test_id("summe-pro-person-je").inner_text()

    lauf = subprocess.run(
        [sys.executable, "-m", "steuerschweiz.cli"],
        cwd=WURZEL,
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )
    treffer = re.search(r"Total CHF ([\d']+) \(CHF ([\d'.,]+) je Person\)", lauf.stdout)
    assert treffer is not None, "CLI-Ausgabe nennt die Summe pro Person nicht"
    assert angezeigt == f"CHF {treffer.group(1)}"
    expect(page.get_by_test_id("summe-pro-person-je")).to_contain_text(
        f"CHF {treffer.group(2)} je Person"
    )
    assert f"CHF {treffer.group(2)} je Person" in je_person
