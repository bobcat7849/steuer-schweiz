"""Bau der GitHub-Pages-Site aus Fork, Browser-Layer und Bevölkerungs-NPZ (Ticket #11.7).

Der Bau ist die einzige Stelle, die die Dateiliste der Site kennt: den
Fork-Inhalt aus ``web/pages/``, ``style.css`` und den Browser-Layer aus
``src/steuerschweiz/web/static/``, das Bevölkerungs-NPZ samt Sidecar, den Wheel
und ``data.zip``. Alle Pfade in der Site bleiben relativ, ``.nojekyll`` liegt
im Site-Root. Das CLI ``scripts/baue_pages_site.py`` baut nur das Wheel und
ruft :func:`baue_site`; der E2E-Test ``tests/e2e/test_uc_pages_fork.py`` bildet
denselben Pfadbauplan ab (inkl. Ladebalken-Fixture aus ``web/pages/``).

Der Loader (``web/static/browser/pyodide-loader.js``) erwartet
``browser/manifest.json``, das Wheel als ``browser/<paket>`` und
``browser/data.zip``; aus dem Zip extrahiert er ``bevoelkerung.npz`` und die
Datendateien nach ``/data``. Die Site enthält deshalb bewusst nur die
Live-App: keine Berichtsseiten und keine kuratierten Szenario-JSONs
(gh-pages-vorschlag.md §4.1, §9.6). Der Fork-README ist Doku, kein
Site-Inhalt, und wird nicht kopiert.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

from steuerschweiz.aggregation import datenstand_hash, kalibrierungsstand
from steuerschweiz.aggregation.lauf import lade_datenstand
from steuerschweiz.bevoelkerung import erzeuge, exportiere, lade_sidecar
from steuerschweiz.daten import lade_projekt

from .manifest import lade_manifest

WURZEL = Path(__file__).resolve().parents[3]
"""Repo-Wurzel; relative Pfade werden dagegen aufgelöst."""

FORK = Path("web") / "pages"
STATIC = Path("src") / "steuerschweiz" / "web" / "static"
BROWSER = STATIC / "browser"

FORK_DATEIEN: tuple[str, ...] = ("index.html", "app.js", "ladebalken.css", ".nojekyll")
"""Nur die Live-App; ``README.md`` bleibt Fork-Doku."""

BROWSER_DATEIEN: tuple[str, ...] = ("pyodide-loader.js", "pyodide-worker.js", "manifest.json")

NPZ_NAME = "bevoelkerung.npz"
SIDECAR_NAME = "bevoelkerung.yaml"
DATEN_ZIP = "data.zip"


@dataclass(frozen=True)
class SiteBau:
    """Ergebnis eines Baus mit Inventar (relative Pfade im Site-Root)."""

    ziel: Path
    kanton: str
    referenzjahr: int
    dateien: tuple[str, ...]


def _pfad(pfad: Path | str, wurzel: Path) -> Path:
    ziel = Path(pfad)
    return ziel if ziel.is_absolute() else wurzel / ziel


def _ort(
    basis: Path,
    npz: Path | None,
    kanton: str | None,
    jahr: int | None,
) -> tuple[str, int]:
    if (kanton is None) != (jahr is None):
        raise ValueError("Kanton und Jahr nur gemeinsam angeben")
    if kanton is not None and jahr is not None:
        return kanton.upper(), jahr
    if npz is not None and npz.is_file():
        sidecar = lade_sidecar(npz)
        return sidecar.kanton, sidecar.referenzjahr
    projekt = lade_projekt(basis / "projekt.yaml")
    return projekt.kanton, projekt.referenzjahr


def _leere(ziel: Path, wurzel: Path) -> None:
    if ziel.exists():
        if ziel.resolve() == wurzel.resolve() or ziel.resolve() == Path(ziel.anchor):
            raise ValueError(f"Ziel {ziel} darf nicht geleert werden")
        shutil.rmtree(ziel)
    ziel.mkdir(parents=True)


def _schreibe_npz(
    ziel: Path,
    quelle: Path | None,
    *,
    basis: Path,
    kanton: str,
    jahr: int,
    erzeugt_am: datetime | None,
) -> None:
    """Übernimmt ein vorhandenes NPZ oder erzeugt es über die #13-Funktion."""

    if quelle is not None and quelle.is_file():
        shutil.copy2(quelle, ziel / NPZ_NAME)
        sidecar = lade_sidecar(quelle).model_copy(update={"datei": NPZ_NAME})
        (ziel / SIDECAR_NAME).write_text(
            yaml.safe_dump(sidecar.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        return
    datenstand, generator_daten, kalibrierung = lade_datenstand(kanton, jahr, basis=basis)
    bevoelkerung = erzeuge(generator_daten)
    exportiere(
        bevoelkerung,
        ziel / NPZ_NAME,
        datenstand_hash=datenstand_hash(datenstand, kalibrierung),
        kalibrierungsstand=kalibrierungsstand(kalibrierung),
        erzeugt_am=erzeugt_am,
    )


def _schreibe_daten_zip(ziel: Path, basis: Path, kanton: str, jahr: int) -> None:
    daten = basis / kanton.lower() / str(jahr)
    if not daten.is_dir():
        raise FileNotFoundError(f"Datendateien fehlen: {daten}")
    with zipfile.ZipFile(
        ziel / "browser" / DATEN_ZIP, "w", compression=zipfile.ZIP_DEFLATED
    ) as archiv:
        for pfad in sorted(daten.rglob("*")):
            if pfad.is_file():
                relativ = pfad.relative_to(daten).as_posix()
                archiv.write(pfad, f"{kanton.lower()}/{jahr}/{relativ}")
        archiv.write(ziel / NPZ_NAME, NPZ_NAME, compress_type=zipfile.ZIP_STORED)
        archiv.write(ziel / SIDECAR_NAME, SIDECAR_NAME, compress_type=zipfile.ZIP_STORED)


def _schreibe_manifest(ziel: Path, vorlage: Path, wheel_name: str) -> None:
    quelle = json.loads(vorlage.read_text(encoding="utf-8"))
    quelle["paket"] = wheel_name
    quelle["daten_zip"] = DATEN_ZIP
    quelle["bevoelkerung_npz"] = NPZ_NAME
    (ziel / "browser" / "manifest.json").write_text(
        json.dumps(quelle, indent=2) + "\n", encoding="utf-8"
    )
    lade_manifest(ziel / "browser" / "manifest.json")


def baue_site(
    ziel: Path | str,
    *,
    wheel: Path | str,
    wurzel: Path | str = WURZEL,
    basis: Path | str = Path("data"),
    npz: Path | str | None = None,
    kanton: str | None = None,
    jahr: int | None = None,
    erzeugt_am: datetime | None = None,
) -> SiteBau:
    """Baut die Site in ``ziel`` und liefert das Inventar.

    ``npz`` ist ein bereits erzeugtes Bevölkerungs-NPZ (dann wird es
    übernommen); fehlt es, erzeugt der Bau es über
    :func:`~steuerschweiz.bevoelkerung.exportiere`. Kanton und Jahr kommen aus
    den Argumenten, dem Sidecar oder ``data/projekt.yaml``.
    """

    wurzel = Path(wurzel)
    ziel = _pfad(ziel, wurzel)
    basis = _pfad(basis, wurzel)
    wheel = _pfad(wheel, wurzel)
    quelle = _pfad(npz, wurzel) if npz is not None else None
    if not wheel.is_file():
        raise FileNotFoundError(f"Wheel fehlt: {wheel}")
    if quelle is not None and quelle.resolve().is_relative_to(ziel.resolve()):
        raise ValueError(f"NPZ-Quelle {quelle} liegt im Site-Ziel {ziel}")

    kanton, jahr = _ort(basis, quelle, kanton, jahr)
    _leere(ziel, wurzel)
    (ziel / "browser").mkdir()

    for name in FORK_DATEIEN:
        shutil.copy2(_pfad(FORK, wurzel) / name, ziel / name)
    shutil.copy2(_pfad(STATIC, wurzel) / "style.css", ziel / "style.css")
    browser = _pfad(BROWSER, wurzel)
    for name in BROWSER_DATEIEN:
        shutil.copy2(browser / name, ziel / "browser" / name)
    shutil.copy2(wheel, ziel / "browser" / wheel.name)

    _schreibe_npz(
        ziel,
        quelle,
        basis=basis,
        kanton=kanton,
        jahr=jahr,
        erzeugt_am=erzeugt_am,
    )
    _schreibe_daten_zip(ziel, basis, kanton, jahr)
    _schreibe_manifest(ziel, browser / "manifest.json", wheel.name)

    dateien = tuple(
        sorted(pfad.relative_to(ziel).as_posix() for pfad in ziel.rglob("*") if pfad.is_file())
    )
    return SiteBau(ziel=ziel, kanton=kanton, referenzjahr=jahr, dateien=dateien)


__all__ = [
    "BROWSER",
    "DATEN_ZIP",
    "FORK",
    "NPZ_NAME",
    "SIDECAR_NAME",
    "WURZEL",
    "SiteBau",
    "baue_site",
]
