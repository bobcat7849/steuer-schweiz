#!/usr/bin/env -S uv run python
"""Baut die GitHub-Pages-Site (Ticket #11.7) — CLI-Einstieg, keine Fachlogik.

Orchestriert nur: aktuelles ``steuerschweiz``-Wheel mit ``uv build`` erzeugen,
dann :func:`~steuerschweiz.browser.pages_site.baue_site` aufrufen. Dateiliste,
Bevölkerungs-NPZ, ``data.zip`` und Manifest liegen in
:mod:`steuerschweiz.browser.pages_site`.

Aufruf::

    uv run python scripts/baue_pages_site.py --ziel _site \
        --npz artefakte/bevoelkerung_zh_2025.npz

Ohne ``--npz`` erzeugt der Bau das Bevölkerungs-NPZ selbst; ``--wheel``
verwendet ein vorhandenes Wheel statt ``uv build``.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter

from steuerschweiz.browser.pages_site import WURZEL, SiteBau, baue_site
from steuerschweiz.daten import Datenfehler


def _argumente(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="baue_pages_site",
        description="Baut die Pages-Site aus Fork, Browser-Layer, NPZ und Wheel.",
    )
    parser.add_argument("--ziel", type=Path, default=Path("_site"), help="Site-Zielordner")
    parser.add_argument("--basis", type=Path, default=Path("data"), help="Wurzel der Datendateien")
    parser.add_argument("--npz", type=Path, help="Vorhandenes Bevölkerungs-NPZ übernehmen")
    parser.add_argument("--wheel", type=Path, help="Vorhandenes Wheel statt uv build")
    parser.add_argument("--kanton", help="Kantonskürzel bei eigener NPZ-Erzeugung")
    parser.add_argument("--jahr", type=int, help="Referenzjahr bei eigener NPZ-Erzeugung")
    return parser.parse_args(argv)


def _wheel(wurzel: Path, vorgabe: Path | None, ordner: Path) -> Path:
    if vorgabe is not None:
        return vorgabe if vorgabe.is_absolute() else wurzel / vorgabe
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(ordner)],
        cwd=wurzel,
        check=True,
    )
    gebaut = sorted(ordner.glob("steuerschweiz-*.whl"))
    if not gebaut:
        raise FileNotFoundError(f"uv build lieferte kein Wheel in {ordner}")
    return gebaut[-1]


def _bericht(bau: SiteBau) -> None:
    print(f"Site: {bau.ziel} (Kanton {bau.kanton}, {bau.referenzjahr})")
    print(f"Dateien: {len(bau.dateien)}")
    for name in bau.dateien:
        print(f"  {name}")


def main(argv: list[str] | None = None) -> int:
    argumente = _argumente(argv)
    start = perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="steuerschweiz-wheel-") as temporaer:
            wheel = _wheel(WURZEL, argumente.wheel, Path(temporaer))
            bau = baue_site(
                argumente.ziel,
                wurzel=WURZEL,
                basis=argumente.basis,
                npz=argumente.npz,
                wheel=wheel,
                kanton=argumente.kanton,
                jahr=argumente.jahr,
            )
    except (Datenfehler, FileNotFoundError, ValueError) as ausnahme:
        print(f"FEHLER: {ausnahme}", file=sys.stderr)
        return 1

    _bericht(bau)
    print(f"Dauer: {perf_counter() - start:.2f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
