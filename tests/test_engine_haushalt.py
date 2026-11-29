"""Nachgerechnete Haushaltsfälle der Engine (FR-001–FR-004, FR-008, C-006).

Alle Erwartungswerte sind von Hand aus den Fixture-Werten (ZH 2025) gerechnet,
nicht aus der Engine abgeleitet. Die Fixtures liegen unter
``tests/fixtures/engine``; ``data/`` wird nie gelesen.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pytest

from steuerschweiz.daten.schema import Datenstand
from steuerschweiz.engine import (
    ANGESTELLT,
    NICHTERWERBSTATIG,
    SELBSTSTAENDIG,
    Bevoelkerung,
)
from steuerschweiz.engine.bericht import Bericht

Bauen = Callable[..., Bevoelkerung]
Rechnen = Callable[[Datenstand, Bevoelkerung], Bericht]


def test_120000_fall_ist_von_hand_nachgerechnet(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """Eine angestellte Person, 120 000 CHF, Stadt Zürich (Füsse 98 + 119)."""

    bericht = rechnen(datenstand, bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)]))
    haushalt = bericht.haushalte

    # Sozialabgaben: AHV 5,3 %, ALV 1,1 %, UVG 1,2 %, KTG 0,5 % je AN und AG.
    assert haushalt.ahv_an[0] == pytest.approx(6_360.0)
    assert haushalt.alv_an[0] == pytest.approx(1_320.0)
    assert haushalt.uvg_an[0] == pytest.approx(1_440.0)
    assert haushalt.ktg_an[0] == pytest.approx(600.0)
    assert haushalt.sozial_an[0] == pytest.approx(9_720.0)
    assert haushalt.sozial_ag[0] == pytest.approx(9_720.0)

    # Abzüge: Berufskosten 3 600 (3 %, innerhalb 2 000/4 000), Versicherung,
    # Arbeitnehmeranteil; der Bund hat eigene Versicherungsgrenzen.
    assert haushalt.abzuege_kanton.berufskosten[0] == pytest.approx(3_600.0)
    assert haushalt.abzuege_kanton.versicherung[0] == pytest.approx(4_350.0)
    assert haushalt.abzuege_kanton.total[0] == pytest.approx(17_670.0)
    assert haushalt.abzuege_bund.total[0] == pytest.approx(16_020.0)
    assert haushalt.steuerbar_kanton[0] == pytest.approx(102_330.0)
    assert haushalt.steuerbar_bund[0] == pytest.approx(103_980.0)

    # Einfache Steuer 6 416,70; Kanton × 0,98, Gemeinde Zürich × 1,19.
    assert haushalt.kanton_einkommen[0] == pytest.approx(6_288.366)
    assert haushalt.gemeinde_einkommen[0] == pytest.approx(7_635.873)
    # Direkte Bundessteuer nach eigenem Bundestarif.
    assert haushalt.bund_dbst[0] == pytest.approx(2_950.75)

    # MWST der Fixture: Dezil 5 konsumiert 30 % normal, 10 % Reduktion und
    # 2 % Sondersatz des Bruttoeinkommens; Steueranteil satz/(100+satz).
    # 120 000 × 0,30 = 36 000 normal → 2 697,50; 12 000 Reduktion → 304,09;
    # 2 400 Sondersatz → 87,86; zusammen 3 089,46.
    assert haushalt.mwst_normal[0] == pytest.approx(2_697.502313)
    assert haushalt.mwst_reduktion[0] == pytest.approx(304.093567)
    assert haushalt.mwst_sonder[0] == pytest.approx(87.861272)
    assert haushalt.konsum[0] == pytest.approx(50_400.0)
    assert haushalt.mwst[0] == pytest.approx(3_089.457152)

    assert haushalt.steuern[0] == pytest.approx(16_874.989)
    assert haushalt.belastung[0] == pytest.approx(39_404.446152)
    # Verfügbar bleibt ohne MWST: 120 000 − 9 720 AN − 16 874,989 Steuern.
    assert haushalt.verfuegbar[0] == pytest.approx(93_405.011)
    assert haushalt.durchschnittssatz[0] == pytest.approx(39_404.446152 / 120_000.0)
    # Grenzsteuersatz: 9 % × (0,98 + 1,19) + 6,6 % Bund = 26,13 %;
    # davon wird nur der nicht abziehbare Rest steuerbar (1 − 3 % Berufskosten
    # − 8,1 % Arbeitnehmeranteil = 88,9 %); dazu die Sozialabgaben mit
    # 10,6 % AHV + 2,2 % ALV + 2,4 % UVG + 1,0 % KTG = 16,2 % und die MWST
    # auf dem Grenzkonsum (2,5745476 % des Bruttoeinkommens).
    assert haushalt.grenz_steuersatz[0] == pytest.approx(0.287045476)
    assert haushalt.grenz_belastungssatz[0] == pytest.approx(0.420041176)


def test_5000_fall_hat_null_steuer_und_volle_sozialabgaben(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    bericht = rechnen(datenstand, bevoelkerung_bauen(einkommen=[(5_000.0, 0.0)]))
    haushalt = bericht.haushalte

    # AHV 5,3 % + ALV 1,1 %; UVG/KTG erst ab Mindestlohn 22 680.
    assert haushalt.ahv_an[0] == pytest.approx(265.0)
    assert haushalt.alv_an[0] == pytest.approx(55.0)
    assert haushalt.uvg_an[0] == pytest.approx(0.0)
    assert haushalt.ktg_an[0] == pytest.approx(0.0)
    assert haushalt.sozial_an[0] == pytest.approx(320.0)
    assert haushalt.sozial_ag[0] == pytest.approx(320.0)

    # Berufskosten-Pauschale 2 000 und Versicherung 4 350 übersteigen das Einkommen.
    assert haushalt.steuerbar_kanton[0] == pytest.approx(0.0)
    assert haushalt.steuern[0] == pytest.approx(0.0)
    # MWST: 5 000 × 42 % Konsum = 2 100; Steueranteil der Fixture 2,5745 %.
    assert haushalt.mwst[0] == pytest.approx(128.727381)
    assert haushalt.belastung[0] == pytest.approx(768.727381)
    # Verfügbar ohne MWST: 5 000 − 320 AN − 0 Steuern.
    assert haushalt.verfuegbar[0] == pytest.approx(4_680.0)
    assert haushalt.durchschnittssatz[0] == pytest.approx(768.727381 / 5_000.0)


def test_einkommen_und_vermoegen_null_oder_negativ_ergeben_null(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    bevoelkerung = bevoelkerung_bauen(
        einkommen=[(0.0, 0.0), (-10_000.0, 0.0)],
        vermoegen=[0.0, -5_000.0],
    )

    bericht = rechnen(datenstand, bevoelkerung)

    assert np.all(bericht.haushalte.steuern == 0.0)
    assert np.all(bericht.haushalte.sozial_an == 0.0)
    assert np.all(bericht.haushalte.sozial_ag == 0.0)
    assert np.all(bericht.haushalte.belastung == 0.0)
    assert np.all(bericht.haushalte.durchschnittssatz == 0.0)
    assert np.all(np.isfinite(bericht.haushalte.verfuegbar))


def test_faktormodell_kanton_und_gemeinde_als_vielfaches_des_einfachen_tarifs(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """C-006/FR-002(b): Kanton × 0,98, Gemeinde Zürich × 1,19, Kilchberg × 0,72."""

    bericht = rechnen(
        datenstand,
        bevoelkerung_bauen(
            einkommen=[(120_000.0, 0.0), (120_000.0, 0.0)],
            gemeinde=[0, 1],
        ),
    )
    haushalt = bericht.haushalte

    kanton = haushalt.kanton_einkommen[0]
    assert haushalt.gemeinde_einkommen[0] / kanton == pytest.approx(119.0 / 98.0)
    assert haushalt.gemeinde_einkommen[1] / kanton == pytest.approx(72.0 / 98.0)
    assert haushalt.kanton_einkommen[1] == pytest.approx(kanton)


def test_verheirateter_fall_rechnet_mit_amtlichem_zh_tarif_nicht_mit_faktor_zwei(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """A-016: eigene Stufentabelle, kein Splitting; Kinder- und Verheiratetenabzüge."""

    bericht = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)], verheiratet=[True], kinder=[2]),
    )
    haushalt = bericht.haushalte

    # Abzüge Kanton: 3 600 Beruf + 8 700 Versicherung + 2 × 1 300 Kind +
    # 2 × 9 300 Kinderabzug + 9 720 Arbeitnehmeranteil = 43 220.
    assert haushalt.abzuege_kanton.kinder[0] == pytest.approx(18_600.0)
    assert haushalt.abzuege_kanton.total[0] == pytest.approx(43_220.0)
    assert haushalt.steuerbar_kanton[0] == pytest.approx(76_780.0)
    # Abzüge Bund: 3 600 + 5 550 Versicherung + 2 × 700 Kind + 2 × 6 800
    # Kinderabzug + 2 800 Verheiratetenabzug + 9 720 = 36 670.
    assert haushalt.abzuege_bund.verheiratet[0] == pytest.approx(2_800.0)
    assert haushalt.abzuege_bund.total[0] == pytest.approx(36_670.0)
    assert haushalt.steuerbar_bund[0] == pytest.approx(83_330.0)
    # Amtlicher Verheiratetentarif: 3 110,60 einfache Steuer.
    assert haushalt.kanton_einkommen[0] == pytest.approx(3_048.388)
    assert haushalt.gemeinde_einkommen[0] == pytest.approx(3_701.614)
    assert haushalt.bund_dbst[0] == pytest.approx(1_098.20)

    # Der Grundtarif auf dasselbe steuerbare Einkommen (4 117,20) ergäbe
    # verdoppelt 8 234,40 — der amtliche Verheiratetentarif rechnet nicht so (A-016).
    einfach_verheiratet = haushalt.kanton_einkommen[0] / 0.98
    assert einfach_verheiratet == pytest.approx(3_110.60)
    assert einfach_verheiratet != pytest.approx(2.0 * 4_117.20)


def test_an_und_ag_anteile_sind_getrennt_ausgewiesen(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    bericht = rechnen(datenstand, bevoelkerung_bauen(einkommen=[(120_000.0, 0.0)]))
    totale = bericht.totale

    assert totale.ahv_an == pytest.approx(totale.ahv_ag)
    assert totale.alv_an == pytest.approx(totale.alv_ag)
    assert totale.sozial_an == pytest.approx(totale.sozial_ag)
    assert set(totale.je_abgabeart()) == {
        "direkte_bundessteuer",
        "kanton_einkommen",
        "gemeinde_einkommen",
        "kanton_vermoegen",
        "gemeinde_vermoegen",
        "mwst_normal",
        "mwst_reduktion",
        "mwst_sonder",
        "verrechnungssteuer_brutto",
        "verrechnungssteuer_rueckfluss",
        "ahv_an",
        "ahv_ag",
        "alv_an",
        "alv_ag",
        "uvg_an",
        "uvg_ag",
        "ktg_an",
        "ktg_ag",
    }


def test_alv_gilt_nur_bis_zur_oberen_bemessungsgrenze_ahv_ohne_grenze(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """E-002: ALV/UVG/KTG bis 148 200; AHV läuft weiter (A-001)."""

    bericht = rechnen(datenstand, bevoelkerung_bauen(einkommen=[(200_000.0, 0.0)]))
    haushalt = bericht.haushalte

    assert haushalt.ahv_an[0] == pytest.approx(10_600.0)  # 200 000 × 5,3 %
    assert haushalt.alv_an[0] == pytest.approx(1_630.20)  # 148 200 × 1,1 %
    assert haushalt.uvg_an[0] == pytest.approx(1_778.40)  # 148 200 × 1,2 %
    assert haushalt.ktg_an[0] == pytest.approx(741.0)  # 148 200 × 0,5 %


def test_gemischter_haushalt_uebrige_einkuenfte_sind_steuerbar_ohne_sozialabgaben(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """A-011: 90 000 Erwerb + 10 000 Kapitalerträge; alles von Hand gerechnet."""

    bericht = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(90_000.0, 0.0)], uebrige_einkuenfte=[(10_000.0, 0.0)]),
    )
    haushalt = bericht.haushalte

    # Sozialabgaben nur auf dem Erwerbseinkommen: AHV 5,3 %, ALV 1,1 %,
    # UVG 1,2 %, KTG 0,5 % von 90 000 = 7 290 je AN und AG.
    assert haushalt.ahv_an[0] == pytest.approx(4_770.0)
    assert haushalt.alv_an[0] == pytest.approx(990.0)
    assert haushalt.uvg_an[0] == pytest.approx(1_080.0)
    assert haushalt.ktg_an[0] == pytest.approx(450.0)
    assert haushalt.sozial_an[0] == pytest.approx(7_290.0)
    assert haushalt.sozial_ag[0] == pytest.approx(7_290.0)

    # Brutto = 100 000; Berufskosten nur 3 % von 90 000 = 2 700, nicht von 100 000.
    assert haushalt.uebrige[0] == pytest.approx(10_000.0)
    assert haushalt.brutto[0] == pytest.approx(100_000.0)
    assert haushalt.abzuege_kanton.berufskosten[0] == pytest.approx(2_700.0)
    # Kanton: 2 700 Beruf + 4 350 Versicherung + 7 290 AN = 14 340.
    assert haushalt.abzuege_kanton.total[0] == pytest.approx(14_340.0)
    assert haushalt.steuerbar_kanton[0] == pytest.approx(85_660.0)
    # Bund: 2 700 + 2 700 Versicherung + 7 290 = 12 690.
    assert haushalt.abzuege_bund.total[0] == pytest.approx(12_690.0)
    assert haushalt.steuerbar_bund[0] == pytest.approx(87_310.0)

    # Einfache Steuer 4 916,40; Kanton × 0,98, Stadt Zürich × 1,19.
    assert haushalt.kanton_einkommen[0] == pytest.approx(4_818.072)
    assert haushalt.gemeinde_einkommen[0] == pytest.approx(5_850.516)
    assert haushalt.bund_dbst[0] == pytest.approx(1_850.53)
    assert haushalt.steuern[0] == pytest.approx(12_519.118)
    # MWST: 100 000 × 42 % = 42 000 Konsum; 2,5745 % des Bruttoeinkommens.
    assert haushalt.mwst[0] == pytest.approx(2_574.547626)
    assert haushalt.belastung[0] == pytest.approx(29_673.665626)
    # Verfügbar ohne MWST: 100 000 − 7 290 AN − 12 519,118 Steuern.
    assert haushalt.verfuegbar[0] == pytest.approx(80_190.882)


def test_uebrige_einkuenfte_aendern_weder_berufskosten_noch_sozialabgaben(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    ohne = rechnen(datenstand, bevoelkerung_bauen(einkommen=[(90_000.0, 0.0)]))
    mit = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(90_000.0, 0.0)], uebrige_einkuenfte=[(10_000.0, 0.0)]),
    )
    haushalt_ohne = ohne.haushalte
    haushalt_mit = mit.haushalte

    assert haushalt_mit.abzuege_kanton.berufskosten[0] == pytest.approx(
        haushalt_ohne.abzuege_kanton.berufskosten[0]
    )
    assert haushalt_mit.sozial_an[0] == pytest.approx(haushalt_ohne.sozial_an[0])
    assert haushalt_mit.sozial_ag[0] == pytest.approx(haushalt_ohne.sozial_ag[0])
    assert haushalt_mit.steuern[0] > haushalt_ohne.steuern[0]


def test_grenzsteuersatz_ist_die_belastung_zusaetzlicher_uebriger_einkuenfte(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """B1: +1 CHF übrige Einkünfte ist als Differenz konsistent ableitbar."""

    einkommen = [40_000.0, 80_000.0, 120_000.0, 200_000.0]
    basis = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(wert, 0.0) for wert in einkommen]),
    )
    plus_eins = rechnen(
        datenstand,
        bevoelkerung_bauen(
            einkommen=[(wert, 0.0) for wert in einkommen],
            uebrige_einkuenfte=[(1.0, 0.0)] * len(einkommen),
        ),
    )

    differenz = plus_eins.haushalte.belastung - basis.haushalte.belastung
    assert np.allclose(differenz, basis.haushalte.grenz_steuersatz, atol=1e-9)
    # Kein Sozialabgabensatz auf übrigen Einkünften: die Belastung wächst
    # höchstens so stark wie beim Erwerbseinkommen, hier echt weniger.
    assert np.all(differenz <= basis.haushalte.grenz_belastungssatz + 1e-12)
    assert np.all(differenz < basis.haushalte.grenz_belastungssatz)


def test_erwerbsstatus_steuert_die_beitraege(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """A-002/A-013: ALV nur Angestellte, Selbstständige zahlen die ganze AHV."""

    bevoelkerung = bevoelkerung_bauen(
        einkommen=[(120_000.0, 0.0), (120_000.0, 0.0), (120_000.0, 0.0)],
        erwerbsstatus=[
            (ANGESTELLT, NICHTERWERBSTATIG),
            (SELBSTSTAENDIG, NICHTERWERBSTATIG),
            (NICHTERWERBSTATIG, NICHTERWERBSTATIG),
        ],
    )
    haushalt = rechnen(datenstand, bevoelkerung).haushalte

    # Angestellt: 5,3 % AN + 5,3 % AG, ALV/UVG/KTG.
    assert haushalt.ahv_an[0] == pytest.approx(6_360.0)
    assert haushalt.ahv_ag[0] == pytest.approx(6_360.0)
    assert haushalt.alv_an[0] == pytest.approx(1_320.0)
    # Selbstständig: ganzer Satz 10,6 % als eigener Beitrag, kein AG-Anteil,
    # keine ALV/UVG/KTG (ALV nur Angestellte, A-002).
    assert haushalt.ahv_an[1] == pytest.approx(12_720.0)
    assert haushalt.ahv_ag[1] == pytest.approx(0.0)
    assert haushalt.alv_an[1] == pytest.approx(0.0)
    assert haushalt.uvg_an[1] == pytest.approx(0.0)
    assert haushalt.ktg_an[1] == pytest.approx(0.0)
    # Nichterwerbstätig: keine Beiträge auf Erwerbseinkommen.
    assert haushalt.sozial_an[2] == pytest.approx(0.0)
    assert haushalt.sozial_ag[2] == pytest.approx(0.0)


def test_grenz_und_durchschnittssatz_sind_konsistent(
    datenstand: Datenstand, bevoelkerung_bauen: Bauen, rechnen: Rechnen
) -> None:
    """FR-001(c): Grenzsatz = Differenz der Belastung bei +1 CHF Einkommen."""

    einkommen = [40_000.0, 80_000.0, 120_000.0, 200_000.0]
    basis = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(wert, 0.0) for wert in einkommen]),
    )
    plus_eins = rechnen(
        datenstand,
        bevoelkerung_bauen(einkommen=[(wert + 1.0, 0.0) for wert in einkommen]),
    )

    differenz = plus_eins.haushalte.belastung - basis.haushalte.belastung
    assert np.allclose(differenz, basis.haushalte.grenz_belastungssatz, atol=1e-9)
    assert np.allclose(
        basis.haushalte.durchschnittssatz,
        basis.haushalte.belastung / basis.haushalte.brutto,
    )
    assert basis.haushalte.grenz_belastungssatz[0] > basis.haushalte.durchschnittssatz[0]
