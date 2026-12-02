"""Szenario-Artefakt: anwenden, versionieren, vergleichen (FR-019–FR-024, NFR-004).

Die persistierte Quelle eines Szenarios ist ``data/<kanton>/<jahr>/szenarien/
<name>.yaml``. Sie enthält ausschliesslich die drehbaren Felder (Tarifstufen
des einfachen Kantonstarifs, Kantons- und Gemeindesteuerfüsse) sowie Datenstand,
Parameterstand, Seed, Haushaltszahl und Zeitstempel. Der Vergleich rechnet die
Baseline und das Szenario auf derselben Bevölkerung und denselben, einmal
fixierten Dezilgrenzen (FR-020, FR-022(a)). Die Kalibrierung wird vor dem
Szenario angewendet (stack.md Datenfluss 3→4); das Szenario ändert danach nur
Tarifstufen und Steuerfüsse.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.bevoelkerung import als_engine_eingabe
from steuerschweiz.daten import (
    Datenstand,
    SzenarioAenderung,
    SzenarioDatei,
    schreibe_szenario,
)
from steuerschweiz.daten.lader import lade_yaml
from steuerschweiz.daten.schema import Kalibrierung, SteuerfuesseDatei
from steuerschweiz.engine import Bericht as EngineBericht
from steuerschweiz.engine import Szenario, simuliere

from .format import satz, zahl
from .lauf import Lauf, Quelle
from .messung import Messung, messe
from .metriken import Metriken, berechne_metriken


class SzenarioFehler(ValueError):
    """Szenario passt nicht zum Datenstand oder zur Population (FR-019, FR-029)."""


AenderungsBereich = Literal["Tarifstufe", "Kantonssteuerfuss", "Gemeindesteuerfuss"]


@dataclass(frozen=True)
class Aenderung:
    """Eine Zeile der Änderungsliste gegenüber der Baseline (FR-021)."""

    bereich: AenderungsBereich
    schluessel: str
    basis: str
    szenario: str


@dataclass(frozen=True)
class SzenarioErgebnis:
    """Ergebnis eines Szenario-Laufs samt Metriken und Änderungsliste."""

    szenario: SzenarioDatei
    bericht: EngineBericht | None
    """Voller Engine-Bericht; ``None`` beim verteilten Browser-Lauf, dessen
    Haupt-Thread nur die Teilaggregate der Worker merged (Ticket #11.4)."""

    messung: Messung
    metriken: Metriken
    aenderungen: tuple[Aenderung, ...]
    datenstand_hash: str
    kalibrierungsstand: str
    basis: Messung | None = None
    """Baseline-Messung des verteilten Laufs; ``None`` beim vollen Lauf.

    Der Browser-Merge summiert die Baseline-Teilaggregate und braucht sie für
    die JSON-Fassung des Berichts (Anker-Abgleich, Dezilaufkommen,
    Summe pro Person), ohne den Engine-Bericht im Haupt-Thread zu halten.
    """


def _kanonisch(inhalt: object) -> str:
    return json.dumps(inhalt, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(inhalt: object) -> str:
    return sha256(_kanonisch(inhalt).encode("utf-8")).hexdigest()


def parameter_hash(aenderung: SzenarioAenderung) -> str:
    """Stabiler Hash der Szenario-Parameter (NFR-004).

    Die Reihenfolge der Tarife und Gemeinden wird normalisiert, damit dieselbe
    Änderung unabhängig von der Schreibreihenfolge denselben Hash ergibt.
    """

    tarife = (
        None
        if aenderung.tarife is None
        else sorted(
            (tarif.model_dump(mode="json") for tarif in aenderung.tarife),
            key=lambda eintrag: str(eintrag["tarifart"]),
        )
    )
    return _hash(
        {
            "tarife": tarife,
            "kantonssteuerfuss": (
                None
                if aenderung.kantonssteuerfuss is None
                else aenderung.kantonssteuerfuss.model_dump(mode="json")
            ),
            "gemeindesteuerfuesse": sorted(
                (gemeinde.model_dump(mode="json") for gemeinde in aenderung.gemeindesteuerfuesse),
                key=lambda eintrag: int(eintrag["bfs_id"]),
            ),
        }
    )


def _kalibrierungsdaten(kalibrierung: Kalibrierung | None) -> object:
    if kalibrierung is None:
        return None
    return sorted(
        (
            {"id": hebel.id, "wert": hebel.wert, "schritte": hebel.schritte}
            for hebel in kalibrierung.hebel
        ),
        key=lambda eintrag: eintrag["id"],
    )


def datenstand_hash(datenstand: Datenstand, kalibrierung: Kalibrierung | None) -> str:
    """Hash des vollständigen Datenstands inklusive Kalibrierungsfaktoren (NFR-004)."""

    return _hash(
        {
            "datenstand": datenstand.model_dump(mode="json"),
            "kalibrierung": _kalibrierungsdaten(kalibrierung),
        }
    )


def kalibrierungsstand(kalibrierung: Kalibrierung | None) -> str:
    """Kurze, lesbare Kennzeichnung des Kalibrierungsstands."""

    if kalibrierung is None:
        return "unkalibriert"
    schritte = sum(hebel.schritte for hebel in kalibrierung.hebel)
    return (
        f"{len(kalibrierung.hebel)} Hebel, {schritte} Schritte, "
        f"Stand {kalibrierung.stand.isoformat()}"
    )


def _steuerfuesse_mit_aenderung(
    datenstand: Datenstand, aenderung: SzenarioAenderung
) -> SteuerfuesseDatei:
    gemeinden = list(datenstand.steuerfuesse.gemeinden)
    index = {gemeinde.bfs_id: position for position, gemeinde in enumerate(gemeinden)}
    for vorgabe in aenderung.gemeindesteuerfuesse:
        if vorgabe.bfs_id not in index:
            raise SzenarioFehler(f"Gemeinde BFS {vorgabe.bfs_id} fehlt im Datenstand (FR-029)")
        position = index[vorgabe.bfs_id]
        gemeinden[position] = gemeinden[position].model_copy(
            update={"einkommen": vorgabe.einkommen, "vermoegen": vorgabe.vermoegen}
        )
    kanton = aenderung.kantonssteuerfuss or datenstand.steuerfuesse.kantonssteuerfuss
    return datenstand.steuerfuesse.model_copy(
        update={"kantonssteuerfuss": kanton, "gemeinden": tuple(gemeinden)}
    )


def engine_szenario(aenderung: SzenarioAenderung, datenstand: Datenstand) -> Szenario:
    """Übersetzt das Szenario-Artefakt in den Engine-Eingang (FR-019, FR-020).

    Nicht geänderte Felder kommen aus der Baseline; der Engine bekommt trotzdem
    vollständige Tarif- und Gemeindelisten, damit die Reihenfolge- und
    BFS-Prüfung der Engine greift (FR-029).
    """

    tarife = aenderung.tarife if aenderung.tarife is not None else datenstand.tarife.tarife
    steuerfuesse = _steuerfuesse_mit_aenderung(datenstand, aenderung)
    return Szenario(
        tarife=tarife,
        kantonssteuerfuss=steuerfuesse.kantonssteuerfuss,
        gemeindesteuerfuesse=steuerfuesse.gemeinden,
    )


def _tarif_aenderungen(aenderung: SzenarioAenderung, datenstand: Datenstand) -> list[Aenderung]:
    if aenderung.tarife is None:
        return []
    basis = {tarif.tarifart: tarif for tarif in datenstand.tarife.tarife}
    ergebnis: list[Aenderung] = []
    for tarif in aenderung.tarife:
        basis_tarif = basis[tarif.tarifart]
        basis_stufen = {stufe.ab: stufe.satz for stufe in basis_tarif.stufen}
        szenario_stufen = {stufe.ab: stufe.satz for stufe in tarif.stufen}
        for ab in sorted(set(basis_stufen) | set(szenario_stufen)):
            vorher = basis_stufen.get(ab)
            nachher = szenario_stufen.get(ab)
            if vorher == nachher:
                continue
            ergebnis.append(
                Aenderung(
                    bereich="Tarifstufe",
                    schluessel=f"{tarif.name} ab CHF {zahl(ab)}",
                    basis="—" if vorher is None else satz(vorher),
                    szenario="—" if nachher is None else satz(nachher),
                )
            )
    return ergebnis


def _steuerfuss_aenderungen(
    aenderung: SzenarioAenderung, datenstand: Datenstand
) -> list[Aenderung]:
    ergebnis: list[Aenderung] = []
    kanton = aenderung.kantonssteuerfuss
    if kanton is not None:
        basis = datenstand.steuerfuesse.kantonssteuerfuss
        for feld, bezeichnung in (("einkommen", "Einkommen"), ("vermoegen", "Vermögen")):
            vorher = getattr(basis, feld)
            nachher = getattr(kanton, feld)
            if vorher == nachher:
                continue
            ergebnis.append(
                Aenderung(
                    bereich="Kantonssteuerfuss",
                    schluessel=bezeichnung,
                    basis=satz(vorher),
                    szenario=satz(nachher),
                )
            )
    gemeinden = {gemeinde.bfs_id: gemeinde for gemeinde in datenstand.steuerfuesse.gemeinden}
    for vorgabe in aenderung.gemeindesteuerfuesse:
        basis = gemeinden.get(vorgabe.bfs_id)
        if basis is None:
            raise SzenarioFehler(f"Gemeinde BFS {vorgabe.bfs_id} fehlt im Datenstand (FR-029)")
        for feld, bezeichnung in (("einkommen", "Einkommen"), ("vermoegen", "Vermögen")):
            vorher = getattr(basis, feld)
            nachher = getattr(vorgabe, feld)
            if vorher == nachher:
                continue
            ergebnis.append(
                Aenderung(
                    bereich="Gemeindesteuerfuss",
                    schluessel=f"{basis.name} (BFS {basis.bfs_id}) {bezeichnung}",
                    basis=satz(vorher),
                    szenario=satz(nachher),
                )
            )
    return ergebnis


def aenderungsliste(aenderung: SzenarioAenderung, datenstand: Datenstand) -> tuple[Aenderung, ...]:
    """Listet ausschliesslich die tatsächlichen Abweichungen zur Baseline (FR-021)."""

    return tuple(
        [
            *_tarif_aenderungen(aenderung, datenstand),
            *_steuerfuss_aenderungen(aenderung, datenstand),
        ]
    )


def erstelle_szenario(
    name: str,
    aenderung: SzenarioAenderung,
    lauf: Lauf | Quelle,
    *,
    beschreibung: str = "",
    version: int = 1,
    erstellt_am: datetime | None = None,
) -> SzenarioDatei:
    """Ergänzt die Vorlage um Datenstand, Parameterstand, Seed und Zeitstempel.

    ``lauf`` ist der volle Lauf oder die geprüfte Quelle des Browser-Laders;
    beide tragen Datenstand, Kalibrierung, Seed und Haushaltszahl.
    """

    return SzenarioDatei(
        name=name,
        kanton=lauf.datenstand.kanton,
        referenzjahr=lauf.datenstand.referenzjahr,
        beschreibung=beschreibung,
        erstellt_am=erstellt_am or datetime.now().astimezone(),
        version=version,
        parameter_hash=parameter_hash(aenderung),
        datenstand_hash=datenstand_hash(lauf.datenstand, lauf.kalibrierung),
        seed=lauf.bevoelkerung.seed,
        anzahl_haushalte=lauf.anzahl_haushalte,
        kalibrierung=kalibrierungsstand(lauf.kalibrierung),
        tarife=aenderung.tarife,
        kantonssteuerfuss=aenderung.kantonssteuerfuss,
        gemeindesteuerfuesse=aenderung.gemeindesteuerfuesse,
    )


def speichere_szenario(pfad: Path | str, szenario: SzenarioDatei) -> SzenarioDatei:
    """Schreibt das Artefakt; gleiche Parameter bleiben unverändert (Versionierung).

    Ein erneutes Speichern mit denselben Parametern und demselben Datenstand
    erhält Version und Zeitstempel. Ändern sich Parameter oder Datenstand,
    steigt die Version um eins. Eine vorhandene, aber ungültige Datei wird
    nicht überschrieben (FR-026(a), FR-029).
    """

    ziel = Path(pfad)
    if ziel.is_file():
        alt, fehler = lade_yaml(ziel, SzenarioDatei)
        if fehler:
            raise SzenarioFehler(f"{ziel}: vorhandenes Szenario ist ungültig")
        if (
            alt is not None
            and alt.parameter_hash == szenario.parameter_hash
            and alt.datenstand_hash == szenario.datenstand_hash
            and alt.beschreibung == szenario.beschreibung
            and alt.seed == szenario.seed
            and alt.anzahl_haushalte == szenario.anzahl_haushalte
        ):
            return alt
        if alt is not None:
            szenario = szenario.model_copy(update={"version": alt.version + 1})
    schreibe_szenario(ziel, szenario)
    return szenario


def pruefe_provenienz(szenario: SzenarioDatei, lauf: Lauf) -> None:
    """Verlangt, dass das Artefakt zu Datenstand und Seed des Laufs passt (NFR-004)."""

    ist = datenstand_hash(lauf.datenstand, lauf.kalibrierung)
    if szenario.datenstand_hash != ist:
        raise SzenarioFehler(
            "Szenario gehört zu einem anderen Datenstand: Artefakt "
            f"{szenario.datenstand_hash[:12]}…, Lauf {ist[:12]}… "
            "(Szenario neu anlegen)"
        )
    if szenario.seed != lauf.bevoelkerung.seed:
        raise SzenarioFehler(
            f"Szenario verlangt Seed {szenario.seed}, der Lauf rechnet mit "
            f"{lauf.bevoelkerung.seed} (NFR-004)"
        )
    # Die effektive Generator-Konfiguration des Laufs: bevoelkerung.yaml
    # bzw. die Testgrösse aus --haushalte.
    if szenario.anzahl_haushalte != lauf.anzahl_haushalte:
        raise SzenarioFehler(
            f"Szenario verlangt {szenario.anzahl_haushalte} Haushalte, der Lauf rechnet "
            f"mit {lauf.anzahl_haushalte} (NFR-004)"
        )


def vergleiche(lauf: Lauf, szenario: SzenarioDatei) -> SzenarioErgebnis:
    """Rechnet das Szenario auf der Baseline-Bevölkerung und baut die Metriken."""

    pruefe_provenienz(szenario, lauf)
    if not lauf.haushaltstypen:
        raise SzenarioFehler("Haushaltstypen des Laufs fehlen (FR-023(c))")

    engineszenario = engine_szenario(szenario, lauf.datenstand)
    wirksam = engineszenario.anwenden(lauf.datenstand)
    bericht = simuliere(
        engineszenario,
        lauf.datenstand,
        als_engine_eingabe(lauf.bevoelkerung),
        cache=lauf.invarianten,
    )
    messung = messe(
        lauf.datenstand,
        lauf.bevoelkerung,
        bericht,
        lauf.anker,
        szenario_steuerfuesse=wirksam.steuerfuesse,
    )

    haushalte = lauf.bevoelkerung.haushalte
    personen = (haushalte.erwachsene + haushalte.kinder).astype(np.float64)
    typen: NDArray[np.int64] = haushalte.typ
    metriken = berechne_metriken(
        lauf.engine_bericht.haushalte,
        bericht.haushalte,
        lauf.kennzahlen,
        messung.kennzahlen,
        haushalte.dezil,
        personen,
        typen,
        lauf.haushaltstypen,
        aufkommen_baseline=lauf.dezile,
        aufkommen_szenario=messung.dezile,
        gewinn_schwelle_chf=lauf.gewinn_schwelle_chf,
    )
    return SzenarioErgebnis(
        szenario=szenario,
        bericht=bericht,
        messung=messung,
        metriken=metriken,
        aenderungen=aenderungsliste(szenario, lauf.datenstand),
        datenstand_hash=datenstand_hash(lauf.datenstand, lauf.kalibrierung),
        kalibrierungsstand=kalibrierungsstand(lauf.kalibrierung),
    )


__all__ = [
    "Aenderung",
    "SzenarioErgebnis",
    "SzenarioFehler",
    "aenderungsliste",
    "datenstand_hash",
    "engine_szenario",
    "erstelle_szenario",
    "kalibrierungsstand",
    "parameter_hash",
    "pruefe_provenienz",
    "speichere_szenario",
    "vergleiche",
]
