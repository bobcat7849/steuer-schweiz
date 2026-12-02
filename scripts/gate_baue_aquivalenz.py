#!/usr/bin/env -S uv run python
"""Führt das CI-Äquivalenz-Gate Browser-Lauf = nativer Lauf aus (Ticket #11.6).

Die Fachlogik liegt in :mod:`steuerschweiz.browser.aquivalenz`; dieses Skript
ist nur der CLI-Einstieg für den Pages-Workflow (Ticket #11.7). Es lädt einen
Lauf (NPZ-Cache oder frisch erzeugt), rechnet den dokumentierten Szenario-Satz
einmal nativ und einmal über den Worker/Merge-Pfad und liefert Exit-Code 1,
sobald ein Berichtswert über CHF 0.01 abweicht, die Browser-Ausgabe fehlt oder
der Baseline-Hash nicht gleich ist. Es gibt keinen Netzzugriff (NFR-009).

Aufruf::

    uv run python scripts/gate_baue_aquivalenz.py --kanton ZH --jahr 2025 \
        --npz artefakte/bevoelkerung_zh_2025.npz
    uv run python scripts/gate_baue_aquivalenz.py --kanton TK --jahr 2023 \
        --basis tests/fixtures --haushalte 80 --seed 23

Die Laufzeit wird nur ausgewiesen (Mess-Orakel §9.1); NFR-013 ist gelöscht und
wird nicht geprüft.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from time import perf_counter

from steuerschweiz.aggregation import Lauf, fuehre_aus, lade_aus_npz
from steuerschweiz.browser.aquivalenz import GateErgebnis, pruefe_gate


def _argumente(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="gate_baue_aquivalenz",
        description="CI-Gate: Browser-Merge und nativer Lauf müssen äquivalent sein.",
    )
    parser.add_argument("--kanton", help="Kantonskürzel, z. B. ZH")
    parser.add_argument("--jahr", type=int, help="Referenzjahr, z. B. 2025")
    parser.add_argument(
        "--npz",
        type=Path,
        help="Bevölkerungs-NPZ (OD-08); ohne Angabe wird die Bevölkerung neu erzeugt",
    )
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien (Vorgabe: data)")
    parser.add_argument("--haushalte", type=int, help="Testgrösse bei neuer Erzeugung")
    parser.add_argument("--seed", type=int, help="Startwert bei neuer Erzeugung")
    parser.add_argument(
        "--anzahl-worker",
        type=int,
        default=4,
        help="Segmente/Worker des Browser-Pfads (Vorgabe: 4, Referenzklasse NFR-003)",
    )
    return parser.parse_args(argv)


def _lade_lauf(argumente: argparse.Namespace) -> Lauf:
    basis = Path(argumente.basis)
    if argumente.npz is not None:
        return lade_aus_npz(argumente.npz, basis=basis)
    if argumente.kanton is None or argumente.jahr is None:
        raise ValueError("Ohne --npz sind --kanton und --jahr Pflicht")
    return fuehre_aus(
        argumente.kanton.upper(),
        argumente.jahr,
        basis=basis,
        haushalte=argumente.haushalte,
        seed=argumente.seed,
    )


def _berichte(ergebnis: GateErgebnis) -> None:
    print(f"Szenarien: {len(ergebnis.szenarien)}")
    for szenario in ergebnis.szenarien:
        if not szenario.abweichungen:
            print(f"  OK  {szenario.fall.name}")
            continue
        print(f"  ROT {szenario.fall.name}")
        for abweichung in szenario.abweichungen:
            print(
                f"      {abweichung.art}: {abweichung.pfad} "
                f"nativ={abweichung.nativ} browser={abweichung.browser} "
                f"delta={abweichung.delta}"
            )


def main(argv: list[str] | None = None) -> int:
    argumente = _argumente(argv)
    start = perf_counter()
    try:
        lauf = _lade_lauf(argumente)
        ergebnis = pruefe_gate(lauf, anzahl_worker=argumente.anzahl_worker)
    except ValueError as ausnahme:
        print(f"FEHLER: {ausnahme}", file=sys.stderr)
        return 2

    _berichte(ergebnis)
    hash_status = "gleich" if ergebnis.hash_gleich else "ABWEICHUNG"
    print(f"Baseline-Hash: nativ {ergebnis.baseline_hash_nativ or '—'}")
    print(f"Baseline-Hash: browser {ergebnis.baseline_hash_browser or '—'} ({hash_status})")
    print(f"Gate-Laufzeit: {ergebnis.dauer_sekunden:.2f} s (dokumentiert, keine Assertion)")
    print(f"Gesamt: {perf_counter() - start:.2f} s")

    if ergebnis.bestanden:
        print("GATE GRÜN: Browser-Merge und nativer Lauf sind äquivalent.")
        return 0
    print("GATE ROT: Browser-Merge und nativer Lauf weichen ab.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
