"""Szenario-invariante Engine-Ausgaben, einmal je Bevölkerung gerechnet (ADR-002).

Sozialabgaben, Abzüge und steuerbares Einkommen, MWST und einfache
Vermögenssteuer samt der Grenzanteile von Sozialabgaben und Berufskosten hängen
nicht an den drehbaren Feldern eines Szenarios (Tarifstufen, Kantons- und
Gemeindefüsse; FR-019). Sie werden hier aus denselben Engine-Funktionen einmal
gerechnet und von :mod:`steuerschweiz.engine.haushalt` wiederverwendet; je
Interaktion laufen nur Tarif, Grenzsatz, Steuerfussfaktoren und Aggregation.

**Kein zweites Orakel** (ADR-002, Amendment 2026-12-02 «Memoisierung ≠
Update-Pfad»): gespeichert werden ausschliesslich die Ausgaben der ersten
Rechnung, keine Delta- oder Update-Logik. Identische Eingaben ergeben identische
Ausgaben (NFR-002); ein Äquivalenz-Gate prüft sie gegen den Volllauf im
NFR-001-Massstab (CHF 0.01 je Berichtswert).

**Cache-Schlüssel.** Er umfasst alle Eingaben dieser Blöcke:
``datenstand.abzuege``, ``datenstand.konsumquoten``, ``datenstand.sozialabgaben``,
``datenstand.vermoegenstarif``, ``datenstand.vermoegensverteilung`` sowie die
Bevölkerungs-Arrays und das übergebene Vermögen. Tarifstufen und Steuerfüsse
(FR-019) sind bewusst nicht Teil des Schlüssels: reine Tarif-/Fuss-Szenarien
treffen den Cache. Wird in Phase 2 ein Sozialabgabesatz drehbar (FR-019(a)),
ändert sich ``datenstand.sozialabgaben`` und der Schlüssel erzwingt ohne weitere
Codeänderung den Volllauf.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.daten.schema import Abzug, Datenstand

from .bericht import Abzuege
from .eingabe import Bevoelkerung
from .mwst import MwstBelastung, berechne_mwst
from .sozial import Grenzsaetze, Sozialbeitraege, grenzsaetze, sozialabgaben
from .tarif import Tarifstufen
from .vermoegen import einfache_vermoegenssteuer, verteile_vermoegen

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


@dataclass(frozen=True)
class Invarianten:
    """Ausgaben der Blöcke, die kein Szenario-Feld liest (FR-019)."""

    brutto: Array
    uebrige: Array
    verheiratet: NDArray[np.bool_]
    gemeinde: NDArray[np.int64]
    beitraege: Sozialbeitraege
    mwst: MwstBelastung
    abzuege_kanton: Abzuege
    abzuege_bund: Abzuege
    steuerbar_kanton: Array
    steuerbar_bund: Array
    soz_grenz: Grenzsaetze
    steuerbar_grenz_kanton: Array
    steuerbar_grenz_bund: Array
    einfach_vermoegen: Array


def berechne_invarianten(
    datenstand: Datenstand, bevoelkerung: Bevoelkerung, vermoegen: Array | None = None
) -> Invarianten:
    """Rechnet die szenario-invarianten Blöcke genau einmal je Bevölkerung."""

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

    if vermoegen is None:
        vermoegen = verteile_vermoegen(brutto, datenstand.vermoegensverteilung)
    else:
        vermoegen = np.asarray(vermoegen, dtype=np.float64)
    vermoegensstufen = Tarifstufen.aus_stufen(datenstand.vermoegenstarif.stufen)
    einfach_vermoegen = einfache_vermoegenssteuer(vermoegen, vermoegensstufen)

    return Invarianten(
        brutto=brutto,
        uebrige=uebrige.sum(axis=1),
        verheiratet=verheiratet,
        gemeinde=gemeinde,
        beitraege=beitraege,
        mwst=mwst,
        abzuege_kanton=abzuege_kanton,
        abzuege_bund=abzuege_bund,
        steuerbar_kanton=steuerbar_kanton,
        steuerbar_bund=steuerbar_bund,
        soz_grenz=soz_grenz,
        steuerbar_grenz_kanton=steuerbar_grenz_kanton,
        steuerbar_grenz_bund=steuerbar_grenz_bund,
        einfach_vermoegen=einfach_vermoegen,
    )


# Szenario-freie Datendateien, die in die invarianten Blöcke eingehen. Tarife
# und Steuerfüsse fehlen bewusst (FR-019); FR-019(a) ändert ``sozialabgaben``.
_SCHLUESSEL_DATEIEN = (
    "abzuege",
    "konsumquoten",
    "sozialabgaben",
    "vermoegenstarif",
    "vermoegensverteilung",
)


def _datenstand_fingerabdruck(datenstand: Datenstand) -> str:
    inhalt = {
        name: getattr(datenstand, name).model_dump(mode="json") for name in _SCHLUESSEL_DATEIEN
    }
    text = json.dumps(inhalt, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(text.encode("utf-8")).hexdigest()


def _bevoelkerung_fingerabdruck(bevoelkerung: Bevoelkerung, vermoegen: Array | None) -> str:
    digest = sha256()
    felder: Sequence[NDArray[Any] | None] = (
        bevoelkerung.einkommen,
        bevoelkerung.uebrige_einkuenfte,
        bevoelkerung.erwerbsstatus,
        bevoelkerung.verheiratet,
        bevoelkerung.kinder,
        bevoelkerung.gemeinde,
        bevoelkerung.dezil,
        vermoegen,
    )
    for feld in felder:
        if feld is None:
            digest.update(b"-;")
            continue
        array = np.ascontiguousarray(feld)
        digest.update(f"{array.shape};{array.dtype.str};".encode())
        digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def cache_schluessel(
    datenstand: Datenstand, bevoelkerung: Bevoelkerung, vermoegen: Array | None = None
) -> str:
    """Schlüssel über alle Eingaben der invarianten Blöcke (FR-019(a))."""

    return (
        f"{_datenstand_fingerabdruck(datenstand)}:"
        f"{_bevoelkerung_fingerabdruck(bevoelkerung, vermoegen)}"
    )


@dataclass
class InvariantenCache:
    """Hält die invarianten Ausgaben einer Bevölkerung über Interaktionen.

    Ein Cache gehört zu einer Bevölkerung; der Schlüssel prüft zusätzlich den
    szenariofreien Datenstand und die Bevölkerungs-Arrays. Nicht threadsicher:
    der Aufrufer serialisiert die Zugriffe (``zustand.sperre``, api.py:175).
    """

    treffer: int = 0
    """Wiederverwendungen der gespeicherten Ausgaben."""
    fehlschlaege: int = 0
    """Vollläufe der invarianten Blöcke (leerer Cache oder neuer Schlüssel)."""
    _schluessel: str | None = field(default=None, repr=False, compare=False)
    _invarianten: Invarianten | None = field(default=None, repr=False, compare=False)

    def hole(
        self, datenstand: Datenstand, bevoelkerung: Bevoelkerung, vermoegen: Array | None = None
    ) -> Invarianten:
        """Liefert die invarianten Ausgaben; ändert sich eine Eingabe, Volllauf."""

        schluessel = cache_schluessel(datenstand, bevoelkerung, vermoegen)
        if schluessel == self._schluessel and self._invarianten is not None:
            self.treffer += 1
            return self._invarianten
        self.fehlschlaege += 1
        self._invarianten = berechne_invarianten(datenstand, bevoelkerung, vermoegen)
        self._schluessel = schluessel
        return self._invarianten


__all__ = [
    "Invarianten",
    "InvariantenCache",
    "abzuege_einkommen",
    "berechne_invarianten",
    "cache_schluessel",
]
