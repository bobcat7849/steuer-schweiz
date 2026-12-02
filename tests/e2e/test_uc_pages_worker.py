"""Pages-Fork: zwei Pyodide-Worker gegen eine NPZ-Fixture (Ticket #11.4).

Grundgerüst-Test der Naht, die #11.5 im Frontend konsumiert: Der Haupt-Thread
lädt NPZ und Datendateien, überträgt je Worker ein Segment per transferablem
ArrayBuffer und merged die Python-Teilaggregate. Verglichen wird mit dem
nativen Volllauf derselben Fixture im NFR-001-Massstab (CHF 0.01).

Keine Assertion gegen ``data/`` oder die 700k-NPZ; die Seite wird aus
``tests/fixtures`` gebaut (DoR-Regel). Pyodide und numpy kommen aus dem CDN.
"""

from __future__ import annotations

import functools
import http.server
import json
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

from steuerschweiz.aggregation import (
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
BROWSER = WURZEL / "src/steuerschweiz/web/static/browser"
ERZEUGT = datetime(2026, 12, 2, 12, 0)
TOLERANZ_CHF = 0.01
START_TIMEOUT_MS = 240_000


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


@pytest.fixture
def seite(wheel: Path, tmp_path: Path) -> Iterator[tuple[str, dict[str, Any]]]:
    """Baut die statische Seite samt NPZ-/Daten-Zip und startet den Server."""

    lauf = fuehre_aus("TK", 2023, basis=FIXTURES, haushalte=80, seed=9)
    tarife = list(lauf.datenstand.tarife.tarife)
    stufen = list(tarife[0].stufen)
    stufen[1] = stufen[1].model_copy(update={"satz": stufen[1].satz + 0.5})
    tarife[0] = tarife[0].model_copy(update={"stufen": tuple(stufen)})
    aenderung = SzenarioAenderung(tarife=tuple(tarife))
    szenario = erstelle_szenario("e2e", aenderung, lauf, erstellt_am=ERZEUGT)
    voll = vergleiche(lauf, szenario)

    root = tmp_path / "seite"
    root.mkdir()
    for name in ("pyodide-loader.js", "pyodide-worker.js"):
        shutil.copy2(BROWSER / name, root / name)
    shutil.copy2(wheel, root / wheel.name)

    npz = root / "bevoelkerung.npz"
    exportiere(
        lauf.bevoelkerung,
        npz,
        datenstand_hash=datenstand_hash(lauf.datenstand, lauf.kalibrierung),
        kalibrierungsstand=kalibrierungsstand(lauf.kalibrierung),
        erzeugt_am=ERZEUGT,
    )
    with zipfile.ZipFile(root / "data.zip", "w") as archiv:
        for pfad in sorted((FIXTURES / "tk").rglob("*")):
            if pfad.is_file():
                archiv.write(pfad, Path("tk") / pfad.relative_to(FIXTURES / "tk"))
        archiv.write(npz, npz.name)
        archiv.write(npz.with_suffix(".yaml"), npz.with_suffix(".yaml").name)

    manifest = json.loads((BROWSER / "manifest.json").read_text(encoding="utf-8"))
    manifest["paket"] = wheel.name
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "index.html").write_text(_html(aenderung.model_dump(mode="json")), encoding="utf-8")

    handler = functools.partial(_Stille, directory=str(root))
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield (
                f"http://127.0.0.1:{server.server_address[1]}/index.html",
                {
                    "total_szenario": voll.metriken.einnahmen.total_szenario,
                    "summe_pro_person": voll.messung.summe_pro_person,
                    "delta_mittel": voll.metriken.gewinn_verlierer.gesamt.delta_mittel,
                    "aufkommen": voll.metriken.aufkommen_szenario[0].aufkommen,
                },
            )
        finally:
            server.shutdown()
            thread.join(timeout=10)


class _Stille(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


def _html(aenderung: dict[str, Any]) -> str:
    return f"""<!doctype html>
<html lang="de">
  <head><meta charset="utf-8"><title>Worker-Grundgerüst</title></head>
  <body>
    <p id="status">lädt</p>
    <script type="module">
      import {{ PyodideFork }} from "./pyodide-loader.js";
      const aenderung = {json.dumps(aenderung)};
      try {{
        const fork = new PyodideFork({{ anzahl: 2 }});
        const ergebnis = await fork.rechne(aenderung);
        window.__ergebnis = ergebnis;
        window.__bereit = true;
        document.getElementById("status").textContent = "fertig";
      }} catch (fehler) {{
        window.__fehler = String(fehler && fehler.stack || fehler);
        window.__bereit = true;
        document.getElementById("status").textContent = "Fehler";
      }}
    </script>
  </body>
</html>
"""


def test_zwei_worker_treffen_den_nativen_lauf(page: Any, seite: tuple[str, dict[str, Any]]) -> None:
    url, erwartet = seite
    page.goto(url)
    page.wait_for_function("() => window.__bereit === true", timeout=START_TIMEOUT_MS)
    fehler = page.evaluate("() => window.__fehler || null")
    assert fehler is None, fehler
    ergebnis = page.evaluate("() => window.__ergebnis")

    def nahe(wert: float, ziel: float, name: str) -> None:
        assert abs(float(wert) - float(ziel)) <= TOLERANZ_CHF, f"{name}: {wert} vs. {ziel}"

    nahe(ergebnis["einnahmen"]["total_szenario"], erwartet["total_szenario"], "total")
    nahe(ergebnis["messung"]["summe_pro_person"], erwartet["summe_pro_person"], "summe")
    nahe(
        ergebnis["gewinn_verlierer"]["gesamt"]["delta_mittel"],
        erwartet["delta_mittel"],
        "delta_mittel",
    )
    nahe(ergebnis["aufkommen_szenario"][0]["aufkommen"], erwartet["aufkommen"], "aufkommen")
