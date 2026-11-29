"""API-Schicht der Weboberfläche: Endpunkte, Validierung, Meldungen (FR-031).

Getestet wird gegen den Testkanton der Fixtures; keine Aussage über den Inhalt
von ``data/`` (DoR). Der Bericht-JSON wird gegen denselben Markdown-Bericht
geprüft, damit beide dieselbe Quelle bleiben (FR-032).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from steuerschweiz.aggregation import als_markdown, erstelle_szenario, vergleiche
from steuerschweiz.daten.schema import Steuerfuss, SzenarioAenderung, Tarif
from steuerschweiz.web.api import AppZustand, create_app


@pytest.fixture
def client(fixture_basis: Path) -> Iterator[TestClient]:
    app = create_app(kanton="TK", jahr=2023, basis=fixture_basis, haushalte=40, seed=7)
    with TestClient(app) as testclient:
        yield testclient


def _szenario(client: TestClient) -> dict[str, Any]:
    antwort = client.get("/api/szenario")
    assert antwort.status_code == 200
    return antwort.json()


def _body(client: TestClient, **aenderungen: Any) -> dict[str, Any]:
    szenario = _szenario(client)
    body: dict[str, Any] = {
        "tarife": szenario["tarife"],
        "kantonssteuerfuss": szenario["kantonssteuerfuss"],
        "gemeindesteuerfuesse": [],
    }
    body.update(aenderungen)
    return body


def test_oberflaeche_wird_ausgeliefert(client: TestClient) -> None:
    antwort = client.get("/")

    assert antwort.status_code == 200
    assert "Tarifstufen des einfachen Kantonstarifs" in antwort.text
    assert "/static/app.js" in antwort.text
    assert client.get("/static/app.js").status_code == 200


def test_stand_nennt_datenstand_und_anker_zustand(client: TestClient) -> None:
    antwort = client.get("/api/stand")

    assert antwort.status_code == 200
    stand = antwort.json()
    assert stand["kanton"] == "TK"
    assert stand["referenzjahr"] == 2023
    assert stand["seed"] == 7
    assert stand["haushalte"] == 40
    assert stand["stichprobe"] is False
    assert stand["budget_sekunden"] == 5.0
    assert len(stand["datenstand_hash"]) == 64
    assert stand["quellen"]
    assert set(stand["anker"]) >= {"belegt", "ausserhalb", "luecken", "kommend"}
    assert stand["bezugsbasis"]["zeilen"]
    assert stand["inzidenz"]["hinweise"]


def test_baseline_hat_alle_panels(client: TestClient) -> None:
    bericht = client.get("/api/baseline").json()

    assert bericht["kopf"]["kanton"] == "TK"
    assert bericht["kopf"]["mit_szenario"] is False
    assert [block["kategorie"] for block in bericht["einnahmen"]["bloecke"]] == [
        "np",
        "jp",
        "bundesaggregat",
    ]
    assert len(bericht["dezilbelastung"]["zeilen"]) == 10
    assert len(bericht["aufkommen_dezile"]["zeilen"]) == 10
    assert bericht["gewinn_verlierer"] is None
    assert bericht["anker"]["zeilen"]
    assert all(
        {"quelle", "jahr", "proxy_jahr"} <= set(zeile) for zeile in bericht["anker"]["zeilen"]
    )
    assert bericht["bezugsbasis"]["zeilen"]
    assert bericht["einnahmen"]["summe_pro_person"]["anzeige"]
    assert bericht["rundung"]["hinweise"]


def test_rechne_ohne_body_ist_die_baseline(client: TestClient) -> None:
    antwort = client.post("/api/rechne")

    assert antwort.status_code == 200
    bericht = antwort.json()
    basis = client.get("/api/baseline").json()
    assert bericht["einnahmen"]["total"] == basis["einnahmen"]["total"]
    assert bericht["meta"]["stichprobe"] is False
    assert bericht["meta"]["budget_sekunden"] == 5.0
    assert bericht["meta"]["anzahl_haushalte"] == 40
    assert bericht["meta"]["innerhalb_budget"] is True


def test_szenario_aendert_alle_metriken(client: TestClient) -> None:
    basis = client.get("/api/baseline").json()
    antwort = client.post(
        "/api/rechne",
        json=_body(client, kantonssteuerfuss={"einkommen": 120.0, "vermoegen": 98.0}),
    )

    assert antwort.status_code == 200
    bericht = antwort.json()
    assert bericht["kopf"]["mit_szenario"] is True
    assert bericht["meta"]["parameter_hash"]
    assert (
        bericht["einnahmen"]["total"]["szenario"]["wert"]
        != basis["einnahmen"]["total"]["szenario"]["wert"]
    )
    assert bericht["gewinn_verlierer"]["gesamt"]["anzahl"] == 40
    assert len(bericht["gewinn_verlierer"]["nach_dezil"]) == 10
    assert bericht["gewinn_verlierer"]["nach_typ"]
    assert any(
        zeile["bereich"] == "Kantonssteuerfuss" for zeile in bericht["aenderungen"]["zeilen"]
    )


def test_gespeichertes_szenario_wird_ohne_body_gerechnet(client: TestClient) -> None:
    basis_body = _body(client)
    gesetzt = client.post(
        "/api/szenario",
        json=_body(client, kantonssteuerfuss={"einkommen": 105.0, "vermoegen": 98.0}),
    )
    assert gesetzt.status_code == 200
    gespeichert = gesetzt.json()
    assert gespeichert["ist_baseline"] is False
    assert any(eintrag["bereich"] == "Kantonssteuerfuss" for eintrag in gespeichert["aenderungen"])

    antwort = client.post("/api/rechne")

    assert antwort.status_code == 200
    assert antwort.json()["meta"]["parameter_hash"] == gespeichert["parameter_hash"]

    zurueck = client.post("/api/szenario", json=basis_body)
    assert zurueck.status_code == 200
    assert zurueck.json()["ist_baseline"] is True


def test_unvollstaendiges_szenario_ist_422_mit_deutscher_meldung(client: TestClient) -> None:
    antwort = client.post("/api/rechne", json={"tarife": [{"name": "ohne Art und Stufen"}]})

    assert antwort.status_code == 422
    detail = antwort.json()["detail"]
    assert detail.startswith("Szenario ungültig")
    assert "Pflichtwert fehlt" in detail


def test_nicht_drehbares_feld_ist_422(client: TestClient) -> None:
    antwort = client.post("/api/rechne", json={"abzuege": []})

    assert antwort.status_code == 422
    assert "Feld ist nicht änderbar (FR-019)" in antwort.json()["detail"]


def test_unbekannte_gemeinde_ist_400_mit_deutscher_meldung(client: TestClient) -> None:
    antwort = client.post(
        "/api/rechne",
        json=_body(
            client,
            gemeindesteuerfuesse=[{"bfs_id": 999999, "einkommen": 100.0, "vermoegen": 100.0}],
        ),
    )

    assert antwort.status_code == 400
    assert "Gemeinde BFS 999999 fehlt im Datenstand (FR-029)" in antwort.json()["detail"]


def test_rechne_stimmt_mit_dem_dienstweg_ueberein(client: TestClient) -> None:
    """FR-032: die API rechnet mit derselben Engine wie der CLI-Szenariolauf."""

    body = _body(client, kantonssteuerfuss={"einkommen": 115.0, "vermoegen": 98.0})
    bericht = client.post("/api/rechne", json=body).json()
    zustand = cast(AppZustand, cast(Any, client.app).state.zustand)
    aenderung = SzenarioAenderung(
        tarife=tuple(Tarif.model_validate(tarif) for tarif in body["tarife"]),
        kantonssteuerfuss=Steuerfuss.model_validate(body["kantonssteuerfuss"]),
        gemeindesteuerfuesse=(),
    )
    datei = erstelle_szenario(
        "web-vergleich", aenderung, zustand.lauf, erstellt_am=datetime(2026, 11, 29)
    )
    ergebnis = vergleiche(zustand.lauf, datei)

    assert bericht["einnahmen"]["total"]["szenario"]["wert"] == pytest.approx(
        ergebnis.metriken.einnahmen.total_szenario
    )
    assert bericht["einnahmen"]["summe_pro_person"]["wert"] == pytest.approx(
        ergebnis.messung.summe_pro_person
    )
    assert bericht["meta"]["parameter_hash"] == datei.parameter_hash


def test_bericht_json_und_markdown_haben_dieselben_zeilen(client: TestClient) -> None:
    body = _body(client, kantonssteuerfuss={"einkommen": 110.0, "vermoegen": 100.0})
    bericht = client.post("/api/rechne", json=body).json()
    zustand = cast(AppZustand, cast(Any, client.app).state.zustand)

    aenderung = SzenarioAenderung(
        tarife=tuple(Tarif.model_validate(tarif) for tarif in body["tarife"]),
        kantonssteuerfuss=Steuerfuss.model_validate(body["kantonssteuerfuss"]),
        gemeindesteuerfuesse=(),
    )
    datei = erstelle_szenario(
        "web-test", aenderung, zustand.lauf, erstellt_am=datetime(2026, 11, 29)
    )
    markdown = als_markdown(zustand.lauf, ergebnis=vergleiche(zustand.lauf, datei))

    for block in bericht["einnahmen"]["bloecke"]:
        assert f"### {block['titel']}" in markdown
        for zeile in block["zeilen"]:
            assert zeile["baseline"]["anzeige"] in markdown
            assert zeile["szenario"]["anzeige"] in markdown
        assert f"**{block['summe']['szenario']['anzeige']}**" in markdown
    assert f"**{bericht['einnahmen']['total']['szenario']['anzeige']}**" in markdown
    assert f"(CHF {bericht['einnahmen']['summe_pro_person']['anzeige']})" in markdown
    for zeile in bericht["dezilbelastung"]["zeilen"]:
        assert zeile["satz_baseline"]["anzeige"] in markdown
        assert zeile["direkt_satz_baseline"]["anzeige"] in markdown
    for zeile in bericht["anker"]["zeilen"]:
        assert zeile["id"] in markdown
