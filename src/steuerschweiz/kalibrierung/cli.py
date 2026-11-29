"""CLI ``uv run kalibriere`` — Faktor-Iteration und Anker-Endzustand (FR-016).

Führt die Hebel-Iteration in 1-%-Schritten auf der vollen Bevölkerung aus,
schreibt das Ergebnis nach ``data/<kanton>/<jahr>/kalibrierung.yaml`` und
berichtet Faktoren, Protokollumfang und den Endzustand der Anker-Tafel.
Exit-Code: ``0`` = Kalibrierung geschrieben, ``1`` = Daten-/Lauf-Fehler,
``2`` = Argumentfehler.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from steuerschweiz.bevoelkerung import BevoelkerungFehler
from steuerschweiz.daten import (
    Datenfehler,
    kalibrierung_pfad,
    lade_projekt,
    schreibe_kalibrierung,
)
from steuerschweiz.kalibrierung.verfahren import Kalibrierlauf, kalibriere


def _argumente(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="kalibriere",
        description=(
            "Kalibriert die Modell-Inputs in 1-%-Schritten gegen die Anker-Tafel "
            "und schreibt kalibrierung.yaml."
        ),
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


def _chf(wert: float) -> str:
    return f"{round(wert / 1000.0) * 1000:,.0f}".replace(",", "'")


def _prozent(wert: float | None) -> str:
    return "—" if wert is None else f"{wert * 100:+.2f} %"


def _bericht(lauf: Kalibrierlauf, pfad: Path) -> None:
    kalibrierung = lauf.kalibrierung
    print(f"Kalibrierung: Kanton {kalibrierung.kanton}, Referenzjahr {kalibrierung.referenzjahr}")
    print("Hebel (1-%-Schritte, nur Modell-Inputs):")
    for hebel in kalibrierung.hebel:
        print(
            f"  {hebel.id:<24} Start {hebel.start:.2f}  Wert {hebel.wert:.4f}  "
            f"{hebel.schritte} Schritte  Ziel {', '.join(hebel.anker)}  ({hebel.quelle})"
        )
    print(f"Protokoll: {len(kalibrierung.protokoll)} ausgewertete Stufen.")
    print()
    print("Anker-Tafel (Endzustand; Toleranz je Anker ±5 %, NFR-012):")
    print(f"  {'Anker':<22} {'Modell CHF':>16} {'Anker CHF':>16} {'Abweichung':>10} Status")
    for abgleich in lauf.messung.abgleich:
        anker = abgleich.anker
        modell = "—" if abgleich.modellwert is None else _chf(abgleich.modellwert)
        ziel = "—" if anker.wert_chf is None else _chf(anker.wert_chf)
        print(
            f"  {anker.id:<22} {modell:>16} {ziel:>16} "
            f"{_prozent(abgleich.abweichung):>10} {abgleich.status}"
        )
    hinweise = [eintrag for eintrag in kalibrierung.befund if eintrag.bemerkung]
    if hinweise:
        print()
        print("Befunde:")
        for eintrag in hinweise:
            print(f"  {eintrag.anker}: {eintrag.bemerkung}")
    print()
    print(f"Dauer: {lauf.dauer_sekunden} s; Faktoren geschrieben nach {pfad.as_posix()}.")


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
        lauf = kalibriere(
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

    pfad = kalibrierung_pfad(kanton, jahr, basis)
    schreibe_kalibrierung(pfad, lauf.kalibrierung)
    _bericht(lauf, pfad)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
