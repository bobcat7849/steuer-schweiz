"""Kalibrierungs-Hebel: Wirkung ausschliesslich über die Modell-Inputs (FR-016(f), OD-04)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from steuerschweiz.bevoelkerung import GeneratorDaten, als_engine_eingabe, erzeuge
from steuerschweiz.daten import lade_daten
from steuerschweiz.daten.schema import (
    KALIBRIERUNGSHEBEL,
    Datenstand,
    Hebel,
    Kalibrierung,
)
from steuerschweiz.engine import Szenario, simuliere
from steuerschweiz.kalibrierung import (
    skaliere_einkommensverteilung,
    skaliere_konsumquoten,
    wende_an,
)


def _kalibrierung(faktoren: dict[str, float]) -> Kalibrierung:
    return Kalibrierung(
        quelle="Test",
        referenzjahr=2025,
        stand=date(2025, 1, 1),
        kanton="ZH",
        verfahren="Test",
        dauer_sekunden=0.0,
        hebel=tuple(
            Hebel(
                id=hebel,
                quelle="Test",
                anker=("a",),
                start=1.0,
                wert=faktoren.get(hebel, 1.0),
                schritte=0,
            )
            for hebel in KALIBRIERUNGSHEBEL
        ),
        protokoll=(),
        befund=(),
    )


def test_konsumquoten_hebel_wirkt_ueber_die_quote(
    datenstand: Datenstand, bevoelkerung_bauen
) -> None:
    """Der MWST-Faktor ändert die Konsumquote und damit Konsum und MWST gemeinsam."""

    bevoelkerung = bevoelkerung_bauen(einkommen=[(90_000.0, 0.0)], dezil=[5])
    basis = simuliere(Szenario.baseline(), datenstand, bevoelkerung)

    skaliert = skaliere_konsumquoten(
        datenstand.konsumquoten, {"normal": 1.5, "reduktion": 1.0, "sonder": 1.0}
    )
    kalibriert = datenstand.model_copy(update={"konsumquoten": skaliert})
    neu = simuliere(Szenario.baseline(), kalibriert, bevoelkerung)

    assert skaliert.skalierungsfaktor_normal == pytest.approx(1.5)
    for zeile in skaliert.zeilen:
        original = next(
            eintrag
            for eintrag in datenstand.konsumquoten.zeilen
            if (eintrag.dezil, eintrag.satzgruppe) == (zeile.dezil, zeile.satzgruppe)
        )
        erwartet = original.quote * (1.5 if zeile.satzgruppe == "normal" else 1.0)
        assert zeile.quote == pytest.approx(erwartet)

    assert neu.haushalte.mwst_normal == pytest.approx(basis.haushalte.mwst_normal * 1.5)
    assert neu.haushalte.mwst_reduktion == pytest.approx(basis.haushalte.mwst_reduktion)
    assert neu.haushalte.konsum > basis.haushalte.konsum
    # Nur die MWST-Quelle ändert sich; die Einkommenssteuer bleibt unberührt.
    assert neu.haushalte.steuern == pytest.approx(basis.haushalte.steuern)


def test_verteilungs_hebel_wirkt_ueber_die_verteilung(
    daten: GeneratorDaten, fixture_basis: Path
) -> None:
    """Der Verteilungs-Hebel verschiebt Einkommen und Steuern gemeinsam."""

    links = erzeuge(daten, haushalte=600, seed=7)
    kalibriert = replace(daten, verteilung=skaliere_einkommensverteilung(daten.verteilung, 1.5))
    rechts = erzeuge(kalibriert, haushalte=600, seed=7)

    np.testing.assert_allclose(rechts.haushalte.einkommen, links.haushalte.einkommen * 1.5)
    np.testing.assert_allclose(
        rechts.haushalte.uebrige_einkuenfte, links.haushalte.uebrige_einkuenfte * 1.5
    )

    stand = lade_daten("TK", 2023, basis=fixture_basis)
    basis = simuliere(Szenario.baseline(), stand, als_engine_eingabe(links))
    neu = simuliere(Szenario.baseline(), stand, als_engine_eingabe(rechts))

    steuern_basis = float(basis.haushalte.steuern.sum())
    steuern_neu = float(neu.haushalte.steuern.sum())
    assert steuern_neu > steuern_basis
    # Kein Anker-Multiplikator: die Steuersumme ist nicht exakt 1,5-mal so gross.
    assert steuern_neu != pytest.approx(steuern_basis * 1.5)
    # Die Quelle ist die Verteilung selbst, nicht das Ankerfeld.
    assert kalibriert.verteilung.zeilen[0].mittel_chf == pytest.approx(
        daten.verteilung.zeilen[0].mittel_chf * 1.5
    )


def test_wende_an_laesst_die_geladenen_daten_unveraendert(
    daten: GeneratorDaten, fixture_basis: Path
) -> None:
    stand = lade_daten("TK", 2023, basis=fixture_basis)
    original_mittel = daten.verteilung.zeilen[0].mittel_chf
    original_quote = stand.konsumquoten.zeilen[0].quote

    kalibrierung = _kalibrierung(
        {
            "einkommensverteilung": 1.2,
            "konsumquote_normal": 1.5,
            "konsumquote_reduktion": 1.0,
            "konsumquote_sonder": 1.0,
        }
    )
    kalibrierter_stand, kalibrierte_generator = wende_an(kalibrierung, stand, daten)

    assert kalibrierter_stand.verteilung.zeilen[0].mittel_chf == pytest.approx(
        original_mittel * 1.2
    )
    assert kalibrierte_generator.verteilung.zeilen[0].mittel_chf == pytest.approx(
        original_mittel * 1.2
    )
    assert kalibrierter_stand.konsumquoten.skalierungsfaktor_normal == pytest.approx(1.5)
    # Die geladenen Datendateien bleiben unverändert (reine Anwendung).
    assert daten.verteilung.zeilen[0].mittel_chf == pytest.approx(original_mittel)
    assert stand.konsumquoten.zeilen[0].quote == pytest.approx(original_quote)


def test_unbekannte_satzgruppe_und_nichtpositiver_faktor_brechen_ab(
    datenstand: Datenstand,
) -> None:
    with pytest.raises(ValueError, match="Konsumquoten-Faktoren"):
        skaliere_konsumquoten(datenstand.konsumquoten, {"normal": 1.0})  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="grösser als null"):
        skaliere_konsumquoten(
            datenstand.konsumquoten, {"normal": 0.0, "reduktion": 1.0, "sonder": 1.0}
        )


def test_wende_an_mit_startwerten_ist_neutral(daten: GeneratorDaten, fixture_basis: Path) -> None:
    """Startwerte 1.0 lassen den Datenstand unverändert (kein stiller Eingriff)."""

    stand = lade_daten("TK", 2023, basis=fixture_basis)

    neutral, generator = wende_an(_kalibrierung({}), stand, daten)

    assert neutral.verteilung == stand.verteilung
    assert neutral.konsumquoten == stand.konsumquoten
    assert generator.verteilung == daten.verteilung
