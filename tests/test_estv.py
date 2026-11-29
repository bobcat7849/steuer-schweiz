"""ESTV-Grunddaten-Export: Einleseweg, Kumulierung, Konflikte, Roundtrip (OD-02)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from steuerschweiz.daten.estv import (
    EstvFehler,
    abzuege_aus_estv,
    pruefe_roundtrip,
    steuerfuesse_aus_estv,
    stufen_aus_bund_tabelle,
    stufen_aus_zuercher_tabelle,
    tarife_aus_estv,
)
from steuerschweiz.daten.schema import Tarif, Tarifstufe

STAND = date(2023, 1, 1)
GRUND = "LEDIG_ALLEINE,LEDIG_KONKUBINAT,LEDIG_OHNE_KINDER"
VERHEIRATET = "LEDIG_ALLEINE,LEDIG_KONKUBINAT,VERHEIRATET,LEDIG_MIT_KINDER"


def tabelle(saetze: list[float], breiten: list[int] | None = None) -> list[dict[str, Any]]:
    """ESTV-``ZUERICH``-Tabelle: ``Amount`` ist die Breite der Stufe."""

    breiten = breiten or [10000] * (len(saetze) - 1) + [99999999]
    return [
        {"Amount": breite, "Percent": satz, "Taxes": 0, "Formula": ""}
        for breite, satz in zip(breiten, saetze, strict=True)
    ]


def bund_tabelle(grenzen: list[int], saetze: list[float]) -> list[dict[str, Any]]:
    """ESTV-``BUND``-Tabelle: ``Amount`` ist die untere Grenze der Stufe."""

    return [
        {"Amount": grenze, "Percent": satz, "Taxes": 0, "Formula": ""}
        for grenze, satz in zip(grenzen, saetze, strict=True)
    ]


# Bundestarif mit fallendem oberen Rand: 13,2 % → 11,5 % (FR-002(c)).
KANTON_GRUND = tabelle([0.0, 5.0, 10.0], [10000, 5000, 99999999])
KANTON_VERHEIRATET = tabelle([0.0, 4.0, 9.0], [20000, 60000, 99999999])
BUND_GRUND = bund_tabelle([0, 350200, 443600, 716600], [0.0, 12.35, 13.2, 11.5])
BUND_VERHEIRATET = bund_tabelle([0, 700400, 887200, 1433200], [0.0, 12.35, 13.2, 11.5])


def eintrag(
    ziel: str,
    tabelle_typ: str,
    gruppe: str,
    tarif_tabelle: list[dict[str, Any]],
    bfs_id: int = 1,
) -> dict[str, Any]:
    return {
        "Location": {
            "TaxLocationID": bfs_id,
            "CantonID": 26,
            "BfsID": bfs_id,
            "BfsName": f"Test{bfs_id}",
            "ZipCode": "",
            "City": f"Test{bfs_id}",
            "Canton": "TK",
        },
        "Target": ziel,
        "TaxType": "EINKOMMENSSTEUER",
        "TableType": tabelle_typ,
        "Splitting": 0,
        "Group": gruppe,
        "Table": tarif_tabelle,
    }


def tarif_export(
    kanton_grund: list[dict[str, Any]] = KANTON_GRUND,
    kanton_verheiratet: list[dict[str, Any]] = KANTON_VERHEIRATET,
    bund_grund: list[dict[str, Any]] = BUND_GRUND,
    bund_verheiratet: list[dict[str, Any]] = BUND_VERHEIRATET,
    bfs_id: int = 1,
) -> dict[str, Any]:
    return {
        "response": [
            eintrag("KANTON", "ZUERICH", GRUND, kanton_grund, bfs_id),
            eintrag("KANTON", "ZUERICH", VERHEIRATET, kanton_verheiratet, bfs_id),
            eintrag("BUND", "BUND", GRUND, bund_grund, bfs_id),
            eintrag("BUND", "BUND", VERHEIRATET, bund_verheiratet, bfs_id),
        ]
    }


def test_zuerich_tabelle_kumuliert_breiten_zu_grenzen() -> None:
    stufen = stufen_aus_zuercher_tabelle(tabelle([0, 5, 10], [10000, 5000, 99999999]))

    assert stufen == [
        {"ab": 0, "satz": 0.0},
        {"ab": 10000, "satz": 5.0},
        {"ab": 15000, "satz": 10.0},
    ]


def test_bund_tabelle_nutzt_amount_als_untere_grenze() -> None:
    stufen = stufen_aus_bund_tabelle(BUND_GRUND)

    assert stufen == [
        {"ab": 0, "satz": 0.0},
        {"ab": 350200, "satz": 12.35},
        {"ab": 443600, "satz": 13.2},
        {"ab": 716600, "satz": 11.5},
    ]


def test_bund_tabelle_mit_nicht_aufsteigenden_grenzen_bricht_ab() -> None:
    kaputt = bund_tabelle([0, 350200, 350200], [0.0, 12.35, 13.2])

    with pytest.raises(EstvFehler, match="nicht aufsteigend"):
        stufen_aus_bund_tabelle(kaputt)


def test_tarife_werden_aus_dem_export_gelesen() -> None:
    datei = tarife_aus_estv(tarif_export(), "TK", 2023, STAND)

    assert datei.referenzjahr == 2023
    assert [tarif.tarifart for tarif in datei.tarife] == ["grundtarif", "verheiratetentarif"]
    assert datei.tarife[0].stufen[1].ab == 10000
    assert [tarif.tarifart for tarif in datei.bundestarife] == [
        "grundtarif",
        "verheiratetentarif",
    ]
    assert datei.bundestarife[0].stufen[1].ab == 350200


def test_bundestarif_behaelt_fallenden_oberen_rand() -> None:
    # 13,2 %, 12,35 % und 11,5 % an ihren Grenzen, 1:1 ohne Monotonieprüfung.
    datei = tarife_aus_estv(tarif_export(), "TK", 2023, STAND)

    grund = datei.bundestarife[0]
    assert [(stufe.ab, stufe.satz) for stufe in grund.stufen[-3:]] == [
        (350200, 12.35),
        (443600, 13.2),
        (716600, 11.5),
    ]
    assert datei.bundestarife[1].stufen[-1].satz == 11.5


def test_fallende_saetze_werden_1_zu_1_uebernommen() -> None:
    # Der Kantonstarif fällt hier ebenfalls; das ist kein Schemafehler mehr.
    fallend = tabelle([0.0, 10.0, 5.0], [10000, 5000, 99999999])

    datei = tarife_aus_estv(tarif_export(kanton_grund=fallend), "TK", 2023, STAND)

    assert [stufe.satz for stufe in datei.tarife[0].stufen] == [0.0, 10.0, 5.0]


def test_unterschiedliche_gemeindetarife_brechen_ab() -> None:
    export = {
        "response": [
            *tarif_export(bfs_id=1)["response"],
            eintrag(
                "KANTON",
                "ZUERICH",
                GRUND,
                tabelle([0.0, 5.0, 10.0], [9000, 6000, 99999999]),
                bfs_id=2,
            ),
        ]
    }

    with pytest.raises(EstvFehler, match="unterscheidet"):
        tarife_aus_estv(export, "TK", 2023, STAND)


def test_unerwartete_group_bricht_ab() -> None:
    export = tarif_export()
    export["response"][0]["Group"] = "LEDIG"

    with pytest.raises(EstvFehler, match="Group"):
        tarife_aus_estv(export, "TK", 2023, STAND)


def test_roundtrip_aller_importierten_tarife_passt() -> None:
    datei = tarife_aus_estv(tarif_export(), "TK", 2023, STAND)

    for tarif, quelle, breiten in (
        (datei.tarife[0], KANTON_GRUND, True),
        (datei.tarife[1], KANTON_VERHEIRATET, True),
        (datei.bundestarife[0], BUND_GRUND, False),
        (datei.bundestarife[1], BUND_VERHEIRATET, False),
    ):
        pruefe_roundtrip(tarif, quelle, breiten=breiten)


def test_roundtrip_schlaegt_bei_jedem_manipulierten_tarif_an() -> None:
    datei = tarife_aus_estv(tarif_export(), "TK", 2023, STAND)

    for tarif, quelle, breiten in (
        (datei.tarife[0], KANTON_GRUND, True),
        (datei.tarife[1], KANTON_VERHEIRATET, True),
        (datei.bundestarife[0], BUND_GRUND, False),
        (datei.bundestarife[1], BUND_VERHEIRATET, False),
    ):
        stufen = tarif.stufen
        verschoben = Tarif(
            name=tarif.name,
            tarifart=tarif.tarifart,
            stufen=(
                stufen[0],
                Tarifstufe(ab=stufen[1].ab + 1, satz=stufen[1].satz),
                *stufen[2:],
            ),
        )
        with pytest.raises(EstvFehler, match="Grenze"):
            pruefe_roundtrip(verschoben, quelle, breiten=breiten)

        veraendert = Tarif(
            name=tarif.name,
            tarifart=tarif.tarifart,
            stufen=(
                stufen[0],
                Tarifstufe(ab=stufen[1].ab, satz=stufen[1].satz + 0.5),
                *stufen[2:],
            ),
        )
        with pytest.raises(EstvFehler, match="Satz"):
            pruefe_roundtrip(veraendert, quelle, breiten=breiten)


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


def test_fehlende_bfs_nummer_bricht_vor_dem_sortieren_ab() -> None:
    eintrag_ohne_id = steuerfuss_eintrag(1, "Testdorf")
    del eintrag_ohne_id["Location"]["BfsID"]

    with pytest.raises(EstvFehler, match="Eintrag 1"):
        steuerfuesse_aus_estv({"response": [eintrag_ohne_id]}, "TK", 2023, STAND)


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
