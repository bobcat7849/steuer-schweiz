"""CLI-Tests: ``uv run validate`` prüft, meldet und bricht ab (FR-026, FR-029)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pytest import CaptureFixture

from steuerschweiz.daten.cli import main


def test_cli_meldet_gueltigen_datenstand(fixture_kopie: Path, capsys: CaptureFixture[str]) -> None:
    (fixture_kopie / "projekt.yaml").write_text(
        "kanton: TK\nreferenzjahr: 2023\n", encoding="utf-8"
    )

    code = main(["--basis", str(fixture_kopie)])

    ausgabe = capsys.readouterr()
    assert code == 0
    assert "Datenstand gültig: Kanton TK, Referenzjahr 2023." in ausgabe.out
    assert "tarife.yaml" in ausgabe.out
    assert "WARNUNG konsumquoten.csv" in ausgabe.out


def test_cli_bricht_bei_fehler_ab(fixture_kopie: Path, capsys: CaptureFixture[str]) -> None:
    pfad = fixture_kopie / "tk" / "2023" / "steuerfuesse.yaml"
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    del inhalt["gemeinden"][0]["einkommen"]
    pfad.write_text(yaml.safe_dump(inhalt), encoding="utf-8")

    code = main(["--basis", str(fixture_kopie), "--kanton", "TK", "--jahr", "2023"])

    ausgabe = capsys.readouterr()
    assert code == 1
    assert "FEHLER" in ausgabe.err
    assert "einkommen" in ausgabe.err
    assert "kein Datenstand erzeugt" in ausgabe.err
    assert ausgabe.out == ""


def test_cli_verlangt_kanton_und_jahr_gemeinsam(fixture_kopie: Path) -> None:
    code = main(["--basis", str(fixture_kopie), "--kanton", "TK"])

    assert code == 2


def test_cli_prueft_die_generatorparameter(
    fixture_kopie: Path, capsys: CaptureFixture[str]
) -> None:
    """M1: ``validate`` deckt auch bevoelkerung.yaml ab."""

    (fixture_kopie / "projekt.yaml").write_text(
        "kanton: TK\nreferenzjahr: 2023\n", encoding="utf-8"
    )

    code = main(["--basis", str(fixture_kopie)])

    ausgabe = capsys.readouterr()
    assert code == 0
    assert "Generatorparameter gültig: bevoelkerung.yaml" in ausgabe.out


def test_cli_bricht_bei_fehlender_bevoelkerung_ab(
    fixture_kopie: Path, capsys: CaptureFixture[str]
) -> None:
    (fixture_kopie / "tk" / "2023" / "bevoelkerung.yaml").unlink()

    code = main(["--basis", str(fixture_kopie), "--kanton", "TK", "--jahr", "2023"])

    ausgabe = capsys.readouterr()
    assert code == 1
    assert "bevoelkerung.yaml" in ausgabe.err
    assert "Datei fehlt" in ausgabe.err
    assert "Generator-Daten" in ausgabe.err
