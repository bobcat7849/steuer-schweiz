"""Generator-Tests: Determinismus, Merkmale, Spitzenschwanz, Gewichte (FR-009–FR-015)."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from steuerschweiz.bevoelkerung import (
    Bevoelkerung,
    BevoelkerungFehler,
    GeneratorDaten,
    erzeuge,
    kalibrierungsziele,
)
from steuerschweiz.bevoelkerung.generator import ZIVILSTAND
from steuerschweiz.bevoelkerung.schema import BevoelkerungKonfiguration
from steuerschweiz.erwerbsstatus import KONFIG_CODES, NICHTERWERBSTATIG, STATUS_CODE


def ordner(basis: Path) -> Path:
    return basis / "tk" / "2023"


def test_gleicher_seed_erzeugt_identische_bevoelkerung(daten: GeneratorDaten) -> None:
    links = erzeuge(daten, seed=7)
    rechts = erzeuge(daten, seed=7)

    for feld in dataclasses.fields(links.haushalte):
        np.testing.assert_array_equal(
            getattr(links.haushalte, feld.name), getattr(rechts.haushalte, feld.name)
        )
    for feld in dataclasses.fields(links.personen):
        np.testing.assert_array_equal(
            getattr(links.personen, feld.name), getattr(rechts.personen, feld.name)
        )
    assert links.dezilgrenzen == rechts.dezilgrenzen


def test_anderer_seed_erzeugt_andere_bevoelkerung(daten: GeneratorDaten) -> None:
    links = erzeuge(daten, seed=7)
    rechts = erzeuge(daten, seed=8)

    assert not np.array_equal(links.haushalte.einkommen, rechts.haushalte.einkommen)


def test_haushalte_und_seed_sind_ueberschreibbar(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten, haushalte=250, seed=3)

    assert len(bev.haushalte.typ) == 250
    assert bev.seed == 3
    assert len(bev.personen.alter) > 250


def test_haushaltstypen_haben_die_konfigurierte_struktur(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten)

    for index, typ in enumerate(daten.konfiguration.haushaltstypen):
        maske = bev.haushalte.typ == index
        assert maske.any()
        assert np.all(bev.haushalte.erwachsene[maske] == typ.erwachsene)
        if typ.kinder[0] == 0:
            assert np.all(bev.haushalte.kinder[maske] >= 1)
        else:
            assert np.all(bev.haushalte.kinder[maske] == 0)


def test_personenalter_und_erwerbsstatus_folgen_den_datendateien(
    daten: GeneratorDaten,
) -> None:
    bev = erzeuge(daten)
    personen = bev.personen
    konfig = daten.konfiguration

    assert np.all(personen.alter[personen.kind] <= konfig.alter.kinder.maximum)
    assert np.all(personen.alter[personen.kind] >= konfig.alter.kinder.minimum)
    assert np.all(personen.alter[~personen.kind] >= konfig.alter.erwachsene.minimum)
    assert np.all(personen.alter[~personen.kind] <= konfig.alter.erwachsene.maximum)
    assert np.all(personen.erwerbsstatus[personen.kind] == NICHTERWERBSTATIG)
    assert set(np.unique(personen.erwerbsstatus[~personen.kind])) == set(STATUS_CODE.values())
    assert abs(np.mean(personen.alter) - konfig.alter.mittel) < 0.1


def test_erwerbsstatus_anteile_der_erwachsenen_entsprechen_der_datei(
    daten: GeneratorDaten,
) -> None:
    bev = erzeuge(daten)
    erwachsene = ~bev.personen.kind
    konfiguration = daten.konfiguration.erwerbsstatus

    # Generator und Engine sprechen dieselben Codes: der Anteil eines Codes
    # wird über die kanonische Tabelle gegen das Konfigurationsfeld geprüft.
    for code, anteil in zip(KONFIG_CODES, konfiguration.anteile, strict=True):
        maske = erwachsene & (bev.personen.erwerbsstatus == code)
        ist = maske.sum() / erwachsene.sum()
        assert abs(ist - anteil) <= daten.konfiguration.toleranz.erwerbsstatus_anteil


def test_zivilstand_und_aquivalenzskala(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten)
    haushalte = bev.haushalte
    personen = bev.personen
    skala = 1.0 + 0.5 * (haushalte.erwachsene - 1) + 0.3 * haushalte.kinder

    np.testing.assert_allclose(haushalte.einkommen, haushalte.aequivalenzeinkommen * skala)
    verheiratet = ZIVILSTAND.index("verheiratet")
    paar = haushalte.erwachsene[personen.haushalt] == 2
    assert np.all(personen.zivilstand[personen.kind] == 0)
    assert np.all(personen.zivilstand[(~personen.kind) & paar] == verheiratet)
    assert np.all(personen.zivilstand[(~personen.kind) & ~paar] == 0)


def test_uebrige_einkuenfte_folgen_dem_a011_anteil_je_dezil(daten: GeneratorDaten) -> None:
    """A-011: die übrigen Einkünfte sind ein *Teil* des Haushaltseinkommens."""

    bev = erzeuge(daten)
    anteile = {zeile.dezil: zeile.anteil for zeile in daten.uebrige_einkuenfte.zeilen}
    erwartet = np.array([anteile[dezil] for dezil in bev.haushalte.ziel_dezil], dtype=np.float64)

    np.testing.assert_allclose(bev.haushalte.uebrige_einkuenfte, bev.haushalte.einkommen * erwartet)
    assert np.all(bev.haushalte.uebrige_einkuenfte >= 0.0)
    # Teil, kein Zuschlag: der Erwerbsrest bleibt positiv (Anteil < 1 im Schema).
    assert np.all(bev.haushalte.uebrige_einkuenfte < bev.haushalte.einkommen)


def test_hochrechnungsgewicht_skaliert_auf_die_kantonsbevoelkerung(
    daten: GeneratorDaten,
) -> None:
    bev = erzeuge(daten)
    personen_gewicht = bev.haushalte.gewicht[bev.personen.haushalt]

    assert personen_gewicht.sum() == pytest.approx(daten.konfiguration.hochrechnung.personen)
    assert bev.gewicht == pytest.approx(
        daten.konfiguration.hochrechnung.personen / len(bev.personen.alter)
    )


def test_spitzenschwanz_hebt_das_oberste_prozent(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten)
    personen = bev.personen.haushalt
    im_schwanz = bev.haushalte.spitzenschwanz[personen]

    assert im_schwanz.mean() == pytest.approx(daten.konfiguration.spitzenschwanz.anteil, abs=0.002)
    dezil_zehn = sorted(daten.verteilung.zeilen, key=lambda zeile: zeile.dezil)[-1]
    schwanz_mittel = bev.haushalte.aequivalenzeinkommen[bev.haushalte.spitzenschwanz].mean()
    assert schwanz_mittel > 2.5 * dezil_zehn.median_chf


def test_spitzenschwanz_faktor_wirkt_auf_das_oberste_prozent(daten: GeneratorDaten) -> None:
    def mit_faktor(faktor: float) -> Bevoelkerung:
        spitzenschwanz = daten.konfiguration.spitzenschwanz.model_copy(update={"faktor": faktor})
        konfiguration = daten.konfiguration.model_copy(update={"spitzenschwanz": spitzenschwanz})
        return erzeuge(dataclasses.replace(daten, konfiguration=konfiguration))

    schwach = mit_faktor(2.0)
    stark = mit_faktor(5.0)

    np.testing.assert_array_equal(schwach.haushalte.spitzenschwanz, stark.haushalte.spitzenschwanz)
    mittel_schwach = schwach.haushalte.aequivalenzeinkommen[schwach.haushalte.spitzenschwanz].mean()
    mittel_stark = stark.haushalte.aequivalenzeinkommen[stark.haushalte.spitzenschwanz].mean()
    assert mittel_stark / mittel_schwach == pytest.approx(2.5, rel=0.05)


def test_gemeindezuteilung_ist_mit_dem_einkommen_korreliert(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten)
    namen = [gemeinde.name for gemeinde in daten.gemeinden]
    dorf = namen.index("Testdorf")
    wil = namen.index("Testwil")

    mittel_dorf = np.mean(
        np.log(bev.haushalte.aequivalenzeinkommen[bev.haushalte.gemeinde == dorf])
    )
    mittel_wil = np.mean(np.log(bev.haushalte.aequivalenzeinkommen[bev.haushalte.gemeinde == wil]))
    assert mittel_wil > mittel_dorf + 0.2

    for index, gemeinde in enumerate(daten.gemeinden):
        anteil = (bev.haushalte.gemeinde == index).mean()
        assert anteil == pytest.approx(gemeinde.anteil, abs=0.02)


def test_ohne_rangkorrelation_ist_die_zuteilung_unabhaengig(daten: GeneratorDaten) -> None:
    gemeinden = daten.konfiguration.gemeinden.model_copy(update={"rangkorrelation": 0.0})
    konfiguration = daten.konfiguration.model_copy(update={"gemeinden": gemeinden})
    bev = erzeuge(dataclasses.replace(daten, konfiguration=konfiguration))

    namen = [gemeinde.name for gemeinde in daten.gemeinden]
    differenz = np.mean(
        np.log(bev.haushalte.aequivalenzeinkommen[bev.haushalte.gemeinde == namen.index("Testwil")])
    ) - np.mean(
        np.log(
            bev.haushalte.aequivalenzeinkommen[bev.haushalte.gemeinde == namen.index("Testdorf")]
        )
    )
    assert abs(differenz) < 0.05


def test_platzhalter_ohne_gemeinde_einkommensdatei(fixture_kopie: Path, daten_laden) -> None:
    (ordner(fixture_kopie) / "gemeinden_einkommen.csv").unlink()
    daten = daten_laden(fixture_kopie)

    assert daten.gemeinde_quelle == "platzhalter"
    assert all(
        gemeinde.anteil == pytest.approx(1 / len(daten.gemeinden)) for gemeinde in daten.gemeinden
    )

    bev = erzeuge(daten, seed=11)
    for index in range(len(daten.gemeinden)):
        assert (bev.haushalte.gemeinde == index).mean() == pytest.approx(
            1 / len(daten.gemeinden), abs=0.02
        )

    # Platzhalter-Rang aus dem Steuerfuss: Testdorf (80) steht über Testwil (120).
    namen = [gemeinde.name for gemeinde in daten.gemeinden]
    mittel_dorf = bev.haushalte.aequivalenzeinkommen[
        bev.haushalte.gemeinde == namen.index("Testdorf")
    ].mean()
    mittel_wil = bev.haushalte.aequivalenzeinkommen[
        bev.haushalte.gemeinde == namen.index("Testwil")
    ].mean()
    assert mittel_dorf > mittel_wil


def test_fehlende_generator_datei_bricht_ab(fixture_kopie: Path, daten_laden) -> None:
    (ordner(fixture_kopie) / "bevoelkerung.yaml").unlink()

    with pytest.raises(BevoelkerungFehler) as ausnahme:
        daten_laden(fixture_kopie)

    assert "Datei fehlt" in str(ausnahme.value)
    assert "bevoelkerung.yaml" in str(ausnahme.value)


def test_fremde_gemeinde_in_der_einkommensdatei_bricht_ab(fixture_kopie: Path, daten_laden) -> None:
    pfad = ordner(fixture_kopie) / "gemeinden_einkommen.csv"
    pfad.write_text(
        pfad.read_text(encoding="utf-8").replace("9001,0.45,60000", "9003,0.45,60000"),
        encoding="utf-8",
    )

    with pytest.raises(BevoelkerungFehler) as ausnahme:
        daten_laden(fixture_kopie)

    assert "Gemeinde fehlt: Testdorf (BFS 9001)" in str(ausnahme.value)


def test_gemeinde_einkommensdatei_kanton_muss_passen(fixture_kopie: Path, daten_laden) -> None:
    pfad = ordner(fixture_kopie) / "gemeinden_einkommen.csv"
    pfad.write_text(
        pfad.read_text(encoding="utf-8").replace("# kanton: TK", "# kanton: ZH"),
        encoding="utf-8",
    )

    with pytest.raises(BevoelkerungFehler) as ausnahme:
        daten_laden(fixture_kopie)

    assert "Kanton ZH" in str(ausnahme.value)


def test_fehlende_einkommensdatei_ohne_platzhalter_bricht_ab(
    fixture_kopie: Path, daten_laden
) -> None:
    (ordner(fixture_kopie) / "gemeinden_einkommen.csv").unlink()
    pfad = ordner(fixture_kopie) / "bevoelkerung.yaml"
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    del inhalt["gemeinden"]["platzhalter"]
    pfad.write_text(yaml.safe_dump(inhalt, allow_unicode=True), encoding="utf-8")

    with pytest.raises(BevoelkerungFehler) as ausnahme:
        daten_laden(fixture_kopie)

    assert "kein Ersatzwert" in str(ausnahme.value)


def test_kanton_muss_zur_datei_passen(fixture_kopie: Path, daten_laden) -> None:
    pfad = ordner(fixture_kopie) / "bevoelkerung.yaml"
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    inhalt["kanton"] = "ZH"
    pfad.write_text(yaml.safe_dump(inhalt, allow_unicode=True), encoding="utf-8")

    with pytest.raises(BevoelkerungFehler) as ausnahme:
        daten_laden(fixture_kopie)

    assert "Kanton ZH" in str(ausnahme.value)


def test_ungueltige_konfiguration_wird_abgelehnt(fixture_basis: Path) -> None:
    pfad = ordner(fixture_basis) / "bevoelkerung.yaml"
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))

    inhalt["spitzenschwanz"]["faktor"] = 7.0
    with pytest.raises(ValidationError):
        BevoelkerungKonfiguration.model_validate(inhalt)

    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    inhalt["haushaltstypen"][0]["anteil"] = 0.5
    with pytest.raises(ValidationError):
        BevoelkerungKonfiguration.model_validate(inhalt)

    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    inhalt["erwerbsstatus"]["unbekannt"] = 0.1
    with pytest.raises(ValidationError):
        BevoelkerungKonfiguration.model_validate(inhalt)


def test_gewinn_schwelle_ist_pflicht(fixture_basis: Path) -> None:
    """Der fachliche Schwellenwert kommt aus der Datendatei (FR-025)."""

    pfad = ordner(fixture_basis) / "bevoelkerung.yaml"
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    del inhalt["gewinn_schwelle_chf"]

    with pytest.raises(ValidationError, match="gewinn_schwelle_chf"):
        BevoelkerungKonfiguration.model_validate(inhalt)


def test_median_null_bricht_das_laden_ab(fixture_kopie: Path, daten_laden) -> None:
    """median > 0 prüft das Schema beim Laden, nicht erst der Generator (D5)."""

    pfad = ordner(fixture_kopie) / "verteilung_einkommen.csv"
    zeilen = pfad.read_text(encoding="utf-8").splitlines()
    for index, zeile in enumerate(zeilen):
        if zeile.startswith("1,"):
            zeilen[index] = "1,0.1,20000,0"
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")

    with pytest.raises(BevoelkerungFehler) as ausnahme:
        daten_laden(fixture_kopie)

    assert "median_chf" in str(ausnahme.value)


def test_testkanton_laeuft_allein_aus_dateien(daten: GeneratorDaten) -> None:
    bev = erzeuge(daten)

    assert daten.konfiguration.kanton == "TK"
    assert daten.konfiguration.referenzjahr == 2023
    assert bev.kanton == "TK"
    assert len(bev.haushalte.typ) == daten.konfiguration.haushalte
    assert len(kalibrierungsziele(daten)) == 41
