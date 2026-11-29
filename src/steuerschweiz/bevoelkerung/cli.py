"""CLI ``uv run bevoelkerung --bericht`` (FR-013, FR-032).

Erzeugt die synthetische Bevölkerung eines Kantons aus den Datendateien und
gibt den Soll/Ist-Bericht aus. Der Exit-Code ist 1, wenn der Lauf wegen einer
Toleranzüberschreitung als «nicht validiert» gilt (FR-013(a)).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from ..daten import Datenfehler, lade_projekt
from .bericht import erzeuge_bericht
from .daten import BevoelkerungFehler, lade_generator_daten
from .generator import erzeuge


def _argumente(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="bevoelkerung",
        description="Erzeugt die synthetische Bevölkerung und prüft sie gegen die Soll-Werte.",
    )
    parser.add_argument("--kanton", help="Kantonskürzel, z. B. ZH (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien (Vorgabe: data)")
    parser.add_argument("--haushalte", type=int, help="Testgrösse; überschreibt die Datendatei")
    parser.add_argument("--seed", type=int, help="Startwert; überschreibt die Datendatei")
    parser.add_argument(
        "--bericht", action="store_true", help="Soll/Ist-Bericht je Merkmal ausgeben"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    argumente = _argumente(argv)
    basis = Path(argumente.basis)

    if (argumente.kanton is None) != (argumente.jahr is None):
        print("FEHLER: --kanton und --jahr nur gemeinsam angeben", file=sys.stderr)
        return 2
    if argumente.kanton is None:
        try:
            projekt = lade_projekt(basis / "projekt.yaml")
        except Datenfehler as ausnahme:
            for fehler in ausnahme.fehler:
                print(f"FEHLER {fehler}", file=sys.stderr)
            print("Abbruch: Projektkonfiguration fehlt oder ist ungültig.", file=sys.stderr)
            return 1
        kanton = projekt.kanton
        jahr = projekt.referenzjahr
    else:
        kanton = argumente.kanton.upper()
        jahr = argumente.jahr

    try:
        daten = lade_generator_daten(kanton=kanton, referenzjahr=jahr, basis=basis)
    except BevoelkerungFehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        print("Abbruch: Generator-Daten fehlen oder sind ungültig.", file=sys.stderr)
        return 1

    bevoelkerung = erzeuge(daten, haushalte=argumente.haushalte, seed=argumente.seed)
    bericht = erzeuge_bericht(daten, bevoelkerung)

    if argumente.bericht:
        print(bericht.als_text())
    else:
        print(
            f"Bevölkerung: Kanton {bevoelkerung.kanton}, "
            f"Referenzjahr {bevoelkerung.referenzjahr}: "
            f"{len(bevoelkerung.haushalte.typ)} Haushalte, "
            f"{len(bevoelkerung.personen.alter)} Personen, "
            f"{len(bericht.zeilen)} Merkmale, "
            f"Status {'validiert' if bericht.validiert else 'nicht validiert'}."
        )
    return 0 if bericht.validiert else 1


if __name__ == "__main__":
    raise SystemExit(main())
