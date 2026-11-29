"""ESTV-Grunddaten-Export: Einleseweg, Kumulierung, Konflikte (OD-02)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from steuerschweiz.daten.estv import (
    EstvFehler,
    abzuege_aus_estv,
    steuerfuesse_aus_estv,
    stufen_aus_zuercher_tabelle,
    tarife_aus_estv,
)

STAND = date(2023, 1, 1)
GRUND = "LEDIG_ALLEINE,LEDIG_KONKUBINAT,LEDIG_OHNE_KINDER"
VERHEIRATET = "LEDIG_ALLEINE,LEDIG_KONKUBINAT,VERHEIRATET,LEDIG_MIT_KINDER"


def tabelle(saetze: list[float], breiten: list[int] | None = None) -> list[dict[str, Any]]:
    breiten = breiten or [10000] * (len(saetze) - 1) + [99999999]
    return [
        {"Amount": breite, "Percent": satz, "Taxes": 0, "Formula": ""}
        for breite, satz in zip(breiten, saetze, strict=True)
    ]


def tarif_eintrag(gruppe: str, breiten: list[int], bfs_id: int = 1) -> dict[str, Any]:
    saetze = [0.0, 5.0, 10.0][: len(breiten)]
    return {
        "Location": {
            "TaxLocationID": 1,
            "CantonID": 26,
            "BfsID": bfs_id,
            "BfsName": f"Test{bfs_id}",
            "ZipCode": "",
            "City": f"Test{bfs_id}",
            "Canton": "TK",
        },
        "Target": "KANTON",
        "TaxType": "EINKOMMENSSTEUER",
        "TableType": "ZUERICH",
        "Splitting": 0,
        "Group": gruppe,
        "Table": tabelle(saetze, breiten),
    }


def test_zuerich_tabelle_kumuliert_breiten_zu_grenzen() -> None:
    stufen = stufen_aus_zuercher_tabelle(tabelle([0, 5, 10], [10000, 5000, 99999999]))

    assert stufen == [
        {"ab": 0, "satz": 0.0},
        {"ab": 10000, "satz": 5.0},
        {"ab": 15000, "satz": 10.0},
    ]


def test_tarife_werden_aus_dem_export_gelesen() -> None:
    export = {
        "response": [
            tarif_eintrag(GRUND, [10000, 5000, 99999999], bfs_id=1),
            tarif_eintrag(GRUND, [10000, 5000, 99999999], bfs_id=2),
            tarif_eintrag(VERHEIRATET, [20000, 60000, 99999999], bfs_id=1),
            tarif_eintrag(VERHEIRATET, [20000, 60000, 99999999], bfs_id=2),
        ]
    }

    datei = tarife_aus_estv(export, "TK", 2023, STAND)

    assert datei.referenzjahr == 2023
    assert [tarif.tarifart for tarif in datei.tarife] == ["grundtarif", "verheiratetentarif"]
    assert datei.tarife[0].stufen[1].ab == 10000


def test_unterschiedliche_gemeindetarife_brechen_ab() -> None:
    export = {
        "response": [
            tarif_eintrag(GRUND, [10000, 5000, 99999999], bfs_id=1),
            tarif_eintrag(GRUND, [9000, 6000, 99999999], bfs_id=2),
            tarif_eintrag(VERHEIRATET, [20000, 60000, 99999999], bfs_id=1),
        ]
    }

    with pytest.raises(EstvFehler, match="unterscheidet"):
        tarife_aus_estv(export, "TK", 2023, STAND)


def test_nicht_monotone_estv_stufen_brechen_ab() -> None:
    # Fallende Sätze aus dem Export sind ein Schemafehler (FR-026(a)/(b)).
    fallend = {
        "response": [
            {
                **tarif_eintrag(GRUND, [10000, 5000, 99999999]),
                "Table": tabelle([0, 10, 5], [10000, 5000, 99999999]),
            },
            tarif_eintrag(VERHEIRATET, [20000, 60000, 99999999]),
        ]
    }

    with pytest.raises(ValidationError, match="fällt"):
        tarife_aus_estv(fallend, "TK", 2023, STAND)


def steuerfuss_eintrag(
    bfs_id: int, name: str, einkommen: int = 80, vermoegen: int | None = None
) -> dict[str, Any]:
    return {
        "Location": {
            "TaxLocationID": bfs_id,
            "CantonID": 26,
            "BfsID": bfs_id,
            "BfsName": name,
            "ZipCode": "",
            "City": name,
            "Canton": "TK",
        },
        "IncomeRateCanton": 100,
        "IncomeRateCity": einkommen,
        "FortuneRateCanton": 100,
        "FortuneRateCity": einkommen if vermoegen is None else vermoegen,
    }


def test_steuerfuesse_werden_aus_dem_export_gelesen() -> None:
    export = {
        "response": [
            steuerfuss_eintrag(2, "Testwil", einkommen=120),
            steuerfuss_eintrag(1, "Testdorf", einkommen=80),
        ]
    }

    datei = steuerfuesse_aus_estv(export, "TK", 2023, STAND)

    assert datei.kantonssteuerfuss.einkommen == 100
    assert [gemeinde.bfs_id for gemeinde in datei.gemeinden] == [1, 2]
    assert datei.gemeinden[1].einkommen == 120


def test_fehlender_gemeindesteuerfuss_bricht_ab() -> None:
    eintrag = steuerfuss_eintrag(1, "Testdorf")
    eintrag["IncomeRateCity"] = None

    with pytest.raises(EstvFehler, match="FR-029"):
        steuerfuesse_aus_estv({"response": [eintrag]}, "TK", 2023, STAND)


def test_doppelte_bfs_nummer_bricht_ab() -> None:
    export = {
        "response": [
            steuerfuss_eintrag(1, "Testdorf"),
            steuerfuss_eintrag(1, "Testdorf Doppelt"),
        ]
    }

    with pytest.raises(EstvFehler, match="mehrfach"):
        steuerfuesse_aus_estv(export, "TK", 2023, STAND)


def abzug_eintrag(target: str, name: str = "Abzug") -> dict[str, Any]:
    return {
        "Location": {
            "TaxLocationID": 1,
            "CantonID": 26,
            "BfsID": 1,
            "BfsName": "Testdorf",
            "ZipCode": "",
            "City": "Testdorf",
            "Canton": "TK",
        },
        "Target": target,
        "TaxType": "EINKOMMENSSTEUER",
        "Table": [
            {
                "Name": {"ID": "X", "DE": name, "FR": name, "IT": name, "EN": name},
                "Format": "MAXIMUM",
                "Amount": 0,
                "Percent": 0,
                "Minimum": 0,
                "Maximum": 3000,
            }
        ],
    }


def test_abzuege_werden_getrennt_nach_kanton_und_bund_gelesen() -> None:
    export = {"response": [abzug_eintrag("KANTON"), abzug_eintrag("BUND")]}

    datei = abzuege_aus_estv(export, "TK", 2023, STAND)

    assert datei.abzuege_kanton[0].maximum == 3000
    assert datei.abzuege_bund[0].bezeichnung == "Abzug"


def test_unterschiedliche_abzuege_zwischen_gemeinden_brechen_ab() -> None:
    export = {
        "response": [
            abzug_eintrag("KANTON", "A"),
            abzug_eintrag("BUND", "B"),
            {
                **abzug_eintrag("KANTON", "C"),
                "Location": {**abzug_eintrag("KANTON")["Location"], "BfsID": 2},
            },
        ]
    }

    with pytest.raises(EstvFehler, match="unterscheiden"):
        abzuege_aus_estv(export, "TK", 2023, STAND)
