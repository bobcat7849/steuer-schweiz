#!/usr/bin/env -S uv run python
"""Exportiert die erzeugte Bevölkerung als NPZ plus Sidecar (Ticket #11.2).

Der Export geht denselben Weg wie der Start (Daten laden, Kalibrierung
anwenden, ``erzeuge`` mit Seed), schreibt aber nur die Arrays, die
:func:`~steuerschweiz.aggregation.szenario.vergleiche` braucht. Der Cache
ersetzt beim Laden die Erzeugung (OD-08, gh-pages-vorschlag.md §9.1); die
Fachlogik liegt in :mod:`steuerschweiz.bevoelkerung.npz_export`, dieses Skript
ist nur der CLI-Einstieg.

Aufruf::

    uv run python scripts/export_bevoelkerung_npz.py --kanton ZH --jahr 2025
    uv run python scripts/export_bevoelkerung_npz.py --haushalte 40 --seed 7

Ohne ``--kanton``/``--jahr`` gelten die Werte aus ``data/projekt.yaml``. Die
Ausgabe ist offline erzeugbar (NFR-009) und schreibt nur nach ``--ziel`` bzw.
``--sidecar``.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

from steuerschweiz.aggregation.szenario import datenstand_hash, kalibrierungsstand
from steuerschweiz.bevoelkerung import (
    BevoelkerungFehler,
    erzeuge,
    exportiere,
    lade_generator_daten,
)
from steuerschweiz.bevoelkerung.npz_export import NpzFehler
from steuerschweiz.daten import (
    Datenfehler,
    lade_daten,
    lade_kalibrierung,
    lade_projekt,
)
from steuerschweiz.kalibrierung import wende_an


def _mb(bytes: int) -> str:
    return f"{bytes / 1_000_000:.1f} MB"


def _argumente(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="export_bevoelkerung_npz",
        description="Erzeugt die Bevölkerung und schreibt sie als NPZ plus Sidecar.",
    )
    parser.add_argument("--kanton", help="Kantonskürzel, z. B. ZH (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien (Vorgabe: data)")
    parser.add_argument("--haushalte", type=int, help="Testgrösse; überschreibt die Datendatei")
    parser.add_argument("--seed", type=int, help="Startwert; überschreibt die Datendatei")
    parser.add_argument(
        "--ziel",
        type=Path,
        help="NPZ-Ziel (Vorgabe: artefakte/bevoelkerung_<kanton>_<jahr>.npz)",
    )
    parser.add_argument(
        "--sidecar",
        type=Path,
        help="Sidecar-Ziel (Vorgabe: gleicher Stamm wie --ziel mit .yaml)",
    )
    return parser.parse_args(argv)


def _ort(kanton: str | None, jahr: int | None, basis: Path) -> tuple[str | None, int | None]:
    if kanton is not None:
        return kanton.upper(), jahr
    try:
        projekt = lade_projekt(basis / "projekt.yaml")
    except Datenfehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        return None, None
    return projekt.kanton, projekt.referenzjahr


def main(argv: list[str] | None = None) -> int:
    argumente = _argumente(argv)
    if (argumente.kanton is None) != (argumente.jahr is None):
        print("FEHLER: --kanton und --jahr nur gemeinsam angeben", file=sys.stderr)
        return 2
    basis = Path(argumente.basis)
    kanton, jahr = _ort(argumente.kanton, argumente.jahr, basis)
    if kanton is None or jahr is None:
        print("Abbruch: Kanton und Jahr fehlen oder sind ungültig.", file=sys.stderr)
        return 1

    start = perf_counter()
    try:
        datenstand = lade_daten(kanton=kanton, referenzjahr=jahr, basis=basis)
        generator_daten = lade_generator_daten(kanton=kanton, referenzjahr=jahr, basis=basis)
        kalibrierung = lade_kalibrierung(kanton, jahr, basis=basis, pflicht=False)
        if kalibrierung is not None:
            datenstand, generator_daten = wende_an(kalibrierung, datenstand, generator_daten)
        bevoelkerung = erzeuge(generator_daten, haushalte=argumente.haushalte, seed=argumente.seed)
        ziel = argumente.ziel or (Path("artefakte") / f"bevoelkerung_{kanton.lower()}_{jahr}.npz")
        ergebnis = exportiere(
            bevoelkerung,
            ziel,
            datenstand_hash=datenstand_hash(datenstand, kalibrierung),
            kalibrierungsstand=kalibrierungsstand(kalibrierung),
            sidecar_pfad=argumente.sidecar,
            erzeugt_am=datetime.now().astimezone(),
        )
    except (Datenfehler, BevoelkerungFehler, NpzFehler) as ausnahme:
        print(f"FEHLER: {ausnahme}", file=sys.stderr)
        print("Abbruch: Export fehlgeschlagen.", file=sys.stderr)
        return 1
    except ValueError as ausnahme:
        print(f"FEHLER: {ausnahme}", file=sys.stderr)
        return 2

    neben = argumente.sidecar or ziel.with_suffix(".yaml")
    print(
        f"Bevölkerung: Kanton {kanton}, {jahr}: {len(bevoelkerung.haushalte.typ)} Haushalte, "
        f"{len(bevoelkerung.personen.alter)} Personen, "
        f"Seed {bevoelkerung.seed}, Kalibrierung: {ergebnis.sidecar.kalibrierungsstand}"
    )
    print(f"NPZ: {ziel} — {_mb(ergebnis.datei_bytes)} komprimiert, {_mb(ergebnis.roh_bytes)} roh")
    print(f"SHA-256: {ergebnis.sidecar.sha256}")
    print(f"Sidecar: {neben}")
    print(f"Dauer: {perf_counter() - start:.2f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
