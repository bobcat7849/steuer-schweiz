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
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.daten.schema import Abzug, Datenstand, Gemeinde

from .bericht import Abzuege, Haushaltsbelastung
from .eingabe import Bevoelkerung
from .mwst import berechne_mwst
from .sozial import grenzsaetze, sozialabgaben
from .tarif import Tarifstufen, einfacher_tarif, grenzsatz, tarif_der_art
from .vermoegen import einfache_vermoegenssteuer

Array = NDArray[np.float64]

# Datenbefund: IDs des ESTV-Grunddaten-Exports, die das Standardmodell braucht.
BERUFSKOSTEN = "HauptErw_EK"
VERSICHERUNG_LEDIG = "KKSparLedigOhneBVGS3a_EK"
VERSICHERUNG_VERHEIRATET = "KKSparVerhOhneBVGS3a_EK"
VERSICHERUNG_PRO_KIND = "KKSparProKind_EK"
KINDERABZUG = "SozKind_EK"
VERHEIRATETENABZUG = "SozVerheiratet_EK"


def _abzug(abzuege: tuple[Abzug, ...], ident: str) -> Abzug | None:
    for abzug in abzuege:
        if abzug.id == ident:
            return abzug
    return None


def _berufskosten(erwerbseinkommen: Array, abzug: Abzug | None) -> Array:
    """Pauschale Berufskosten je erwerbstätigem Erwachsenen (Prozent, Min, Max).

    Die Pauschale hängt am Erwerbseinkommen allein: übrige Einkünfte erzeugen
    keine Berufskosten, und ohne Erwerbseinkommen entfällt sie ganz (A-011).
    """

    if abzug is None:
        return np.zeros(erwerbseinkommen.shape[0], dtype=np.float64)
    betrag = np.where(
        erwerbseinkommen > 0,
        np.maximum(erwerbseinkommen * abzug.prozent / 100, abzug.minimum),
        0.0,
    )
    if abzug.maximum > 0:
        betrag = np.minimum(betrag, abzug.maximum)
    return betrag.sum(axis=1)


def _berufskosten_grenzsatz(erwerbseinkommen: Array, abzug: Abzug | None) -> Array:
    """Grenzanteil der Berufskosten je zusätzlicher Erwerbseinkommenseinheit."""

    if abzug is None:
        return np.zeros(erwerbseinkommen.shape[0], dtype=np.float64)
    roh = erwerbseinkommen * abzug.prozent / 100
    aktiv = (erwerbseinkommen > 0) & (roh > abzug.minimum)
    if abzug.maximum > 0:
        aktiv = aktiv & (roh < abzug.maximum)
    return np.where(aktiv, abzug.prozent / 100, 0.0).sum(axis=1)


def _maximum(abzug: Abzug | None) -> float:
    return abzug.maximum if abzug is not None else 0.0


def _betrag(abzug: Abzug | None) -> float:
    return abzug.betrag if abzug is not None else 0.0


def _gemeindefaktoren(gemeinden: tuple[Gemeinde, ...], feld: Callable[[Gemeinde], float]) -> Array:
    """Steuerfuss einer Gemeindeliste als Faktor (Prozent → Bruchteil)."""

    return np.array([feld(gemeinde) for gemeinde in gemeinden], dtype=np.float64) / 100


def abzuege_einkommen(
    erwerbseinkommen: Array,
    verheiratet: Array,
    kinder: Array,
    sozialabgaben_an: Array,
    abzuege: tuple[Abzug, ...],
) -> Abzuege:
    """Angewendete Abzüge einer Abzugstabelle (Kanton oder Bund)."""

    beruf = _berufskosten(erwerbseinkommen, _abzug(abzuege, BERUFSKOSTEN))
    versicherung = np.where(
        verheiratet,
        _maximum(_abzug(abzuege, VERSICHERUNG_VERHEIRATET)),
        _maximum(_abzug(abzuege, VERSICHERUNG_LEDIG)),
    ) + kinder * _maximum(_abzug(abzuege, VERSICHERUNG_PRO_KIND))
    verheiratet_abzug = np.where(verheiratet, _betrag(_abzug(abzuege, VERHEIRATETENABZUG)), 0.0)
    kinder_abzug = kinder * _betrag(_abzug(abzuege, KINDERABZUG))
    total = beruf + versicherung + verheiratet_abzug + kinder_abzug + sozialabgaben_an
    return Abzuege(
        berufskosten=beruf,
        versicherung=versicherung,
        verheiratet=np.asarray(verheiratet_abzug, dtype=np.float64),
        kinder=kinder_abzug,
        sozialabgaben=sozialabgaben_an,
        total=total,
    )


def berechne_haushalte(
    datenstand: Datenstand, bevoelkerung: Bevoelkerung, vermoegen: Array
) -> Haushaltsbelastung:
    """Belastung je Haushalt: Steuern aller Ebenen plus Sozialabgaben."""

    tarife = datenstand.tarife
    grund_kanton = Tarifstufen.aus(tarif_der_art(tarife.tarife, "grundtarif"))
    verh_kanton = Tarifstufen.aus(tarif_der_art(tarife.tarife, "verheiratetentarif"))
    grund_bund = Tarifstufen.aus(tarif_der_art(tarife.bundestarife, "grundtarif"))
    verh_bund = Tarifstufen.aus(tarif_der_art(tarife.bundestarife, "verheiratetentarif"))
    vermoegensstufen = Tarifstufen.aus_stufen(datenstand.vermoegenstarif.stufen)

    verheiratet = np.asarray(bevoelkerung.verheiratet, dtype=bool)
    kinder = np.asarray(bevoelkerung.kinder, dtype=np.float64)
    gemeinde = np.asarray(bevoelkerung.gemeinde, dtype=np.int64)
    erwerb = np.asarray(bevoelkerung.einkommen, dtype=np.float64)
    uebrige = np.asarray(bevoelkerung.uebrige_einkuenfte, dtype=np.float64)

    beitraege = sozialabgaben(erwerb, bevoelkerung.erwerbsstatus, datenstand.sozialabgaben)
    brutto = erwerb.sum(axis=1) + uebrige.sum(axis=1)
    mwst = berechne_mwst(brutto, bevoelkerung.dezil, datenstand.konsumquoten)

    abzuege_kanton = abzuege_einkommen(
        erwerb,
        verheiratet,
        kinder,
        beitraege.arbeitnehmer,
        datenstand.abzuege.abzuege_kanton,
    )
    abzuege_bund = abzuege_einkommen(
        erwerb,
        verheiratet,
        kinder,
        beitraege.arbeitnehmer,
        datenstand.abzuege.abzuege_bund,
    )
    steuerbar_kanton = np.maximum(brutto - abzuege_kanton.total, 0.0)
    steuerbar_bund = np.maximum(brutto - abzuege_bund.total, 0.0)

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

    einfach_vermoegen = einfache_vermoegenssteuer(vermoegen, vermoegensstufen)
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
    soz_grenz = grenzsaetze(erwerb, bevoelkerung.erwerbsstatus, datenstand.sozialabgaben)
    beruf_grenz_kanton = _berufskosten_grenzsatz(
        erwerb, _abzug(datenstand.abzuege.abzuege_kanton, BERUFSKOSTEN)
    )
    beruf_grenz_bund = _berufskosten_grenzsatz(
        erwerb, _abzug(datenstand.abzuege.abzuege_bund, BERUFSKOSTEN)
    )
    # Eine zusätzliche Einheit Erwerbseinkommen hebt das steuerbare Einkommen
    # nur um den nicht abziehbaren Rest: Berufskosten- und Arbeitnehmeranteil
    # wachsen mit. Eine Einheit übriger Einkünfte hebt es voll (A-011); ihre
    # Grenzbelastung ist der Grenzsteuersatz (siehe ``bericht.BEZUGSBASIS``).
    steuerbar_grenz_kanton = np.maximum(1.0 - beruf_grenz_kanton - soz_grenz.arbeitnehmer, 0.0)
    steuerbar_grenz_bund = np.maximum(1.0 - beruf_grenz_bund - soz_grenz.arbeitnehmer, 0.0)
    steuer_grenzsatz = np.where(
        steuerbar_kanton > 0,
        grenz_kanton
        * (kanton_einkommen_faktor + gemeinde_einkommen_faktor)
        * steuerbar_grenz_kanton,
        0.0,
    ) + np.where(steuerbar_bund > 0, grenz_bund * steuerbar_grenz_bund, 0.0)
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
        uebrige=uebrige.sum(axis=1),
        steuerbar_kanton=steuerbar_kanton,
        steuerbar_bund=steuerbar_bund,
        abzuege_kanton=abzuege_kanton,
        abzuege_bund=abzuege_bund,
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
