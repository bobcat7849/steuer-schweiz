"""CI-Äquivalenz-Gate Browser-Lauf = nativer Lauf (Ticket #11.6).

Testdesign QA: der Gate-Satz deckt Tarif- und Fuss-Dimension mit Grenzfällen,
jeder Berichtswert liegt im NFR-001-Massstab CHF 0.01, eine +0.02-Perturbation
macht das Gate rot, eine fehlende/leere Browser-Ausgabe ebenfalls (fail-closed),
und der Baseline-Hash blendet nur die meta-Zeitfelder aus. Alle Läufe nutzen den
Fixture-Kanton ``TK`` aus ``tests/fixtures`` (keine ``data/``-Assertion, DoR).
"""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from steuerschweiz.aggregation import Lauf, als_json, fuehre_aus
from steuerschweiz.browser.aquivalenz import (
    GateErgebnis,
    GateFall,
    baseline_hash,
    erzeuge_gate_szenarien,
    pruefe_gate,
    vergleiche_berichte,
)

WURZEL = Path(__file__).resolve().parents[1]
FIXTURES = WURZEL / "tests" / "fixtures"
BASELINE = GateFall("baseline", "baseline", "Baseline (unverändert)", None)


@pytest.fixture(scope="module")
def lauf() -> Lauf:
    """Kleiner Fixture-Lauf mit festem Seed (keine shipped-data assertion)."""

    return fuehre_aus("TK", 2023, basis=FIXTURES, haushalte=80, seed=23)


@pytest.fixture(scope="module")
def gate(lauf: Lauf) -> GateErgebnis:
    """Der vollständige Gate-Lauf, einmal für alle Kern-Assertions."""

    return pruefe_gate(lauf, anzahl_worker=3)


def _bericht(wert: float) -> dict[str, Any]:
    return {"einnahmen": {"total": {"baseline": {"wert": wert}}}}


def test_gate_ist_gruen_fuer_alle_berichtswerte(gate: GateErgebnis) -> None:
    """Akzeptanz: |nativ − Browser| ≤ CHF 0.01 je Wert und gleicher Baseline-Hash."""

    assert gate.abweichungen == ()
    assert gate.bestanden is True
    assert gate.hash_gleich is True
    assert gate.baseline_hash_nativ
    assert gate.baseline_hash_nativ == gate.baseline_hash_browser
    assert len(gate.szenarien) >= 20
    assert all(szenario.abweichungen == () for szenario in gate.szenarien)


def test_szenario_satz_deckt_tarif_und_fuss_dimensionen(lauf: Lauf) -> None:
    """Statik über den generierten Satz: Tarif, Fuss und die geforderten Grenzfälle."""

    faelle = erzeuge_gate_szenarien(lauf)
    namen = {fall.name for fall in faelle}

    assert faelle[0] == BASELINE
    assert len(namen) == len(faelle)
    assert all(fall.aenderung is not None for fall in faelle if fall.art != "baseline")

    assert sum(fall.art == "tarif" for fall in faelle) == 14
    assert any("plus-100" in name for name in namen)
    assert any("minus-100" in name for name in namen)
    assert any("klemmung" in name for name in namen)

    assert "fuss-kanton-beide-0" in namen
    assert "fuss-kanton-nur-vermoegen-0" in namen
    assert "fuss-kanton-einkommen-minus-25" in namen
    assert any(name.startswith("fuss-gemeinde-") and name.endswith("-beide-0") for name in namen)
    assert any(
        name.startswith("fuss-gemeinde-") and "nur-vermoegen-plus-25" in name for name in namen
    )
    assert any(fall.art == "kombination" for fall in faelle)

    nur_vermoegen = next(fall for fall in faelle if fall.name == "fuss-kanton-nur-vermoegen-0")
    assert nur_vermoegen.aenderung is not None
    assert nur_vermoegen.aenderung.kantonssteuerfuss is not None
    assert nur_vermoegen.aenderung.kantonssteuerfuss.einkommen == (
        lauf.datenstand.steuerfuesse.kantonssteuerfuss.einkommen
    )
    assert nur_vermoegen.aenderung.kantonssteuerfuss.vermoegen == 0


def test_toleranzgrenze_001_gruen_002_rot() -> None:
    """Genau ein Rappen besteht, zwei Rappen sind eine Abweichung."""

    nativ = _bericht(100.0)
    assert vergleiche_berichte(nativ, _bericht(100.01)) == ()

    abweichungen = vergleiche_berichte(nativ, _bericht(100.02))
    assert len(abweichungen) == 1
    abweichung = abweichungen[0]
    assert abweichung.pfad == "einnahmen.total.baseline.wert"
    assert abweichung.nativ == 100.0
    assert abweichung.browser == 100.02
    assert abweichung.delta == pytest.approx(0.02)
    assert abweichung.art == "wert"


def test_negativ_perturbation_002_macht_das_gate_rot(lauf: Lauf) -> None:
    """Einmaliger Negativnachweis: +0.02 auf einem Vergleichswert → rot."""

    bericht: Any = json.loads(json.dumps(als_json(lauf)))
    gestoert = copy.deepcopy(bericht)
    pfad = "einnahmen.summe_pro_person.je_person"
    gestoert["einnahmen"]["summe_pro_person"]["je_person"] += 0.02

    ergebnis = pruefe_gate(
        lauf,
        szenarien=(BASELINE,),
        browser_bericht=lambda _fall, _szenario: gestoert,
    )

    assert ergebnis.bestanden is False
    assert ergebnis.hash_gleich is False
    treffer = [abweichung for abweichung in ergebnis.abweichungen if abweichung.pfad == pfad]
    assert len(treffer) == 1
    assert treffer[0].delta == pytest.approx(0.02, abs=1e-9)


@pytest.mark.parametrize("leer", [None, {}])
def test_fehlende_browser_ausgabe_ist_fail_closed(lauf: Lauf, leer: Any) -> None:
    """Keine oder leere Browser-Ausgabe → Gate rot, nie grün."""

    ergebnis = pruefe_gate(
        lauf,
        szenarien=(BASELINE,),
        browser_bericht=lambda _fall, _szenario: leer,
    )

    assert ergebnis.bestanden is False
    assert ergebnis.hash_gleich is False
    assert [abweichung.art for abweichung in ergebnis.abweichungen] == ["fehlend"]


def test_baseline_hash_ignoriert_meta_zeitfelder_und_sieht_fachwerte(lauf: Lauf) -> None:
    """Hash deckt den ganzen Bericht; nur flüchtige meta-Zeitfelder sind ausgenommen."""

    bericht: Any = json.loads(json.dumps(als_json(lauf)))
    assert baseline_hash(bericht) == baseline_hash(copy.deepcopy(bericht))

    mit_meta = copy.deepcopy(bericht)
    mit_meta["meta"] = {
        "dauer_sekunden": 1.234,
        "budget_sekunden": 5.0,
        "innerhalb_budget": True,
        "messung": "Server",
        "referenzhardware": "Referenzklasse",
    }
    anderes_meta = copy.deepcopy(mit_meta)
    anderes_meta["meta"]["dauer_sekunden"] = 9.9
    anderes_meta["meta"]["budget_sekunden"] = 1.0
    anderes_meta["meta"]["innerhalb_budget"] = False
    assert baseline_hash(mit_meta) == baseline_hash(anderes_meta)

    fachwert = copy.deepcopy(bericht)
    fachwert["einnahmen"]["total"]["baseline"]["wert"] += 1.0
    assert baseline_hash(fachwert) != baseline_hash(bericht)


def test_cli_liefert_bei_rot_exitcode_1(
    fixture_basis: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QA: ein rotes Gate ist ein Nicht-null-Exit (Workflow-Schritt bricht ab)."""

    spezifikation = importlib.util.spec_from_file_location(
        "gate_baue_aquivalenz", WURZEL / "scripts/gate_baue_aquivalenz.py"
    )
    assert spezifikation is not None and spezifikation.loader is not None
    cli = importlib.util.module_from_spec(spezifikation)
    spezifikation.loader.exec_module(cli)

    monkeypatch.setattr(
        cli,
        "pruefe_gate",
        lambda _lauf, *, anzahl_worker: GateErgebnis((), "", "", 0.0),
    )
    code = cli.main(
        [
            "--kanton",
            "TK",
            "--jahr",
            "2023",
            "--basis",
            str(fixture_basis),
            "--haushalte",
            "40",
            "--seed",
            "7",
        ]
    )
    assert code == 1


@pytest.mark.parametrize(
    "pfad",
    [
        WURZEL / "src/steuerschweiz/browser/aquivalenz.py",
        WURZEL / "scripts/gate_baue_aquivalenz.py",
    ],
)
def test_gate_ohne_netzaufrufe(pfad: Path) -> None:
    """Statische Prüfung: das Gate enthält keine fetch-/HTTP-Aufrufe (NFR-009)."""

    quelle = pfad.read_text(encoding="utf-8")
    for muster in (
        "import requests",
        "import httpx",
        "import urllib",
        "urlopen(",
        "fetch(",
        "http://",
        "https://",
    ):
        assert muster not in quelle, (pfad.name, muster)
