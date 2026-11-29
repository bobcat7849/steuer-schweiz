"""pydantic-Schemas der versionierten Eingabedateien (FR-025–FR-030).

Jede Datei trägt Quelle, Referenzjahr und Stand (FR-027). Alle Felder sind
Pflicht, unbekannte Felder sind Fehler: ein Tippfehler in einer Datendatei
darf nicht stillschweigend zu einem Ersatzwert führen (FR-029).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

KantonCode = Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
Jahr = Annotated[int, Field(ge=2000, le=2100)]
Prozent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Betrag = Annotated[float, Field(allow_inf_nan=False)]

Status = Literal["verbindlich", "platzhalter", "leer"]
Tarifart = Literal["grundtarif", "verheiratetentarif"]
Satzgruppe = Literal["normal", "reduziert", "sondersatz"]


class Streng(BaseModel):
    """Gemeinsame Basis: keine unbekannten Felder, unveränderlich."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Kopf(Streng):
    """Metadaten jeder Datendatei (FR-027)."""

    quelle: str = Field(min_length=1)
    referenzjahr: Jahr
    stand: date
    status: Status = "verbindlich"


class Tarifstufe(Streng):
    """Eine Stufe mit Stufen-Semantik: gilt ab ``ab`` bis zur nächsten Grenze."""

    ab: int = Field(ge=0)
    satz: Prozent


def pruefe_tarifstufen(stufen: tuple[Tarifstufe, ...]) -> None:
    """Monotonieprüfung der Tarifstufen (FR-026(b)).

    Grenzen steigen streng, Sätze fallen nicht, die erste Stufe beginnt bei 0.
    Ein Verstoss ist ein Schemafehler und bricht den Import ab (FR-026(a)).
    """

    if not stufen:
        raise ValueError("Tarif hat keine Stufen")
    if stufen[0].ab != 0:
        raise ValueError(f"erste Tarifstufe muss bei 0 beginnen, nicht bei {stufen[0].ab}")
    for nummer, (vorher, jetzt) in enumerate(zip(stufen, stufen[1:], strict=False), start=2):
        if jetzt.ab <= vorher.ab:
            raise ValueError(
                f"Stufe {nummer}: Grenze {jetzt.ab} liegt nicht über der vorigen ({vorher.ab})"
            )
        if jetzt.satz < vorher.satz:
            raise ValueError(
                f"Stufe {nummer}: Satz {jetzt.satz} fällt gegenüber der vorigen Stufe "
                f"({vorher.satz})"
            )


class Tarif(Streng):
    name: str = Field(min_length=1)
    tarifart: Tarifart
    stufen: tuple[Tarifstufe, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _monoton(self) -> Tarif:
        pruefe_tarifstufen(self.stufen)
        return self


class TarifDatei(Kopf):
    """Kantonstarife je Veranlagungsart (FR-002, FR-019)."""

    kanton: KantonCode
    tarife: tuple[Tarif, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _eine_je_art(self) -> TarifDatei:
        arten = [tarif.tarifart for tarif in self.tarife]
        if len(set(arten)) != len(arten):
            raise ValueError("Tarifart kommt mehrfach vor")
        for pflicht in ("grundtarif", "verheiratetentarif"):
            if pflicht not in arten:
                raise ValueError(f"Tarifart {pflicht} fehlt")
        return self


class Steuerfuss(Streng):
    einkommen: float = Field(ge=0, allow_inf_nan=False)
    vermoegen: float = Field(ge=0, allow_inf_nan=False)


class Gemeinde(Streng):
    bfs_id: int = Field(gt=0)
    name: str = Field(min_length=1)
    einkommen: float = Field(ge=0, allow_inf_nan=False)
    vermoegen: float = Field(ge=0, allow_inf_nan=False)


class SteuerfuesseDatei(Kopf):
    """Kantons- und Gemeindesteuerfüsse (FR-002(b), FR-029)."""

    kanton: KantonCode
    kantonssteuerfuss: Steuerfuss
    gemeinden: tuple[Gemeinde, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _eindeutig(self) -> SteuerfuesseDatei:
        ids = [gemeinde.bfs_id for gemeinde in self.gemeinden]
        if len(set(ids)) != len(ids):
            raise ValueError("BFS-Nummer kommt mehrfach vor")
        namen = [gemeinde.name for gemeinde in self.gemeinden]
        if len(set(namen)) != len(namen):
            raise ValueError("Gemeindename kommt mehrfach vor")
        return self


class Abzug(Streng):
    """Eine Abzugsposition des ESTV-Grunddaten-Exports (FR-003(a))."""

    id: str = Field(min_length=1)
    bezeichnung: str = Field(min_length=1)
    format: str = Field(min_length=1)
    betrag: Betrag
    prozent: Prozent
    minimum: Betrag
    maximum: Betrag

    @model_validator(mode="after")
    def _spanne(self) -> Abzug:
        if self.maximum > 0 and self.minimum > self.maximum:
            raise ValueError(f"Minimum {self.minimum} liegt über Maximum {self.maximum}")
        return self


class AbzuegeDatei(Kopf):
    """Abzüge der natürlichen Personen, getrennt nach Kanton und Bund."""

    kanton: KantonCode
    abzuege_kanton: tuple[Abzug, ...] = Field(min_length=1)
    abzuege_bund: tuple[Abzug, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _eindeutig(self) -> AbzuegeDatei:
        for feld, abzuege in (
            ("abzuege_kanton", self.abzuege_kanton),
            ("abzuege_bund", self.abzuege_bund),
        ):
            ids = [abzug.id for abzug in abzuege]
            if len(set(ids)) != len(ids):
                raise ValueError(f"{feld}: Abzugs-ID kommt mehrfach vor")
        return self


class Verteilungszeile(Streng):
    """Ein Einkommensdezil der BFS-Verteilung (FR-009, FR-022)."""

    dezil: int = Field(ge=1, le=10)
    anteil: float = Field(gt=0, le=1, allow_inf_nan=False)
    mittel_chf: float = Field(ge=0, allow_inf_nan=False)
    median_chf: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _median_unter_mittel(self) -> Verteilungszeile:
        if self.median_chf > self.mittel_chf:
            raise ValueError(f"Median {self.median_chf} liegt über Mittel {self.mittel_chf}")
        return self


class VerteilungDatei(Kopf):
    """Einkommensverteilung je Dezil; eine Zeile je Dezil (FR-009)."""

    kanton: KantonCode
    zeilen: tuple[Verteilungszeile, ...] = Field(max_length=10)

    @model_validator(mode="after")
    def _vollstaendig(self) -> VerteilungDatei:
        dezile = sorted(zeile.dezil for zeile in self.zeilen)
        if dezile != list(range(1, 11)):
            raise ValueError("jedes Dezil 1–10 muss genau einmal vorkommen")
        summe = sum(zeile.anteil for zeile in self.zeilen)
        if abs(summe - 1.0) > 1e-6:
            raise ValueError(f"Anteile summieren sich auf {summe}, nicht auf 1")
        return self


class Konsumquote(Streng):
    """Konsumquote je Dezil und MWST-Satzgruppe (FR-005, A-006)."""

    dezil: int = Field(ge=1, le=10)
    satzgruppe: Satzgruppe
    quote: float = Field(ge=0, le=1, allow_inf_nan=False)


class KonsumquotenDatei(Kopf):
    """Vorbereitet, bis die BFS/HABE-Konsumquoten vorliegen (Q5)."""

    kanton: KantonCode
    zeilen: tuple[Konsumquote, ...] = Field(default=())

    @model_validator(mode="after")
    def _eindeutig(self) -> KonsumquotenDatei:
        paare = [(zeile.dezil, zeile.satzgruppe) for zeile in self.zeilen]
        if len(set(paare)) != len(paare):
            raise ValueError("Dezil/Satzgruppe kommt mehrfach vor")
        return self


class Projektkonfiguration(Streng):
    """Fixiert Kanton und Referenzjahr des Projekts (OD-03, FR-030)."""

    kanton: KantonCode
    referenzjahr: Jahr


class Quellenangabe(Streng):
    datei: str
    quelle: str
    referenzjahr: Jahr
    stand: date
    status: Status


class Datenstand(Streng):
    """Geprüfter, vollständiger Datenstand eines Laufs (FR-027, FR-030).

    Existiert nur, wenn alle Dateien fehlerfrei gelesen wurden; es gibt keinen
    Teilzustand (FR-026(a), FR-029).
    """

    kanton: KantonCode
    referenzjahr: Jahr
    tarife: TarifDatei
    steuerfuesse: SteuerfuesseDatei
    abzuege: AbzuegeDatei
    verteilung: VerteilungDatei
    konsumquoten: KonsumquotenDatei
    quellen: tuple[Quellenangabe, ...]
