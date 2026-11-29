"""Szenario-Artefakt: Schema, Lader, Hash, Version und Vergleich (FR-019–FR-024).

Alle Läufe nutzen den Testkanton ``TK`` aus ``tests/fixtures``; es gibt keine
Assertion gegen ``data/`` (NFR-010). Die Metrik-Arithmetik steht in
``test_metriken.py``; hier geht es um die persistierte Quelle bis zum
Engine-Eingang und um die Rückführbarkeit (NFR-004).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path

import pytest
import yaml

from steuerschweiz.aggregation import fuehre_aus
from steuerschweiz.aggregation.szenario import (
    SzenarioFehler,
    aenderungsliste,
    datenstand_hash,
    engine_szenario,
    erstelle_szenario,
    parameter_hash,
    pruefe_provenienz,
    speichere_szenario,
    vergleiche,
)
from steuerschweiz.cli import bericht_main, main, szenario_main
from steuerschweiz.daten import (
    Datenfehler,
    Datenstand,
    Kalibrierung,
    lade_daten,
    lade_szenario,
    lade_szenario_vorgabe,
)
from steuerschweiz.daten.lader import _ordne_szenario
from steuerschweiz.daten.schema import (
    KALIBRIERUNGSHEBEL,
    Hebel,
    Steuerfuss,
    SzenarioDatei,
    SzenarioGemeinde,
    SzenarioVorgabe,
)

ERSTELLT = datetime(2026, 11, 29, 12, 0)


def _tarife(datenstand: Datenstand) -> list[dict[str, object]]:
    return [tarif.model_dump(mode="json") for tarif in datenstand.tarife.tarife]


def _vorlage(datenstand: Datenstand, *, satz: float = 4.5) -> dict[str, object]:
    tarife = _tarife(datenstand)
    stufen = tarife[0]["stufen"]
    assert isinstance(stufen, list)
    stufen[1]["satz"] = satz
    return {"beschreibung": "Teständerung", "tarife": tarife}


def _schreibe(pfad: Path, inhalt: Mapping[str, object]) -> Path:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(yaml.safe_dump(dict(inhalt), sort_keys=False), encoding="utf-8")
    return pfad


@pytest.fixture
def stand(fixture_basis: Path) -> Datenstand:
    return lade_daten("TK", 2023, basis=fixture_basis)


@pytest.fixture
def vorgabe(stand: Datenstand, tmp_path: Path) -> SzenarioVorgabe:
    pfad = _schreibe(tmp_path / "vorlage.yaml", _vorlage(stand))
    return lade_szenario_vorgabe(pfad)


def test_vorgabe_liest_nur_drehbare_felder(vorgabe: SzenarioVorgabe) -> None:
    assert vorgabe.tarife is not None
    assert [tarif.tarifart for tarif in vorgabe.tarife] == [
        "grundtarif",
        "verheiratetentarif",
    ]
    assert vorgabe.tarife[0].stufen[1].satz == pytest.approx(4.5)
    assert vorgabe.kantonssteuerfuss is None
    assert vorgabe.gemeindesteuerfuesse == ()


def test_unbekanntes_feld_bricht_ab(stand: Datenstand, tmp_path: Path) -> None:
    inhalt = _vorlage(stand)
    inhalt["abzuege"] = []

    with pytest.raises(Datenfehler, match="unbekanntes Feld"):
        lade_szenario_vorgabe(_schreibe(tmp_path / "vorlage.yaml", inhalt))


def test_bundestarif_ist_kein_szenariofeld(stand: Datenstand, tmp_path: Path) -> None:
    inhalt = _vorlage(stand)
    inhalt["bundestarife"] = []

    with pytest.raises(Datenfehler, match="unbekanntes Feld"):
        lade_szenario_vorgabe(_schreibe(tmp_path / "vorlage.yaml", inhalt))


def test_fehlender_pflichtwert_bricht_ab(stand: Datenstand, tmp_path: Path) -> None:
    inhalt = _vorlage(stand)
    tarife = inhalt["tarife"]
    assert isinstance(tarife, list)
    stufen = tarife[0]["stufen"]
    assert isinstance(stufen, list)
    del stufen[1]["satz"]

    with pytest.raises(Datenfehler, match="Pflichtwert fehlt"):
        lade_szenario_vorgabe(_schreibe(tmp_path / "vorlage.yaml", inhalt))


def test_beide_tarifarten_sind_pflicht(stand: Datenstand, tmp_path: Path) -> None:
    inhalt = _vorlage(stand)
    tarife = inhalt["tarife"]
    assert isinstance(tarife, list)
    inhalt["tarife"] = [tarife[0]]

    with pytest.raises(Datenfehler, match="verheiratetentarif fehlt"):
        lade_szenario_vorgabe(_schreibe(tmp_path / "vorlage.yaml", inhalt))


def test_doppelte_gemeinde_bricht_ab(tmp_path: Path) -> None:
    inhalt = {
        "gemeindesteuerfuesse": [
            {"bfs_id": 9001, "einkommen": 85.0, "vermoegen": 85.0},
            {"bfs_id": 9001, "einkommen": 86.0, "vermoegen": 86.0},
        ]
    }

    with pytest.raises(Datenfehler, match="mehrfach"):
        lade_szenario_vorgabe(_schreibe(tmp_path / "vorlage.yaml", inhalt))


def test_leere_aenderung_bricht_ab(tmp_path: Path) -> None:
    with pytest.raises(Datenfehler, match="mindestens eine Änderung"):
        lade_szenario_vorgabe(_schreibe(tmp_path / "vorlage.yaml", {"beschreibung": "leer"}))


def test_parameter_hash_ist_stabil_und_sensibel(stand: Datenstand) -> None:
    links = SzenarioVorgabe.model_validate(_vorlage(stand, satz=4.5))
    rechts = SzenarioVorgabe.model_validate(_vorlage(stand, satz=4.5))
    geaendert = SzenarioVorgabe.model_validate(_vorlage(stand, satz=3.5))

    assert parameter_hash(links) == parameter_hash(rechts)
    assert parameter_hash(links) != parameter_hash(geaendert)
    assert len(parameter_hash(links)) == 64


def test_parameter_hash_ignoriert_die_schreibreihenfolge(stand: Datenstand) -> None:
    inhalt = _vorlage(stand)
    tarife = inhalt["tarife"]
    assert isinstance(tarife, list)
    inhalt["tarife"] = list(reversed(tarife))

    links = SzenarioVorgabe.model_validate(_vorlage(stand))
    rechts = SzenarioVorgabe.model_validate(inhalt)

    assert parameter_hash(links) == parameter_hash(rechts)


def _kalibrierung() -> Kalibrierung:
    return Kalibrierung(
        quelle="Test",
        referenzjahr=2023,
        stand=date(2023, 1, 1),
        kanton="TK",
        verfahren="Test",
        dauer_sekunden=0.0,
        hebel=tuple(
            Hebel(
                id=hebel,
                quelle="Test",
                anker=("a",),
                start=1.0,
                wert=1.0,
                schritte=0,
            )
            for hebel in KALIBRIERUNGSHEBEL
        ),
        protokoll=(),
        befund=(),
    )


def test_datenstand_hash_ist_stabil_und_sensibel(
    stand: Datenstand, fixture_basis: Path, fixture_kopie: Path
) -> None:
    assert datenstand_hash(stand, None) == datenstand_hash(stand, None)
    assert datenstand_hash(stand, None) != datenstand_hash(stand, _kalibrierung())

    pfall = fixture_kopie / "tk" / "2023" / "tarife.yaml"
    pfall.write_text(
        pfall.read_text(encoding="utf-8").replace("stand: 2023-01-01", "stand: 2023-02-01"),
        encoding="utf-8",
    )
    kopie = lade_daten("TK", 2023, basis=fixture_kopie)
    assert datenstand_hash(stand, None) != datenstand_hash(kopie, None)


def test_speichern_laden_und_versionierung(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    vorgabe = SzenarioVorgabe.model_validate(_vorlage(lauf.datenstand))
    datei = erstelle_szenario("reform", vorgabe, lauf, erstellt_am=ERSTELLT)
    ziel = tmp_path / "szenarien" / "reform.yaml"

    gespeichert = speichere_szenario(ziel, datei)
    geladen = lade_szenario("TK", 2023, "reform", fixture_basis, szenarien=tmp_path / "szenarien")

    assert gespeichert.version == 1
    assert geladen.name == "reform"
    assert geladen.version == 1
    assert geladen.parameter_hash == datei.parameter_hash
    assert geladen.datenstand_hash == datei.datenstand_hash
    assert geladen.anzahl_haushalte == 20
    assert geladen.erstellt_am == ERSTELLT

    # Gleiche Parameter, gleicher Datenstand und gleiche Beschreibung: keine neue Version.
    erneut = speichere_szenario(
        ziel, datei.model_copy(update={"erstellt_am": datetime(2026, 12, 1, 8, 0)})
    )
    assert erneut.version == 1
    assert erneut.erstellt_am == ERSTELLT

    # Geänderte Beschreibung: Version steigt (Metadatenstand ändert sich).
    mit_text = speichere_szenario(ziel, datei.model_copy(update={"beschreibung": "präzisiert"}))
    assert mit_text.version == 2

    # Geänderte Parameter: Version steigt erneut.
    geaendert = erstelle_szenario(
        "reform",
        SzenarioVorgabe.model_validate(_vorlage(lauf.datenstand, satz=3.5)),
        lauf,
        erstellt_am=ERSTELLT,
    )
    neu = speichere_szenario(ziel, geaendert)
    assert neu.version == 3
    assert (
        lade_szenario("TK", 2023, "reform", fixture_basis, szenarien=tmp_path / "szenarien").version
        == 3
    )


def test_version_steigt_bei_geaenderter_provenienz(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    datei = erstelle_szenario(
        "reform",
        SzenarioVorgabe.model_validate(_vorlage(lauf.datenstand)),
        lauf,
        erstellt_am=ERSTELLT,
    )
    ziel = tmp_path / "szenarien" / "reform.yaml"
    assert speichere_szenario(ziel, datei).version == 1

    anders = datei.model_copy(update={"seed": 4})
    assert speichere_szenario(ziel, anders).version == 2

    anders = datei.model_copy(update={"anzahl_haushalte": 21})
    assert speichere_szenario(ziel, anders).version == 3


def test_provenienz_prueft_datenstand_und_seed(fixture_basis: Path, tmp_path: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    vorgabe = SzenarioVorgabe.model_validate(_vorlage(lauf.datenstand))
    datei = erstelle_szenario("reform", vorgabe, lauf, erstellt_am=ERSTELLT)

    pruefe_provenienz(datei, lauf)

    with pytest.raises(SzenarioFehler, match="anderen Datenstand"):
        pruefe_provenienz(datei.model_copy(update={"datenstand_hash": "0" * 64}), lauf)
    with pytest.raises(SzenarioFehler, match="Seed"):
        pruefe_provenienz(datei.model_copy(update={"seed": 99}), lauf)
    with pytest.raises(SzenarioFehler, match="Haushalte"):
        pruefe_provenienz(datei.model_copy(update={"anzahl_haushalte": 21}), lauf)


def test_aenderungsliste_listet_nur_abweichungen(stand: Datenstand) -> None:
    inhalt = _vorlage(stand, satz=4.5)
    inhalt["kantonssteuerfuss"] = {"einkommen": 90.0, "vermoegen": 100.0}
    inhalt["gemeindesteuerfuesse"] = [
        {"bfs_id": 9001, "einkommen": 85.0, "vermoegen": 80.0},
        {"bfs_id": 9002, "einkommen": 120.0, "vermoegen": 120.0},
    ]
    vorgabe = SzenarioVorgabe.model_validate(inhalt)

    liste = aenderungsliste(vorgabe, stand)
    texte = [
        f"{eintrag.bereich} {eintrag.schluessel} {eintrag.basis} {eintrag.szenario}"
        for eintrag in liste
    ]

    assert len(liste) == 3
    assert any("ab CHF 10'000" in text and "5.00 %" in text and "4.50 %" in text for text in texte)
    assert any("Kantonssteuerfuss Einkommen" in text for text in texte)
    assert any("Testdorf (BFS 9001) Einkommen" in text for text in texte)
    assert not any("ab CHF 50'000" in text for text in texte)
    assert not any("Testwil" in text for text in texte)


def test_engine_szenario_aendert_nur_drehbare_felder(stand: Datenstand) -> None:
    inhalt = _vorlage(stand, satz=4.5)
    inhalt["kantonssteuerfuss"] = {"einkommen": 90.0, "vermoegen": 100.0}
    inhalt["gemeindesteuerfuesse"] = [{"bfs_id": 9001, "einkommen": 85.0, "vermoegen": 80.0}]
    vorgabe = SzenarioVorgabe.model_validate(inhalt)

    wirksam = engine_szenario(vorgabe, stand).anwenden(stand)

    assert wirksam.tarife.tarife[0].stufen[1].satz == pytest.approx(4.5)
    assert wirksam.steuerfuesse.kantonssteuerfuss.einkommen == pytest.approx(90.0)
    assert wirksam.steuerfuesse.gemeinden[0].einkommen == pytest.approx(85.0)
    assert wirksam.steuerfuesse.gemeinden[1] == stand.steuerfuesse.gemeinden[1]
    assert wirksam.tarife.bundestarife == stand.tarife.bundestarife
    assert wirksam.abzuege == stand.abzuege
    assert wirksam.sozialabgaben == stand.sozialabgaben


def test_vergleich_auf_fixture_skaliert_jp_und_laesst_sozialabgaben_unberuehrt(
    fixture_basis: Path,
) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=40, seed=7)
    inhalt = _vorlage(lauf.datenstand, satz=4.5)
    inhalt["kantonssteuerfuss"] = {"einkommen": 110.0, "vermoegen": 100.0}
    datei = erstelle_szenario(
        "reform", SzenarioVorgabe.model_validate(inhalt), lauf, erstellt_am=ERSTELLT
    )

    ergebnis = vergleiche(lauf, datei)

    assert len(ergebnis.metriken.dezile) == 10
    assert sum(
        eintrag.aufkommen for eintrag in ergebnis.metriken.aufkommen_szenario
    ) == pytest.approx(ergebnis.messung.summe_pro_person)
    assert sum(eintrag.anteil for eintrag in ergebnis.metriken.aufkommen_szenario) == pytest.approx(
        1.0
    )
    assert ergebnis.messung.jp.kanton_gewinn == pytest.approx(lauf.jp.kanton_gewinn * 1.10)
    assert ergebnis.metriken.einnahmen.zeile("ahv_an").delta == pytest.approx(0.0)
    assert ergebnis.metriken.einnahmen.zeile("kanton_einkommen").delta != 0.0
    assert lauf.gewinn_schwelle_chf == pytest.approx(1.0)
    assert ergebnis.metriken.gewinn_verlierer.schwelle == lauf.gewinn_schwelle_chf
    assert ergebnis.metriken.gewinn_verlierer.gesamt.anzahl == lauf.anzahl_haushalte
    assert ergebnis.aenderungen


def test_cli_legt_szenario_an_und_laedt_es_wieder(
    fixture_basis: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    vorlage = _schreibe(
        tmp_path / "vorlage.yaml", _vorlage(lade_daten("TK", 2023, basis=fixture_basis))
    )
    szenarien = tmp_path / "szenarien"
    ergebnisse = tmp_path / "ergebnisse"
    gemeinsam = [
        "--kanton",
        "TK",
        "--jahr",
        "2023",
        "--basis",
        str(fixture_basis),
        "--haushalte",
        "20",
        "--seed",
        "3",
        "--szenarien",
        str(szenarien),
        "--ergebnisse",
        str(ergebnisse),
        "--name",
        "reform",
    ]

    assert szenario_main([*gemeinsam, "--datei", str(vorlage)]) == 0
    ausgabe = capsys.readouterr().out
    assert "Szenario 'reform'" in ausgabe
    assert (szenarien / "reform.yaml").is_file()
    assert (ergebnisse / "tk" / "2023" / "szenario-reform-v1.md").is_file()

    assert szenario_main([*gemeinsam, "--laden"]) == 0
    assert "Szenario 'reform'" in capsys.readouterr().out

    assert (
        bericht_main(
            [
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_basis),
                "--haushalte",
                "20",
                "--szenarien",
                str(szenarien),
                "--ergebnisse",
                str(ergebnisse),
                "--szenario",
                "reform",
            ]
        )
        == 0
    )
    assert "Bericht:" in capsys.readouterr().out


def test_cli_laden_ist_mit_allen_aenderungsflags_exklusiv(
    fixture_basis: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for zusatz in (
        ["--datei", "x.yaml"],
        ["--tarifstufe", "grundtarif:10000:4.5"],
        ["--gemeindesteuerfuss", "9001:85:80"],
        ["--kantonssteuerfuss-einkommen", "95"],
        ["--kantonssteuerfuss-vermoegen", "95"],
        ["--beschreibung", "x"],
    ):
        with pytest.raises(SystemExit) as fehler:
            szenario_main(
                [
                    "--kanton",
                    "TK",
                    "--jahr",
                    "2023",
                    "--basis",
                    str(fixture_basis),
                    "--laden",
                    "--name",
                    "reform",
                    "--szenarien",
                    str(tmp_path / "szenarien"),
                    *zusatz,
                ]
            )
        assert fehler.value.code == 2
        assert "nicht kombinierbar" in capsys.readouterr().err


def test_cli_bricht_bei_abweichender_haushaltszahl_ab(
    fixture_basis: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    szenarien = tmp_path / "szenarien"
    ergebnisse = tmp_path / "ergebnisse"
    gemeinsam = [
        "--kanton",
        "TK",
        "--jahr",
        "2023",
        "--basis",
        str(fixture_basis),
        "--szenarien",
        str(szenarien),
        "--ergebnisse",
        str(ergebnisse),
        "--name",
        "reform",
    ]
    assert (
        szenario_main(
            [
                *gemeinsam,
                "--haushalte",
                "20",
                "--seed",
                "3",
                "--datei",
                str(
                    _schreibe(
                        tmp_path / "vorlage.yaml",
                        _vorlage(lade_daten("TK", 2023, basis=fixture_basis)),
                    )
                ),
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        szenario_main(
            [
                *gemeinsam,
                "--haushalte",
                "21",
                "--seed",
                "3",
                "--laden",
            ]
        )
        == 1
    )
    assert "Haushalte" in capsys.readouterr().err


def test_szenario_feldreihenfolge_ist_strict(fixture_basis: Path) -> None:
    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=20, seed=3)
    datei = erstelle_szenario(
        "reform",
        SzenarioVorgabe.model_validate(_vorlage(lauf.datenstand)),
        lauf,
        erstellt_am=ERSTELLT,
    )
    inhalt = datei.model_dump(mode="json")
    assert "anzahl_haushalte" in _ordne_szenario(inhalt)

    fremd = dict(inhalt)
    fremd["unbekannt"] = 1
    with pytest.raises(ValueError, match="unbekannte Felder"):
        _ordne_szenario(fremd)

    fehlend = dict(inhalt)
    del fehlend["seed"]
    with pytest.raises(ValueError, match="fehlende Felder"):
        _ordne_szenario(fehlend)


def test_bericht_vergleicht_mehrere_szenarien(
    fixture_basis: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    szenarien = tmp_path / "szenarien"
    ergebnisse = tmp_path / "ergebnisse"
    gemeinsam = [
        "--kanton",
        "TK",
        "--jahr",
        "2023",
        "--basis",
        str(fixture_basis),
        "--haushalte",
        "20",
        "--seed",
        "3",
        "--szenarien",
        str(szenarien),
        "--ergebnisse",
        str(ergebnisse),
    ]
    assert (
        szenario_main([*gemeinsam, "--name", "senkung", "--kantonssteuerfuss-einkommen", "95"]) == 0
    )
    assert (
        szenario_main([*gemeinsam, "--name", "erhoehung", "--kantonssteuerfuss-einkommen", "105"])
        == 0
    )
    capsys.readouterr()

    assert (
        bericht_main(
            [
                *gemeinsam,
                "--szenario",
                "senkung",
                "--szenario",
                "erhoehung",
            ]
        )
        == 0
    )
    vergleich = ergebnisse / "tk" / "2023" / "vergleich.md"
    assert vergleich.is_file()
    text = vergleich.read_text(encoding="utf-8")
    assert "Szenarien im Vergleich — Kanton TK 2023" in text
    assert "senkung" in text
    assert "erhoehung" in text


def test_cli_bricht_bei_nicht_drehbarem_feld_ab(
    fixture_basis: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inhalt = _vorlage(lade_daten("TK", 2023, basis=fixture_basis))
    inhalt["abzuege"] = []
    vorlage = _schreibe(tmp_path / "vorlage.yaml", inhalt)

    assert (
        szenario_main(
            [
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_basis),
                "--haushalte",
                "20",
                "--seed",
                "3",
                "--name",
                "reform",
                "--datei",
                str(vorlage),
                "--szenarien",
                str(tmp_path / "szenarien"),
                "--ergebnisse",
                str(tmp_path / "ergebnisse"),
            ]
        )
        == 1
    )
    assert "unbekanntes Feld" in capsys.readouterr().err


def test_simuliere_schreibt_baseline_bericht(
    fixture_basis: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        main(
            [
                "--kanton",
                "TK",
                "--jahr",
                "2023",
                "--basis",
                str(fixture_basis),
                "--haushalte",
                "20",
                "--seed",
                "3",
                "--bericht",
                "--ergebnisse",
                str(tmp_path / "ergebnisse"),
            ]
        )
        == 0
    )
    assert "Markdown-Bericht:" in capsys.readouterr().out
    assert (tmp_path / "ergebnisse" / "tk" / "2023" / "baseline.md").is_file()


def test_artefakt_lehnt_unbekanntes_feld_ab(vorgabe: SzenarioVorgabe, stand: Datenstand) -> None:
    inhalt = {
        "name": "reform",
        "kanton": "TK",
        "referenzjahr": 2023,
        "beschreibung": "",
        "erstellt_am": "2026-11-29T12:00:00",
        "version": 1,
        "parameter_hash": "a" * 64,
        "datenstand_hash": "b" * 64,
        "seed": 3,
        "anzahl_haushalte": 20,
        "kalibrierung": "unkalibriert",
        "tarife": [tarif.model_dump(mode="json") for tarif in vorgabe.tarife or ()],
        "bundestarife": [],
    }

    with pytest.raises(ValueError, match="bundestarife"):
        SzenarioDatei.model_validate(inhalt)


def test_szenario_gemeinde_ist_schmal_und_steuerfuss_vollstaendig() -> None:
    with pytest.raises(ValueError):
        SzenarioGemeinde.model_validate({"bfs_id": 9001, "einkommen": 85.0})
    with pytest.raises(ValueError):
        Steuerfuss.model_validate({"einkommen": 90.0})
