"""Sozialabgaben je Erwerbsstatus, Arbeitnehmer- und Arbeitgeberanteil getrennt.

AHV/IV/EO kennt keine Obergrenze (A-001); ALV gilt nur für Angestellte bis zur
oberen Bemessungsgrenze (A-002); UVG und KTG beginnen ab Mindestlohn mit
Durchschnittssätzen (A-003, A-004). Selbstständige tragen den ganzen
AHV/IV/EO-Satz selbst, ohne Arbeitgeberanteil und ohne ALV/UVG/KTG;
Nichterwerbstätige zahlen auf Erwerbseinkommen keine Beiträge (A-013). Die
Sätze, Grenzen und Regeln stehen in der Datendatei (FR-025, C-002).

Bemessungsgrundlage ist ausschliesslich das Erwerbseinkommen; die übrigen
Einkünfte (A-011) tragen keine Sozialabgaben.

Das BVG ist nicht Teil des Modells (Q3).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from steuerschweiz.daten.schema import Beitrag, Erwerbsregel, SozialabgabenDatei
from steuerschweiz.erwerbsstatus import STATUS_CODE

Array = NDArray[np.float64]


@dataclass(frozen=True)
class Sozialbeitraege:
    """Beiträge je Haushalt (Summe der Erwachsenen), AN und AG getrennt."""

    ahv_an: Array
    ahv_ag: Array
    alv_an: Array
    alv_ag: Array
    uvg_an: Array
    uvg_ag: Array
    ktg_an: Array
    ktg_ag: Array

    @property
    def arbeitnehmer(self) -> Array:
        return self.ahv_an + self.alv_an + self.uvg_an + self.ktg_an

    @property
    def arbeitgeber(self) -> Array:
        return self.ahv_ag + self.alv_ag + self.uvg_ag + self.ktg_ag

    @property
    def total(self) -> Array:
        return self.arbeitnehmer + self.arbeitgeber


def _bemessung(einkommen: Array, beitrag: Beitrag) -> Array:
    """Bemessungsgrundlage: ab Mindestlohn, höchstens bis zur Obergrenze."""

    basis = einkommen
    if beitrag.obergrenze is not None:
        basis = np.minimum(basis, beitrag.obergrenze)
    return np.where(einkommen >= beitrag.mindestlohn, basis, 0.0)


def _regeln(datei: SozialabgabenDatei) -> tuple[dict[str, Beitrag], dict[str, Erwerbsregel]]:
    beitraege = {beitrag.id: beitrag for beitrag in datei.beitraege}
    regeln = {regel.status: regel for regel in datei.regeln}
    return beitraege, regeln


def _anteile(basis: Array, beitrag: Beitrag, *, voll: bool = False) -> tuple[Array, Array]:
    """Arbeitnehmer- und Arbeitgeberbetrag; ``voll`` legt alles auf den AN-Anteil."""

    if voll:
        return basis * (beitrag.satz_an + beitrag.satz_ag) / 100, np.zeros_like(basis)
    return basis * beitrag.satz_an / 100, basis * beitrag.satz_ag / 100


def sozialabgaben(
    einkommen: ArrayLike, erwerbsstatus: ArrayLike, datei: SozialabgabenDatei
) -> Sozialbeitraege:
    """Sozialabgaben je Haushalt, vektorisiert über Haushalte und Erwachsene."""

    eink = np.maximum(np.asarray(einkommen, dtype=np.float64), 0.0)
    status = np.asarray(erwerbsstatus)
    beitraege, regeln = _regeln(datei)
    an = {kennung: np.zeros_like(eink) for kennung in beitraege}
    ag = {kennung: np.zeros_like(eink) for kennung in beitraege}

    for name, regel in regeln.items():
        maske = status == STATUS_CODE[name]
        ahv = beitraege["ahv_iv_eo"]
        if regel.ahv == "keine":
            ahv_an = np.zeros_like(eink)
            ahv_ag = np.zeros_like(eink)
        else:
            ahv_an, ahv_ag = _anteile(_bemessung(eink, ahv), ahv, voll=regel.ahv == "voll")
        an["ahv_iv_eo"] = np.where(maske, ahv_an, an["ahv_iv_eo"])
        ag["ahv_iv_eo"] = np.where(maske, ahv_ag, ag["ahv_iv_eo"])

        for kennung, aktiv in (("alv", regel.alv), ("uvg", regel.uvg), ("ktg", regel.ktg)):
            beitrag = beitraege[kennung]
            if aktiv:
                beitrag_an, beitrag_ag = _anteile(_bemessung(eink, beitrag), beitrag)
            else:
                beitrag_an = np.zeros_like(eink)
                beitrag_ag = np.zeros_like(eink)
            an[kennung] = np.where(maske, beitrag_an, an[kennung])
            ag[kennung] = np.where(maske, beitrag_ag, ag[kennung])

    def summe(feld: dict[str, Array], kennung: str) -> Array:
        return feld[kennung].sum(axis=1)

    return Sozialbeitraege(
        ahv_an=summe(an, "ahv_iv_eo"),
        ahv_ag=summe(ag, "ahv_iv_eo"),
        alv_an=summe(an, "alv"),
        alv_ag=summe(ag, "alv"),
        uvg_an=summe(an, "uvg"),
        uvg_ag=summe(ag, "uvg"),
        ktg_an=summe(an, "ktg"),
        ktg_ag=summe(ag, "ktg"),
    )


@dataclass(frozen=True)
class Grenzsaetze:
    """Grenzbeitragssätze je Haushalt: Arbeitnehmeranteil und Gesamt."""

    arbeitnehmer: Array
    total: Array


def _beitrag_grenzsatz(einkommen: Array, beitrag: Beitrag, *, aktiv: bool) -> tuple[Array, Array]:
    """Grenzbeitragssätze (AN, AN + AG) einer zusätzlichen Einkommenseinheit."""

    if not aktiv:
        return np.zeros_like(einkommen), np.zeros_like(einkommen)
    innerhalb = einkommen >= beitrag.mindestlohn
    if beitrag.obergrenze is not None:
        innerhalb &= einkommen < beitrag.obergrenze
    an = np.where(innerhalb, beitrag.satz_an / 100, 0.0)
    total = np.where(innerhalb, (beitrag.satz_an + beitrag.satz_ag) / 100, 0.0)
    return an, total


def grenzsaetze(
    einkommen: ArrayLike, erwerbsstatus: ArrayLike, datei: SozialabgabenDatei
) -> Grenzsaetze:
    """Grenzbelastungssatz der Sozialabgaben je Haushalt (Bruchteil)."""

    eink = np.maximum(np.asarray(einkommen, dtype=np.float64), 0.0)
    status = np.asarray(erwerbsstatus)
    beitraege, regeln = _regeln(datei)
    an = np.zeros_like(eink)
    total = np.zeros_like(eink)

    for name, regel in regeln.items():
        maske = status == STATUS_CODE[name]
        if regel.ahv == "keine":
            ahv_an = np.zeros_like(eink)
            ahv_total = np.zeros_like(eink)
        else:
            ahv_an, ahv_total = _beitrag_grenzsatz(eink, beitraege["ahv_iv_eo"], aktiv=True)
            if regel.ahv == "voll":
                ahv_an = ahv_total
        an = np.where(maske, an + ahv_an, an)
        total = np.where(maske, total + ahv_total, total)

        for kennung, aktiv in (("alv", regel.alv), ("uvg", regel.uvg), ("ktg", regel.ktg)):
            beitrag_an, beitrag_total = _beitrag_grenzsatz(eink, beitraege[kennung], aktiv=aktiv)
            an = np.where(maske, an + beitrag_an, an)
            total = np.where(maske, total + beitrag_total, total)

    return Grenzsaetze(arbeitnehmer=an.sum(axis=1), total=total.sum(axis=1))
