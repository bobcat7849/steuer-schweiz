"""pydantic-Schemas der Generator-Datendateien (FR-009–FR-013).

Die Verteilungsdatei (`verteilung_einkommen.csv`) und ihre A-011-Ergänzung
prüft der gemeinsame Datenimport (:mod:`steuerschweiz.daten`). Hier stehen die
Generatorparameter (`bevoelkerung.yaml`) und die Gemeinde-Einkommensdatei
(`gemeinden_einkommen.csv`); Basisklassen und Wertebereiche kommen aus
:mod:`steuerschweiz.daten.schema`. Alle Felder sind Pflicht, unbekannte Felder
sind Fehler: ein Tippfehler darf nicht stillschweigend zu einem Ersatzwert
führen (FR-029).
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..daten.schema import (
    KantonsDatei,
    Streng,
    summe_eins,
)

Anteil = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class HaushaltstypKonfig(Streng):
    """Ein Haushaltstyp mit Erwachsenenzahl und Kinderverteilung (FR-012).

    ``kinder[i]`` ist die Wahrscheinlichkeit für ``i`` Kinder; die Liste
    beginnt bei null Kindern. Ein Typ ohne Wahrscheinlichkeit für null Kinder
    ist damit zwangsläufig ein Haushalt mit Kindern.
    """

    name: str = Field(min_length=1)
    anteil: Anteil
    erwachsene: int = Field(ge=1, le=2)
    kinder: tuple[Anteil, ...] = Field(min_length=1, max_length=6)

    @model_validator(mode="after")
    def _kinderverteilung(self) -> HaushaltstypKonfig:
        summe_eins(self.kinder, f"{self.name}.kinder")
        if self.kinder[0] < 1.0 and len(self.kinder) < 2:
            raise ValueError(f"{self.name}.kinder: Verteilung endet vor dem ersten Kind")
        return self


class ErwachsenenAlter(Streng):
    """Alter der Erwachsenen als gestutzte Normalverteilung."""

    mittel: float = Field(gt=0, le=120, allow_inf_nan=False)
    streuung: float = Field(gt=0, allow_inf_nan=False)
    minimum: int = Field(ge=18, le=120)
    maximum: int = Field(ge=18, le=120)

    @model_validator(mode="after")
    def _spanne(self) -> ErwachsenenAlter:
        if self.minimum >= self.maximum:
            raise ValueError("erwachsene: minimum muss unter maximum liegen")
        return self


class KinderAlter(Streng):
    """Alter der Kinder als Gleichverteilung über die Jahre."""

    minimum: int = Field(ge=0, le=17)
    maximum: int = Field(ge=0, le=17)

    @model_validator(mode="after")
    def _spanne(self) -> KinderAlter:
        if self.minimum >= self.maximum:
            raise ValueError("kinder: minimum muss unter maximum liegen")
        return self


class Alterskonfig(Streng):
    """Altersverteilung; ``mittel`` ist das personengewichtete Soll (FR-011)."""

    mittel: float = Field(gt=0, le=120, allow_inf_nan=False)
    erwachsene: ErwachsenenAlter
    kinder: KinderAlter


class ErwerbsstatusKonfig(Streng):
    """Erwerbsstatus der Erwachsenen (FR-004(c), FR-011)."""

    angestellt: Anteil
    selbststaendig: Anteil
    nicht_erwerbstaetig: Anteil

    @model_validator(mode="after")
    def _summe(self) -> ErwerbsstatusKonfig:
        summe_eins(
            (self.angestellt, self.selbststaendig, self.nicht_erwerbstaetig),
            "erwerbsstatus",
        )
        return self

    @property
    def anteile(self) -> tuple[float, float, float]:
        """Anteile in der Feldreihenfolge von ``steuerschweiz.erwerbsstatus``."""

        return (self.angestellt, self.selbststaendig, self.nicht_erwerbstaetig)


class SpitzenschwanzKonfig(Streng):
    """Oberstes 1 %: Faktor 2–6 über dem Dezilmedian (FR-009(b)).

    ``anteil`` ist der Personenanteil des Spitzenschwanzes (FR-009(b): 1 %).
    ``streuung`` ist die Streuung des Logarithmus um den Zielwert; der
    Erwartungswert bleibt der Faktor mal Dezilmedian.
    """

    anteil: float = Field(gt=0, lt=0.1, allow_inf_nan=False)
    faktor: float = Field(ge=2, le=6, allow_inf_nan=False)
    streuung: float = Field(ge=0, lt=1, allow_inf_nan=False)


class GemeindenPlatzhalter(Streng):
    """Korrelation ohne ESTV-Reineinkommen (dokumentierter Ersatz, Ticket #1.2).

    Solange ``gemeinden_einkommen.csv`` fehlt, sind die Gemeindeanteile
    gleichverteilt und der Einkommensrang folgt dem Rang des
    Gemeindesteuerfusses (tiefer Steuerfuss = höherer Rang). Beides ist ein
    Platzhalter, keine fachliche Aussage über das Einkommen.
    """

    anteile: Literal["gleichverteilt"]
    einkommensrang: Literal["steuerfuss"]


class GemeindenKonfig(Streng):
    """Kopplung von Haushaltseinkommen und Gemeindeeinkommen (FR-009(a)).

    ``platzhalter`` ist nur nötig, wenn ``gemeinden_einkommen.csv`` fehlt; ohne
    Datei und ohne Platzhalter bricht der Lauf ab (FR-029, kein Ersatzwert).
    """

    rangkorrelation: float = Field(ge=0, le=1, allow_inf_nan=False)
    platzhalter: GemeindenPlatzhalter | None = None


class Toleranzen(Streng):
    """Toleranzen je Merkmal (FR-013(a)); Anteile absolut, Geld relativ."""

    dezil_anteil: float = Field(gt=0, allow_inf_nan=False)
    einkommen_relativ: float = Field(gt=0, allow_inf_nan=False)
    spitzenschwanz_relativ: float = Field(gt=0, allow_inf_nan=False)
    haushaltstyp_anteil: float = Field(gt=0, allow_inf_nan=False)
    gemeinde_anteil: float = Field(gt=0, allow_inf_nan=False)
    erwerbsstatus_anteil: float = Field(gt=0, allow_inf_nan=False)
    alter_mittel_jahre: float = Field(gt=0, allow_inf_nan=False)


class Hochrechnung(Streng):
    """Zielgrösse der Hochrechnung (FR-015)."""

    personen: int = Field(gt=0)


class BevoelkerungKonfiguration(KantonsDatei):
    """Generatorparameter eines Kantons und Referenzjahrs (FR-009–FR-013).

    ``gewinn_schwelle_chf`` ist die Schwelle der Gewinner-/Verlierer-Metrik
    (FR-023(c)); sie ist ein fachlicher Wert aus der Datendatei (FR-025),
    keine Codekonstante. Annahme mit Quelle «Review #1.8».
    """

    seed: int = Field(ge=0)
    haushalte: int = Field(gt=0)
    gewinn_schwelle_chf: float = Field(gt=0, allow_inf_nan=False)
    hochrechnung: Hochrechnung
    haushaltstypen: tuple[HaushaltstypKonfig, ...] = Field(min_length=1)
    alter: Alterskonfig
    erwerbsstatus: ErwerbsstatusKonfig
    spitzenschwanz: SpitzenschwanzKonfig
    gemeinden: GemeindenKonfig
    toleranz: Toleranzen

    @model_validator(mode="after")
    def _eindeutig(self) -> BevoelkerungKonfiguration:
        namen = [typ.name for typ in self.haushaltstypen]
        if len(set(namen)) != len(namen):
            raise ValueError("Haushaltstypname kommt mehrfach vor")
        summe_eins(tuple(typ.anteil for typ in self.haushaltstypen), "haushaltstypen")
        return self


class GemeindeEinkommen(Streng):
    """Eine Gemeinde mit Bevölkerungsanteil und mittlerem Reineinkommen."""

    bfs_id: int = Field(gt=0)
    anteil: float = Field(gt=0, le=1, allow_inf_nan=False)
    mittleres_reineinkommen: float = Field(gt=0, allow_inf_nan=False)


class GemeindeEinkommenDatei(KantonsDatei):
    """Mittleres Reineinkommen je Gemeinde aus der ESTV-Statistik (FR-009(a)).

    Fehlt die Datei, greift der dokumentierte Platzhalter aus
    ``bevoelkerung.yaml`` (Ticket #1.2); die Lücke steht im Bericht.
    """

    zeilen: tuple[GemeindeEinkommen, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _eindeutig(self) -> GemeindeEinkommenDatei:
        ids = [zeile.bfs_id for zeile in self.zeilen]
        if len(set(ids)) != len(ids):
            raise ValueError("BFS-Nummer kommt mehrfach vor")
        summe_eins(tuple(zeile.anteil for zeile in self.zeilen), "gemeinden")
        return self
