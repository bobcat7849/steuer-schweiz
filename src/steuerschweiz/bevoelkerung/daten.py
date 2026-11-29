"""Lädt die Generator-Datendateien und baut die Ziehungsgrundlage (FR-009).

Die Einkommensverteilung, die A-011-Quote und die übrigen Eingabedateien
kommen aus dem gemeinsamen Datenimport (:func:`steuerschweiz.daten.lade_daten`).
Zusätzlich liest dieses Modul ``bevoelkerung.yaml`` und, wenn vorhanden,
``gemeinden_einkommen.csv`` — mit denselben Lade- und Meldungshelfern
(:func:`~steuerschweiz.daten.lade_yaml`, :func:`~steuerschweiz.daten.lade_csv`,
:func:`~steuerschweiz.daten.pruefe_kopf`) statt einer zweiten Kopie.

Fehlt die Gemeinde-Einkommensdatei, greift der in ``bevoelkerung.yaml``
dokumentierte Platzhalter; die Lücke wird im Bericht ausgewiesen (Ticket #1.2).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..daten import Dateifehler, Datenfehler, lade_csv, lade_yaml, pruefe_kopf
from ..daten.lader import lade_daten
from ..daten.schema import Gemeinde as SteuerfussGemeinde
from ..daten.schema import VerteilungDatei, VerteilungUebrigeEinkuenfteDatei
from .schema import (
    BevoelkerungKonfiguration,
    GemeindeEinkommenDatei,
)

GemeindeQuelle = Literal["gemeinden_einkommen.csv", "platzhalter"]


class BevoelkerungFehler(Exception):
    """Generator-Daten fehlen oder sind ungültig; kein Teilresultat (FR-026, FR-029)."""

    def __init__(self, fehler: list[Dateifehler]) -> None:
        self.fehler = tuple(fehler)
        super().__init__("\n".join(str(f) for f in self.fehler))


@dataclass(frozen=True)
class GemeindeZiel:
    """Zielverteilung einer Gemeinde für die korrelierte Ziehung (FR-009(a)).

    ``rang`` ist der standardisierte Einkommensrang in (0, 1); er ordnet die
    Gemeinden für die Gauss-Copula. ``anteil`` ist der Bevölkerungsanteil.
    """

    bfs_id: int
    name: str
    anteil: float
    rang: float


@dataclass(frozen=True)
class GeneratorDaten:
    """Geprüfte Ziehungsgrundlage: Parameter, Verteilung und Gemeinden."""

    konfiguration: BevoelkerungKonfiguration
    verteilung: VerteilungDatei
    uebrige_einkuenfte: VerteilungUebrigeEinkuenfteDatei
    gemeinden: tuple[GemeindeZiel, ...]
    gemeinde_quelle: GemeindeQuelle


def _raenge(werte: list[float]) -> list[float]:
    """Mittlere Ränge in (0, 1), deterministisch bei Gleichständen."""

    anzahl = len(werte)
    reihenfolge = sorted(range(anzahl), key=lambda index: werte[index])
    raenge = [0.0] * anzahl
    start = 0
    while start < anzahl:
        ende = start
        while ende + 1 < anzahl and werte[reihenfolge[ende + 1]] == werte[reihenfolge[start]]:
            ende += 1
        mitte = (start + ende) / 2
        for position in range(start, ende + 1):
            raenge[reihenfolge[position]] = (mitte + 0.5) / anzahl
        start = ende + 1
    return raenge


def _platzhalter_gemeinden(
    gemeinden: tuple[SteuerfussGemeinde, ...],
) -> tuple[GemeindeZiel, ...]:
    """Gemeindeanteile und Einkommensrang aus dem dokumentierten Platzhalter.

    Die Anteile sind gleichverteilt; der Einkommensrang folgt dem Steuerfuss
    (tiefer Fuss = höherer Rang). Das ist keine Einkommensaussage, sondern der
    Ersatz bis die ESTV-Reineinkommen kuratiert sind (Ticket #1.2). Dass nur
    dieser Platzhalter erlaubt ist, pinnt das Schema (``GemeindenPlatzhalter``).
    """

    anzahl = len(gemeinden)
    raenge = _raenge([-gemeinde.einkommen for gemeinde in gemeinden])
    return tuple(
        GemeindeZiel(
            bfs_id=gemeinde.bfs_id,
            name=gemeinde.name,
            anteil=1 / anzahl,
            rang=raenge[index],
        )
        for index, gemeinde in enumerate(gemeinden)
    )


def _gemeinden_aus_datei(
    datei: GemeindeEinkommenDatei, gemeinden: tuple[SteuerfussGemeinde, ...]
) -> tuple[GemeindeZiel, ...]:
    """Gemeindeziele in der Reihenfolge der Steuerfüsse (Gemeinde-Index-Vertrag).

    Der Generator-Index eines Haushalts ist die Position in
    ``steuerfuesse.gemeinden``; die Engine liest dieselbe Position. Die
    Einkommensdatei darf in anderer Reihenfolge stehen, die Ausgabe nicht.
    """

    bekannt = {gemeinde.bfs_id: gemeinde.name for gemeinde in gemeinden}
    geliefert = {zeile.bfs_id: zeile for zeile in datei.zeilen}
    fehler: list[Dateifehler] = []
    for bfs_id, name in bekannt.items():
        if bfs_id not in geliefert:
            fehler.append(
                Dateifehler(
                    datei="gemeinden_einkommen.csv",
                    position="gemeinden",
                    meldung=f"Gemeinde fehlt: {name} (BFS {bfs_id})",
                )
            )
    for bfs_id, _zeile in geliefert.items():
        if bfs_id not in bekannt:
            fehler.append(
                Dateifehler(
                    datei="gemeinden_einkommen.csv",
                    position="gemeinden",
                    meldung=f"unerwartete Gemeinde: BFS {bfs_id}",
                )
            )
    if fehler:
        raise BevoelkerungFehler(fehler)
    raenge = _raenge([zeile.mittleres_reineinkommen for zeile in datei.zeilen])
    rang_je_id = {zeile.bfs_id: raenge[index] for index, zeile in enumerate(datei.zeilen)}
    return tuple(
        GemeindeZiel(
            bfs_id=gemeinde.bfs_id,
            name=gemeinde.name,
            anteil=geliefert[gemeinde.bfs_id].anteil,
            rang=rang_je_id[gemeinde.bfs_id],
        )
        for gemeinde in gemeinden
    )


def lade_generator_daten(
    kanton: str,
    referenzjahr: int,
    basis: Path | str = Path("data"),
) -> GeneratorDaten:
    """Lädt Datenstand, Generatorparameter und Gemeindeziele eines Kantons."""

    try:
        stand = lade_daten(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    except Datenfehler as ausnahme:
        raise BevoelkerungFehler(list(ausnahme.fehler)) from ausnahme

    ordner = Path(basis) / kanton.lower() / str(referenzjahr)
    konfiguration, fehler = lade_yaml(ordner / "bevoelkerung.yaml", BevoelkerungKonfiguration)
    if konfiguration is not None:
        fehler.extend(
            pruefe_kopf(
                (ordner / "bevoelkerung.yaml").as_posix(), konfiguration, kanton, referenzjahr
            )
        )
    einkommen, csv_fehler = lade_csv(
        ordner / "gemeinden_einkommen.csv", GemeindeEinkommenDatei, pflicht=False
    )
    fehler.extend(csv_fehler)
    if einkommen is not None:
        fehler.extend(
            pruefe_kopf(
                (ordner / "gemeinden_einkommen.csv").as_posix(),
                einkommen,
                kanton,
                referenzjahr,
            )
        )
    if fehler:
        raise BevoelkerungFehler(fehler)
    if konfiguration is None:  # schon als Dateifehler gemeldet; defensiv abbrechen
        raise BevoelkerungFehler(
            [
                Dateifehler(
                    datei=(ordner / "bevoelkerung.yaml").as_posix(),
                    position="<datei>",
                    meldung="Datei fehlt",
                )
            ]
        )

    if einkommen is None:
        if konfiguration.gemeinden.platzhalter is None:
            raise BevoelkerungFehler(
                [
                    Dateifehler(
                        datei=(ordner / "gemeinden_einkommen.csv").as_posix(),
                        position="<datei>",
                        meldung=(
                            "Datei fehlt und gemeinden.platzhalter ist nicht gesetzt; "
                            "kein Ersatzwert (FR-029)"
                        ),
                    )
                ]
            )
        gemeinden = _platzhalter_gemeinden(stand.steuerfuesse.gemeinden)
        quelle: GemeindeQuelle = "platzhalter"
    else:
        gemeinden = _gemeinden_aus_datei(einkommen, stand.steuerfuesse.gemeinden)
        quelle = "gemeinden_einkommen.csv"
    return GeneratorDaten(
        konfiguration=konfiguration,
        verteilung=stand.verteilung,
        uebrige_einkuenfte=stand.verteilung_uebrige_einkuenfte,
        gemeinden=gemeinden,
        gemeinde_quelle=quelle,
    )
