"""Soll/Ist-Bericht der synthetischen Bevölkerung (FR-011, FR-013).

Der Bericht vergleicht je Merkmal den Soll-Wert aus den Datendateien mit dem
Ist-Wert der erzeugten Bevölkerung. Die Toleranzen stehen in
``bevoelkerung.yaml``; eine Überschreitung markiert den Lauf als «nicht
validiert» (FR-013(a)). Die Funktion :func:`kalibrierungsziele` ist die
Schnittstelle für die spätere Kalibrierung (FR-011).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from ..daten.schema import Verteilungszeile
from ..erwerbsstatus import KONFIG_CODES, STATUS_NAMEN
from .adapter import ANNAHME_SPLIT
from .daten import GeneratorDaten
from .dezile import DEZILE, gewichtetes_quantil
from .generator import AEQUIVALENZSKALA, Bevoelkerung

Art = Literal[
    "dezil_anteil",
    "dezil_mittel",
    "dezil_median",
    "spitzenschwanz",
    "haushaltstyp",
    "alter_mittel",
    "erwerbsstatus",
    "gemeinde",
]

# Fussnote zur Vergleichbarkeit von Dezil 10 (Datenbefund 2026-11-29): die
# Sollwerte der Verteilungsdatei stammen aus einer Verteilung ohne den separat
# modellierten Spitzenschwanz. Der Ist-Wert von Dezil 10 wird deshalb ohne die
# Schwanzhaushalte gerechnet (pre-tail); den Schwanz prüft das eigene Ziel
# ``spitzenschwanz``. Ohne diese Trennung misst der Vergleich zwei verschiedene
# Grundgesamtheiten.
VERGLEICHSBASIS_D10 = (
    "Dezil 10: Ist ohne die Schwanzhaushalte gerechnet (pre-tail), weil die Sollwerte "
    "aus einer Verteilung ohne den separat modellierten Spitzenschwanz stammen (FR-009(b), "
    "FR-013)"
)


@dataclass(frozen=True)
class Ziel:
    """Ein Kalibrierungsziel (Soll) mit Toleranz und Bezugsbasis (FR-013)."""

    art: Art
    schluessel: int
    merkmal: str
    soll: float
    toleranz: float
    einheit: str
    relativ: bool


@dataclass(frozen=True)
class Zeile:
    """Eine Zeile des Soll/Ist-Berichts."""

    art: Art
    schluessel: int
    merkmal: str
    soll: float
    ist: float
    toleranz: float
    einheit: str
    status: Literal["ok", "ueberschritten"]


@dataclass(frozen=True)
class Bericht:
    """Soll/Ist-Bericht mit Gesamturteil (FR-013(a))."""

    bevoelkerung: Bevoelkerung
    zeilen: tuple[Zeile, ...]
    validiert: bool
    hinweise: tuple[str, ...]

    def als_text(self) -> str:
        """Deutsche Textfassung für die CLI (NFR-008)."""

        bev = self.bevoelkerung
        zeilen = {(zeile.art, zeile.schluessel): zeile for zeile in self.zeilen}
        anzahl_haushalte = len(bev.haushalte.typ)
        anzahl_personen = len(bev.personen.alter)
        aus = [
            f"Bevölkerung: Kanton {bev.kanton}, Referenzjahr {bev.referenzjahr}, Seed {bev.seed}",
            (
                f"  {_zahl(anzahl_haushalte)} Haushalte, {_zahl(anzahl_personen)} Personen; "
                f"Hochrechnungsgewicht {bev.gewicht:.4f} auf "
                f"{_zahl(bev.hochrechnung_personen)} Personen"
            ),
            "Dezile (Ziel-Dezil der Ziehung, äquivalenzskaliert, personengewichtet):",
            (
                "  Äquivalenzskala OECD-modifiziert: "
                f"{AEQUIVALENZSKALA[0]} erster Erwachsener, "
                f"{AEQUIVALENZSKALA[1]} weitere Erwachsene, "
                f"{AEQUIVALENZSKALA[2]} je Kind"
            ),
            "  Dezil  Anteil Soll  Anteil Ist  Mittel Soll  Mittel Ist  "
            "Median Soll  Median Ist  Status",
        ]
        for dezil in range(1, DEZILE + 1):
            anteil = zeilen[("dezil_anteil", dezil)]
            mittel = zeilen[("dezil_mittel", dezil)]
            median = zeilen[("dezil_median", dezil)]
            aus.append(
                f"  Dezil {dezil}  {_prozent(anteil.soll)}  {_prozent(anteil.ist)}  "
                f"{_chf(mittel.soll):>10}  {_chf(mittel.ist):>9}  "
                f"{_chf(median.soll):>10}  {_chf(median.ist):>9}  {anteil.status}"
            )
        spitze = zeilen[("spitzenschwanz", 0)]
        aus.append(
            f"{spitze.merkmal}: Soll {_chf(spitze.soll)}, Ist {_chf(spitze.ist)}, "
            f"Status {spitze.status}"
        )
        aus.append("Haushaltstypen:")
        for (art, _schluessel), ziel in zeilen.items():
            if art == "haushaltstyp":
                aus.append(
                    f"  {ziel.merkmal}: Soll {_prozent(ziel.soll)}, Ist {_prozent(ziel.ist)}, "
                    f"Status {ziel.status}"
                )
        alter = zeilen[("alter_mittel", 0)]
        aus.append(
            f"Alter: Soll {alter.soll:.1f} Jahre, Ist {alter.ist:.2f} Jahre, Status {alter.status}"
        )
        aus.append("Erwerbsstatus (Erwachsene):")
        for (art, _schluessel), ziel in zeilen.items():
            if art == "erwerbsstatus":
                aus.append(
                    f"  {ziel.merkmal}: Soll {_prozent(ziel.soll)}, Ist {_prozent(ziel.ist)}, "
                    f"Status {ziel.status}"
                )
        gemeinden = [ziel for (art, _), ziel in zeilen.items() if art == "gemeinde"]
        ausserhalb = [ziel for ziel in gemeinden if ziel.status != "ok"]
        aus.append(
            f"Gemeinden: {len(gemeinden)} geprüft, {len(ausserhalb)} ausserhalb der Toleranz"
        )
        for ziel in ausserhalb:
            aus.append(
                f"  {ziel.merkmal}: Soll {_prozent(ziel.soll)}, Ist {_prozent(ziel.ist)}, "
                f"Toleranz {_prozent(ziel.toleranz)}"
            )
        aus.append(f"Fussnote: {VERGLEICHSBASIS_D10}")
        aus.append(f"Fussnote: {ANNAHME_SPLIT}")
        for hinweis in self.hinweise:
            aus.append(f"Hinweis: {hinweis}")
        if self.validiert:
            aus.append("Status: validiert")
        else:
            anzahl_ausserhalb = sum(zeile.status == "ueberschritten" for zeile in self.zeilen)
            aus.append(
                f"Status: NICHT VALIDIERT ({anzahl_ausserhalb} Merkmale ausserhalb der Toleranz)"
            )
        return "\n".join(aus)


def _zahl(wert: int) -> str:
    return f"{wert:,}".replace(",", "'")


def _chf(wert: float) -> str:
    """Aggregat auf CHF 1'000 gerundet, Schweizer Trennzeichen (NFR-007)."""

    gerundet = float(round(wert / 1000.0) * 1000)
    return f"{gerundet:,.0f}".replace(",", "'")


def _prozent(wert: float) -> str:
    return f"{wert * 100:.2f} %"


def kalibrierungsziele(daten: GeneratorDaten) -> tuple[Ziel, ...]:
    """Soll-Werte aller Merkmale — Schnittstelle für die Kalibrierung (FR-011)."""

    konfiguration = daten.konfiguration
    toleranz = konfiguration.toleranz
    ziele: list[Ziel] = []

    for zeile in sorted(daten.verteilung.zeilen, key=lambda eintrag: eintrag.dezil):
        ziele.append(
            Ziel(
                "dezil_anteil",
                zeile.dezil,
                f"Dezil {zeile.dezil} Anteil",
                zeile.anteil,
                toleranz.dezil_anteil,
                "Anteil",
                False,
            )
        )
        ziele.append(
            Ziel(
                "dezil_mittel",
                zeile.dezil,
                f"Dezil {zeile.dezil} Mittel",
                zeile.mittel_chf,
                toleranz.einkommen_relativ,
                "CHF",
                True,
            )
        )
        ziele.append(
            Ziel(
                "dezil_median",
                zeile.dezil,
                f"Dezil {zeile.dezil} Median",
                zeile.median_chf,
                toleranz.einkommen_relativ,
                "CHF",
                True,
            )
        )

    dezil_zehn: Verteilungszeile = sorted(daten.verteilung.zeilen, key=lambda z: z.dezil)[-1]
    anteil_spitze = konfiguration.spitzenschwanz.anteil
    ziele.append(
        Ziel(
            "spitzenschwanz",
            0,
            f"Spitzenschwanz oberste {anteil_spitze * 100:.0f} %",
            konfiguration.spitzenschwanz.faktor * dezil_zehn.median_chf,
            toleranz.spitzenschwanz_relativ,
            "CHF",
            True,
        )
    )
    for index, haushaltstyp in enumerate(konfiguration.haushaltstypen):
        ziele.append(
            Ziel(
                "haushaltstyp",
                index,
                f"Haushaltstyp {haushaltstyp.name}",
                haushaltstyp.anteil,
                toleranz.haushaltstyp_anteil,
                "Anteil",
                False,
            )
        )
    ziele.append(
        Ziel(
            "alter_mittel",
            0,
            "Alter Mittel",
            konfiguration.alter.mittel,
            toleranz.alter_mittel_jahre,
            "Jahre",
            False,
        )
    )
    for code, anteil in zip(KONFIG_CODES, konfiguration.erwerbsstatus.anteile, strict=True):
        ziele.append(
            Ziel(
                "erwerbsstatus",
                code,
                f"Erwerbsstatus {STATUS_NAMEN[code]} (Erwachsene)",
                anteil,
                toleranz.erwerbsstatus_anteil,
                "Anteil",
                False,
            )
        )
    for index, gemeinde in enumerate(daten.gemeinden):
        ziele.append(
            Ziel(
                "gemeinde",
                index,
                f"Gemeinde {gemeinde.name}",
                gemeinde.anteil,
                toleranz.gemeinde_anteil,
                "Anteil",
                False,
            )
        )
    return tuple(ziele)


def _ist(bevoelkerung: Bevoelkerung, ziel: Ziel) -> float:
    haushalte = bevoelkerung.haushalte
    personen = bevoelkerung.personen
    personen_gewicht = haushalte.gewicht[personen.haushalt]
    dezil_person = haushalte.ziel_dezil[personen.haushalt]
    aequivalenz_person = haushalte.aequivalenzeinkommen[personen.haushalt]

    if ziel.art == "dezil_anteil":
        maske = dezil_person == ziel.schluessel
        return float(personen_gewicht[maske].sum() / personen_gewicht.sum())
    if ziel.art in ("dezil_mittel", "dezil_median"):
        maske = dezil_person == ziel.schluessel
        if ziel.schluessel == DEZILE:
            # Pre-tail: den separat modellierten Spitzenschwanz nicht mitmessen
            # (VERGLEICHSBASIS_D10).
            maske = maske & ~haushalte.spitzenschwanz[personen.haushalt]
        if ziel.art == "dezil_mittel":
            return float(np.average(aequivalenz_person[maske], weights=personen_gewicht[maske]))
        return gewichtetes_quantil(aequivalenz_person[maske], personen_gewicht[maske], 0.5)
    if ziel.art == "spitzenschwanz":
        maske = haushalte.spitzenschwanz[personen.haushalt]
        return float(np.average(aequivalenz_person[maske], weights=personen_gewicht[maske]))
    if ziel.art == "haushaltstyp":
        maske = haushalte.typ == ziel.schluessel
        return float(haushalte.gewicht[maske].sum() / haushalte.gewicht.sum())
    if ziel.art == "alter_mittel":
        return float(np.average(personen.alter, weights=personen_gewicht))
    if ziel.art == "erwerbsstatus":
        erwachsene = ~personen.kind
        maske = erwachsene & (personen.erwerbsstatus == ziel.schluessel)
        return float(personen_gewicht[maske].sum() / personen_gewicht[erwachsene].sum())
    if ziel.art == "gemeinde":
        maske = haushalte.gemeinde[personen.haushalt] == ziel.schluessel
        return float(personen_gewicht[maske].sum() / personen_gewicht.sum())
    raise ValueError(f"unbekannte Berichtsart: {ziel.art}")


def _status(ziel: Ziel, ist: float) -> Literal["ok", "ueberschritten"]:
    if ziel.relativ:
        abweichung = abs(ist - ziel.soll) / ziel.soll if ziel.soll else abs(ist - ziel.soll)
    else:
        abweichung = abs(ist - ziel.soll)
    return "ok" if abweichung <= ziel.toleranz + 1e-12 else "ueberschritten"


def erzeuge_bericht(daten: GeneratorDaten, bevoelkerung: Bevoelkerung) -> Bericht:
    """Vergleicht Soll und Ist je Merkmal und setzt das Gesamturteil (FR-013)."""

    zeilen: list[Zeile] = []
    for ziel in kalibrierungsziele(daten):
        ist = _ist(bevoelkerung, ziel)
        zeilen.append(
            Zeile(
                art=ziel.art,
                schluessel=ziel.schluessel,
                merkmal=ziel.merkmal,
                soll=ziel.soll,
                ist=ist,
                toleranz=ziel.toleranz,
                einheit=ziel.einheit,
                status=_status(ziel, ist),
            )
        )
    validiert = all(zeile.status == "ok" for zeile in zeilen)
    hinweise: list[str] = []
    if daten.gemeinde_quelle == "platzhalter":
        hinweise.append(
            "gemeinden_einkommen.csv fehlt: Gemeindeanteile gleichverteilt und "
            "Einkommensrang aus dem Steuerfuss (Platzhalter, FR-009(a)); durch die "
            "ESTV-Reineinkommen je Gemeinde ersetzen."
        )
    if daten.konfiguration.status != "verbindlich":
        hinweise.append(
            f"Generatorparameter aus bevoelkerung.yaml mit Status {daten.konfiguration.status}."
        )
    if daten.verteilung.status != "verbindlich":
        hinweise.append(
            "Einkommensverteilung aus verteilung_einkommen.csv mit Status "
            f"{daten.verteilung.status}."
        )
    if daten.uebrige_einkuenfte.status != "verbindlich":
        hinweise.append(
            "Anteil übriger Einkünfte (A-011) aus verteilung_uebrige_einkuenfte.csv mit "
            f"Status {daten.uebrige_einkuenfte.status}."
        )
    return Bericht(
        bevoelkerung=bevoelkerung,
        zeilen=tuple(zeilen),
        validiert=validiert,
        hinweise=tuple(hinweise),
    )
