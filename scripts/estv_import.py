#!/usr/bin/env -S uv run python
"""Holt die ESTV-Grunddaten und schreibt die kuratierten Dateien nach data/.

Einmaliger, netzgebundener Datenvorbereitungsschritt (OD-02); der Rechenlauf
selbst bleibt offline (NFR-009). Die Rohantworten werden nicht abgelegt oder
weiterveröffentlicht (C-009).

Aufruf::

    uv run python scripts/estv_import.py --jahr 2023

Die Endpunkte sind die des ESTV-Steuerrechners (Grunddaten abrufen):
``API_exportManyTaxScales``, ``API_exportManySimpleRates``,
``API_exportManyDeductions``.
"""

from __future__ import annotations

import argparse
import json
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
    parser.add_argument("--jahr", type=int, required=True, help="ESTV-Steuerjahr, z. B. 2023")
    parser.add_argument("--kanton", default="ZH", help="Kantonskürzel (Vorgabe: ZH)")
    parser.add_argument("--ziel", type=Path, help="Zielordner (Vorgabe: data/<kanton>/<jahr>)")
    parser.add_argument("--stand", type=date.fromisoformat, default=date.today())
    argumente = parser.parse_args()

    kanton = argumente.kanton.upper()
    if kanton not in KANTON_GRUPPEN:
        parser.error(f"Kanton {kanton} ist im Import noch nicht hinterlegt")
    gruppe = KANTON_GRUPPEN[kanton]
    ziel = argumente.ziel or Path("data") / kanton.lower() / str(argumente.jahr)

    schreibe(
        ziel / "tarife.yaml",
        tarife_aus_estv(
            hole("API_exportManyTaxScales", argumente.jahr, gruppe),
            kanton,
            argumente.jahr,
            argumente.stand,
        ),
    )
    schreibe(
        ziel / "steuerfuesse.yaml",
        steuerfuesse_aus_estv(
            hole("API_exportManySimpleRates", argumente.jahr, gruppe),
            kanton,
            argumente.jahr,
            argumente.stand,
        ),
    )
    schreibe(
        ziel / "abzuege.yaml",
        abzuege_aus_estv(
            hole("API_exportManyDeductions", argumente.jahr, gruppe),
            kanton,
            argumente.jahr,
            argumente.stand,
        ),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
