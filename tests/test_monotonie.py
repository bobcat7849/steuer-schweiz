"""Monotonieprüfung der Tarifstufen (FR-026(b), Abbruch nach FR-026(a))."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from steuerschweiz.daten.schema import Tarif, Tarifstufe, pruefe_tarifstufen


def test_monotone_stufen_sind_gueltig() -> None:
    stufen = (
        Tarifstufe(ab=0, satz=0),
        Tarifstufe(ab=10000, satz=5),
        Tarifstufe(ab=50000, satz=10),
    )

    pruefe_tarifstufen(stufen)


def test_grenze_muss_steigen() -> None:
    stufen = (Tarifstufe(ab=0, satz=0), Tarifstufe(ab=10000, satz=5), Tarifstufe(ab=10000, satz=6))

    with pytest.raises(ValueError, match="liegt nicht über"):
        pruefe_tarifstufen(stufen)


def test_satz_darf_nicht_fallen() -> None:
    stufen = (Tarifstufe(ab=0, satz=5), Tarifstufe(ab=10000, satz=4))

    with pytest.raises(ValueError, match="fällt"):
        pruefe_tarifstufen(stufen)


def test_erste_stufe_beginnt_bei_null() -> None:
    stufen = (Tarifstufe(ab=5000, satz=0), Tarifstufe(ab=10000, satz=5))

    with pytest.raises(ValueError, match="bei 0 beginnen"):
        pruefe_tarifstufen(stufen)


def test_import_bricht_bei_nicht_monotonem_tarif_ab() -> None:
    with pytest.raises(ValidationError, match="fällt"):
        Tarif.model_validate(
            {
                "name": "Kaputt",
                "tarifart": "grundtarif",
                "stufen": [
                    {"ab": 0, "satz": 10},
                    {"ab": 10000, "satz": 5},
                ],
            }
        )
