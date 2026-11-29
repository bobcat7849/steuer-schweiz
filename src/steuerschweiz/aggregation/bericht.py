"""Textbericht des vollen Laufs: Totale, Hochrechnung und Anker-Tafel (FR-014–FR-016).

Alle Beträge erscheinen im Schweizer Format (NFR-007): Aggregate auf CHF 1'000
gerundet, Einzelbeträge auf CHF 0.01. Die Anker-Tafel nennt je Anker Modellwert,
Ankerwert, relative Abweichung, Toleranzurteil und Quelle (FR-016(e)).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.daten.schema import Bundesabgabeart
from steuerschweiz.engine.bericht import Haushaltsbelastung
from steuerschweiz.kalibrierung import AnkerAbgleich

if TYPE_CHECKING:
    from .lauf import Lauf

_BUNDES_LABEL: dict[Bundesabgabeart, str] = {
    "mineraloelsteuer_lsva": "Mineralölsteuer inkl. LSVA",
    "zoelle": "Zölle",
    "uebrige_bundesabgaben": "Übrige Bundesabgaben",
}


def _zahl(wert: int) -> str:
    return f"{wert:,}".replace(",", "'")


def _chf_aggregat(wert: float) -> str:
    gerundet = float(round(wert / 1000.0) * 1000)
    return f"{gerundet:,.0f}".replace(",", "'")


def _chf_genau(wert: float) -> str:
    return f"{wert:,.2f}".replace(",", "'")


def _prozent(wert: float) -> str:
    return f"{wert * 100:+.2f} %"


def _vorzeichen_chf(wert: float) -> str:
    return f"{wert:+,.2f}".replace(",", "'")


def zaehle_entsparen(haushalte: Haushaltsbelastung, gewichte: NDArray[np.float64]) -> int:
    """Hochgerechnete Haushalte mit Konsum über positivem Einkommen (E-006)."""

    maske = (haushalte.konsum - haushalte.brutto > 1e-6) & (haushalte.brutto > 0)
    return int(np.sum(maske * gewichte))


def _anker_zeile(abgleich: AnkerAbgleich) -> str:
    anker = abgleich.anker
    assert abgleich.modellwert is not None
    assert abgleich.abweichung is not None
    assert anker.wert_chf is not None
    modell = _chf_aggregat(abgleich.modellwert)
    wert = _chf_aggregat(anker.wert_chf)
    abweichung = _prozent(abgleich.abweichung)
    status = abgleich.status
    return (
        f"  {anker.id:<22} {anker.kategorie:<15} {anker.ebene + '/' + anker.abgabeart:<36} "
        f"{modell:>16} {wert:>16} {abweichung:>10} {status}"
    )


def als_text(lauf: Lauf) -> str:
    """Deutsche Textfassung des vollen Laufs (NFR-008)."""

    bev = lauf.bevoelkerung
    aus: list[str] = [
        (
            f"Lauf: Kanton {lauf.datenstand.kanton}, Referenzjahr "
            f"{lauf.datenstand.referenzjahr}, Seed {bev.seed}"
        ),
        (
            f"Bevölkerung: {_zahl(lauf.anzahl_haushalte)} Haushalte, "
            f"{_zahl(lauf.anzahl_personen)} Personen (Modell); Hochrechnung auf "
            f"{_zahl(bev.hochrechnung_personen)} Personen, Gewicht "
            f"{bev.gewicht:.4f} je Person"
        ),
        (
            f"Laufzeit: {lauf.dauer_sekunden:.2f} s (voller Lauf inkl. Laden, "
            "Erzeugung, Simulation und Anker-Abgleich; ohne Textausgabe; "
            "Budget NFR-003: 300 s)"
        ),
        "",
        "Datenstand (FR-027, FR-030):",
    ]
    for quelle in lauf.datenstand.quellen:
        aus.append(
            f"  {quelle.datei:<32} {quelle.referenzjahr}  Stand {quelle.stand.isoformat()}  "
            f"Status {quelle.status}  {quelle.quelle}"
        )
    aus.append(
        f"  {'anker.csv':<32} {lauf.anker.referenzjahr}  Stand {lauf.anker.stand.isoformat()}  "
        f"Status {lauf.anker.status}  {lauf.anker.quelle}"
    )

    aus.extend(
        [
            "",
            "Einnahmen (FR-023(a), FR-033, FR-034):",
            "  Block 1 — NP-Mikrosimulation und Beitragsaufkommen (hochgerechnet, FR-015):",
            (
                f"    Hochgerechnet (Summe über Haushalte × Gewicht): "
                f"CHF {_chf_aggregat(lauf.totale.belastung)}"
            ),
            (
                f"    Modellstichprobe (ungewichtet):                  "
                f"CHF {_chf_aggregat(lauf.roh_totale.belastung)}"
            ),
            "    NP je Ebene (hochgerechnet):",
        ]
    )
    for ebene, wert in lauf.totale.je_ebene().items():
        aus.append(f"      {ebene:<14} CHF {_chf_aggregat(wert):>18}")
    aus.append("    NP je Abgabeart (hochgerechnet):")
    for art, wert in lauf.totale.je_abgabeart().items():
        aus.append(f"      {art:<24} CHF {_chf_aggregat(wert):>18}")

    entsparen = zaehle_entsparen(lauf.engine_bericht.haushalte, lauf.bevoelkerung.haushalte.gewicht)
    konsumquote = lauf.totale.konsum / lauf.totale.brutto if lauf.totale.brutto else 0.0
    aus.extend(
        [
            "",
            "Konsum und MWST (FR-005, A-005, E-006):",
            (
                f"  Konsum (inkl. MWST im Preis): CHF {_chf_aggregat(lauf.totale.konsum)} "
                f"({konsumquote * 100:.2f} % des Bruttoeinkommens)"
            ),
            (
                f"  MWST total: CHF {_chf_aggregat(lauf.totale.mwst)} — "
                f"normal {_chf_aggregat(lauf.totale.mwst_normal)}, "
                f"Reduktion {_chf_aggregat(lauf.totale.mwst_reduktion)}, "
                f"Sondersatz {_chf_aggregat(lauf.totale.mwst_sonder)}"
            ),
            (
                f"  Haushalte mit Konsum über Einkommen (Entsparen, E-006): "
                f"{_zahl(entsparen)} (hochgerechnet; kein Deckel)"
            ),
            "  Inzidenz je Abgabeart (FR-018):",
            "    MWST: vollständige Überwälzung auf den Konsumenten (A-005).",
            "    Direkte Steuern: volle Last beim Veranlagten.",
            (
                "    Sozialabgaben: Arbeitnehmer-/Arbeitgeberanteil gemäss Modell; "
                "der Arbeitgeberanteil ist überwälzungsneutral ausgewiesen."
            ),
            (
                "  MWST-Verteilungswirkung: über Dezil-Aufkommen und Belastungssatz; "
                "das verfügbare Einkommen bleibt ohne MWST-Abzug (FR-023(c), Glossar)."
            ),
            (
                f"  Verrechnungssteuer (Q15, FR-006): brutto "
                f"CHF {_chf_aggregat(lauf.totale.verrechnungssteuer_brutto)}, Rückfluss "
                f"CHF {_chf_aggregat(-lauf.totale.verrechnungssteuer_rueckfluss)}, "
                "netto CHF 0 im Personenmodell; kein Belastungsposten."
            ),
            "",
            "==> Summe pro-Person-Aufkommen (NP-Mikrosimulation + Beitragsaufkommen inkl. MWST):",
            (
                f"    Total CHF {_chf_aggregat(lauf.summe_pro_person)} "
                f"(CHF {_chf_genau(lauf.summe_pro_person / bev.hochrechnung_personen)} je Person)"
            ),
            (
                "    Summe der Dezilaufkommen: "
                f"CHF {_chf_aggregat(sum(lauf.dezile))}; Differenz (interne Prüfung): "
                f"CHF {_vorzeichen_chf(lauf.differenz_dezile)}"
            ),
            (
                "    JP-Aggregatblock und Bundesaggregate sind getrennte Blöcke und "
                "nicht pro Person verteilt (FR-033(a), FR-034(a))."
            ),
            "",
            "Einnahmen (FR-023(a), FR-033, FR-034) — Fortsetzung:",
            "  Block 2 — JP-Aggregatblock (kalibrierte Jahreswerte, A-017):",
            (
                f"    Kanton: Gewinnsteuer CHF {_chf_aggregat(lauf.jp.kanton_gewinn)}; "
                f"Kapitalsteuer CHF {_chf_aggregat(lauf.jp.kanton_kapital)}; "
                f"Summe CHF {_chf_aggregat(lauf.jp.kanton)}"
            ),
            (
                f"    Gemeinde: Gewinnsteuer CHF {_chf_aggregat(lauf.jp.gemeinde_gewinn)}; "
                f"Kapitalsteuer CHF {_chf_aggregat(lauf.jp.gemeinde_kapital)}; "
                f"Summe CHF {_chf_aggregat(lauf.jp.gemeinde)}"
            ),
            (
                f"    JP total: CHF {_chf_aggregat(lauf.jp.total)} "
                "(Basis konstant, nur Fuss-Skalierung; keine Mikrosimulation)"
            ),
            "",
            "  Block 3 — Bundesaggregate (nationale Jahreswerte, nicht pro Person, FR-034):",
        ]
    )
    for zeile in lauf.bundesaggregate.zeilen:
        aus.append(
            f"    {_BUNDES_LABEL[zeile.abgabeart]:<32} CHF "
            f"{_chf_aggregat(zeile.betrag_chf):>18}  ({zeile.jahr})"
        )
    aus.append(
        f"    {'Summe Bundesaggregate':<32} CHF {_chf_aggregat(lauf.bundesaggregate.total):>18}"
    )
    aus.append("    Übrige Bundesabgaben = Stempel-, Tabak- und Spielbankenabgabe.")
    aus.extend(
        [
            "",
            "  Je Ebene, Kategorie getrennt (FR-017):",
        ]
    )
    for ebene, kategorien in lauf.kennzahlen.je_ebene_kategorie().items():
        for kategorie, wert in kategorien.items():
            aus.append(f"    {ebene:<14} {kategorie:<16} CHF {_chf_aggregat(wert):>18}")
    aus.append(f"    {'total':<14} {'':<16} CHF {_chf_aggregat(lauf.total_aufkommen):>18}")
    aus.extend(
        [
            "",
            "==> Total Aufkommen (NP pro Person + JP-Aggregatblock + Bundesaggregate):",
            (
                f"    Total CHF {_chf_aggregat(lauf.total_aufkommen)} = "
                f"NP pro Person CHF {_chf_aggregat(lauf.summe_pro_person)} + "
                f"JP CHF {_chf_aggregat(lauf.jp.total)} + "
                f"Bundesaggregate CHF {_chf_aggregat(lauf.bundesaggregate.total)}"
            ),
            "",
            "Anker-Tafel (Toleranz je Anker ±5 %, NFR-012):",
            (
                f"  {'Anker':<22} {'Kategorie':<15} {'Ebene/Abgabeart':<36} "
                f"{'Modell CHF':>16} {'Anker CHF':>16} {'Abweichung':>10} Status"
            ),
        ]
    )
    belegt = [abgleich for abgleich in lauf.abgleich if abgleich.anker.status == "belegt"]
    for abgleich in belegt:
        aus.append(_anker_zeile(abgleich))
    if belegt:
        modell_summe = 0.0
        anker_summe = 0.0
        for abgleich in belegt:
            assert abgleich.modellwert is not None
            assert abgleich.anker.wert_chf is not None
            modell_summe += abgleich.modellwert
            anker_summe += abgleich.anker.wert_chf
        summe_abweichung = (modell_summe - anker_summe) / anker_summe if anker_summe else 0.0
        jahre = sorted({abgleich.anker.jahr for abgleich in belegt})
        jahr_text = str(jahre[0]) if len(jahre) == 1 else f"{jahre[0]}–{jahre[-1]}"
        aus.append(
            f"  {'Summe belegte Anker':<22} {'':<15} {'':<36} {_chf_aggregat(modell_summe):>16} "
            f"{_chf_aggregat(anker_summe):>16} {_prozent(summe_abweichung):>10} "
            f"(Ankerjahre {jahr_text}, indikativ)"
        )

    luecken = [abgleich for abgleich in lauf.abgleich if abgleich.anker.status == "luecke"]
    if luecken:
        aus.append("")
        aus.append("Lücken (FR-016(g), keine erfundenen Werte):")
        for abgleich in luecken:
            anker = abgleich.anker
            proxy = f", Proxy {anker.proxy_jahr}" if anker.proxy_jahr is not None else ""
            abgabe = f"{anker.ebene}/{anker.abgabeart}"
            aus.append(
                f"  [{anker.kategorie}] {anker.id}: {abgabe} — {anker.quelle} "
                f"({anker.jahr}{proxy}) — {anker.bemerkung}"
            )

    kommend = [abgleich for abgleich in lauf.abgleich if abgleich.anker.status == "kommend"]
    if kommend:
        aus.append("")
        aus.append("Kommend (noch kein Modellposten):")
        for abgleich in kommend:
            anker = abgleich.anker
            abgabe = f"{anker.ebene}/{anker.abgabeart}"
            aus.append(f"  [{anker.kategorie}] {anker.id}: {abgabe} — {anker.bemerkung}")

    aus.append("")
    aus.append("Quelle und Jahr je Anker (FR-016(e), FR-027):")
    for abgleich in lauf.abgleich:
        anker = abgleich.anker
        proxy = f", Proxy {anker.proxy_jahr}" if anker.proxy_jahr is not None else ""
        aus.append(
            f"  {anker.id}: {anker.quelle} ({anker.jahr}{proxy}, Stand {anker.stand.isoformat()})"
        )

    if lauf.kalibrierung is not None:
        aus.append("")
        aus.append("Kalibrierung (FR-016(f), 1-%-Schritte; Faktoren aus kalibrierung.yaml):")
        for hebel in lauf.kalibrierung.hebel:
            aus.append(
                f"  {hebel.id:<24} Faktor {hebel.wert:.4f} "
                f"({hebel.schritte} Schritte) — {hebel.quelle}"
            )
        for befund in lauf.kalibrierung.befund:
            if befund.bemerkung:
                aus.append(f"  {befund.anker}: {befund.bemerkung}")
    else:
        aus.append("")
        aus.append("Kalibrierung: unkalibriert (keine kalibrierung.yaml).")

    if lauf.engine_bericht.markierungen:
        aus.append("")
        aus.append("Markierungen:")
        for markierung in lauf.engine_bericht.markierungen:
            aus.append(f"  {markierung}")
    if bev.gemeinde_quelle == "platzhalter":
        aus.append(
            "  Gemeindezuteilung: Platzhalter (Steuerfuss-Rang), ESTV-Reineinkommen fehlen "
            "(A-021, FR-009(a))"
        )

    aus.append("")
    aus.append(
        "Anzeige auf CHF 1'000 gerundet; Rundungsdifferenzen zwischen Zeilen und "
        "Total möglich (NFR-007)."
    )
    aus.append(
        "Hinweis: Modellrechnung, keine Steuerveranlagung (C-004); statische "
        "Mikrosimulation mit derselben Bevölkerung, ohne Verhaltensreaktionen (Q4, FR-021(a))."
    )
    return "\n".join(aus)
