"""Schema-Tests: Pflichtwerte, Tippfehler, Verteilungsvollständigkeit."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from steuerschweiz.daten.schema import (
    AbzuegeDatei,
    Abzug,
    Beitrag,
    Gemeinde,
    Konsumquote,
    SozialabgabenDatei,
    Tarif,
    TarifDatei,
    Tarifstufe,
    VerteilungDatei,
    Verteilungszeile,
    VerteilungUebrigeEinkuenfteDatei,
)


def tarif(stufen: list[dict[str, object]], art: str = "grundtarif") -> Tarif:
    return Tarif.model_validate({"name": "Testtarif", "tarifart": art, "stufen": stufen})


@pytest.mark.parametrize("fehlend", ["ab", "satz"])
def test_tarifstufe_verlangt_ab_und_satz(fehlend: str) -> None:
    daten = {"ab": 0, "satz": 5}
    daten.pop(fehlend)

    with pytest.raises(ValidationError) as fehler:
        Tarifstufe.model_validate(daten)

    assert fehlend in str(fehler.value)


def test_tarifstufe_lehnt_unbekanntes_feld_ab() -> None:
    with pytest.raises(ValidationError) as fehler:
        Tarifstufe.model_validate({"ab": 0, "satz": 5, "satzz": 7})

    assert "satzz" in str(fehler.value)


def test_tarif_akzeptiert_monotone_stufen() -> None:
    ergebnis = tarif(
        [
            {"ab": 0, "satz": 0},
            {"ab": 10000, "satz": 5},
            {"ab": 50000, "satz": 5},
        ]
    )

    assert [stufe.ab for stufe in ergebnis.stufen] == [0, 10000, 50000]


def test_tarif_akzeptiert_fallende_saetze() -> None:
    # Keine Monotonieprüfung (FR-026): der Bundestarif fällt oben 13,2 % → 11,5 %.
    ergebnis = tarif(
        [
            {"ab": 0, "satz": 13.2},
            {"ab": 716600, "satz": 11.5},
        ]
    )

    assert [stufe.satz for stufe in ergebnis.stufen] == [13.2, 11.5]


def test_tarifdatei_verlangt_beide_tarifarten() -> None:
    with pytest.raises(ValidationError) as fehler:
        TarifDatei.model_validate(
            {
                "quelle": "Fixture",
                "referenzjahr": 2023,
                "stand": "2023-01-01",
                "kanton": "TK",
                "tarife": [
                    {
                        "name": "Nur Grund",
                        "tarifart": "grundtarif",
                        "stufen": [{"ab": 0, "satz": 0}],
                    }
                ],
                "bundestarife": [
                    {"name": "A", "tarifart": "grundtarif", "stufen": [{"ab": 0, "satz": 0}]},
                    {
                        "name": "B",
                        "tarifart": "verheiratetentarif",
                        "stufen": [{"ab": 0, "satz": 0}],
                    },
                ],
            }
        )

    assert "verheiratetentarif" in str(fehler.value)


def test_tarifdatei_verlangt_bundestarife() -> None:
    with pytest.raises(ValidationError) as fehler:
        TarifDatei.model_validate(
            {
                "quelle": "Fixture",
                "referenzjahr": 2023,
                "stand": "2023-01-01",
                "kanton": "TK",
                "tarife": [
                    {"name": "A", "tarifart": "grundtarif", "stufen": [{"ab": 0, "satz": 0}]},
                    {
                        "name": "B",
                        "tarifart": "verheiratetentarif",
                        "stufen": [{"ab": 0, "satz": 0}],
                    },
                ],
            }
        )

    assert "bundestarife" in str(fehler.value)


def test_datei_verlangt_quelle_referenzjahr_und_stand() -> None:
    with pytest.raises(ValidationError) as fehler:
        TarifDatei.model_validate(
            {
                "kanton": "TK",
                "tarife": [
                    {"name": "A", "tarifart": "grundtarif", "stufen": [{"ab": 0, "satz": 0}]},
                    {
                        "name": "B",
                        "tarifart": "verheiratetentarif",
                        "stufen": [{"ab": 0, "satz": 0}],
                    },
                ],
                "bundestarife": [
                    {"name": "C", "tarifart": "grundtarif", "stufen": [{"ab": 0, "satz": 0}]},
                    {
                        "name": "D",
                        "tarifart": "verheiratetentarif",
                        "stufen": [{"ab": 0, "satz": 0}],
                    },
                ],
            }
        )

    meldung = str(fehler.value)
    assert "quelle" in meldung
    assert "referenzjahr" in meldung
    assert "stand" in meldung


def test_gemeinde_verlangt_steuerfuss() -> None:
    with pytest.raises(ValidationError) as fehler:
        Gemeinde.model_validate({"bfs_id": 9001, "name": "Testdorf", "einkommen": 80})

    assert "vermoegen" in str(fehler.value)


def test_abzug_verlangt_betrag() -> None:
    with pytest.raises(ValidationError) as fehler:
        Abzug.model_validate(
            {
                "id": "X",
                "bezeichnung": "X",
                "format": "MAXIMUM",
                "prozent": 0,
                "minimum": 0,
                "maximum": 0,
            }
        )

    assert "betrag" in str(fehler.value)


def test_abzuege_datei_verlangt_kanton_und_bund() -> None:
    abzug = {
        "id": "X",
        "bezeichnung": "X",
        "format": "MAXIMUM",
        "betrag": 0,
        "prozent": 0,
        "minimum": 0,
        "maximum": 0,
    }
    with pytest.raises(ValidationError) as fehler:
        AbzuegeDatei.model_validate(
            {
                "quelle": "Fixture",
                "referenzjahr": 2023,
                "stand": "2023-01-01",
                "kanton": "TK",
                "abzuege_kanton": [abzug],
            }
        )

    assert "abzuege_bund" in str(fehler.value)


def test_verteilungszeile_median_nicht_ueber_mittel() -> None:
    with pytest.raises(ValidationError) as fehler:
        Verteilungszeile.model_validate(
            {"dezil": 1, "anteil": 0.1, "mittel_chf": 100, "median_chf": 200}
        )

    assert "Median" in str(fehler.value)


def test_konsumquote_verlangt_bekannte_satzgruppe() -> None:
    with pytest.raises(ValidationError) as fehler:
        Konsumquote.model_validate({"dezil": 1, "satzgruppe": "normalsteuer", "quote": 0.7})

    assert "satzgruppe" in str(fehler.value)


def beitrag(**aenderungen: object) -> dict[str, object]:
    daten: dict[str, object] = {
        "id": "ahv_iv_eo",
        "bezeichnung": "AHV/IV/EO",
        "satz_an": 5.3,
        "satz_ag": 5.3,
        "obergrenze": None,
        "mindestlohn": 0,
    }
    daten.update(aenderungen)
    return daten


@pytest.mark.parametrize("fehlend", ["obergrenze", "mindestlohn"])
def test_beitrag_verlangt_bemessungsgrenzen(fehlend: str) -> None:
    """Kein stiller Default: fehlt eine Grenze, ist die Datei ungültig (FR-029)."""

    daten = beitrag()
    daten.pop(fehlend)

    with pytest.raises(ValidationError) as fehler:
        Beitrag.model_validate(daten)

    assert fehlend in str(fehler.value)


def test_beitrag_nimmt_null_als_keine_obergrenze() -> None:
    ergebnis = Beitrag.model_validate(beitrag(obergrenze=None))

    assert ergebnis.obergrenze is None


def test_beitrag_lehnt_negative_obergrenze_ab() -> None:
    with pytest.raises(ValidationError):
        Beitrag.model_validate(beitrag(obergrenze=-1))


def test_sozialabgaben_verlangen_jeden_beitrag_und_jeden_status() -> None:
    regeln = [
        {"status": status, "ahv": "keine", "alv": False, "uvg": False, "ktg": False}
        for status in ("angestellt", "selbststaendig", "nichterwerbstaetig")
    ]
    kopfdaten = {
        "quelle": "Fixture",
        "referenzjahr": 2023,
        "stand": "2023-01-01",
        "kanton": "TK",
    }

    with pytest.raises(ValidationError) as fehler:
        SozialabgabenDatei.model_validate({**kopfdaten, "beitraege": [beitrag()], "regeln": regeln})
    assert "ALV" in str(fehler.value)

    with pytest.raises(ValidationError) as fehler:
        SozialabgabenDatei.model_validate(
            {
                **kopfdaten,
                "beitraege": [
                    beitrag(id=kennung) for kennung in ("ahv_iv_eo", "alv", "uvg", "ktg")
                ],
                "regeln": regeln[:2],
            }
        )
    assert "Erwerbsstatus" in str(fehler.value)


def test_verteilungszeile_verlangt_positiven_median() -> None:
    """median > 0 gehört ins Schema, nicht in einen Generator-Check (D5)."""

    with pytest.raises(ValidationError) as fehler:
        Verteilungszeile.model_validate(
            {"dezil": 1, "anteil": 0.1, "mittel_chf": 20000, "median_chf": 0}
        )

    assert "median_chf" in str(fehler.value)


def test_uebrige_einkuenfte_verlangen_alle_dezile() -> None:
    kopfdaten = {
        "quelle": "Fixture",
        "referenzjahr": 2023,
        "stand": "2023-01-01",
        "kanton": "TK",
    }
    zeilen = [{"dezil": dezil, "anteil": 0.01} for dezil in range(1, 10)]

    with pytest.raises(ValidationError) as fehler:
        VerteilungUebrigeEinkuenfteDatei.model_validate({**kopfdaten, "zeilen": zeilen})

    assert "Dezil" in str(fehler.value)


def test_verteilungsdatei_verlangt_alle_dezile() -> None:
    kopfdaten = {
        "quelle": "Fixture",
        "referenzjahr": 2023,
        "stand": "2023-01-01",
        "kanton": "TK",
    }
    zeilen = [
        {"dezil": dezil, "anteil": 0.1, "mittel_chf": 20000, "median_chf": 18000}
        for dezil in range(1, 10)
    ]

    with pytest.raises(ValidationError) as fehler:
        VerteilungDatei.model_validate({**kopfdaten, "zeilen": zeilen})

    assert "Dezil" in str(fehler.value)
