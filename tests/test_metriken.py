"""Die drei Vergleichsmetriken auf handgerechneten Fixture-Werten (FR-023).

Keine Assertion gegen ``data/``: die Tests bauen die Engine-Felder selbst und
prüfen die Metrik-Arithmetik (Dezilmittel, Gewinner/Verlierer, Prozent-Spalte,
«nur direkte Steuern», Dezilanteile exakt 100 %).
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np
import numpy.typing as npt
import pytest

from steuerschweiz.aggregation.format import gerundete_prozente
from steuerschweiz.aggregation.jp import JpTotale
from steuerschweiz.aggregation.kennzahlen import Bundesaggregate, Kennzahlen
from steuerschweiz.aggregation.metriken import (
    aufkommen_je_dezil,
    dezilbelastung,
    einnahmen_vergleich,
    gewinn_verlierer,
)
from steuerschweiz.daten.schema import ANKER_EBENEN, BundesaggregatZeile
from steuerschweiz.engine import Totale


@dataclass
class Zahlen:
    """Minimalform einer Haushaltsbelastung für die Metrik-Funktionen."""

    brutto: npt.NDArray[np.float64]
    steuern: npt.NDArray[np.float64]
    belastung: npt.NDArray[np.float64]
    verfuegbar: npt.NDArray[np.float64]
    grenz_belastungssatz: npt.NDArray[np.float64]


def _zahlen(
    *,
    brutto: list[float],
    steuern: list[float],
    belastung: list[float],
    verfuegbar: list[float],
    grenz: list[float] | None = None,
) -> Zahlen:
    return Zahlen(
        brutto=np.array(brutto, dtype=np.float64),
        steuern=np.array(steuern, dtype=np.float64),
        belastung=np.array(belastung, dtype=np.float64),
        verfuegbar=np.array(verfuegbar, dtype=np.float64),
        grenz_belastungssatz=np.array(grenz or [0.0] * len(brutto), dtype=np.float64),
    )


def test_dezilbelastung_ist_personengewichtet_und_zeigt_direkte_steuern() -> None:
    basis = _zahlen(
        brutto=[100.0, 200.0, 300.0, 400.0],
        steuern=[5.0, 20.0, 30.0, 80.0],
        belastung=[10.0, 40.0, 60.0, 160.0],
        verfuegbar=[90.0, 180.0, 270.0, 320.0],
        grenz=[0.10, 0.20, 0.30, 0.40],
    )
    szenario = _zahlen(
        brutto=[100.0, 200.0, 300.0, 400.0],
        steuern=[6.0, 22.0, 31.0, 82.0],
        belastung=[12.0, 44.0, 62.0, 164.0],
        verfuegbar=[88.0, 176.0, 268.0, 316.0],
        grenz=[0.11, 0.21, 0.31, 0.41],
    )
    dezile = np.array([1, 1, 2, 2], dtype=np.int64)
    personen = np.array([1.0, 2.0, 1.0, 2.0], dtype=np.float64)

    werte = dezilbelastung(basis, szenario, dezile, personen)

    assert len(werte) == 10
    eins = werte[0]
    assert eins.haushalte == 2
    assert eins.personen == pytest.approx(3.0)
    # Brutto: (100*1 + 200*2) / 3 = 500/3
    assert eins.brutto_pro_person == pytest.approx(500.0 / 3.0)
    # Belastung: (10*1 + 40*2) / 3 = 90/3
    assert eins.belastung_pro_person_baseline == pytest.approx(90.0 / 3.0)
    # Satz: 90 / 500
    assert eins.satz_baseline == pytest.approx(90.0 / 500.0)
    # «Nur direkte Steuern»: (5 + 20*2) / 500
    assert eins.direkt_satz_baseline == pytest.approx(45.0 / 500.0)
    # Grenz-Satz personengewichtet: (0.1*1 + 0.2*2) / 3
    assert eins.grenz_satz_baseline == pytest.approx(0.5 / 3.0)

    zwei = werte[1]
    assert zwei.personen == pytest.approx(3.0)
    assert zwei.brutto_pro_person == pytest.approx(1100.0 / 3.0)
    assert zwei.satz_baseline == pytest.approx(380.0 / 1100.0)
    assert zwei.direkt_satz_baseline == pytest.approx(190.0 / 1100.0)
    # Ein Dezil ohne Haushalte bleibt als Zeile erhalten (NFR-005).
    assert werte[2].haushalte == 0
    assert werte[2].satz_baseline == 0.0


def test_gewinn_verlierer_mittel_prozent_und_summen() -> None:
    basis = _zahlen(
        brutto=[0.0] * 4,
        steuern=[0.0] * 4,
        belastung=[0.0] * 4,
        verfuegbar=[100.0, 200.0, 300.0, 400.0],
    )
    szenario = _zahlen(
        brutto=[0.0] * 4,
        steuern=[0.0] * 4,
        belastung=[0.0] * 4,
        verfuegbar=[110.0, 190.0, 330.0, 360.0],
    )
    dezile = np.array([1, 1, 2, 2], dtype=np.int64)
    typen = np.array([0, 1, 0, 1], dtype=np.int64)

    werte = gewinn_verlierer(
        basis, szenario, dezile, typen, ("Alleinstehend", "Ehepaar"), schwelle=1.0
    )

    gesamt = werte.gesamt
    assert gesamt.anzahl == 4
    assert gesamt.delta_summe == pytest.approx(-10.0)
    assert gesamt.delta_mittel == pytest.approx(-2.5)
    assert gesamt.basis_verfuegbar_summe == pytest.approx(1000.0)
    assert gesamt.delta_prozent == pytest.approx(-0.01)
    assert (gesamt.gewinner, gesamt.verlierer, gesamt.neutral) == (2, 2, 0)

    dezil_eins = werte.nach_dezil[0]
    assert dezil_eins.anzahl == 2
    assert dezil_eins.delta_summe == pytest.approx(0.0)
    assert dezil_eins.delta_mittel == pytest.approx(0.0)
    assert dezil_eins.delta_prozent == pytest.approx(0.0)
    assert (dezil_eins.gewinner, dezil_eins.verlierer, dezil_eins.neutral) == (1, 1, 0)

    dezil_zwei = werte.nach_dezil[1]
    assert dezil_zwei.delta_summe == pytest.approx(-10.0)
    assert dezil_zwei.delta_mittel == pytest.approx(-5.0)
    assert dezil_zwei.basis_verfuegbar_summe == pytest.approx(700.0)
    assert dezil_zwei.delta_prozent == pytest.approx(-10.0 / 700.0)
    assert (dezil_zwei.gewinner, dezil_zwei.verlierer) == (1, 1)

    allein = werte.nach_typ[0]
    assert allein.delta_summe == pytest.approx(40.0)
    assert allein.delta_mittel == pytest.approx(20.0)
    assert allein.delta_prozent == pytest.approx(0.10)
    assert (allein.gewinner, allein.verlierer) == (2, 0)

    ehepaar = werte.nach_typ[1]
    assert ehepaar.delta_summe == pytest.approx(-50.0)
    assert ehepaar.delta_mittel == pytest.approx(-25.0)
    assert ehepaar.delta_prozent == pytest.approx(-50.0 / 600.0)


def test_prozent_spalte_ist_absolute_aenderung_durch_baseline_einkommen() -> None:
    basis = _zahlen(
        brutto=[0.0, 0.0, 0.0],
        steuern=[0.0, 0.0, 0.0],
        belastung=[0.0, 0.0, 0.0],
        verfuegbar=[100.0, 200.0, 300.0],
    )
    szenario = _zahlen(
        brutto=[0.0, 0.0, 0.0],
        steuern=[0.0, 0.0, 0.0],
        belastung=[0.0, 0.0, 0.0],
        verfuegbar=[90.0, 190.0, 330.0],
    )
    dezile = np.array([1, 2, 3], dtype=np.int64)
    typen = np.array([0, 0, 1], dtype=np.int64)

    werte = gewinn_verlierer(basis, szenario, dezile, typen, ("A", "B"), schwelle=1.0)

    for gruppe in (werte.gesamt, *werte.nach_dezil, *werte.nach_typ):
        if gruppe.basis_verfuegbar_summe:
            assert gruppe.delta_prozent == pytest.approx(
                gruppe.delta_summe / gruppe.basis_verfuegbar_summe
            )
        else:
            assert gruppe.delta_prozent == 0.0


def test_aufkommen_je_dezil_summiert_auf_eins_und_exakt_hundert_prozent() -> None:
    aufkommen = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]

    werte = aufkommen_je_dezil(aufkommen)

    assert [eintrag.dezil for eintrag in werte] == list(range(1, 11))
    assert sum(eintrag.aufkommen for eintrag in werte) == pytest.approx(55.0)
    assert sum(eintrag.anteil for eintrag in werte) == pytest.approx(1.0)
    assert sum(gerundete_prozente([eintrag.anteil for eintrag in werte])) == pytest.approx(100.0)


def test_gerundete_prozente_bleiben_exakt_bei_gleichverteilung() -> None:
    anteile = [0.1] * 10

    assert gerundete_prozente(anteile) == tuple(10.0 for _ in anteile)
    assert sum(gerundete_prozente([0.333, 0.333, 0.334])) == pytest.approx(100.0)


def _totale(**werte: float) -> Totale:
    daten = {feld.name: 0.0 for feld in fields(Totale)}
    daten.update(werte)
    return Totale(**daten)


def _bund(zeilen: tuple[BundesaggregatZeile, ...] | None = None) -> Bundesaggregate:
    return Bundesaggregate(
        zeilen=zeilen
        or (
            BundesaggregatZeile(
                abgabeart="mineraloelsteuer_lsva", betrag_chf=7.0, quelle="Test", jahr=2023
            ),
            BundesaggregatZeile(abgabeart="zoelle", betrag_chf=5.0, quelle="Test", jahr=2023),
            BundesaggregatZeile(
                abgabeart="uebrige_bundesabgaben", betrag_chf=3.0, quelle="Test", jahr=2023
            ),
        )
    )


def _kennzahlen(
    *,
    kanton_einkommen: float = 200.0,
    kanton_gewinn: float = 40_000.0,
) -> Kennzahlen:
    steuern = 100.0 + kanton_einkommen + 300.0 + 10.0 + 20.0
    sozial_an = 60.0 + 8.0 + 4.0 + 1.0
    sozial_ag = 70.0 + 9.0 + 5.0 + 1.0
    mwst = 400.0 + 50.0 + 5.0
    return Kennzahlen(
        pro_person=_totale(
            bund_dbst=100.0,
            kanton_einkommen=kanton_einkommen,
            kanton_vermoegen=10.0,
            gemeinde_einkommen=300.0,
            gemeinde_vermoegen=20.0,
            mwst_normal=400.0,
            mwst_reduktion=50.0,
            mwst_sonder=5.0,
            mwst=mwst,
            ahv_an=60.0,
            ahv_ag=70.0,
            alv_an=8.0,
            alv_ag=9.0,
            uvg_an=4.0,
            uvg_ag=5.0,
            ktg_an=1.0,
            ktg_ag=1.0,
            verrechnungssteuer_brutto=30.0,
            verrechnungssteuer_rueckfluss=-30.0,
            steuern=steuern,
            sozial_an=sozial_an,
            sozial_ag=sozial_ag,
            belastung=steuern + sozial_an + sozial_ag + mwst,
        ),
        jp=JpTotale(
            kanton_gewinn=kanton_gewinn,
            kanton_kapital=2_000.0,
            gemeinde_gewinn=3_000.0,
            gemeinde_kapital=1_000.0,
        ),
        bund=_bund(),
    )


def test_einnahmen_vergleich_trennt_bloecke_und_summiert_zum_total() -> None:
    basis = _kennzahlen()
    szenario = _kennzahlen(kanton_einkommen=220.0, kanton_gewinn=44_000.0)

    vergleich = einnahmen_vergleich(basis, szenario)

    assert len(vergleich.zeilen) == 18 + 4 + 3
    assert vergleich.summe("np") == (basis.summe_pro_person, szenario.summe_pro_person)
    assert vergleich.summe("jp") == (basis.jp.total, szenario.jp.total)
    assert vergleich.summe("bundesaggregat") == (basis.bund.total, szenario.bund.total)
    assert vergleich.total_baseline == pytest.approx(basis.total)
    assert vergleich.total_szenario == pytest.approx(szenario.total)

    kanton = vergleich.zeile("kanton_einkommen")
    assert kanton.baseline == pytest.approx(200.0)
    assert kanton.szenario == pytest.approx(220.0)
    assert kanton.delta == pytest.approx(20.0)
    assert kanton.delta_prozent == pytest.approx(0.10)

    unveraendert = vergleich.zeile("ahv_an")
    assert unveraendert.delta == pytest.approx(0.0)
    assert unveraendert.delta_prozent == pytest.approx(0.0)


def test_einnahmen_vergleich_je_ebene_summiert_zum_total() -> None:
    basis = _kennzahlen()

    vergleich = einnahmen_vergleich(basis, basis)
    ebenen = vergleich.je_ebene()

    assert [zeile.bezeichnung for zeile in ebenen] == list(ANKER_EBENEN)
    assert sum(zeile.baseline for zeile in ebenen) == pytest.approx(vergleich.total_baseline)
