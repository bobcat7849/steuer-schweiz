"""Markdown-Bericht je Szenario und für die Baseline (FR-021, FR-023, NFR-004).

Ein Dokument enthält Kopf und Rückführbarkeit (Datenstand, Parameterstand,
Seed; ohne Wanduhr), die drei Metriken aus FR-023, das Aufkommen je Dezil, die
Anker-Tafel, die Änderungsliste, die Inzidenz-Hinweise (FR-018), die
Rundungsausweise (NFR-007, E-007) und die Statik-Einschränkung (FR-021(a)).
Jede Belastungs- und Einkommenszahl nennt ihre Bezugsbasis (FR-001(e)).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

from steuerschweiz.bevoelkerung.generator import AEQUIVALENZSKALA

from .format import (
    balken,
    chf_aggregat,
    chf_genau,
    chf_vorzeichen,
    gerundete_prozente,
    gerundete_summe,
    mrd,
    prozent,
    zahl,
)
from .inhalte import (
    BEZUGSBASIS_HINWEIS,
    BEZUGSBASIS_ZEILEN,
    EINNAHME_BLOECKE,
    EINSCHRAENKUNG,
    INZIDENZ_HINWEISE,
    RUNDUNG_HINWEISE,
    e007_satz,
)
from .lauf import Lauf
from .metriken import (
    DezilAufkommen,
    DezilBelastung,
    EinnahmenVergleich,
    EinnahmeZeile,
    GewinnVerlierer,
    aufkommen_je_dezil,
    dezilbelastung,
    einnahmen_vergleich,
)
from .szenario import SzenarioErgebnis, datenstand_hash, kalibrierungsstand


def _tabellenkopf(spalten: Sequence[str]) -> list[str]:
    return ["| " + " | ".join(spalten) + " |", "|" + "|".join("---" for _ in spalten) + "|"]


def _zeile(werte: Iterable[object]) -> str:
    return "| " + " | ".join(str(wert) for wert in werte) + " |"


def _e007(roh: float, gerundet: float, bezug: str = "Summe") -> str:
    return e007_satz(roh, gerundet, bezug)


def _delta_zeile(zeile: EinnahmeZeile) -> list[object]:
    delta_prozent = "—" if zeile.delta_prozent is None else prozent(zeile.delta_prozent)
    return [
        zeile.ebene,
        zeile.bezeichnung,
        chf_aggregat(zeile.baseline),
        chf_aggregat(zeile.szenario),
        chf_aggregat(zeile.delta),
        delta_prozent,
    ]


def _kopf(aus: list[str], lauf: Lauf, ergebnis: SzenarioErgebnis | None) -> None:
    kanton = lauf.datenstand.kanton
    jahr = lauf.datenstand.referenzjahr
    bev = lauf.bevoelkerung
    if ergebnis is None:
        bericht = "Baseline"
        parameterstand = "Baseline (unverändert)"
        datenstand_hash_text = f"`{datenstand_hash(lauf.datenstand, lauf.kalibrierung)[:16]}…`"
    else:
        szenario = ergebnis.szenario
        bericht = f"Szenario `{szenario.name}` (Version {szenario.version})"
        parameterstand = (
            f"Szenario `{szenario.name}` Version {szenario.version}, "
            f"Hash `{szenario.parameter_hash[:16]}…`"
        )
        datenstand_hash_text = f"`{ergebnis.datenstand_hash[:16]}…`"
    kalibrierung = (
        ergebnis.kalibrierungsstand
        if ergebnis is not None
        else kalibrierungsstand(lauf.kalibrierung)
    )
    aus.extend(
        [
            f"# Steuerbelastung und Steueraufkommen — Kanton {kanton} {jahr}",
            "",
            f"- **Bericht:** {bericht}",
            (
                f"- **Datenstand:** Kanton {kanton}, Referenzjahr {jahr}, "
                f"{len(lauf.datenstand.quellen)} Dateien"
            ),
            f"- **Datenstand-Hash:** {datenstand_hash_text}",
            f"- **Kalibrierungsstand:** {kalibrierung}",
            f"- **Parameterstand:** {parameterstand}",
            f"- **Startwert (Seed):** {bev.seed}",
            (
                f"- **Hochrechnung:** {zahl(lauf.anzahl_haushalte)} Haushalte, "
                f"{zahl(lauf.anzahl_personen)} Personen (Modell) auf "
                f"{zahl(bev.hochrechnung_personen)} Personen, Gewicht "
                f"{bev.gewicht:.4f} je Person"
            ),
            "",
        ]
    )


def _bezugsbasis(aus: list[str]) -> None:
    aus.extend(
        [
            "## Bezugsbasis (FR-001(e))",
            "",
            BEZUGSBASIS_HINWEIS,
            "",
            "| Bezugsbasis | Definition |",
            "|---|---|",
        ]
    )
    for name, definition in BEZUGSBASIS_ZEILEN:
        aus.append(f"| {name} | {definition} |")
    aus.append("")


def _datenstand(aus: list[str], lauf: Lauf) -> None:
    aus.extend(
        [
            "## Datenstand (FR-027, FR-030)",
            "",
            "| Datei | Quelle | Referenzjahr | Stand | Status |",
            "|---|---|---|---|---|",
        ]
    )
    for quelle in lauf.datenstand.quellen:
        aus.append(
            _zeile(
                [
                    quelle.datei,
                    quelle.quelle,
                    quelle.referenzjahr,
                    quelle.stand.isoformat(),
                    quelle.status,
                ]
            )
        )
    anker = lauf.anker
    aus.append(
        _zeile(
            ["anker.csv", anker.quelle, anker.referenzjahr, anker.stand.isoformat(), anker.status]
        )
    )
    aus.append("")


def _einnahmen(aus: list[str], vergleich: EinnahmenVergleich, *, mit_szenario: bool) -> None:
    aus.extend(["## Metrik (a) — Einnahmen je Ebene und Abgabeart (FR-023(a))", ""])
    aus.append(
        "Bezugsbasis: hochgerechnete Jahreswerte je Abgabeart. NP-Mikrosimulation, "
        "JP-Aggregatblock und Bundesaggregate bleiben getrennt; der Total addiert sie "
        "(FR-033(a), FR-034(a)). Die Verrechnungssteuer erscheint brutto und mit "
        "gleich hohem Rückfluss, netto null (Q15, FR-006)."
    )
    aus.append("")
    bloecke = EINNAHME_BLOECKE
    spalten = (
        ["Ebene", "Abgabeart", "Baseline CHF", "Szenario CHF", "Δ CHF", "Δ %"]
        if mit_szenario
        else ["Ebene", "Abgabeart", "CHF"]
    )
    for kategorie, titel in bloecke:
        aus.extend([f"### {titel}", ""])
        aus.extend(_tabellenkopf(spalten))
        zeilen_liste = [zeile for zeile in vergleich.zeilen if zeile.kategorie == kategorie]
        for zeile in zeilen_liste:
            if mit_szenario:
                aus.append(_zeile(_delta_zeile(zeile)))
            else:
                aus.append(_zeile([zeile.ebene, zeile.bezeichnung, chf_aggregat(zeile.baseline)]))
        basis_summe, szenario_summe = vergleich.summe(kategorie)
        if mit_szenario:
            aus.append(
                _zeile(
                    [
                        "**Summe Block**",
                        "",
                        f"**{chf_aggregat(basis_summe)}**",
                        f"**{chf_aggregat(szenario_summe)}**",
                        f"**{chf_aggregat(szenario_summe - basis_summe)}**",
                        "—"
                        if abs(basis_summe) < 1e-9
                        else prozent((szenario_summe - basis_summe) / basis_summe),
                    ]
                )
            )
        else:
            aus.append(_zeile(["**Summe Block**", "", f"**{chf_aggregat(basis_summe)}**"]))
        aus.append("")
        aus.append(
            _e007(
                basis_summe,
                gerundete_summe(zeile.baseline for zeile in zeilen_liste),
                "Baseline",
            )
        )
        if mit_szenario:
            aus.append(
                _e007(
                    szenario_summe,
                    gerundete_summe(zeile.szenario for zeile in zeilen_liste),
                    "Szenario",
                )
            )
            aus.append(
                _e007(
                    szenario_summe - basis_summe,
                    gerundete_summe(zeile.szenario - zeile.baseline for zeile in zeilen_liste),
                    "Δ",
                )
            )
        aus.append("")
    if mit_szenario:
        aus.extend(_tabellenkopf(["Block", "Baseline CHF", "Szenario CHF", "Δ CHF", "Δ %"]))
        for kategorie, titel in bloecke:
            basis_summe, szenario_summe = vergleich.summe(kategorie)
            aus.append(
                _zeile(
                    [
                        titel.split(" — ")[0],
                        chf_aggregat(basis_summe),
                        chf_aggregat(szenario_summe),
                        chf_aggregat(szenario_summe - basis_summe),
                        "—"
                        if abs(basis_summe) < 1e-9
                        else prozent((szenario_summe - basis_summe) / basis_summe),
                    ]
                )
            )
        aus.append(
            _zeile(
                [
                    "**Total Aufkommen**",
                    f"**{chf_aggregat(vergleich.total_baseline)}**",
                    f"**{chf_aggregat(vergleich.total_szenario)}**",
                    f"**{chf_aggregat(vergleich.total_szenario - vergleich.total_baseline)}**",
                    "—"
                    if abs(vergleich.total_baseline) < 1e-9
                    else prozent(
                        (vergleich.total_szenario - vergleich.total_baseline)
                        / vergleich.total_baseline
                    ),
                ]
            )
        )
        aus.append("")
        aus.append(
            _e007(
                vergleich.total_baseline,
                sum(gerundete_summe([vergleich.summe(kategorie)[0]]) for kategorie, _ in bloecke),
                "Baseline",
            )
        )
        aus.append(
            _e007(
                vergleich.total_szenario,
                sum(gerundete_summe([vergleich.summe(kategorie)[1]]) for kategorie, _ in bloecke),
                "Szenario",
            )
        )
        aus.append(
            _e007(
                vergleich.total_szenario - vergleich.total_baseline,
                sum(
                    gerundete_summe([vergleich.summe(kategorie)[1] - vergleich.summe(kategorie)[0]])
                    for kategorie, _ in bloecke
                ),
                "Δ",
            )
        )
        aus.append("")
    else:
        aus.append(
            f"**Total Aufkommen:** CHF {chf_aggregat(vergleich.total_baseline)} = "
            f"NP pro Person CHF {chf_aggregat(vergleich.summe('np')[0])} + "
            f"JP CHF {chf_aggregat(vergleich.summe('jp')[0])} + "
            f"Bundesaggregate CHF {chf_aggregat(vergleich.summe('bundesaggregat')[0])}."
        )
        aus.append("")
    aus.extend(["### Je Ebene (FR-017)", ""])
    ebene_spalten = (
        ["Ebene", "Baseline CHF", "Szenario CHF", "Δ CHF", "Δ %"]
        if mit_szenario
        else ["Ebene", "CHF"]
    )
    aus.extend(_tabellenkopf(ebene_spalten))
    for zeile in vergleich.je_ebene():
        if mit_szenario:
            aus.append(
                _zeile(
                    [
                        zeile.bezeichnung,
                        chf_aggregat(zeile.baseline),
                        chf_aggregat(zeile.szenario),
                        chf_aggregat(zeile.delta),
                        "—" if zeile.delta_prozent is None else prozent(zeile.delta_prozent),
                    ]
                )
            )
        else:
            aus.append(_zeile([zeile.bezeichnung, chf_aggregat(zeile.baseline)]))
    aus.append("")
    ebene_zeilen = vergleich.je_ebene()
    aus.append(
        _e007(
            vergleich.total_baseline,
            gerundete_summe(zeile.baseline for zeile in ebene_zeilen),
            "Baseline",
        )
    )
    if mit_szenario:
        aus.append(
            _e007(
                vergleich.total_szenario,
                gerundete_summe(zeile.szenario for zeile in ebene_zeilen),
                "Szenario",
            )
        )
        aus.append(
            _e007(
                vergleich.total_szenario - vergleich.total_baseline,
                gerundete_summe(zeile.delta for zeile in ebene_zeilen),
                "Δ",
            )
        )
    aus.append("")


def _aufkommen_dezile(aus: list[str], aufkommen: Sequence[DezilAufkommen]) -> None:
    aus.extend(["## Aufkommen je Dezil (FR-023(a))", ""])
    aus.append(
        "Zerlegung des pro-Person-Aufkommens (NP-Mikrosimulation plus "
        "Beitragsaufkommen inklusive MWST; ohne JP-Block und Bundesaggregate, "
        "FR-033(a), FR-034(a)). Die Dezile sind einmal auf der Baseline fixiert "
        "und personengewichtet (FR-022). Die Anteile sind Anzeige-Rundungen auf "
        "zwei Stellen; ihre Summe ist mit dem Grössten-Rest-Verfahren exakt "
        "100.00 % (E-007)."
    )
    aus.append("")
    aus.extend(_tabellenkopf(["Dezil", "Aufkommen (Mrd CHF)", "Anteil", "Balken"]))
    anteile = [eintrag.anteil for eintrag in aufkommen]
    gerundet = gerundete_prozente(anteile)
    maximum = max(anteile) if anteile else 0.0
    for eintrag, anzeige in zip(aufkommen, gerundet, strict=True):
        aus.append(
            _zeile(
                [
                    eintrag.dezil,
                    mrd(eintrag.aufkommen),
                    f"{anzeige:.2f} %",
                    balken(eintrag.anteil, maximum),
                ]
            )
        )
    aus.append(
        _zeile(
            [
                "**Total**",
                f"**{mrd(sum(eintrag.aufkommen for eintrag in aufkommen))}**",
                f"**{sum(gerundet):.2f} %**",
                "",
            ]
        )
    )
    aus.append("")
    gesamt = sum(eintrag.aufkommen for eintrag in aufkommen)
    aus.append(
        "Bezugsbasis: Summe der Dezilaufkommen = pro-Person-Aufkommen "
        f"(CHF {chf_aggregat(gesamt)}). "
        "JP-Aggregatblock und Bundesaggregate sind nicht pro Person verteilt."
    )
    aus.append(
        "Die Mrd-Spalte ist auf drei Nachkommastellen angezeigt; die Summe der "
        "angezeigten Mrd-Werte kann deshalb um bis zu 0.005 Mrd abweichen "
        f"(E-007). Exakt: CHF {chf_genau(gesamt)}."
    )
    aus.append("")


def _dezilbelastung(aus: list[str], werte: Sequence[DezilBelastung], *, mit_szenario: bool) -> None:
    aus.extend(["## Metrik (b) — Effektive Durchschnittsbelastung je Dezil (FR-023(b))", ""])
    aus.append(
        "**Bezugsbasis (FR-001(e)):** Ø-Belastung je Person enthält Steuern, "
        "Arbeitnehmer- und Arbeitgeberanteil der Sozialabgaben und MWST. "
        "Ø-Satz = Totalbelastung / Bruttoeinkommen. Grenz-Satz = Belastung einer "
        "zusätzlichen Einheit Erwerbseinkommen (Durchschnitts- und Grenzbelastung, "
        "FR-001(c)). Die Sicht «nur direkte Steuern» enthält direkte Bundes-, "
        "Kantons- und Gemeindesteuern inklusive Vermögenssteuer, ohne MWST und ohne "
        "Sozialabgaben."
    )
    aus.append("")
    aus.append(
        f"**Gruppierung (FR-022(b)):** zehn Einkommensdezile, einmal auf der Baseline "
        f"fixiert, personengewichtet; Äquivalenzskala OECD-modifiziert "
        f"({AEQUIVALENZSKALA[0]:.1f} / {AEQUIVALENZSKALA[1]:.1f} / "
        f"{AEQUIVALENZSKALA[2]:.1f}). Szenarien ordnen nie neu (FR-022(a))."
    )
    aus.append("")
    spalten = [
        "Dezil",
        "Haushalte",
        "Personen",
        "Ø Brutto/Person CHF",
    ]
    if mit_szenario:
        spalten.extend(
            [
                "Ø Belastung/Person Basis",
                "Ø Belastung/Person Szenario",
                "Ø-Satz Basis %",
                "Ø-Satz Szenario %",
                "Grenz-Satz Basis %",
                "Grenz-Satz Szenario %",
                "Direkte Steuern Basis %",
                "Direkte Steuern Szenario %",
            ]
        )
    else:
        spalten.extend(["Ø Belastung/Person", "Ø-Satz %", "Grenz-Satz %", "Direkte Steuern %"])
    aus.extend(_tabellenkopf(spalten))
    for eintrag in werte:
        if mit_szenario:
            aus.append(
                _zeile(
                    [
                        eintrag.dezil,
                        zahl(eintrag.haushalte),
                        zahl(int(round(eintrag.personen))),
                        chf_genau(eintrag.brutto_pro_person),
                        chf_genau(eintrag.belastung_pro_person_baseline),
                        chf_genau(eintrag.belastung_pro_person_szenario),
                        f"{eintrag.satz_baseline * 100:.2f} %",
                        f"{eintrag.satz_szenario * 100:.2f} %",
                        f"{eintrag.grenz_satz_baseline * 100:.2f} %",
                        f"{eintrag.grenz_satz_szenario * 100:.2f} %",
                        f"{eintrag.direkt_satz_baseline * 100:.2f} %",
                        f"{eintrag.direkt_satz_szenario * 100:.2f} %",
                    ]
                )
            )
        else:
            aus.append(
                _zeile(
                    [
                        eintrag.dezil,
                        zahl(eintrag.haushalte),
                        zahl(int(round(eintrag.personen))),
                        chf_genau(eintrag.brutto_pro_person),
                        chf_genau(eintrag.belastung_pro_person_baseline),
                        f"{eintrag.satz_baseline * 100:.2f} %",
                        f"{eintrag.grenz_satz_baseline * 100:.2f} %",
                        f"{eintrag.direkt_satz_baseline * 100:.2f} %",
                    ]
                )
            )
    aus.append("")


def _gewinn_verlierer(aus: list[str], werte: GewinnVerlierer | None) -> None:
    aus.extend(["## Metrik (c) — Gewinner und Verlierer (FR-023(c))", ""])
    if werte is None:
        aus.extend(
            [
                "Kein Szenario: Die Gewinner-/Verliereranalyse erscheint im Szenariobericht.",
                "",
            ]
        )
        return
    aus.append(
        "**Bezugsbasis (FR-001(e)):** Nettoänderung des verfügbaren Einkommens "
        "(Bruttoeinkommen minus Arbeitnehmeranteil minus Steuern; ohne MWST und ohne "
        "Arbeitgeberanteil). Δ % = aggregierte Nettoänderung / aggregiertes verfügbares "
        "Baseline-Einkommen derselben Gruppe. Gewinn oder Verlust ab "
        f"CHF {chf_genau(werte.schwelle)} je Haushalt; kleinere Änderungen sind neutral. "
        "Die Gruppen sind die fixierten Baseline-Dezile (FR-022(a)) und die "
        "Haushaltstypen der Ziehung."
    )
    aus.append("")
    gesamt = werte.gesamt
    aus.append(
        f"Gesamt: {zahl(gesamt.anzahl)} Haushalte (Modellstichprobe), "
        f"Ø Δ CHF {chf_vorzeichen(gesamt.delta_mittel)}, "
        f"Δ {prozent(gesamt.delta_prozent)} des verfügbaren Baseline-Einkommens; "
        f"{zahl(gesamt.gewinner)} Gewinner, {zahl(gesamt.verlierer)} Verlierer, "
        f"{zahl(gesamt.neutral)} neutral."
    )
    aus.append("")
    aus.extend(["### Je Dezil", ""])
    aus.extend(
        _tabellenkopf(
            [
                "Dezil",
                "Haushalte",
                "Ø Δ CHF",
                "Δ % des verfügbaren Baseline-Einkommens",
                "Gewinner",
                "Verlierer",
                "Neutral",
            ]
        )
    )
    for gruppe in werte.nach_dezil:
        aus.append(
            _zeile(
                [
                    gruppe.schluessel.removeprefix("dezil_"),
                    zahl(gruppe.anzahl),
                    chf_vorzeichen(gruppe.delta_mittel),
                    prozent(gruppe.delta_prozent),
                    zahl(gruppe.gewinner),
                    zahl(gruppe.verlierer),
                    zahl(gruppe.neutral),
                ]
            )
        )
    aus.append("")
    aus.extend(["### Je Haushaltstyp", ""])
    aus.extend(
        _tabellenkopf(
            [
                "Haushaltstyp",
                "Haushalte",
                "Ø Δ CHF",
                "Δ % des verfügbaren Baseline-Einkommens",
                "Gewinner",
                "Verlierer",
                "Neutral",
            ]
        )
    )
    for gruppe in werte.nach_typ:
        aus.append(
            _zeile(
                [
                    gruppe.schluessel,
                    zahl(gruppe.anzahl),
                    chf_vorzeichen(gruppe.delta_mittel),
                    prozent(gruppe.delta_prozent),
                    zahl(gruppe.gewinner),
                    zahl(gruppe.verlierer),
                    zahl(gruppe.neutral),
                ]
            )
        )
    aus.append("")
    aus.append(
        "**Bezugsbasis (FR-001(e), FR-022):** Die Gruppierung ist die "
        "personengewichtete Baseline-Dezilzuordnung und wird im Szenario nicht neu "
        "sortiert. Ø Δ und die Gewinner-/Verlierer-Zähler sind ungewichtet über die "
        "Modell-Haushalte gerechnet («Modellstichprobe»); Δ % ist die aggregierte "
        "Nettoänderung geteilt durch das aggregierte verfügbare "
        "Baseline-Einkommen derselben Gruppe."
    )
    aus.append("")


def _anker(aus: list[str], lauf: Lauf, ergebnis: SzenarioErgebnis | None) -> None:
    abgleich = ergebnis.messung.abgleich if ergebnis is not None else lauf.abgleich
    aus.extend(["## Anker-Tafel (FR-016, NFR-012)", ""])
    if ergebnis is not None:
        aus.append(
            "Die Abweichungen des Szenarios sind gewollt: Die Anker sind Ziele der "
            "Baseline-Kalibrierung; das Szenario verändert Parameter und weicht deshalb "
            "systematisch ab. Die Tafel dient der Rückführbarkeit (NFR-004)."
        )
        aus.append("")
    aus.extend(
        _tabellenkopf(
            [
                "Anker",
                "Kategorie",
                "Ebene/Abgabeart",
                "Modell CHF",
                "Anker CHF",
                "Abweichung",
                "Status",
            ]
        )
    )
    for eintrag in abgleich:
        anker = eintrag.anker
        modell = "—" if eintrag.modellwert is None else chf_aggregat(eintrag.modellwert)
        wert = "—" if anker.wert_chf is None else chf_aggregat(anker.wert_chf)
        abweichung = "—" if eintrag.abweichung is None else prozent(eintrag.abweichung)
        aus.append(
            _zeile(
                [
                    anker.id,
                    anker.kategorie,
                    f"{anker.ebene}/{anker.abgabeart}",
                    modell,
                    wert,
                    abweichung,
                    eintrag.status,
                ]
            )
        )
    aus.append("")
    luecken = [eintrag for eintrag in abgleich if eintrag.anker.status == "luecke"]
    if luecken:
        aus.extend(["Lücken (FR-016(g), keine erfundenen Werte):", ""])
        for eintrag in luecken:
            anker = eintrag.anker
            proxy = f", Proxy {anker.proxy_jahr}" if anker.proxy_jahr is not None else ""
            aus.append(
                f"- **{anker.id}** ({anker.ebene}/{anker.abgabeart}): {anker.quelle} "
                f"({anker.jahr}{proxy}) — {anker.bemerkung}"
            )
        aus.append("")
    kommend = [eintrag for eintrag in abgleich if eintrag.anker.status == "kommend"]
    if kommend:
        aus.extend(["Kommend (noch kein Modellposten):", ""])
        for eintrag in kommend:
            anker = eintrag.anker
            aus.append(f"- **{anker.id}** ({anker.ebene}/{anker.abgabeart}): {anker.bemerkung}")
        aus.append("")
    aus.extend(["Quelle und Jahr je Anker (FR-016(e), FR-027):", ""])
    for eintrag in abgleich:
        anker = eintrag.anker
        proxy = f", Proxy {anker.proxy_jahr}" if anker.proxy_jahr is not None else ""
        aus.append(
            f"- {anker.id}: {anker.quelle} ({anker.jahr}{proxy}, Stand {anker.stand.isoformat()})"
        )
    aus.append("")


def _aenderungen(aus: list[str], ergebnis: SzenarioErgebnis | None) -> None:
    aus.extend(["## Änderungsliste gegenüber Baseline (FR-019, FR-021)", ""])
    if ergebnis is None:
        aus.extend(["Baseline — keine Änderung (Referenzfall).", ""])
        return
    if ergebnis.szenario.beschreibung:
        aus.extend([ergebnis.szenario.beschreibung, ""])
    if not ergebnis.aenderungen:
        aus.extend(["Keine inhaltliche Änderung; die Parameter entsprechen der Baseline.", ""])
        return
    aus.extend(_tabellenkopf(["Bereich", "Schlüssel", "Baseline", "Szenario"]))
    for aenderung in ergebnis.aenderungen:
        aus.append(
            _zeile([aenderung.bereich, aenderung.schluessel, aenderung.basis, aenderung.szenario])
        )
    aus.append("")


def _inzidenz(aus: list[str]) -> None:
    aus.extend(["## Inzidenz je Abgabeart (FR-018)", ""])
    for name, text in INZIDENZ_HINWEISE:
        aus.append(f"- **{name}:** {text}")
    aus.append("")


def _rundung(aus: list[str]) -> None:
    aus.extend(["## Rundung und Rückführbarkeit (NFR-004, NFR-007, E-007)", ""])
    for hinweis in RUNDUNG_HINWEISE:
        aus.append(f"- {hinweis}")
    aus.append("")


def _einschraenkung(aus: list[str]) -> None:
    aus.extend(["## Einschränkung (FR-021(a), Q4)", "", EINSCHRAENKUNG, ""])


def basis_dezilbelastung(lauf: Lauf) -> tuple[DezilBelastung, ...]:
    haushalte = lauf.bevoelkerung.haushalte
    personen = (haushalte.erwachsene + haushalte.kinder).astype(np.float64)
    return dezilbelastung(
        lauf.engine_bericht.haushalte,
        lauf.engine_bericht.haushalte,
        haushalte.dezil,
        personen,
    )


def als_markdown(
    lauf: Lauf,
    *,
    ergebnis: SzenarioErgebnis | None = None,
) -> str:
    """Erzeugt den Markdown-Bericht der Baseline oder eines Szenarios.

    Der Bericht ist deterministisch: keine Wanduhr, keine Laufzeit. Der
    Erstellungszeitpunkt steht im Szenario-Artefakt (NFR-004), nicht im
    getrackten Markdown.
    """

    mit_szenario = ergebnis is not None
    if ergebnis is not None:
        vergleich = ergebnis.metriken.einnahmen
        dezile = ergebnis.metriken.dezile
        gewinn = ergebnis.metriken.gewinn_verlierer
        aufkommen = ergebnis.metriken.aufkommen_szenario
    else:
        vergleich = einnahmen_vergleich(lauf.kennzahlen, lauf.kennzahlen)
        dezile = basis_dezilbelastung(lauf)
        gewinn = None
        aufkommen = aufkommen_je_dezil(lauf.dezile)

    aus: list[str] = []
    _kopf(aus, lauf, ergebnis)
    _bezugsbasis(aus)
    _datenstand(aus, lauf)
    _einnahmen(aus, vergleich, mit_szenario=mit_szenario)
    _aufkommen_dezile(aus, aufkommen)
    _dezilbelastung(aus, dezile, mit_szenario=mit_szenario)
    _gewinn_verlierer(aus, gewinn)
    _anker(aus, lauf, ergebnis)
    _aenderungen(aus, ergebnis)
    _inzidenz(aus)
    _rundung(aus)
    _einschraenkung(aus)
    return "\n".join(aus).rstrip() + "\n"


__all__ = ["als_markdown"]
