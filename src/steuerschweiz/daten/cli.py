"""CLI ``uv run validate`` — prüft Datendateien und Generatorparameter (FR-025–FR-030)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .lader import Datenfehler, lade_anker, lade_daten, lade_projekt


def _argumente(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="validate",
        description="Prüft die Datendateien gegen die Schemas und bricht bei Fehlern ab.",
    )
    parser.add_argument("--kanton", help="Kantonskürzel, z. B. ZH (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument(
        "--basis",
        default="data",
        help="Wurzel der Datendateien (Vorgabe: data)",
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
        stand = lade_daten(kanton=kanton, referenzjahr=jahr, basis=basis)
    except Datenfehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        print(
            f"Abbruch: {len(ausnahme.fehler)} Fehler, kein Datenstand erzeugt.",
            file=sys.stderr,
        )
        return 1

    print(f"Datenstand gültig: Kanton {stand.kanton}, Referenzjahr {stand.referenzjahr}.")
    for quelle in stand.quellen:
        print(f"  {quelle.datei}: {quelle.quelle} (Stand {quelle.stand.isoformat()})")
        if quelle.status != "verbindlich":
            print(f"  WARNUNG {quelle.datei}: Status {quelle.status}")

    # Die Anker-Tafel ist eine eigene Eingabedatei der Kalibrierung (FR-016);
    # ``validate`` prüft sie mit demselben Lader wie der volle Lauf.
    try:
        anker = lade_anker(kanton=kanton, referenzjahr=jahr, basis=basis)
    except Datenfehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        print("Abbruch: Anker-Tafel fehlt oder ist ungültig.", file=sys.stderr)
        return 1

    print(f"Anker-Tafel gültig: {len(anker.zeilen)} Anker.")

    # ``validate`` ist der Kompositionspunkt: es prüft auch die
    # Generatorparameter (bevoelkerung.yaml), damit ein Lauf nicht erst im
    # Generator an einer fehlerhaften Datei scheitert (FR-025–FR-030).
    from steuerschweiz.bevoelkerung.daten import BevoelkerungFehler, lade_generator_daten

    try:
        generator = lade_generator_daten(kanton=kanton, referenzjahr=jahr, basis=basis)
    except BevoelkerungFehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        print("Abbruch: Generator-Daten fehlen oder sind ungültig.", file=sys.stderr)
        return 1

    print(
        f"Generatorparameter gültig: bevoelkerung.yaml "
        f"(Status {generator.konfiguration.status}, "
        f"Gemeindequelle {generator.gemeinde_quelle})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
