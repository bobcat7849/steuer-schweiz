"""Statische Abnahme des Pages-Workflows und des Site-Baus (Ticket #11.7, QA #18).

Keine shipped-data assertion: Der Workflow wird als YAML gelesen, der Site-Bau
läuft gegen die Testkanton-Fixture in ``tmp_path``. Der E2E-Test
``tests/e2e/test_uc_pages_fork.py`` bildet denselben Pfadbauplan ab; hier wird
nur der gemeinsame Pfadbauplan geprüft.
"""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from steuerschweiz.bevoelkerung import lade_sidecar
from steuerschweiz.browser.pages_site import BROWSER_DATEIEN, baue_site

WURZEL = Path(__file__).resolve().parents[1]
FIXTURES = WURZEL / "tests" / "fixtures"
WORKFLOW = WURZEL / ".github" / "workflows" / "pages.yml"
ERZEUGT = datetime(2026, 12, 2, 12, 0)


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    inhalt = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(inhalt, dict)
    return cast(dict[str, Any], inhalt)


def _on(workflow: dict[str, Any]) -> dict[str, Any]:
    # PyYAML liest den YAML-1.1-Schlüssel ``on`` als boolesches True.
    beliebig = cast(dict[Any, Any], workflow)
    wert = beliebig.get("on") or beliebig.get(True)
    assert isinstance(wert, dict)
    return cast(dict[str, Any], wert)


def _job(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    return cast(dict[str, Any], workflow["jobs"][name])


def _runs(job: dict[str, Any]) -> list[str]:
    return [str(schritt.get("run", "")) for schritt in job["steps"]]


def _index(runs: list[str], marker: str) -> int:
    return next(index for index, run in enumerate(runs) if marker in run)


def test_workflow_traegt_die_erwarteten_rechte(workflow: dict[str, Any]) -> None:
    assert workflow["permissions"] == {
        "contents": "read",
        "pages": "write",
        "id-token": "write",
    }


def test_workflow_trigger_push_main_und_workflow_dispatch(workflow: dict[str, Any]) -> None:
    on = _on(workflow)
    assert on["push"]["branches"] == ["main"]
    assert "workflow_dispatch" in on


def test_workflow_hat_concurrency_pages(workflow: dict[str, Any]) -> None:
    assert workflow["concurrency"]["group"] == "pages"


def test_workflow_runner_ist_die_referenzklasse(workflow: dict[str, Any]) -> None:
    for name in ("bauen", "veroeffentlichen"):
        assert _job(workflow, name)["runs-on"] == "ubuntu-latest"


def test_workflow_reihenfolge_gate_vor_deploy(workflow: dict[str, Any]) -> None:
    bauen = _job(workflow, "bauen")
    runs = _runs(bauen)
    assert (
        _index(runs, "uv sync")
        < _index(runs, "uv run validate")
        < _index(runs, 'uv run pytest -m "not e2e"')
        < _index(runs, "export_bevoelkerung_npz.py")
        < _index(runs, "gate_baue_aquivalenz.py")
        < _index(runs, "baue_pages_site.py")
    )
    uses = [str(schritt.get("uses", "")) for schritt in bauen["steps"]]
    upload = next(index for index, use in enumerate(uses) if "upload-pages-artifact@v3" in use)
    assert _index(runs, "gate_baue_aquivalenz.py") < upload
    assert bauen["steps"][upload]["with"]["path"] == "_site"


def test_workflow_gate_nutzt_npz_und_vier_worker(workflow: dict[str, Any]) -> None:
    runs = "\n".join(_runs(_job(workflow, "bauen")))
    assert "gate_baue_aquivalenz.py" in runs
    assert "--npz artefakte/bevoelkerung_zh_2025.npz" in runs
    assert "--basis data --anzahl-worker 4" in runs


def test_workflow_veroeffentlichen_braucht_bauen_und_deployt(workflow: dict[str, Any]) -> None:
    veroeffentlichen = _job(workflow, "veroeffentlichen")
    assert veroeffentlichen["needs"] == "bauen"
    uses = [str(schritt.get("uses", "")) for schritt in veroeffentlichen["steps"]]
    assert any("actions/deploy-pages@v4" in use for use in uses)
    assert all(
        "deploy-pages" not in str(s.get("uses", "")) for s in _job(workflow, "bauen")["steps"]
    )


def test_workflow_ohne_secrets() -> None:
    assert "secrets." not in WORKFLOW.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    pfad = tmp_path_factory.mktemp("wheel") / "steuerschweiz-0.1.0-py3-none-any.whl"
    pfad.write_bytes(b"wheel-platzhalter")
    return pfad


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory, wheel: Path) -> dict[str, Any]:
    ziel = tmp_path_factory.mktemp("pages") / "_site"
    bau = baue_site(
        ziel,
        wheel=wheel,
        basis=FIXTURES,
        kanton="TK",
        jahr=2023,
        erzeugt_am=ERZEUGT,
    )
    return {"ziel": ziel, "bau": bau, "wheel": wheel}


def test_fork_transport_konstanten_stimmen_mit_loader_und_manifest() -> None:
    """Die Render-kritische Naht der Ganzkopie driftet nicht still.

    Drei Transport-Konstanten müssen zwischen ``web/pages/app.js``,
    ``pyodide-loader.js`` und ``manifest.json`` übereinstimmen; ein Rename auf
    nur einer Seite macht den Test rot. Kein Diff-Abgleich der Kopie.
    """

    app = (WURZEL / "web" / "pages" / "app.js").read_text(encoding="utf-8")
    browser = WURZEL / "src" / "steuerschweiz" / "web" / "static" / "browser"
    loader = (browser / "pyodide-loader.js").read_text(encoding="utf-8")
    manifest = json.loads((browser / "manifest.json").read_text(encoding="utf-8"))

    # 1) Manifest-Pfad: der Fork importiert den Loader aus ./browser/, der
    #    Loader lädt manifest.json relativ zu diesem Ordner.
    assert 'from "./browser/pyodide-loader.js"' in app
    assert "pyodide-loader.js" in BROWSER_DATEIEN
    assert 'new URL("manifest.json", this.basisUrl)' in loader
    assert "manifest.json" in BROWSER_DATEIEN

    # 2) Worker-Dateiname, den der Loader startet und der Site-Bau kopiert.
    assert 'new URL("pyodide-worker.js", this.basisUrl)' in loader
    assert "pyodide-worker.js" in BROWSER_DATEIEN

    # 3) Statuszeile: Fork-Fallback und Manifest-meta beginnen gleich.
    fallback = re.search(r'let metaText = "([^"]+)"', app)
    assert fallback is not None
    assert manifest["meta"].startswith(fallback.group(1))


def test_site_enthaelt_die_pflichtdateien(site: dict[str, Any]) -> None:
    dateien = set(site["bau"].dateien)
    erwartet = {
        "index.html",
        "app.js",
        "style.css",
        "ladebalken.css",
        ".nojekyll",
        "bevoelkerung.npz",
        "bevoelkerung.yaml",
        "browser/manifest.json",
        "browser/pyodide-loader.js",
        "browser/pyodide-worker.js",
        "browser/data.zip",
        f"browser/{site['wheel'].name}",
    }
    assert erwartet <= dateien


def test_site_hat_keine_berichtsseiten_oder_szenarien(site: dict[str, Any]) -> None:
    ziel: Path = site["ziel"]
    for name in ("bericht", "berichte", "szenarien", "ergebnisse"):
        assert not (ziel / name).exists()
    json_dateien = {pfad.relative_to(ziel).as_posix() for pfad in ziel.rglob("*.json")}
    assert json_dateien == {"browser/manifest.json"}


def test_site_pfade_bleiben_relativ(site: dict[str, Any]) -> None:
    ziel: Path = site["ziel"]
    index = (ziel / "index.html").read_text(encoding="utf-8")
    app = (ziel / "app.js").read_text(encoding="utf-8")
    assert 'href="style.css"' in index
    assert 'href="ladebalken.css"' in index
    assert 'src="app.js"' in index
    assert '"./browser/pyodide-loader.js"' in app
    for quelle in (index, app):
        assert '"/api' not in quelle
        assert "'/api" not in quelle
        assert '"/static' not in quelle
        assert "'/static" not in quelle
    assert (ziel / ".nojekyll").is_file()
    assert (ziel / ".nojekyll").stat().st_size == 0


def test_manifest_pfade_zeigen_auf_gebaute_dateien(site: dict[str, Any]) -> None:
    ziel: Path = site["ziel"]
    manifest = json.loads((ziel / "browser" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["paket"] == site["wheel"].name
    assert (ziel / "browser" / manifest["paket"]).is_file()
    assert manifest["daten_zip"] == "data.zip"
    assert (ziel / "browser" / manifest["daten_zip"]).is_file()
    with zipfile.ZipFile(ziel / "browser" / "data.zip") as archiv:
        assert manifest["bevoelkerung_npz"] in archiv.namelist()


def test_data_zip_enthaelt_npz_sidecar_und_datendateien(site: dict[str, Any]) -> None:
    with zipfile.ZipFile(site["ziel"] / "browser" / "data.zip") as archiv:
        namen = set(archiv.namelist())
    assert {"bevoelkerung.npz", "bevoelkerung.yaml"} <= namen
    assert "tk/2023/abzuege.yaml" in namen
    assert "tk/2023/verteilung_einkommen.csv" in namen


def test_sidecar_passt_zur_gegebenen_npz(site: dict[str, Any]) -> None:
    sidecar = lade_sidecar(site["ziel"] / "bevoelkerung.npz")
    assert sidecar.datei == "bevoelkerung.npz"
    assert sidecar.kanton == "TK"
    assert sidecar.referenzjahr == 2023


def test_bau_uebernimmt_ein_vorhandenes_npz(tmp_path: Path, site: dict[str, Any]) -> None:
    quelle: Path = site["ziel"] / "bevoelkerung.npz"
    ziel = tmp_path / "site"
    baue_site(
        ziel,
        wheel=site["wheel"],
        basis=FIXTURES,
        npz=quelle,
        kanton="TK",
        jahr=2023,
        erzeugt_am=ERZEUGT,
    )
    assert (ziel / "bevoelkerung.npz").read_bytes() == quelle.read_bytes()
    assert lade_sidecar(ziel / "bevoelkerung.npz").datei == "bevoelkerung.npz"
