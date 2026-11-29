#!/usr/bin/env -S uv run python
"""Holt die ESTV-Grunddaten und schreibt die kuratierten Dateien nach data/.

Einmaliger, netzgebundener Datenvorbereitungsschritt (OD-02); der Rechenlauf
selbst bleibt offline (NFR-009). Die Rohantworten werden nicht abgelegt oder
weiterveröffentlicht (C-009).

Aufruf::

    uv run python scripts/estv_import.py --jahr 2025 --stand 2026-11-29

Die Endpunkte sind die des ESTV-Steuerrechners (Grunddaten abrufen):
``API_exportManyTaxScales`` (Kanton- und Bundestarife),
``API_exportManySimpleRates``, ``API_exportManyDeductions``.

Alle Exporte werden zuerst geholt und geprüft; geschrieben wird in einen
Staging-Ordner und erst danach atomar an den Platz verschoben. Ein Abbruch
hinterlässt keinen Teilzustand.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import urllib.request
from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel

from steuerschweiz.daten.estv import (
    abzuege_aus_estv,
    steuerfuesse_aus_estv,
    tarife_aus_estv,
)

BASIS_URL = (
    "https://swisstaxcalculator.estv.admin.ch/delegate/ost-integration/v1/"
    "lg-proxy/operation/c3b67379_ESTV"
)

# TaxGroupID der ESTV-Exporte: Kantone alphabetisch (AG=1 … ZH=26).
KANTON_GRUPPEN = {"ZH": 26}


def hole(endpunkt: str, jahr: int, gruppe: int) -> dict[str, object]:
    koerper = json.dumps({"TaxYear": jahr, "TaxGroupID": gruppe}).encode("utf-8")
    anfrage = urllib.request.Request(
        f"{BASIS_URL}/{endpunkt}",
        data=koerper,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(anfrage, timeout=120) as antwort:
        return json.load(antwort)


def schreibe(pfad: Path, modell: BaseModel) -> None:
    inhalt = modell.model_dump(mode="json")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(
        yaml.safe_dump(inhalt, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"geschrieben: {pfad}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jahr", type=int, required=True, help="ESTV-Steuerjahr, z. B. 2025")
    parser.add_argument("--kanton", default="ZH", help="Kantonskürzel (Vorgabe: ZH)")
    parser.add_argument("--ziel", type=Path, help="Zielordner (Vorgabe: data/<kanton>/<jahr>)")
    parser.add_argument(
        "--stand",
        type=date.fromisoformat,
        required=True,
        help="Stand der Daten als ISO-Datum, z. B. 2026-11-29",
    )
    argumente = parser.parse_args()

    kanton = argumente.kanton.upper()
    if kanton not in KANTON_GRUPPEN:
        parser.error(f"Kanton {kanton} ist im Import noch nicht hinterlegt")
    gruppe = KANTON_GRUPPEN[kanton]
    ziel = argumente.ziel or Path("data") / kanton.lower() / str(argumente.jahr)
    stand = argumente.stand

    # Erst holen und umwandeln: ein Fehler schreibt noch keine Datei.
    modelle: dict[str, BaseModel] = {
        "tarife.yaml": tarife_aus_estv(
            hole("API_exportManyTaxScales", argumente.jahr, gruppe),
            kanton,
            argumente.jahr,
            stand,
        ),
        "steuerfuesse.yaml": steuerfuesse_aus_estv(
            hole("API_exportManySimpleRates", argumente.jahr, gruppe),
            kanton,
            argumente.jahr,
            stand,
        ),
        "abzuege.yaml": abzuege_aus_estv(
            hole("API_exportManyDeductions", argumente.jahr, gruppe),
            kanton,
            argumente.jahr,
            stand,
        ),
    }

    for name in modelle:
        if (ziel / name).exists():
            print(f"überschreibt vorhandene Datei: {ziel / name}")

    staging = ziel.parent / f".{ziel.name}.staging"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        for name, modell in modelle.items():
            schreibe(staging / name, modell)
        ziel.mkdir(parents=True, exist_ok=True)
        for name in modelle:
            os.replace(staging / name, ziel / name)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    print(f"Datenstand geschrieben: {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
