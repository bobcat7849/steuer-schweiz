"""JP-Aggregatblock und Bundesaggregate: Skalierung, Trennung und Anker (FR-033, FR-034)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pydantic import ValidationError

from steuerschweiz.aggregation import Bundesaggregate, JpTotale, Kennzahlen, jp_totale
from steuerschweiz.daten import Datenfehler, Datenstand, lade_daten
from steuerschweiz.daten.schema import (
    Anker,
    AnkerDatei,
    BundesaggregateDatei,
    BundesaggregatZeile,
    JpAufkommenDatei,
    SteuerfuesseDatei,
)
from steuerschweiz.engine import Bevoelkerung, Szenario, Totale, simuliere
from steuerschweiz.kalibrierung import gleiche_ab


def _leere_totale() -> Totale:
    return Totale(**{feld.name: 0.0 for feld in fields(Totale)})


def _steuerfuesse(daten: Datenstand) -> SteuerfuesseDatei:
    return daten.steuerfuesse


def test_jp_kanton_skaliert_mit_kantonsfuss(fixture_basis: Path) -> None:
    """A-017: +10 % Kantonsfuss → +10 % JP-Kantonssteuer; Gemeinde unverändert."""

    daten = lade_daten("TK", 2023, basis=fixture_basis)
    basis = _steuerfuesse(daten)
    kanton = basis.kantonssteuerfuss.model_copy(
        update={"einkommen": basis.kantonssteuerfuss.einkommen * 1.10}
    )
    szenario = basis.model_copy(update={"kantonssteuerfuss": kanton})

    ohne = jp_totale(daten.jp_aufkommen, basis, basis)
    mit = jp_totale(daten.jp_aufkommen, basis, szenario)

    assert ohne.kanton_gewinn == pytest.approx(40_000.0)
    assert mit.kanton_gewinn == pytest.approx(ohne.kanton_gewinn * 1.10)
    assert mit.kanton_kapital == pytest.approx(ohne.kanton_kapital * 1.10)
    assert mit.gemeinde_gewinn == pytest.approx(ohne.gemeinde_gewinn)
    assert mit.gemeinde_kapital == pytest.approx(ohne.gemeinde_kapital)


def test_jp_gemeinde_skaliert_nur_ihren_fuss(fixture_basis: Path) -> None:
    """Die Gemeindesteuer folgt je Gemeinde ihrem eigenen Steuerfuss."""

    daten = lade_daten("TK", 2023, basis=fixture_basis)
    basis = _steuerfuesse(daten)
    testdorf = basis.gemeinden[0].model_copy(
        update={"einkommen": basis.gemeinden[0].einkommen * 1.10}
    )
    szenario = basis.model_copy(update={"gemeinden": (testdorf, basis.gemeinden[1])})

    ohne = jp_totale(daten.jp_aufkommen, basis, basis)
    mit = jp_totale(daten.jp_aufkommen, basis, szenario)

    assert mit.gemeinde_gewinn == pytest.approx(12_000.0 * 1.10 + 8_000.0)
    assert mit.gemeinde_kapital == pytest.approx(1_000.0 * 1.10 + 1_000.0)
    assert mit.kanton_gewinn == pytest.approx(ohne.kanton_gewinn)
    assert mit.kanton_kapital == pytest.approx(ohne.kanton_kapital)


def test_jp_reagiert_nicht_auf_vermoegensfuss_allein(fixture_basis: Path) -> None:
    """Der Einkommensfuss ist der gemeinsame JP-Fuss; der Vermögensfuss bleibt NP."""

    daten = lade_daten("TK", 2023, basis=fixture_basis)
    basis = _steuerfuesse(daten)
    kanton = basis.kantonssteuerfuss.model_copy(update={"vermoegen": 200.0})
    szenario = basis.model_copy(update={"kantonssteuerfuss": kanton})

    ohne = jp_totale(daten.jp_aufkommen, basis, basis)
    mit = jp_totale(daten.jp_aufkommen, basis, szenario)

    assert mit == ohne


def test_bundesaggregate_aendern_weder_belastung_noch_verfuegbar(
    datenstand: Datenstand, bevoelkerung_bauen: Callable[..., Bevoelkerung]
) -> None:
    """FR-034(a): Bundesaggregate sind kein Personenposten."""

    bevoelkerung: Bevoelkerung = bevoelkerung_bauen(
        einkommen=[(120_000.0, 0.0), (0.0, 60_000.0)],
        verheiratet=[False, True],
        kinder=[0, 2],
    )
    bericht = simuliere(Szenario.baseline(), datenstand, bevoelkerung)
    totale = Totale.aus(
        bericht.haushalte,
        np.array([1.0, 1.0]),
        verrechnungssteuer_satz=datenstand.verrechnungssteuer.satz_anteil,
    )
    jp = jp_totale(datenstand.jp_aufkommen, datenstand.steuerfuesse, datenstand.steuerfuesse)
    verdoppelt = Bundesaggregate(
        zeilen=tuple(
            zeile.model_copy(update={"betrag_chf": zeile.betrag_chf * 2.0})
            for zeile in datenstand.bundesaggregate.zeilen
        )
    )

    klein = Kennzahlen(
        pro_person=totale,
        jp=jp,
        bund=Bundesaggregate.aus(datenstand.bundesaggregate),
    )
    gross = Kennzahlen(pro_person=totale, jp=jp, bund=verdoppelt)

    assert klein.pro_person == gross.pro_person
    assert klein.summe_pro_person == pytest.approx(gross.summe_pro_person)
    for ebene in ("kanton", "gemeinde", "sozialwerk", "versicherer"):
        assert klein.je_ebene()[ebene] == pytest.approx(gross.je_ebene()[ebene]), ebene
    assert gross.total > klein.total
    assert gross.je_ebene_kategorie()["kanton"]["np"] == pytest.approx(
        klein.je_ebene_kategorie()["kanton"]["np"]
    )
    assert gross.je_ebene_kategorie()["gemeinde"]["np"] == pytest.approx(
        klein.je_ebene_kategorie()["gemeinde"]["np"]
    )
    assert gross.je_ebene_kategorie()["sozialwerk"] == klein.je_ebene_kategorie()["sozialwerk"]
    assert gross.je_ebene_kategorie()["versicherer"] == klein.je_ebene_kategorie()["versicherer"]
    assert gross.je_ebene_kategorie()["bund"]["bundesaggregat"] == pytest.approx(
        klein.je_ebene_kategorie()["bund"]["bundesaggregat"] * 2.0
    )
    np_felder = set(klein.pro_person.je_abgabeart())
    for feld, wert in klein.je_abgabeart().items():
        if feld in np_felder:
            assert gross.je_abgabeart()[feld] == pytest.approx(wert), feld


def test_totale_zerlegung_ist_vollstaendig(
    datenstand: Datenstand, bevoelkerung_bauen: Callable[..., Bevoelkerung]
) -> None:
    """FR-033(a): pro Person + JP + Bundesaggregate = Gesamt, ohne Doppelzählung."""

    bevoelkerung: Bevoelkerung = bevoelkerung_bauen(
        einkommen=[(90_000.0, 0.0), (30_000.0, 0.0)],
        verheiratet=[True, False],
        kinder=[1, 0],
    )
    bericht = simuliere(Szenario.baseline(), datenstand, bevoelkerung)
    totale = Totale.aus(
        bericht.haushalte,
        np.array([1.0, 1.0]),
        verrechnungssteuer_satz=datenstand.verrechnungssteuer.satz_anteil,
    )
    kennzahlen = Kennzahlen(
        pro_person=totale,
        jp=jp_totale(datenstand.jp_aufkommen, datenstand.steuerfuesse, datenstand.steuerfuesse),
        bund=Bundesaggregate.aus(datenstand.bundesaggregate),
    )

    assert kennzahlen.summe_pro_person == pytest.approx(totale.belastung)
    assert kennzahlen.total == pytest.approx(
        kennzahlen.summe_pro_person + kennzahlen.summe_aggregate
    )
    assert kennzahlen.summe_aggregate == pytest.approx(kennzahlen.jp.total + kennzahlen.bund.total)
    assert sum(kennzahlen.je_abgabeart().values()) == pytest.approx(kennzahlen.total)
    assert sum(kennzahlen.je_ebene().values()) == pytest.approx(kennzahlen.total)


def _jp_kopf() -> dict[str, Any]:
    return {
        "quelle": "Fixture",
        "referenzjahr": 2025,
        "stand": "2026-11-29",
        "kanton": "ZH",
    }


def _jp_zeile(**aenderungen: Any) -> dict[str, Any]:
    daten: dict[str, Any] = {
        "ebene": "gemeinde",
        "abgabeart": "gewinn",
        "bfs_id": 261,
        "betrag_chf": 1000,
        "quelle": "Fixture",
        "jahr": 2025,
    }
    daten.update(aenderungen)
    return daten


def test_jp_schema_verlangt_pflichtwerte_und_gemeinde_nummer() -> None:
    for fehlend in ("betrag_chf", "quelle", "jahr"):
        zeile = _jp_zeile()
        zeile.pop(fehlend)
        with pytest.raises(ValidationError) as fehler:
            JpAufkommenDatei.model_validate(
                {
                    **_jp_kopf(),
                    "zeilen": [
                        _jp_zeile(ebene="kanton", abgabeart="gewinn", bfs_id=None),
                        _jp_zeile(ebene="kanton", abgabeart="kapital", bfs_id=None),
                        zeile,
                        _jp_zeile(abgabeart="kapital"),
                    ],
                }
            )
        assert fehlend in str(fehler.value)

    with pytest.raises(ValidationError) as fehler:
        JpAufkommenDatei.model_validate(
            {
                **_jp_kopf(),
                "zeilen": [
                    _jp_zeile(ebene="kanton", abgabeart="gewinn", bfs_id=None),
                    _jp_zeile(ebene="kanton", abgabeart="kapital", bfs_id=None),
                    _jp_zeile(bfs_id=None),
                ],
            }
        )
    assert "bfs_id" in str(fehler.value)


def test_jp_schema_verlangt_beide_arten_je_gemeinde() -> None:
    with pytest.raises(ValidationError) as fehler:
        JpAufkommenDatei.model_validate(
            {
                **_jp_kopf(),
                "zeilen": [
                    _jp_zeile(ebene="kanton", abgabeart="gewinn", bfs_id=None),
                    _jp_zeile(ebene="kanton", abgabeart="kapital", bfs_id=None),
                    _jp_zeile(),
                ],
            }
        )

    assert "Kapitalsteuer" in str(fehler.value)


def test_jp_schema_lehnt_doppelten_posten_ab() -> None:
    with pytest.raises(ValidationError) as fehler:
        JpAufkommenDatei.model_validate(
            {
                **_jp_kopf(),
                "zeilen": [
                    _jp_zeile(ebene="kanton", abgabeart="gewinn", bfs_id=None),
                    _jp_zeile(ebene="kanton", abgabeart="kapital", bfs_id=None),
                    _jp_zeile(),
                    _jp_zeile(abgabeart="kapital"),
                    _jp_zeile(),
                ],
            }
        )

    assert "mehrfach" in str(fehler.value)


def _bund_kopf() -> dict[str, Any]:
    return {
        "quelle": "Fixture",
        "referenzjahr": 2025,
        "stand": "2026-11-29",
        "kanton": "ZH",
    }


def _bund_zeile(**aenderungen: Any) -> dict[str, Any]:
    daten: dict[str, Any] = {
        "abgabeart": "zoelle",
        "betrag_chf": 100,
        "quelle": "Fixture",
        "jahr": 2025,
    }
    daten.update(aenderungen)
    return daten


def test_bundesaggregate_schema_verlangt_drei_arten() -> None:
    with pytest.raises(ValidationError) as fehler:
        BundesaggregateDatei.model_validate(
            {
                **_bund_kopf(),
                "zeilen": [
                    _bund_zeile(abgabeart="mineraloelsteuer_lsva"),
                    _bund_zeile(abgabeart="zoelle"),
                ],
            }
        )

    assert "übrige Bundesabgaben" in str(fehler.value)


def test_bundesaggregate_schema_verlangt_positiven_wert() -> None:
    with pytest.raises(ValidationError):
        BundesaggregateDatei.model_validate(
            {
                **_bund_kopf(),
                "zeilen": [
                    _bund_zeile(abgabeart="mineraloelsteuer_lsva"),
                    _bund_zeile(abgabeart="zoelle", betrag_chf=0),
                    _bund_zeile(abgabeart="uebrige_bundesabgaben"),
                ],
            }
        )


def test_jp_und_bund_werden_geladen(fixture_basis: Path) -> None:
    stand = lade_daten("TK", 2023, basis=fixture_basis)

    assert len(stand.jp_aufkommen.zeilen) == 6
    assert len(stand.bundesaggregate.zeilen) == 3
    assert {zeile.abgabeart for zeile in stand.bundesaggregate.zeilen} == {
        "mineraloelsteuer_lsva",
        "zoelle",
        "uebrige_bundesabgaben",
    }


def test_fehlende_jp_gemeinde_bricht_ab(fixture_kopie: Path) -> None:
    pfad = fixture_kopie / "tk" / "2023" / "jp_aufkommen.csv"
    zeilen = [
        zeile
        for zeile in pfad.read_text(encoding="utf-8").splitlines()
        if not zeile.startswith(("gemeinde,gewinn,9002", "gemeinde,kapital,9002"))
    ]
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")

    with pytest.raises(Datenfehler) as ausnahme:
        lade_daten("TK", 2023, basis=fixture_kopie)

    assert "JP-Gemeinde fehlt: Testwil" in str(ausnahme.value)


def test_fehlendes_bundesaggregat_bricht_ab(fixture_kopie: Path) -> None:
    (fixture_kopie / "tk" / "2023" / "bundesaggregate.csv").unlink()

    with pytest.raises(Datenfehler) as ausnahme:
        lade_daten("TK", 2023, basis=fixture_kopie)

    assert "bundesaggregate.csv" in str(ausnahme.value)


def test_anker_abgleich_der_neuen_posten() -> None:
    """FR-016(b),(c): JP und Bundesaggregate sind getrennte Modellfelder."""

    anker = (
        Anker(
            id="jp_gewinn_kanton",
            kategorie="jp",
            ebene="kanton",
            abgabeart="jp_gewinnsteuer",
            modell="jp_gewinn_kanton",
            wert_chf=1_000.0,
            toleranz=0.05,
            quelle="Test",
            jahr=2025,
            stand=date(2026, 11, 29),
            status="belegt",
        ),
        Anker(
            id="mineraloel",
            kategorie="bundesaggregat",
            ebene="bund",
            abgabeart="mineraloelsteuer_lsva",
            modell="mineraloelsteuer_lsva",
            wert_chf=2_000.0,
            toleranz=0.05,
            quelle="Test",
            jahr=2025,
            stand=date(2026, 11, 29),
            status="belegt",
        ),
    )
    datei = AnkerDatei(
        quelle="Test",
        referenzjahr=2025,
        stand=date(2026, 11, 29),
        kanton="ZH",
        zeilen=anker,
    )
    kennzahlen = Kennzahlen(
        pro_person=_leere_totale(),
        jp=JpTotale(
            kanton_gewinn=1_010.0,
            kanton_kapital=0.0,
            gemeinde_gewinn=0.0,
            gemeinde_kapital=0.0,
        ),
        bund=Bundesaggregate(
            zeilen=(
                BundesaggregatZeile(
                    abgabeart="mineraloelsteuer_lsva",
                    betrag_chf=2_500.0,
                    quelle="Test",
                    jahr=2025,
                ),
            )
        ),
    )
    abgleich = gleiche_ab(datei, kennzahlen)

    assert abgleich[0].modellwert == pytest.approx(1_010.0)
    assert abgleich[0].abweichung == pytest.approx(0.01)
    assert abgleich[0].status == "ok"
    assert abgleich[1].modellwert == pytest.approx(2_500.0)
    assert abgleich[1].status == "AUSSERHALB"
