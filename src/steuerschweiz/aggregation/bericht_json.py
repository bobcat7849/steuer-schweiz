"""JSON-Fassung des Berichts für die Weboberfläche (FR-031, FR-023, NFR-004).

Dieselbe Quelle wie der Markdown-Bericht: derselbe ``Lauf``, dasselbe
``SzenarioErgebnis`` und dieselben Formatierer (``aggregation.format``,
``aggregation.inhalte``). Hier wird nichts gerechnet, nur die bereits
berechneten Werte strukturiert und im Schweizer Format (NFR-007) beschriftet.
"""

from __future__ import annotations

from collections.abc import Sequence

from steuerschweiz.bevoelkerung import Bevoelkerung as GeneratorBevoelkerung
from steuerschweiz.daten import AnkerDatei
from steuerschweiz.daten.schema import Datenstand, Kalibrierung, SzenarioDatei
from steuerschweiz.engine import markierungen as engine_markierungen
from steuerschweiz.kalibrierung import AnkerAbgleich

from .format import (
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
from .lauf import Lauf, Quelle
from .markdown import basis_dezilbelastung
from .metriken import (
    DezilAufkommen,
    DezilBelastung,
    EinnahmenVergleich,
    EinnahmeZeile,
    Gruppe,
    Metriken,
    aufkommen_je_dezil,
    einnahmen_vergleich,
)
from .szenario import SzenarioErgebnis, datenstand_hash, kalibrierungsstand

Bericht = dict[str, object]


def _chf(wert: float) -> dict[str, object]:
    return {"wert": wert, "anzeige": chf_aggregat(wert)}


def _chf_genau(wert: float) -> dict[str, object]:
    return {"wert": wert, "anzeige": chf_genau(wert)}


def _prozent(wert: float) -> dict[str, object]:
    return {"wert": wert, "anzeige": prozent(wert)}


def _satz(wert: float) -> dict[str, object]:
    return {"wert": wert, "anzeige": f"{wert * 100:.2f} %"}


def _kopf(
    datenstand: Datenstand,
    bevoelkerung: GeneratorBevoelkerung,
    *,
    mit_szenario: bool,
    szenario: SzenarioDatei | None,
    datenstand_hash: str,
    kalibrierungsstand_text: str,
) -> Bericht:
    kanton = datenstand.kanton
    jahr = datenstand.referenzjahr
    bev = bevoelkerung
    if mit_szenario:
        if szenario is None:
            raise ValueError("Szenariobericht braucht das Szenario-Artefakt")
        bericht = f"Szenario `{szenario.name}` (Version {szenario.version})"
        parameterstand = (
            f"Szenario `{szenario.name}` Version {szenario.version}, "
            f"Hash `{szenario.parameter_hash[:16]}…`"
        )
    else:
        bericht = "Baseline"
        parameterstand = "Baseline (unverändert)"
    return {
        "titel": f"Steuerbelastung und Steueraufkommen — Kanton {kanton} {jahr}",
        "bericht": bericht,
        "kanton": kanton,
        "referenzjahr": jahr,
        "datenstand": (f"Kanton {kanton}, Referenzjahr {jahr}, {len(datenstand.quellen)} Dateien"),
        "datenstand_hash": datenstand_hash,
        "datenstand_hash_kurz": f"{datenstand_hash[:16]}…",
        "kalibrierungsstand": kalibrierungsstand_text,
        "parameterstand": parameterstand,
        "seed": bev.seed,
        "hochrechnung": {
            "haushalte": len(bev.haushalte.typ),
            "personen": len(bev.personen.alter),
            "haushalte_anzeige": zahl(len(bev.haushalte.typ)),
            "personen_anzeige": zahl(len(bev.personen.alter)),
            "hochrechnung_personen": bev.hochrechnung_personen,
            "hochrechnung_personen_anzeige": zahl(bev.hochrechnung_personen),
            "gewicht": bev.gewicht,
            "gewicht_anzeige": f"{bev.gewicht:.4f}",
        },
        "mit_szenario": mit_szenario,
    }


def _datenstand(datenstand: Datenstand, anker: AnkerDatei) -> Bericht:
    quellen = [
        {
            "datei": quelle.datei,
            "quelle": quelle.quelle,
            "referenzjahr": quelle.referenzjahr,
            "stand": quelle.stand.isoformat(),
            "status": quelle.status,
        }
        for quelle in datenstand.quellen
    ]
    quellen.append(
        {
            "datei": "anker.csv",
            "quelle": anker.quelle,
            "referenzjahr": anker.referenzjahr,
            "stand": anker.stand.isoformat(),
            "status": anker.status,
        }
    )
    return {"quellen": quellen}


def _einnahmezeile(zeile: EinnahmeZeile) -> Bericht:
    return {
        "schluessel": zeile.schluessel,
        "bezeichnung": zeile.bezeichnung,
        "ebene": zeile.ebene,
        "baseline": _chf(zeile.baseline),
        "szenario": _chf(zeile.szenario),
        "delta": _chf(zeile.delta),
        "delta_prozent": (
            {"wert": None, "anzeige": "—"}
            if zeile.delta_prozent is None
            else _prozent(zeile.delta_prozent)
        ),
    }


def _rundung(roh: float, gerundet: float, bezug: str) -> Bericht:
    return {
        "bezug": bezug,
        "roh": roh,
        "gerundet": gerundet,
        "differenz": gerundet - roh,
        "anzeige": e007_satz(roh, gerundet, bezug),
    }


def _einnahmen(
    vergleich: EinnahmenVergleich, *, mit_szenario: bool, summe_pro_person: float, personen: float
) -> Bericht:
    bloecke: list[Bericht] = []
    for kategorie, titel in EINNAHME_BLOECKE:
        zeilen = [zeile for zeile in vergleich.zeilen if zeile.kategorie == kategorie]
        basis_summe, szenario_summe = vergleich.summe(kategorie)
        rundung: list[Bericht] = [
            _rundung(basis_summe, gerundete_summe(zeile.baseline for zeile in zeilen), "Baseline")
        ]
        if mit_szenario:
            rundung.append(
                _rundung(
                    szenario_summe,
                    gerundete_summe(zeile.szenario for zeile in zeilen),
                    "Szenario",
                )
            )
            rundung.append(
                _rundung(
                    szenario_summe - basis_summe,
                    gerundete_summe(zeile.szenario - zeile.baseline for zeile in zeilen),
                    "Δ",
                )
            )
        bloecke.append(
            {
                "kategorie": kategorie,
                "titel": titel,
                "kurz": titel.split(" — ")[0],
                "zeilen": [_einnahmezeile(zeile) for zeile in zeilen],
                "summe": {
                    "baseline": _chf(basis_summe),
                    "szenario": _chf(szenario_summe),
                    "delta": _chf(szenario_summe - basis_summe),
                    "delta_prozent": _delta_prozent(szenario_summe - basis_summe, basis_summe),
                },
                "rundung": rundung,
            }
        )

    total_basis = vergleich.total_baseline
    total_szenario = vergleich.total_szenario
    total_rundung = [
        _rundung(
            total_basis,
            sum(
                gerundete_summe([vergleich.summe(kategorie)[0]])
                for kategorie, _ in EINNAHME_BLOECKE
            ),
            "Baseline",
        )
    ]
    if mit_szenario:
        total_rundung.append(
            _rundung(
                total_szenario,
                sum(
                    gerundete_summe([vergleich.summe(kategorie)[1]])
                    for kategorie, _ in EINNAHME_BLOECKE
                ),
                "Szenario",
            )
        )
        total_rundung.append(
            _rundung(
                total_szenario - total_basis,
                sum(
                    gerundete_summe([vergleich.summe(kategorie)[1] - vergleich.summe(kategorie)[0]])
                    for kategorie, _ in EINNAHME_BLOECKE
                ),
                "Δ",
            )
        )

    return {
        "bloecke": bloecke,
        "total": {
            "baseline": _chf(total_basis),
            "szenario": _chf(total_szenario),
            "delta": _chf(total_szenario - total_basis),
            "delta_prozent": _delta_prozent(total_szenario - total_basis, total_basis),
        },
        "rundung": total_rundung,
        "summe_pro_person": {
            "wert": summe_pro_person,
            "anzeige": chf_aggregat(summe_pro_person),
            "je_person": summe_pro_person / personen,
            "je_person_anzeige": chf_genau(summe_pro_person / personen),
        },
        "je_ebene": [
            {
                "ebene": zeile.bezeichnung,
                "baseline": _chf(zeile.baseline),
                "szenario": _chf(zeile.szenario),
                "delta": _chf(zeile.delta),
            }
            for zeile in vergleich.je_ebene()
        ],
    }


def _delta_prozent(delta: float, basis: float) -> Bericht:
    if abs(basis) < 1e-9:
        return {"wert": None, "anzeige": "—"}
    return _prozent(delta / basis)


def _aufkommen(aufkommen: Sequence[DezilAufkommen]) -> Bericht:
    anteile = [eintrag.anteil for eintrag in aufkommen]
    gerundet = gerundete_prozente(anteile)
    maximum = max(anteile) if anteile else 0.0
    zeilen = [
        {
            "dezil": eintrag.dezil,
            "aufkommen": _chf(eintrag.aufkommen),
            "aufkommen_mrd": mrd(eintrag.aufkommen),
            "anteil": eintrag.anteil,
            "anteil_anzeige": f"{anzeige:.2f} %",
            "balken_breite": round(eintrag.anteil / maximum * 100, 1) if maximum > 0 else 0.0,
        }
        for eintrag, anzeige in zip(aufkommen, gerundet, strict=True)
    ]
    gesamt = sum(eintrag.aufkommen for eintrag in aufkommen)
    return {
        "zeilen": zeilen,
        "total": {
            "aufkommen": _chf(gesamt),
            "aufkommen_mrd": mrd(gesamt),
            "anteil_anzeige": f"{sum(gerundet):.2f} %",
        },
        "hinweis": (
            "Bezugsbasis: Summe der Dezilaufkommen = pro-Person-Aufkommen "
            f"(CHF {chf_aggregat(gesamt)}). JP-Aggregatblock und Bundesaggregate sind nicht "
            "pro Person verteilt."
        ),
        "rundungshinweis": (
            "Die Mrd-Spalte ist auf drei Nachkommastellen angezeigt; die Summe der "
            "angezeigten Mrd-Werte kann deshalb um bis zu 0.005 Mrd abweichen (E-007). "
            f"Exakt: CHF {chf_genau(gesamt)}."
        ),
    }


def _dezilzeile(eintrag: DezilBelastung) -> Bericht:
    return {
        "dezil": eintrag.dezil,
        "haushalte": eintrag.haushalte,
        "haushalte_anzeige": zahl(eintrag.haushalte),
        "personen": eintrag.personen,
        "personen_anzeige": zahl(int(round(eintrag.personen))),
        "brutto_pro_person": _chf_genau(eintrag.brutto_pro_person),
        "belastung_pro_person_baseline": _chf_genau(eintrag.belastung_pro_person_baseline),
        "belastung_pro_person_szenario": _chf_genau(eintrag.belastung_pro_person_szenario),
        "satz_baseline": _satz(eintrag.satz_baseline),
        "satz_szenario": _satz(eintrag.satz_szenario),
        "grenz_satz_baseline": _satz(eintrag.grenz_satz_baseline),
        "grenz_satz_szenario": _satz(eintrag.grenz_satz_szenario),
        "direkt_satz_baseline": _satz(eintrag.direkt_satz_baseline),
        "direkt_satz_szenario": _satz(eintrag.direkt_satz_szenario),
        "verfuegbar_pro_person_baseline": _chf_genau(eintrag.verfuegbar_pro_person_baseline),
        "verfuegbar_pro_person_szenario": _chf_genau(eintrag.verfuegbar_pro_person_szenario),
    }


def _gruppe(gruppe: Gruppe, bezeichnung: str) -> Bericht:
    return {
        "schluessel": gruppe.schluessel,
        "bezeichnung": bezeichnung,
        "anzahl": gruppe.anzahl,
        "anzahl_anzeige": zahl(gruppe.anzahl),
        "delta_mittel": _chf_genau(gruppe.delta_mittel),
        "delta_mittel_vorzeichen": chf_vorzeichen(gruppe.delta_mittel),
        "delta_prozent": _prozent(gruppe.delta_prozent),
        "gewinner": gruppe.gewinner,
        "verlierer": gruppe.verlierer,
        "neutral": gruppe.neutral,
        "gewinner_anzeige": zahl(gruppe.gewinner),
        "verlierer_anzeige": zahl(gruppe.verlierer),
        "neutral_anzeige": zahl(gruppe.neutral),
    }


def _gewinn_verlierer(metriken: Metriken) -> Bericht:
    werte = metriken.gewinn_verlierer
    return {
        "schwelle": _chf_genau(werte.schwelle),
        "gesamt": _gruppe(werte.gesamt, "Gesamt"),
        "nach_dezil": [
            _gruppe(gruppe, f"Dezil {gruppe.schluessel.removeprefix('dezil_')}")
            for gruppe in werte.nach_dezil
        ],
        "nach_typ": [_gruppe(gruppe, gruppe.schluessel) for gruppe in werte.nach_typ],
        "hinweis": (
            "Bezugsbasis (FR-001(e)): Nettoänderung des verfügbaren Einkommens. Δ % = "
            "aggregierte Nettoänderung / aggregiertes verfügbares Baseline-Einkommen "
            "derselben Gruppe; Ø Δ und Zähler sind ungewichtet über die Modell-Haushalte."
        ),
    }


def _ankerzeile(abgleich: AnkerAbgleich) -> Bericht:
    anker = abgleich.anker
    return {
        "id": anker.id,
        "kategorie": anker.kategorie,
        "ebene": anker.ebene,
        "abgabeart": anker.abgabeart,
        "ebene_abgabeart": f"{anker.ebene}/{anker.abgabeart}",
        "modell": {"wert": abgleich.modellwert, "anzeige": "—"}
        if abgleich.modellwert is None
        else _chf(abgleich.modellwert),
        "anker": {"wert": anker.wert_chf, "anzeige": "—"}
        if anker.wert_chf is None
        else _chf(anker.wert_chf),
        "abweichung": {"wert": None, "anzeige": "—"}
        if abgleich.abweichung is None
        else _prozent(abgleich.abweichung),
        "status": abgleich.status,
        "ausserhalb": abgleich.ausserhalb,
        "quelle": anker.quelle,
        "jahr": anker.jahr,
        "proxy_jahr": anker.proxy_jahr,
        "stand": anker.stand.isoformat(),
        "bemerkung": anker.bemerkung,
    }


def _anker(abgleich: Sequence[AnkerAbgleich], *, mit_szenario: bool) -> Bericht:
    belegt = [eintrag for eintrag in abgleich if eintrag.anker.status == "belegt"]
    return {
        "zeilen": [_ankerzeile(eintrag) for eintrag in abgleich],
        "zusammenfassung": {
            "belegt": len(belegt),
            "ausserhalb": sum(1 for eintrag in belegt if eintrag.ausserhalb),
            "luecken": sum(1 for eintrag in abgleich if eintrag.anker.status == "luecke"),
            "kommend": sum(1 for eintrag in abgleich if eintrag.anker.status == "kommend"),
        },
        "toleranz_anzeige": "±5 % je Anker (NFR-012)",
        "hinweis": (
            "Die Abweichungen des Szenarios sind gewollt: Die Anker sind Ziele der "
            "Baseline-Kalibrierung; das Szenario verändert Parameter und weicht deshalb "
            "systematisch ab (NFR-004)."
        )
        if mit_szenario
        else "",
    }


def _kalibrierung(kalibrierung: Kalibrierung | None) -> dict[str, object] | None:
    if kalibrierung is None:
        return None
    return {
        "verfahren": kalibrierung.verfahren,
        "stand": kalibrierung.stand.isoformat(),
        "hebel": [
            {
                "id": hebel.id,
                "wert": hebel.wert,
                "wert_anzeige": f"{hebel.wert:.4f}",
                "schritte": hebel.schritte,
                "quelle": hebel.quelle,
            }
            for hebel in kalibrierung.hebel
        ],
    }


def _aenderungen(ergebnis: SzenarioErgebnis) -> list[Bericht]:
    return [
        {
            "bereich": aenderung.bereich,
            "schluessel": aenderung.schluessel,
            "basis": aenderung.basis,
            "szenario": aenderung.szenario,
        }
        for aenderung in ergebnis.aenderungen
    ]


def _bericht(
    *,
    datenstand: Datenstand,
    anker: AnkerDatei,
    bevoelkerung: GeneratorBevoelkerung,
    kalibrierung: Kalibrierung | None,
    markierungen: Sequence[str],
    mit_szenario: bool,
    szenario: SzenarioDatei | None,
    datenstand_hash_wert: str,
    kalibrierungsstand_text: str,
    vergleich: EinnahmenVergleich,
    dezile: Sequence[DezilBelastung],
    aufkommen: Sequence[DezilAufkommen],
    abgleich: Sequence[AnkerAbgleich],
    summe_pro_person: float,
    gewinn: Bericht | None,
    aenderungen: Sequence[Bericht],
    beschreibung: str,
) -> Bericht:
    """Baut die JSON-Fassung aus bereits berechneten Teilen.

    Eine Stelle für den vollen Lauf (:func:`als_json`) und den verteilten
    Browser-Lauf (:func:`als_json_verteilt`): beide liefern dieselbe Struktur,
    weil der Render-Code des Forks sie unverändert liest (Ticket #11.5).
    """

    einnahmen = _einnahmen(
        vergleich,
        mit_szenario=mit_szenario,
        summe_pro_person=summe_pro_person,
        personen=bevoelkerung.hochrechnung_personen,
    )
    return {
        "kopf": _kopf(
            datenstand,
            bevoelkerung,
            mit_szenario=mit_szenario,
            szenario=szenario,
            datenstand_hash=datenstand_hash_wert,
            kalibrierungsstand_text=kalibrierungsstand_text,
        ),
        "bezugsbasis": {
            "hinweis": BEZUGSBASIS_HINWEIS,
            "zeilen": [{"name": name, "definition": text} for name, text in BEZUGSBASIS_ZEILEN],
        },
        "datenstand": _datenstand(datenstand, anker),
        "kalibrierung": _kalibrierung(kalibrierung),
        "einnahmen": einnahmen,
        "aufkommen_dezile": _aufkommen(aufkommen),
        "dezilbelastung": {"zeilen": [_dezilzeile(eintrag) for eintrag in dezile]},
        "gewinn_verlierer": gewinn,
        "anker": _anker(abgleich, mit_szenario=mit_szenario),
        "aenderungen": {"beschreibung": beschreibung, "zeilen": list(aenderungen)},
        "inzidenz": {
            "hinweise": [{"name": name, "text": text} for name, text in INZIDENZ_HINWEISE]
        },
        "rundung": {"hinweise": list(RUNDUNG_HINWEISE)},
        "einschraenkung": EINSCHRAENKUNG,
        "markierungen": list(markierungen),
    }


def als_json(
    lauf: Lauf,
    *,
    ergebnis: SzenarioErgebnis | None = None,
) -> Bericht:
    """Erzeugt den Bericht der Baseline oder eines Szenarios als JSON-Struktur."""

    mit_szenario = ergebnis is not None
    if ergebnis is not None:
        vergleich = ergebnis.metriken.einnahmen
        dezile = ergebnis.metriken.dezile
        aufkommen = ergebnis.metriken.aufkommen_szenario
        abgleich = ergebnis.messung.abgleich
        summe_pro_person = ergebnis.messung.summe_pro_person
        gewinn = _gewinn_verlierer(ergebnis.metriken)
        aenderungen: Sequence[Bericht] = _aenderungen(ergebnis)
        beschreibung = ergebnis.szenario.beschreibung
        szenario: SzenarioDatei | None = ergebnis.szenario
        hash_wert = ergebnis.datenstand_hash
        kalibrierungsstand_text = ergebnis.kalibrierungsstand
    else:
        vergleich = einnahmen_vergleich(lauf.kennzahlen, lauf.kennzahlen)
        dezile = basis_dezilbelastung(lauf)
        aufkommen = aufkommen_je_dezil(lauf.dezile)
        abgleich = lauf.abgleich
        summe_pro_person = lauf.summe_pro_person
        gewinn = None
        aenderungen = []
        beschreibung = ""
        szenario = None
        hash_wert = datenstand_hash(lauf.datenstand, lauf.kalibrierung)
        kalibrierungsstand_text = kalibrierungsstand(lauf.kalibrierung)

    return _bericht(
        datenstand=lauf.datenstand,
        anker=lauf.anker,
        bevoelkerung=lauf.bevoelkerung,
        kalibrierung=lauf.kalibrierung,
        markierungen=lauf.engine_bericht.markierungen,
        mit_szenario=mit_szenario,
        szenario=szenario,
        datenstand_hash_wert=hash_wert,
        kalibrierungsstand_text=kalibrierungsstand_text,
        vergleich=vergleich,
        dezile=dezile,
        aufkommen=aufkommen,
        abgleich=abgleich,
        summe_pro_person=summe_pro_person,
        gewinn=gewinn,
        aenderungen=aenderungen,
        beschreibung=beschreibung,
    )


def als_json_verteilt(
    quelle: Quelle,
    ergebnis: SzenarioErgebnis,
    *,
    mit_szenario: bool,
) -> Bericht:
    """JSON-Fassung aus den gemergten Worker-Teilaggregaten (Ticket #11.5).

    Der kompakte Merge aus #11.4 (``teile_zusammen_json``) liefert nur die
    FR-023-Werte; die Fork-Panels lesen dagegen die volle ``als_json``-Struktur
    und dürfen sie unverändert rendern. Deshalb ergänzt diese Funktion aus
    ``Quelle`` plus Merge dieselben Felder wie der Volllauf: ``kopf``,
    ``bezugsbasis``, ``datenstand``, ``kalibrierung``, die Block- und
    Rundungszeilen der Einnahmen, die Anker-Tafel und die statischen Hinweise.
    Gerechnet wird nichts Neues — ``_bericht`` ist dieselbe Stelle wie
    :func:`als_json`.

    ``ergebnis.basis`` ist die Baseline-Messung des Merges; ohne sie fehlten
    Anker-Abgleich, Dezilaufkommen und Summe pro Person. Die Markierungen
    kommen aus derselben Engine-Funktion wie im Volllauf; das Interim-Vermögen
    ist im Browser-Pfad immer abgeleitet, weil die NPZ keinen Vermögensvektor
    trägt und ``segmentiere`` ihn einmal global berechnet.

    Einziges echtes Feld, das entfällt: ``meta`` mit ``dauer_sekunden`` und
    ``budget_sekunden`` (Server-Messung). Stattdessen zeigt der Fork in der
    Statuszeile «Live im Browser, Pyodide 314.0.8, numpy 2.4.6,
    Server-Messung n/a» — die Versionen stehen im Manifest, die Messung ist
    absichtlich keine Serverzahl.
    """

    basis = ergebnis.basis
    if basis is None:
        raise ValueError("Verteilter Bericht braucht die Baseline-Messung des Merges")

    if mit_szenario:
        vergleich = ergebnis.metriken.einnahmen
        dezile = ergebnis.metriken.dezile
        aufkommen = ergebnis.metriken.aufkommen_szenario
        gewinn = _gewinn_verlierer(ergebnis.metriken)
        aenderungen: Sequence[Bericht] = _aenderungen(ergebnis)
        beschreibung = ergebnis.szenario.beschreibung
        szenario: SzenarioDatei | None = ergebnis.szenario
        hash_wert = ergebnis.datenstand_hash
        kalibrierungsstand_text = ergebnis.kalibrierungsstand
        abgleich = ergebnis.messung.abgleich
        summe_pro_person = ergebnis.messung.summe_pro_person
    else:
        # Baseline-Sicht: dieselben Werte wie ``als_json(lauf)``, aber aus den
        # gemergten Summen statt aus dem Engine-Bericht des Haupt-Threads.
        vergleich = einnahmen_vergleich(basis.kennzahlen, basis.kennzahlen)
        dezile = ergebnis.metriken.dezile
        aufkommen = aufkommen_je_dezil(basis.dezile)
        gewinn = None
        aenderungen = []
        beschreibung = ""
        szenario = None
        hash_wert = datenstand_hash(quelle.datenstand, quelle.kalibrierung)
        kalibrierungsstand_text = kalibrierungsstand(quelle.kalibrierung)
        abgleich = basis.abgleich
        summe_pro_person = basis.summe_pro_person

    return _bericht(
        datenstand=quelle.datenstand,
        anker=quelle.anker,
        bevoelkerung=quelle.bevoelkerung,
        kalibrierung=quelle.kalibrierung,
        markierungen=engine_markierungen(quelle.datenstand, vermoegen_abgeleitet=True),
        mit_szenario=mit_szenario,
        szenario=szenario,
        datenstand_hash_wert=hash_wert,
        kalibrierungsstand_text=kalibrierungsstand_text,
        vergleich=vergleich,
        dezile=dezile,
        aufkommen=aufkommen,
        abgleich=abgleich,
        summe_pro_person=summe_pro_person,
        gewinn=gewinn,
        aenderungen=aenderungen,
        beschreibung=beschreibung,
    )


__all__ = ["als_json", "als_json_verteilt"]
