"""Lader-Tests: alle Dateiarten, Pflichtwert-Abbruch, kein Teilresultat, Determinismus."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from steuerschweiz.daten.lader import Datenfehler, lade_daten
from steuerschweiz.daten.schema import Datenstand


def lade(pfad: Path) -> Datenstand:
    return lade_daten("TK", 2023, basis=pfad)


def lies_yaml(pfad: Path) -> dict[str, Any]:
    return yaml.safe_load(pfad.read_text(encoding="utf-8"))


def schreibe_yaml(pfad: Path, inhalt: object) -> None:
    pfad.write_text(yaml.safe_dump(inhalt, allow_unicode=True), encoding="utf-8")


def ordner(pfad: Path) -> Path:
    return pfad / "tk" / "2023"


def test_laedt_zweiten_kanton_allein_aus_dateien(fixture_basis: Path) -> None:
    stand = lade(fixture_basis)

    assert stand.kanton == "TK"
    assert stand.referenzjahr == 2023
    assert len(stand.steuerfuesse.gemeinden) == 2
    assert stand.steuerfuesse.kantonssteuerfuss.einkommen == 100
    assert stand.tarife.tarife[0].stufen[1].ab == 10000
    assert [tarif.tarifart for tarif in stand.bundestarife] == [
        "grundtarif",
        "verheiratetentarif",
    ]
    assert len(stand.verteilung.zeilen) == 10
    assert len(stand.konsumquoten.zeilen) == 30


def test_laedt_sozialabgaben_vermoegen_und_uebrige_einkuenfte(fixture_basis: Path) -> None:
    stand = lade(fixture_basis)

    assert stand.sozialabgaben.referenzjahr == 2023
    assert [beitrag.id for beitrag in stand.sozialabgaben.beitraege] == [
        "ahv_iv_eo",
        "alv",
        "uvg",
        "ktg",
    ]
    assert stand.vermoegenstarif.status == "platzhalter"
    assert [zeile.klasse for zeile in stand.vermoegensverteilung.zeilen] == [1, 2, 3]
    dezile = [zeile.dezil for zeile in stand.verteilung_uebrige_einkuenfte.zeilen]
    assert dezile == list(range(1, 11))


def test_wiedereinlesen_ist_deterministisch(fixture_basis: Path) -> None:
    assert lade(fixture_basis) == lade(fixture_basis)


def test_quellen_nennen_quelle_jahr_und_stand(fixture_basis: Path) -> None:
    stand = lade(fixture_basis)

    assert [quelle.datei for quelle in stand.quellen] == [
        "tarife.yaml",
        "steuerfuesse.yaml",
        "abzuege.yaml",
        "verteilung_einkommen.csv",
        "konsumquoten.csv",
        "gemeinden_erwartet.csv",
        "sozialabgaben.yaml",
        "vermoegenstarif.yaml",
        "verteilung_vermoegen.csv",
        "verteilung_uebrige_einkuenfte.csv",
        "verrechnungssteuer.yaml",
        "jp_aufkommen.csv",
        "bundesaggregate.csv",
    ]
    for quelle in stand.quellen:
        assert quelle.quelle
        assert quelle.referenzjahr == 2023
        assert quelle.stand.isoformat() == "2023-01-01"


def test_pflichtwertluecke_bricht_ab_und_nennt_position(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "steuerfuesse.yaml"
    inhalt = lies_yaml(pfad)
    del inhalt["gemeinden"][0]["einkommen"]
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    fehler = ausnahme.value.fehler
    assert len(fehler) == 1
    assert fehler[0].position == "gemeinden.0.einkommen"
    assert fehler[0].meldung == "Pflichtwert fehlt"
    assert "steuerfuesse.yaml" in str(fehler[0])


def test_fehlende_datei_bricht_ab(fixture_kopie: Path) -> None:
    (ordner(fixture_kopie) / "tarife.yaml").unlink()

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "Datei fehlt" in str(ausnahme.value)
    assert "tarife.yaml" in str(ausnahme.value)


def test_fehlende_engine_datei_bricht_ab(fixture_kopie: Path) -> None:
    (ordner(fixture_kopie) / "sozialabgaben.yaml").unlink()

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "sozialabgaben.yaml" in str(ausnahme.value)
    assert "Datei fehlt" in str(ausnahme.value)


def test_fehlende_bemessungsgrenze_bricht_ab(fixture_kopie: Path) -> None:
    """Kein stiller Default: jede Grenze steht ausdrücklich in der Datei (FR-029)."""

    pfad = ordner(fixture_kopie) / "sozialabgaben.yaml"
    inhalt = lies_yaml(pfad)
    del inhalt["beitraege"][0]["mindestlohn"]
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "mindestlohn" in str(ausnahme.value)
    assert "Pflichtwert fehlt" in str(ausnahme.value)


def test_fehlender_beitrag_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "sozialabgaben.yaml"
    inhalt = lies_yaml(pfad)
    inhalt["beitraege"] = [beitrag for beitrag in inhalt["beitraege"] if beitrag["id"] != "alv"]
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "ALV" in str(ausnahme.value)


def test_vermoegensverteilung_mit_falscher_anteilssumme_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "verteilung_vermoegen.csv"
    pfad.write_text(
        pfad.read_text(encoding="utf-8").replace("2,0.30,100000", "2,0.10,100000"),
        encoding="utf-8",
    )

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "nicht auf 1" in str(ausnahme.value)


def test_alle_fehler_werden_zeilenweise_gesammelt(fixture_kopie: Path) -> None:
    tarifpfad = ordner(fixture_kopie) / "tarife.yaml"
    tarife = lies_yaml(tarifpfad)
    tarife["tarife"][0]["stufen"][2]["satz"] = 150
    schreibe_yaml(tarifpfad, tarife)

    steuerfusspfad = ordner(fixture_kopie) / "steuerfuesse.yaml"
    steuerfuesse = lies_yaml(steuerfusspfad)
    del steuerfuesse["gemeinden"][1]["vermoegen"]
    schreibe_yaml(steuerfusspfad, steuerfuesse)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    fehler = ausnahme.value.fehler
    assert len(fehler) == 2
    assert len(str(ausnahme.value).splitlines()) == 2
    assert any("100" in eintrag.meldung for eintrag in fehler)
    assert any("vermoegen" in eintrag.position for eintrag in fehler)


def test_fallender_tarifsatz_bricht_import_nicht_ab(fixture_kopie: Path) -> None:
    # Keine Monotonieprüfung: der amtliche Bundestarif fällt am oberen Rand.
    pfad = ordner(fixture_kopie) / "tarife.yaml"
    inhalt = lies_yaml(pfad)
    inhalt["tarife"][0]["stufen"][2]["satz"] = 1
    schreibe_yaml(pfad, inhalt)

    stand = lade(fixture_kopie)

    assert stand.tarife.tarife[0].stufen[2].satz == 1


def test_technischer_zinssatz_wird_unveraendert_durchgereicht(fixture_basis: Path) -> None:
    """350 ist ein Prozentwert des Exports, kein anwendbarer Satz (FR-026)."""

    stand = lade_daten("ZH", 2025, basis=fixture_basis / "engine")
    abzuege = stand.abzuege
    kanton = [abzug for abzug in abzuege.abzuege_kanton if abzug.id.startswith("MaxTechn")]
    bund = [abzug for abzug in abzuege.abzuege_bund if abzug.id.startswith("MaxTechn")]

    assert kanton[0].prozent == 350.0
    assert bund[0].prozent == 350.0


def test_referenzjahr_muss_zum_ordner_passen(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "tarife.yaml"
    inhalt = lies_yaml(pfad)
    inhalt["referenzjahr"] = 2022
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert any(eintrag.position == "referenzjahr" for eintrag in ausnahme.value.fehler)


def test_kanton_muss_zur_datei_passen(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "abzuege.yaml"
    inhalt = lies_yaml(pfad)
    inhalt["kanton"] = "ZH"
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert any(eintrag.position == "kanton" for eintrag in ausnahme.value.fehler)


def test_engine_datei_kanton_muss_passen(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "vermoegenstarif.yaml"
    inhalt = lies_yaml(pfad)
    inhalt["kanton"] = "BE"
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert any(eintrag.position == "kanton" for eintrag in ausnahme.value.fehler)


def test_kaputtes_yaml_bricht_ab(fixture_kopie: Path) -> None:
    (ordner(fixture_kopie) / "tarife.yaml").write_text("tarife: [\n", encoding="utf-8")

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "Zeile" in str(ausnahme.value)


def test_verteilung_ohne_dezil_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "verteilung_einkommen.csv"
    zeilen = pfad.read_text(encoding="utf-8").splitlines()
    pfad.write_text("\n".join(zeilen[:-1]) + "\n", encoding="utf-8")

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "Dezil" in str(ausnahme.value)


def test_uebrige_einkuenfte_ohne_dezil_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "verteilung_uebrige_einkuenfte.csv"
    zeilen = pfad.read_text(encoding="utf-8").splitlines()
    pfad.write_text("\n".join(zeilen[:-1]) + "\n", encoding="utf-8")

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "Dezil" in str(ausnahme.value)


def test_unbekannte_csv_spalte_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "verteilung_einkommen.csv"
    inhalt = pfad.read_text(encoding="utf-8")
    pfad.write_text(
        inhalt.replace(
            "dezil,anteil,mittel_chf,median_chf", "dezil,anteil,mittel_chf,median_chf,tippfehler"
        ),
        encoding="utf-8",
    )

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "tippfehler" in str(ausnahme.value)


def test_konsumquoten_sind_vollstaendig_und_tragen_saetze(fixture_basis: Path) -> None:
    """FR-005: 30 Pflichtzeilen plus MWST-Sätze und Skalierungsfaktoren."""

    stand = lade(fixture_basis)
    konsumquoten = stand.konsumquoten

    assert len(konsumquoten.zeilen) == 30
    assert {(zeile.dezil, zeile.satzgruppe) for zeile in konsumquoten.zeilen} == {
        (dezil, satzgruppe)
        for dezil in range(1, 11)
        for satzgruppe in ("normal", "reduktion", "sonder")
    }
    assert konsumquoten.mwst_satz_normal == pytest.approx(8.1)
    assert konsumquoten.mwst_satz_reduktion == pytest.approx(2.6)
    assert konsumquoten.mwst_satz_sonder == pytest.approx(3.8)
    assert konsumquoten.skalierungsfaktor_normal == pytest.approx(1.0)


def test_konsumquote_ueber_eins_ist_zulaessig(fixture_kopie: Path) -> None:
    """E-006: Entsparen wird nicht gedeckelt."""

    pfad = ordner(fixture_kopie) / "konsumquoten.csv"
    pfad.write_text(
        pfad.read_text(encoding="utf-8").replace("1,normal,0.72", "1,normal,1.20", 1),
        encoding="utf-8",
    )

    stand = lade(fixture_kopie)

    assert stand.konsumquoten.zeilen[0].quote == pytest.approx(1.20)


def test_konsumquoten_ohne_satzgruppe_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "konsumquoten.csv"
    zeilen = [
        zeile
        for zeile in pfad.read_text(encoding="utf-8").splitlines()
        if not zeile.startswith("1,sonder")
    ]
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "jedes Dezil" in str(ausnahme.value)


def test_konsumquoten_mit_steigender_summe_brechen_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "konsumquoten.csv"
    inhalt = pfad.read_text(encoding="utf-8").replace("2,normal,0.65", "2,normal,0.90", 1)
    pfad.write_text(inhalt, encoding="utf-8")

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "darf nicht unter" in str(ausnahme.value)


def test_verrechnungssteuer_satz_wird_gelesen(fixture_basis: Path) -> None:
    stand = lade(fixture_basis)

    assert stand.verrechnungssteuer.satz == pytest.approx(35.0)
    assert stand.verrechnungssteuer.satz_anteil == pytest.approx(0.35)


def test_projektkonfiguration_wird_gelesen(fixture_kopie: Path) -> None:
    from steuerschweiz.daten.lader import lade_projekt

    (fixture_kopie / "projekt.yaml").write_text(
        "kanton: TK\nreferenzjahr: 2023\n", encoding="utf-8"
    )

    projekt = lade_projekt(fixture_kopie / "projekt.yaml")

    assert projekt.kanton == "TK"
    assert projekt.referenzjahr == 2023


def test_fehlende_gemeinde_bricht_mit_namen_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "steuerfuesse.yaml"
    inhalt = lies_yaml(pfad)
    inhalt["gemeinden"] = [
        gemeinde for gemeinde in inhalt["gemeinden"] if gemeinde["name"] != "Testwil"
    ]
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "Gemeinde fehlt: Testwil (BFS 9002)" in str(ausnahme.value)


def test_unerwartete_gemeinde_bricht_ab(fixture_kopie: Path) -> None:
    pfad = ordner(fixture_kopie) / "steuerfuesse.yaml"
    inhalt = lies_yaml(pfad)
    inhalt["gemeinden"].append(
        {"bfs_id": 9003, "name": "Testhausen", "einkommen": 90, "vermoegen": 90}
    )
    schreibe_yaml(pfad, inhalt)

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "unerwartete Gemeinde: Testhausen (BFS 9003)" in str(ausnahme.value)


def test_fehlende_gemeindeliste_bricht_ab(fixture_kopie: Path) -> None:
    (ordner(fixture_kopie) / "gemeinden_erwartet.csv").unlink()

    with pytest.raises(Datenfehler) as ausnahme:
        lade(fixture_kopie)

    assert "gemeinden_erwartet.csv" in str(ausnahme.value)
