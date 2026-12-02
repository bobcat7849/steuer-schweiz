"""Öffentlicher Einstieg der Engine: Szenario auf Bevölkerung rechnen.

``simuliere`` ist der Test-Seam der Service-Schicht: rein, IO-frei und
vektorisiert; er liest den geprüften Datenstand und die Bevölkerung als
Argumente (Spec-Seam ``simuliere(Szenario, Daten)``, Issue #1). Ein Szenario
kopiert Tarifstufen und Steuerfüsse und ändert nur diese (FR-019); der
Bundestarif und die Sozialabgabesätze bleiben fest (Q3, FR-019(a)). Vermögen
kommt entweder mitgeliefert oder als Interim aus der Verteilungsdatei.

Ein optionaler ``cache`` reicht die szenario-invarianten Blöcke aus einem
früheren Lauf derselben Bevölkerung weiter (ADR-002, Amendment 2026-12-02);
ohne Cache rechnet jeder Aufruf vollständig. Beide Wege rufen dieselben
Engine-Funktionen und liefern identische Berichte (NFR-001, NFR-002).
"""

from __future__ import annotations

from dataclasses import dataclass

from steuerschweiz.daten.schema import Datenstand, Gemeinde, Steuerfuss, Tarif

from .bericht import Bericht, Totale
from .eingabe import Bevoelkerung
from .haushalt import berechne_haushalte
from .invarianten import InvariantenCache


@dataclass(frozen=True)
class Szenario:
    """Änderungen gegenüber der Baseline (FR-019): nur Tarifstufen und Steuerfüsse.

    ``None`` heisst unverändert. Der Bundestarif ist bewusst kein Feld
    (FR-002(c): die direkte Bundessteuer ist in Version 1 nicht drehbar).
    """

    tarife: tuple[Tarif, ...] | None = None
    kantonssteuerfuss: Steuerfuss | None = None
    gemeindesteuerfuesse: tuple[Gemeinde, ...] | None = None

    @classmethod
    def baseline(cls) -> Szenario:
        """Unveränderter Ausgangszustand."""

        return cls()

    def anwenden(self, datenstand: Datenstand) -> Datenstand:
        """Kopiert den Datenstand und setzt die Szenario-Änderungen (FR-019)."""

        tarifdatei = datenstand.tarife
        if self.tarife is not None:
            arten = [tarif.tarifart for tarif in self.tarife]
            if sorted(arten) != ["grundtarif", "verheiratetentarif"]:
                raise ValueError(
                    "Szenario: Kantonstarif braucht Grund- und Verheiratetentarif je einmal"
                )
            tarifdatei = tarifdatei.model_copy(update={"tarife": self.tarife})

        steuerfuesse = datenstand.steuerfuesse
        if self.kantonssteuerfuss is not None:
            steuerfuesse = steuerfuesse.model_copy(
                update={"kantonssteuerfuss": self.kantonssteuerfuss}
            )
        if self.gemeindesteuerfuesse is not None:
            vorhanden = [gemeinde.bfs_id for gemeinde in steuerfuesse.gemeinden]
            szenario_ids = [gemeinde.bfs_id for gemeinde in self.gemeindesteuerfuesse]
            if szenario_ids != vorhanden:
                raise ValueError(
                    "Szenario: Steuerfussliste passt nicht zur Baseline "
                    "(BFS-Nummern fehlen oder Reihenfolge weicht ab) (FR-029)"
                )
            steuerfuesse = steuerfuesse.model_copy(update={"gemeinden": self.gemeindesteuerfuesse})

        return datenstand.model_copy(update={"tarife": tarifdatei, "steuerfuesse": steuerfuesse})


def markierungen(datenstand: Datenstand, *, vermoegen_abgeleitet: bool) -> tuple[str, ...]:
    """Unsicherheit der Vermögenssäule und Herkunft des Vermögens (Q9, C-002).

    Öffentlich, weil der verteilte Browser-Lauf die Markierungen ohne
    Engine-Bericht im Haupt-Thread zusammensetzt (Ticket #11.5). Dieselbe
    Funktion liefert sie im Volllauf über :func:`simuliere`.
    """

    markierungen: list[str] = []
    for bezeichnung, datei in (
        ("Vermögenstarif", datenstand.vermoegenstarif),
        ("Vermögensverteilung", datenstand.vermoegensverteilung),
    ):
        if datei.status != "verbindlich":
            markierungen.append(f"{bezeichnung}: Status {datei.status} — unsicherste Säule (Q9)")
    if vermoegen_abgeleitet:
        markierungen.append(
            "Vermögen aus Interim-Verteilung nach Einkommensrang zugeordnet (bis ESTV-Import)"
        )
    if datenstand.konsumquoten.status != "verbindlich":
        markierungen.append(
            "MWST-Konsumquoten: Status "
            f"{datenstand.konsumquoten.status} — BFS-HABE-Proxy, "
            "Satzgruppen-Skalierung ist mit #1.7 kalibriert (A-006)"
        )
    return tuple(markierungen)


def simuliere(
    szenario: Szenario,
    datenstand: Datenstand,
    bevoelkerung: Bevoelkerung,
    *,
    cache: InvariantenCache | None = None,
) -> Bericht:
    """Rechnet ein Szenario auf der Bevölkerung und liefert den Bericht."""

    anzahl_gemeinden = len(datenstand.steuerfuesse.gemeinden)
    bevoelkerung.pruefe(anzahl_gemeinden)
    wirksam = szenario.anwenden(datenstand)

    vermoegen_abgeleitet = bevoelkerung.vermoegen is None
    haushalte = berechne_haushalte(wirksam, bevoelkerung, bevoelkerung.vermoegen, cache=cache)
    return Bericht(
        haushalte=haushalte,
        totale=Totale.aus(
            haushalte, verrechnungssteuer_satz=wirksam.verrechnungssteuer.satz_anteil
        ),
        markierungen=markierungen(wirksam, vermoegen_abgeleitet=vermoegen_abgeleitet),
    )
