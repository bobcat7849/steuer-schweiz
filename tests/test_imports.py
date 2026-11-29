"""Frische-Interpreter-Importe: kein Zyklus zwischen Kalibrierung und Aggregation."""

from __future__ import annotations

import subprocess
import sys


def _importiere(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_messung_zuerst_importieren_ist_zyklenfrei() -> None:
    ergebnis = _importiere(
        "import steuerschweiz.aggregation.messung; "
        "import steuerschweiz.aggregation.lauf; "
        "import steuerschweiz.kalibrierung; "
        "import steuerschweiz.kalibrierung.verfahren; "
        "import steuerschweiz.cli"
    )

    assert ergebnis.returncode == 0, ergebnis.stderr


def test_verfahren_zuerst_importieren_ist_zyklenfrei() -> None:
    ergebnis = _importiere(
        "import steuerschweiz.kalibrierung.verfahren; "
        "import steuerschweiz.aggregation.messung; "
        "import steuerschweiz.aggregation.lauf"
    )

    assert ergebnis.returncode == 0, ergebnis.stderr


def test_verfahren_wird_nicht_im_paket_vorgezogen() -> None:
    ergebnis = _importiere(
        "import steuerschweiz.kalibrierung as k; "
        "assert not hasattr(k, 'verfahren'), 'verfahren ist eager importiert'"
    )

    assert ergebnis.returncode == 0, ergebnis.stderr
