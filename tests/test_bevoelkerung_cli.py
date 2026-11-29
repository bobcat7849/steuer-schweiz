"""CLI-Tests: ``uv run bevoelkerung --bericht`` (FR-013, FR-032)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pytest import CaptureFixture

from steuerschweiz.bevoelkerung.cli import main


def test_cli_gibt_bericht_aus(fixture_basis: Path, capsys: CaptureFixture[str]) -> None:
    code = main(["--basis", str(fixture_basis), "--kanton", "TK", "--jahr", "2023", "--bericht"])

    ausgabe = capsys.readouterr()
    assert code == 0
    assert "Status: validiert" in ausgabe.out
    assert "Dezil 10" in ausgabe.out
    assert "Spitzenschwanz" in ausgabe.out


def test_cli_ohne_bericht_nur_zusammenfassung(
    fixture_basis: Path, capsys: CaptureFixture[str]
) -> None:
    code = main(["--basis", str(fixture_basis), "--kanton", "TK", "--jahr", "2023"])

    ausgabe = capsys.readouterr()
    assert code == 0
    assert "Status validiert" in ausgabe.out
    assert "Dezil 10" not in ausgabe.out


def test_cli_liest_die_projektkonfiguration(
    fixture_kopie: Path, capsys: CaptureFixture[str]
) -> None:
    (fixture_kopie / "projekt.yaml").write_text(
        "kanton: TK\nreferenzjahr: 2023\n", encoding="utf-8"
    )

    code = main(["--basis", str(fixture_kopie)])

    assert code == 0
    assert "Kanton TK" in capsys.readouterr().out


def test_cli_meldet_nicht_validiert_mit_exitcode_1(
    fixture_kopie: Path, capsys: CaptureFixture[str]
) -> None:
    pfad = fixture_kopie / "tk" / "2023" / "bevoelkerung.yaml"
    inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    inhalt["toleranz"]["dezil_anteil"] = 0.0001
    pfad.write_text(yaml.safe_dump(inhalt, allow_unicode=True), encoding="utf-8")

    code = main(["--basis", str(fixture_kopie), "--kanton", "TK", "--jahr", "2023", "--bericht"])

    ausgabe = capsys.readouterr()
    assert code == 1
    assert "NICHT VALIDIERT" in ausgabe.out


def test_cli_verlangt_kanton_und_jahr_gemeinsam(
    fixture_basis: Path, capsys: CaptureFixture[str]
) -> None:
    code = main(["--basis", str(fixture_basis), "--kanton", "TK"])

    assert code == 2
    assert "--kanton und --jahr" in capsys.readouterr().err


def test_cli_meldet_fehlende_generator_datei(
    fixture_kopie: Path, capsys: CaptureFixture[str]
) -> None:
    (fixture_kopie / "tk" / "2023" / "bevoelkerung.yaml").unlink()

    code = main(["--basis", str(fixture_kopie), "--kanton", "TK", "--jahr", "2023"])

    ausgabe = capsys.readouterr()
    assert code == 1
    assert "FEHLER" in ausgabe.err
    assert "Datei fehlt" in ausgabe.err


def test_cli_haushalte_und_seed_ueberschreiben(
    fixture_basis: Path, capsys: CaptureFixture[str]
) -> None:
    code = main(
        [
            "--basis",
            str(fixture_basis),
            "--kanton",
            "TK",
            "--jahr",
            "2023",
            "--haushalte",
            "500",
            "--seed",
            "5",
        ]
    )

    ausgabe = capsys.readouterr()
    # Kleine Stichprobe: die Toleranzen können zufällig reissen; geprüft wird
    # hier nur, dass die Overrides ankommen.
    assert code in (0, 1)
    assert "500 Haushalte" in ausgabe.out
