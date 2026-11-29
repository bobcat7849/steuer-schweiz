"""CLI ``uv run simuliere`` / ``uv run steuerschweiz lauf`` (FR-014–FR-016, FR-032).

Führt den vollen Baseline-Lauf über die echte Bevölkerung aus und gibt den
Bericht mit Totale, Hochrechnung und Anker-Tafel aus. Exit-Code:
``0`` = Lauf vollständig (Toleranzstatus siehe Tafel), ``1`` = Daten- oder
Lauf-Fehler, ``2`` = Argumentfehler.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .aggregation import fuehre_aus
from .bevoelkerung import BevoelkerungFehler
from .daten import Datenfehler, lade_projekt
from .kalibrierung import AnkerFehler


def _argumente(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="simuliere",
        description=(
            "Voller Baseline-Lauf: Bevölkerung erzeugen, Baseline rechnen, "
            "auf die Gesamtbevölkerung hochrechnen und die Anker-Tafel ausweisen."
        ),
    )
    parser.add_argument(
        "befehl",
        nargs="?",
        choices=["lauf"],
        help="Optionaler Unterbefehl für den Aufruf über 'steuerschweiz lauf'",
    )
    parser.add_argument("--kanton", help="Kantonskürzel, z. B. ZH (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien (Vorgabe: data)")
    parser.add_argument("--haushalte", type=int, help="Testgrösse; überschreibt die Datendatei")
    parser.add_argument("--seed", type=int, help="Startwert; überschreibt die Datendatei")
    argumente = parser.parse_args(argv)
    if argumente.seed is not None and argumente.seed < 0:
        parser.error("--seed darf nicht negativ sein")
    if argumente.haushalte is not None and argumente.haushalte <= 0:
        parser.error("--haushalte muss grösser als null sein")
    return argumente


def main(argv: Sequence[str] | None = None) -> int:
    argumente = _argumente(argv)
    basis = Path(argumente.basis)

    if argumente.kanton is None or argumente.jahr is None:
        try:
            projekt = lade_projekt(basis / "projekt.yaml")
        except Datenfehler as ausnahme:
            for fehler in ausnahme.fehler:
                print(f"FEHLER {fehler}", file=sys.stderr)
            print("Abbruch: Projektkonfiguration fehlt oder ist ungültig.", file=sys.stderr)
            return 1
        kanton = argumente.kanton.upper() if argumente.kanton is not None else projekt.kanton
        jahr = argumente.jahr if argumente.jahr is not None else projekt.referenzjahr
    else:
        kanton = argumente.kanton.upper()
        jahr = argumente.jahr

    try:
        lauf = fuehre_aus(
            kanton,
            jahr,
            basis=basis,
            haushalte=argumente.haushalte,
            seed=argumente.seed,
        )
    except Datenfehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        print("Abbruch: Datenstand oder Anker-Tafel fehlt oder ist ungültig.", file=sys.stderr)
        return 1
    except BevoelkerungFehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        print("Abbruch: Generator-Daten fehlen oder sind ungültig.", file=sys.stderr)
        return 1
    except AnkerFehler as ausnahme:
        print(f"FEHLER: {ausnahme}", file=sys.stderr)
        print("Abbruch: Anker-Tafel passt nicht zur Engine.", file=sys.stderr)
        return 1

    print(lauf.als_text())
    belegt = [abgleich for abgleich in lauf.abgleich if abgleich.anker.status == "belegt"]
    ausserhalb = sum(abgleich.ausserhalb for abgleich in belegt)
    print(
        f"{ausserhalb} von {len(belegt)} Ankern ausserhalb der Toleranz "
        "(NFR-012; Toleranzstatus siehe Tafel)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
