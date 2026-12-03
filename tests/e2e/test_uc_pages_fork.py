"""Pages-Fork der Oberfläche: Worker statt ``POST /api/rechne`` (Ticket #11.5).

Der Test baut die Fork-Site unter ``/steuer-schweiz/`` (wie die Projekt-Site)
aus ``web/pages`` plus dem geteilten Browser-Layer, überträgt die NPZ-Fixture
und startet einen statischen Server. Geprüft werden das QA-Design aus #16:

* kein Request an ``/api/*`` während Baseline, Drag und Regler;
* Render-Output = natives ``als_json`` für dieselben Parameter (NFR-001);
* Drag/Regler aktualisieren die Panels ohne Navigation;
* Mobile-Emulation zeigt den Gerätehinweis ohne Worker-Boot;
* ein Touchscreen mit feinem Primärzeiger (Laptop) bootet;
* relative Pfade liefern 200, ``.nojekyll`` liegt im Site-Root;
* die Statuszeile nennt die Live-Browser-Metadaten;
* der Ladebalken zeigt Phasentext und Prozent und verschwindet im Bereit-Zustand.

Keine Assertion gegen ``data/`` oder die 700k-NPZ; die Seite entsteht aus
``tests/fixtures`` (DoR-Regel). Pyodide und numpy kommen aus dem CDN.
"""

from __future__ import annotations

import functools
import http.server
import json
import re
import shutil
import socketserver
import subprocess
import threading
import zipfile
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, expect

from steuerschweiz.aggregation import (
    als_json,
    datenstand_hash,
    erstelle_szenario,
    fuehre_aus,
    kalibrierungsstand,
    vergleiche,
)
from steuerschweiz.bevoelkerung import exportiere
from steuerschweiz.daten.schema import SzenarioAenderung

pytestmark = pytest.mark.e2e

WURZEL = Path(__file__).resolve().parents[2]
FIXTURES = WURZEL / "tests" / "fixtures"
FORK = WURZEL / "web" / "pages"
BROWSER = WURZEL / "src/steuerschweiz/web/static/browser"
STYLE = WURZEL / "src/steuerschweiz/web/static/style.css"
ERZEUGT = datetime(2026, 12, 2, 12, 0)
TOLERANZ_CHF = 0.01
START_TIMEOUT_MS = 240_000
STATUS_META = "Live im Browser, Pyodide 314.0.8, numpy 2.4.6, Server-Messung n/a"

# Zeichnet jede gesetzte Ladebalken-Zeile auf, auch wenn eine Phase schneller
# vorbeizieht als ein Playwright-Poll. Liest je Mutation den neuen Textknoten.
LADEBALKEN_VERLAUF = """
window.__ladebalkenVerlauf = [];
function _merke(text, hidden) {
  if (text) window.__ladebalkenVerlauf.push({ text: text, hidden: hidden });
}
function _beobachte() {
  const leiste = document.getElementById("ladebalken");
  if (!leiste) {
    requestAnimationFrame(_beobachte);
    return;
  }
  _merke(leiste.textContent.trim(), leiste.hidden);
  new MutationObserver((eintraege) => {
    for (const eintrag of eintraege) {
      if (eintrag.type === "attributes") {
        _merke(leiste.textContent.trim(), leiste.hidden);
      } else {
        for (const knoten of eintrag.addedNodes) {
          _merke((knoten.textContent || "").trim(), leiste.hidden);
        }
      }
    }
  }).observe(leiste, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: ["hidden", "data-status"],
  });
}
requestAnimationFrame(_beobachte);
"""


@pytest.fixture(scope="session")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Baut das aktuelle ``steuerschweiz``-Wheel für den Worker."""

    ziel = tmp_path_factory.mktemp("wheel")
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(ziel)],
        cwd=WURZEL,
        check=True,
        capture_output=True,
        text=True,
    )
    return next(ziel.glob("*.whl"))


def _aenderung(lauf: Any, *, satz: float = 7.5) -> SzenarioAenderung:
    """Dieselbe Änderung wie das Setzen von «Stufe 2 Satz» im Fork."""

    tarife = list(lauf.datenstand.tarife.tarife)
    stufen = list(tarife[0].stufen)
    stufen[1] = stufen[1].model_copy(update={"satz": satz})
    tarife[0] = tarife[0].model_copy(update={"stufen": tuple(stufen)})
    return SzenarioAenderung(tarife=tuple(tarife))


@pytest.fixture
def seite(wheel: Path, tmp_path: Path) -> Iterator[dict[str, Any]]:
    """Baut die Fork-Site, die Fixture-NPZ und startet den Server."""

    lauf = fuehre_aus("TK", 2023, basis=FIXTURES, haushalte=80, seed=9)
    aenderung = _aenderung(lauf)
    szenario = erstelle_szenario(
        "web", aenderung, lauf, beschreibung="Webszenario", erstellt_am=ERZEUGT
    )
    bericht_szenario = als_json(lauf, ergebnis=vergleiche(lauf, szenario))
    bericht_basis = als_json(lauf)

    root = tmp_path / "site"
    projekt = root / "steuer-schweiz"
    (projekt / "browser").mkdir(parents=True)
    shutil.copy2(FORK / "index.html", projekt / "index.html")
    shutil.copy2(FORK / "app.js", projekt / "app.js")
    shutil.copy2(FORK / "ladebalken.css", projekt / "ladebalken.css")
    shutil.copy2(STYLE, projekt / "style.css")
    shutil.copy2(FORK / ".nojekyll", projekt / ".nojekyll")
    for name in ("pyodide-loader.js", "pyodide-worker.js"):
        shutil.copy2(BROWSER / name, projekt / "browser" / name)
    shutil.copy2(wheel, projekt / "browser" / wheel.name)

    npz = projekt / "bevoelkerung.npz"
    exportiere(
        lauf.bevoelkerung,
        npz,
        datenstand_hash=datenstand_hash(lauf.datenstand, lauf.kalibrierung),
        kalibrierungsstand=kalibrierungsstand(lauf.kalibrierung),
        erzeugt_am=ERZEUGT,
    )
    with zipfile.ZipFile(projekt / "browser" / "data.zip", "w") as archiv:
        for pfad in sorted((FIXTURES / "tk").rglob("*")):
            if pfad.is_file():
                archiv.write(pfad, Path("tk") / pfad.relative_to(FIXTURES / "tk"))
        archiv.write(npz, npz.name)
        archiv.write(npz.with_suffix(".yaml"), npz.with_suffix(".yaml").name)

    manifest = json.loads((BROWSER / "manifest.json").read_text(encoding="utf-8"))
    manifest["paket"] = wheel.name
    (projekt / "browser" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    handler = functools.partial(_Stille, directory=str(root))
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield {
                "url": f"http://127.0.0.1:{server.server_address[1]}/steuer-schweiz/index.html",
                "basis": f"http://127.0.0.1:{server.server_address[1]}/",
                "projekt": projekt,
                "bericht_basis": bericht_basis,
                "bericht_szenario": bericht_szenario,
            }
        finally:
            server.shutdown()
            thread.join(timeout=10)


class _Stille(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


def _zahl(text: str) -> float:
    """Liest eine Anzeige wie ``CHF 1'234.50`` bzw. ``12.34 %`` als Zahl."""

    roh = re.sub(r"[^\d.,'-]", "", text).replace("'", "").replace(",", ".")
    return float(roh)


def _nahe(links: str, rechts: str, name: str) -> None:
    """DOM-Anzeige und native Anzeige im NFR-001-Massstab (CHF 0.01)."""

    assert links == rechts, f"{name}: {links!r} != {rechts!r}"
    if not re.search(r"\d", links):
        return
    assert abs(_zahl(links) - _zahl(rechts)) <= TOLERANZ_CHF, name


def _vergleiche_panels(page: Page, bericht: dict[str, Any]) -> None:
    """Vergleicht die gerenderten Panelwerte mit dem nativen Berichts-JSON."""

    summe = bericht["einnahmen"]["summe_pro_person"]
    expect(page.get_by_test_id("summe-pro-person-wert")).to_have_text(f"CHF {summe['anzeige']}")
    expect(page.get_by_test_id("summe-pro-person-je")).to_contain_text(
        f"CHF {summe['je_person_anzeige']} je Person"
    )

    tabellen = page.locator("#einnahmen-bloecke table")
    assert tabellen.count() == len(bericht["einnahmen"]["bloecke"])
    for index, block in enumerate(bericht["einnahmen"]["bloecke"]):
        zeilen = tabellen.nth(index).locator("tbody tr")
        assert zeilen.count() == len(block["zeilen"]) + 1
        for zeile_index, zeile in enumerate(block["zeilen"]):
            zellen = zeilen.nth(zeile_index).locator("td")
            werte = [zellen.nth(i).inner_text() for i in range(6)]
            _nahe(werte[2], zeile["baseline"]["anzeige"], f"{block['kurz']} baseline")
            _nahe(werte[3], zeile["szenario"]["anzeige"], f"{block['kurz']} szenario")
            _nahe(werte[4], zeile["delta"]["anzeige"], f"{block['kurz']} delta")
            _nahe(werte[5], zeile["delta_prozent"]["anzeige"], f"{block['kurz']} delta %")
        summe_zellen = zeilen.nth(len(block["zeilen"])).locator("td")
        _nahe(summe_zellen.nth(1).inner_text(), block["summe"]["baseline"]["anzeige"], "summe")
        _nahe(summe_zellen.nth(2).inner_text(), block["summe"]["szenario"]["anzeige"], "summe")
        _nahe(summe_zellen.nth(3).inner_text(), block["summe"]["delta"]["anzeige"], "summe")
        _nahe(
            summe_zellen.nth(4).inner_text(),
            block["summe"]["delta_prozent"]["anzeige"],
            "summe %",
        )

    dezilen = page.get_by_test_id("dezile").locator("tr")
    assert dezilen.count() == len(bericht["dezilbelastung"]["zeilen"])
    felder = (
        "haushalte_anzeige",
        "personen_anzeige",
        "brutto_pro_person",
        "belastung_pro_person_baseline",
        "belastung_pro_person_szenario",
        "satz_baseline",
        "satz_szenario",
        "grenz_satz_baseline",
        "grenz_satz_szenario",
        "direkt_satz_baseline",
        "direkt_satz_szenario",
    )
    for index, zeile in enumerate(bericht["dezilbelastung"]["zeilen"]):
        zellen = dezilen.nth(index).locator("td")
        for spalte, feld in enumerate(felder, start=1):
            anzeige = zeile[feld]["anzeige"] if isinstance(zeile[feld], dict) else zeile[feld]
            _nahe(zellen.nth(spalte).inner_text(), anzeige, f"dezil {index} {feld}")

    aufkommen = page.locator("#aufkommen tr")
    assert aufkommen.count() == len(bericht["aufkommen_dezile"]["zeilen"]) + 1
    for index, zeile in enumerate(bericht["aufkommen_dezile"]["zeilen"]):
        zellen = aufkommen.nth(index).locator("td")
        _nahe(zellen.nth(1).inner_text(), zeile["aufkommen_mrd"], "aufkommen mrd")
        _nahe(zellen.nth(2).inner_text(), zeile["anteil_anzeige"], "aufkommen anteil")

    if bericht["gewinn_verlierer"]:
        expect(page.get_by_test_id("gewinn-inhalt")).to_contain_text(
            bericht["gewinn_verlierer"]["gesamt"]["delta_mittel_vorzeichen"]
        )
    else:
        expect(page.get_by_text("Kein Szenario:", exact=False)).to_be_visible()

    assert page.get_by_test_id("anker").locator("tr").count() == len(bericht["anker"]["zeilen"])


def _oeffne(page: Page, url: str) -> None:
    page.goto(url)
    status = page.get_by_test_id("rechenstatus")
    expect(status).to_have_attribute("data-status", "fertig", timeout=START_TIMEOUT_MS)
    expect(status).to_have_attribute("data-lauf", "0")


def test_fork_rendert_nativ_ohne_api_und_ohne_navigation(page: Page, seite: dict[str, Any]) -> None:
    """QA 1/2/3/5/6: Baseline, Parameteränderung, Drag und Regler in einem Boot."""

    requests: list[str] = []
    responses: list[tuple[str, int]] = []
    navigationen: list[str] = []
    page.on("request", lambda request: requests.append(request.url))
    page.on("response", lambda response: responses.append((response.url, response.status)))
    page.on("framenavigated", lambda frame: navigationen.append(frame.url))

    _oeffne(page, seite["url"])

    # QA 5: relative Pfade, kein 404, .nojekyll im Site-Root.
    assert (seite["projekt"] / ".nojekyll").is_file()
    assert re.search(r'href="style\.css"', (FORK / "index.html").read_text("utf-8"))
    assert re.search(r'src="app\.js"', (FORK / "index.html").read_text("utf-8"))
    assert '"./browser/pyodide-loader.js"' in (FORK / "app.js").read_text("utf-8")
    fehlerhaft = [
        (url, status)
        for url, status in responses
        if url.startswith(seite["basis"]) and status >= 400
    ]
    assert fehlerhaft == []

    # QA 6: Statuszeile mit Live-Browser-Metadaten.
    expect(page.get_by_test_id("rechenstatus")).to_have_text(STATUS_META)
    _vergleiche_panels(page, seite["bericht_basis"])

    # QA 2: dieselben Parameter wie das native Szenario.
    page.get_by_label("Stufe 2 Satz (%)").fill("7.5")
    status = page.get_by_test_id("rechenstatus")
    expect(status).to_have_attribute("data-lauf", "1", timeout=START_TIMEOUT_MS)
    expect(status).to_have_text(STATUS_META)
    _vergleiche_panels(page, seite["bericht_szenario"])
    expect(page.get_by_test_id("gewinn-inhalt")).to_contain_text("Je Dezil")

    # QA 3: Drag aktualisiert die Panels ohne Navigation.
    vorher = page.get_by_test_id("summe-pro-person-wert").inner_text()
    punkt = page.get_by_role("slider", name=re.compile(r"^Stufe 2 "))
    box = punkt.bounding_box()
    assert box is not None
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 40, y - 80, steps=8)
    page.mouse.up()
    expect(status).to_have_attribute("data-lauf", "2", timeout=START_TIMEOUT_MS)
    expect(page.get_by_test_id("summe-pro-person-wert")).not_to_have_text(vorher)

    # QA 3: Fuss-Regler bleibt aktiv.
    vorher = page.get_by_test_id("summe-pro-person-wert").inner_text()
    regler = page.get_by_label("Kantonssteuerfuss Einkommen")
    regler.focus()
    regler.press("End")
    expect(status).to_have_attribute("data-lauf", "3", timeout=START_TIMEOUT_MS)
    expect(page.get_by_test_id("summe-pro-person-wert")).not_to_have_text(vorher)

    # QA 1: Null Requests auf /api/* -- auch während der Interaktionen.
    assert [url for url in requests if "/api/" in url] == []
    assert set(navigationen) <= {seite["url"]}


def test_ladebalken_zeigt_phasen_und_verschwindet(page: Page, seite: dict[str, Any]) -> None:
    """Ladebalken: Phasentext sichtbar, Prozent bei der Bevölkerung, danach weg."""

    page.add_init_script(LADEBALKEN_VERLAUF)
    page.goto(seite["url"])
    leiste = page.get_by_test_id("ladebalken")
    expect(leiste).to_be_visible()
    expect(leiste).to_contain_text(re.compile(r"(Pyodide|Pakete|Bevölkerung|Kalibrierung)"))

    status = page.get_by_test_id("rechenstatus")
    expect(status).to_have_attribute("data-status", "fertig", timeout=START_TIMEOUT_MS)
    expect(leiste).to_be_hidden()

    verlauf = page.evaluate("() => window.__ladebalkenVerlauf")
    sichtbar = [eintrag["text"] for eintrag in verlauf if not eintrag["hidden"]]
    assert any("Pyodide wird geladen" in text for text in sichtbar), sichtbar
    assert any(re.search(r"Bevölkerung wird geladen.*[0-9]+ ?%", text) for text in sichtbar), (
        sichtbar
    )


def test_mobile_emulation_zeigt_guard_ohne_worker_boot(
    browser: Browser, seite: dict[str, Any]
) -> None:
    """QA 4: Mobile-Emulation erhält die Geräteaussage, kein Pyodide-Load."""

    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    page = context.new_page()
    requests: list[str] = []
    page.on("request", lambda request: requests.append(request.url))
    try:
        page.goto(seite["url"])
        hinweis = page.get_by_test_id("geraete-hinweis")
        expect(hinweis).to_be_visible()
        expect(hinweis).to_contain_text("zu langsam")
        expect(page.get_by_test_id("rechenstatus")).to_be_hidden()
        gebootet = [
            url
            for url in requests
            if url.endswith(("pyodide.js", "pyodide.mjs", "manifest.json", "data.zip", ".whl"))
        ]
        assert gebootet == []
        assert [url for url in requests if "/api/" in url] == []
    finally:
        context.close()


def test_touchscreen_laptop_mit_feinem_zeiger_bootet(
    browser: Browser, seite: dict[str, Any]
) -> None:
    """Guard: Touchscreen mit Maus bootet; nur grober Zeiger oder Schmal-Viewport sperrt."""

    context = browser.new_context(viewport={"width": 1200, "height": 800})
    page = context.new_page()
    page.add_init_script("Object.defineProperty(navigator, 'maxTouchPoints', { get: () => 1 });")
    try:
        page.goto(seite["url"])
        assert page.evaluate(
            "() => [navigator.maxTouchPoints, matchMedia('(pointer: fine)').matches]"
        ) == [1, True]
        expect(page.get_by_test_id("ladebalken")).to_be_visible()
        expect(page.get_by_test_id("geraete-hinweis")).to_be_hidden()
        status = page.get_by_test_id("rechenstatus")
        expect(status).to_have_attribute("data-status", "fertig", timeout=START_TIMEOUT_MS)
        expect(page.get_by_test_id("geraete-hinweis")).to_be_hidden()
    finally:
        context.close()


def test_fork_code_hat_keine_absoluten_pfade() -> None:
    """Statische Prüfung: keine absoluten ``/api``- oder ``/static``-Pfade."""

    for name in ("app.js", "index.html"):
        quelle = (FORK / name).read_text(encoding="utf-8")
        assert '"/api' not in quelle
        assert "'/api" not in quelle
        assert '"/static' not in quelle
        assert "'/static" not in quelle
