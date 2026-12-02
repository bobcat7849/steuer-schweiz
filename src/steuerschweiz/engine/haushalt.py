"""Abzüge, steuerbares Einkommen und Tarifrechnung je Haushalt.

Reihenfolge wie im geprüften Prototyp: Sozialabgaben → Abzüge → steuerbares
Einkommen → einfacher Tarif × Steuerfüsse (C-006, stack.md). Kanton und Bund
haben eigene Abzüge und eigene Tarife (FR-002(c)); der Bundestarif ist in
Version 1 kein Szenario-Parameter (Q3).

Das steuerbare Einkommen ist Erwerbseinkommen plus übrige Einkünfte (A-011).
Die übrigen Einkünfte tragen keine Sozialabgaben und keine Berufskosten: beide
gelten nur für Erwerbseinkommen über null (FR-007, A-011).

Abgebildet wird das Standardmodell mit Pauschalen (A-007). Die angewendeten
Abzugspositionen sind über ihre ESTV-IDs adressiert (Datenbefund); die
Säule-3a-/BVG-Variante "ohne" gilt, weil das BVG nicht modelliert ist (Q3).
Nicht angewendet werden Positionen ohne Merkmal im Modell (Fahrkosten,
Verpflegung, Liegenschaftsunterhalt, Kinderdrittbetreuung, Säule 3a,
Zweitverdiener) sowie der technische Zinssatz: der Export führt dort 350 als
Prozentwert, der unverändert durchgereicht und nie als Satz gedeutet wird
(FR-026, Datenquellen).

Die Rechnung ist zweistufig (ADR-002-Amendment 2026-12-02): die szenario-
invarianten Blöcke stehen in :mod:`steuerschweiz.engine.invarianten`, hier
laufen je Interaktion nur Tarif, Grenzsatz, Steuerfussfaktoren und Aggregation.
Beide Stufen rufen dieselben Engine-Funktionen; die Memoisierung liefert
identische Ausgaben (NFR-002).
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.daten.schema import Datenstand, Gemeinde

from .bericht import Haushaltsbelastung
from .eingabe import Bevoelkerung
from .invarianten import Invarianten, InvariantenCache, berechne_invarianten
from .tarif import Tarifstufen, einfacher_tarif, grenzsatz, tarif_der_art

Array = NDArray[np.float64]


def _gemeindefaktoren(gemeinden: tuple[Gemeinde, ...], feld: Callable[[Gemeinde], float]) -> Array:
    """Steuerfuss einer Gemeindeliste als Faktor (Prozent → Bruchteil)."""

    return np.array([feld(gemeinde) for gemeinde in gemeinden], dtype=np.float64) / 100


def berechne_haushalte(
    datenstand: Datenstand,
    bevoelkerung: Bevoelkerung,
    vermoegen: Array | None = None,
    *,
    cache: InvariantenCache | None = None,
) -> Haushaltsbelastung:
    """Belastung je Haushalt: Steuern aller Ebenen plus Sozialabgaben.

    Ohne ``cache`` rechnet jeder Aufruf die invarianten Blöcke mit; mit einem
    Cache werden sie je (Bevölkerung, szenariofreier Datenstand) einmal
    gerechnet und wiederverwendet (ADR-002, Amendment 2026-12-02).
    """

    if cache is None:
        invarianten = berechne_invarianten(datenstand, bevoelkerung, vermoegen)
    else:
        invarianten = cache.hole(datenstand, bevoelkerung, vermoegen)
    return berechne_haushalte_mit(invarianten, datenstand)


def berechne_haushalte_mit(invarianten: Invarianten, datenstand: Datenstand) -> Haushaltsbelastung:
    """Tarifabhängiger Rest eines Laufs: einfacher Tarif, Grenzsatz, Faktoren."""

    tarife = datenstand.tarife
    grund_kanton = Tarifstufen.aus(tarif_der_art(tarife.tarife, "grundtarif"))
    verh_kanton = Tarifstufen.aus(tarif_der_art(tarife.tarife, "verheiratetentarif"))
    grund_bund = Tarifstufen.aus(tarif_der_art(tarife.bundestarife, "grundtarif"))
    verh_bund = Tarifstufen.aus(tarif_der_art(tarife.bundestarife, "verheiratetentarif"))

    verheiratet = invarianten.verheiratet
    gemeinde = invarianten.gemeinde
    brutto = invarianten.brutto
    uebrige = invarianten.uebrige
    beitraege = invarianten.beitraege
    mwst = invarianten.mwst
    steuerbar_kanton = invarianten.steuerbar_kanton
    steuerbar_bund = invarianten.steuerbar_bund

    einfach_kanton = np.where(
        verheiratet,
        einfacher_tarif(steuerbar_kanton, verh_kanton),
        einfacher_tarif(steuerbar_kanton, grund_kanton),
    )
    bund_dbst = np.where(
        verheiratet,
        einfacher_tarif(steuerbar_bund, verh_bund),
        einfacher_tarif(steuerbar_bund, grund_bund),
    )

    steuerfuesse = datenstand.steuerfuesse
    kanton_einkommen_faktor = steuerfuesse.kantonssteuerfuss.einkommen / 100
    kanton_vermoegen_faktor = steuerfuesse.kantonssteuerfuss.vermoegen / 100
    gemeinde_einkommen_faktor = _gemeindefaktoren(
        steuerfuesse.gemeinden, lambda eintrag: eintrag.einkommen
    )[gemeinde]
    gemeinde_vermoegen_faktor = _gemeindefaktoren(
        steuerfuesse.gemeinden, lambda eintrag: eintrag.vermoegen
    )[gemeinde]

    einfach_vermoegen = invarianten.einfach_vermoegen
    kanton_vermoegen = einfach_vermoegen * kanton_vermoegen_faktor
    gemeinde_vermoegen = einfach_vermoegen * gemeinde_vermoegen_faktor

    steuern = (
        bund_dbst
        + einfach_kanton * kanton_einkommen_faktor
        + einfach_kanton * gemeinde_einkommen_faktor
        + kanton_vermoegen
        + gemeinde_vermoegen
    )
    kanton_einkommen = einfach_kanton * kanton_einkommen_faktor
    gemeinde_einkommen = einfach_kanton * gemeinde_einkommen_faktor

    grenz_kanton = np.where(
        verheiratet,
        grenzsatz(steuerbar_kanton, verh_kanton),
        grenzsatz(steuerbar_kanton, grund_kanton),
    )
    grenz_bund = np.where(
        verheiratet,
        grenzsatz(steuerbar_bund, verh_bund),
        grenzsatz(steuerbar_bund, grund_bund),
    )
    soz_grenz = invarianten.soz_grenz
    steuer_grenzsatz = np.where(
        steuerbar_kanton > 0,
        grenz_kanton
        * (kanton_einkommen_faktor + gemeinde_einkommen_faktor)
        * invarianten.steuerbar_grenz_kanton,
        0.0,
    ) + np.where(steuerbar_bund > 0, grenz_bund * invarianten.steuerbar_grenz_bund, 0.0)
    # Die MWST auf dem Grenzkonsum folgt der festen Konsumquote des Dezils:
    # eine zusätzliche Einkommenseinheit wird mit derselben Quote konsumiert
    # (ANNAHME_GRENZKONSUM in konsumquoten.csv). Das ist die dokumentierte
    # Vereinfachung des statischen Modells; sie hält den Grenzbelastungssatz
    # zur Differenzrechnung konsistent.
    grenz_steuersatz = (
        grenz_kanton * (kanton_einkommen_faktor + gemeinde_einkommen_faktor)
        + grenz_bund
        + mwst.grenzsatz
    )
    grenz_belastungssatz = steuer_grenzsatz + soz_grenz.total + mwst.grenzsatz

    belastung = steuern + beitraege.arbeitnehmer + beitraege.arbeitgeber + mwst.total
    # Verbindliche Definition (Glossar, requirements.md): Brutto minus
    # Arbeitnehmeranteil minus Steuern, ohne MWST. Die MWST bleibt vollständig
    # in ``belastung``; die Verteilungswirkung läuft über Belastungssatz und
    # Dezil-Aufkommen, nicht über das verfügbare Einkommen (FR-023(c)).
    verfuegbar = brutto - beitraege.arbeitnehmer - steuern
    teiler = np.where(brutto > 0, brutto, 1.0)
    durchschnittssatz = np.where(brutto > 0, belastung / teiler, 0.0)

    return Haushaltsbelastung(
        brutto=brutto,
        uebrige=uebrige,
        steuerbar_kanton=steuerbar_kanton,
        steuerbar_bund=steuerbar_bund,
        abzuege_kanton=invarianten.abzuege_kanton,
        abzuege_bund=invarianten.abzuege_bund,
        ahv_an=beitraege.ahv_an,
        ahv_ag=beitraege.ahv_ag,
        alv_an=beitraege.alv_an,
        alv_ag=beitraege.alv_ag,
        uvg_an=beitraege.uvg_an,
        uvg_ag=beitraege.uvg_ag,
        ktg_an=beitraege.ktg_an,
        ktg_ag=beitraege.ktg_ag,
        konsum=mwst.konsum,
        mwst_normal=mwst.normal,
        mwst_reduktion=mwst.reduktion,
        mwst_sonder=mwst.sonder,
        mwst=mwst.total,
        mwst_grenzsatz=mwst.grenzsatz,
        kanton_einkommen=kanton_einkommen,
        gemeinde_einkommen=gemeinde_einkommen,
        bund_dbst=bund_dbst,
        kanton_vermoegen=kanton_vermoegen,
        gemeinde_vermoegen=gemeinde_vermoegen,
        steuern=steuern,
        sozial_an=beitraege.arbeitnehmer,
        sozial_ag=beitraege.arbeitgeber,
        belastung=belastung,
        verfuegbar=verfuegbar,
        durchschnittssatz=durchschnittssatz,
        grenz_steuersatz=grenz_steuersatz,
        grenz_belastungssatz=grenz_belastungssatz,
    )
