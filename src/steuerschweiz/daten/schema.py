"""pydantic-Schemas der versionierten Eingabedateien (FR-025–FR-030).

Jede Datei trägt Quelle, Referenzjahr und Stand (FR-027). Alle Felder sind
Pflicht, unbekannte Felder sind Fehler: ein Tippfehler in einer Datendatei
darf nicht stillschweigend zu einem Ersatzwert führen (FR-029).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

KantonCode = Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
Jahr = Annotated[int, Field(ge=2000, le=2100)]
Prozent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
# Abzüge tragen den ESTV-Prozentwert unverändert; der Export nennt einzelne
# Werte über 100 (2025: 350 beim technischen Zinssatz), die nicht als Satz
# gedeutet, sondern nur durchgereicht werden.
Abzugsprozent = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Betrag = Annotated[float, Field(allow_inf_nan=False)]
Obergrenze = Annotated[float, Field(gt=0, allow_inf_nan=False)]

Status = Literal["verbindlich", "platzhalter", "leer"]
AnkerStatus = Literal["belegt", "luecke", "kommend"]
AnkerKategorie = Literal["np", "jp", "bundesaggregat"]
AnkerEbene = Literal["bund", "kanton", "gemeinde", "sozialwerk", "versicherer"]
ANKER_EBENEN: tuple[AnkerEbene, ...] = (
    "bund",
    "kanton",
    "gemeinde",
    "sozialwerk",
    "versicherer",
)
"""Kanonische Empfängerreihenfolge (FR-017); eine Quelle für Schema und Metriken."""
JpEbene = Literal["kanton", "gemeinde"]
JpAbgabeart = Literal["gewinn", "kapital"]
Bundesabgabeart = Literal["mineraloelsteuer_lsva", "zoelle", "uebrige_bundesabgaben"]
BUNDESABGABEARTEN: tuple[Bundesabgabeart, ...] = (
    "mineraloelsteuer_lsva",
    "zoelle",
    "uebrige_bundesabgaben",
)
"""Kanonische Bundesaggregate (FR-034(a)); eine Quelle für Schema und Bericht."""
Tarifart = Literal["grundtarif", "verheiratetentarif"]
Satzgruppe = Literal["normal", "reduktion", "sonder"]
SATZGRUPPEN: tuple[Satzgruppe, ...] = ("normal", "reduktion", "sonder")
"""Kanonische Satzgruppen; eine Quelle für Schema und Engine (FR-005(a))."""
ErwerbsstatusName = Literal["angestellt", "selbststaendig", "nichterwerbstaetig"]
BeitragId = Literal["ahv_iv_eo", "alv", "uvg", "ktg"]
AhvRegel = Literal["geteilt", "voll", "keine"]


class Streng(BaseModel):
    """Gemeinsame Basis: keine unbekannten Felder, unveränderlich."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Kopf(Streng):
    """Metadaten jeder Datendatei (FR-027)."""

    quelle: str = Field(min_length=1)
    referenzjahr: Jahr
    stand: date
    status: Status = "verbindlich"


class KantonsDatei(Kopf):
    """Datendatei eines Kantons; Kanton und Jahr prüft der Lader (FR-029)."""

    kanton: KantonCode


def summe_eins(werte: tuple[float, ...], feld: str) -> None:
    """Verlangt, dass Anteile sich auf eins summieren (FR-009, FR-029)."""

    summe = sum(werte)
    if abs(summe - 1.0) > 1e-6:
        raise ValueError(f"{feld}: Anteile summieren sich auf {summe}, nicht auf 1")


class Tarifstufe(Streng):
    """Eine Stufe mit Stufen-Semantik: gilt ab ``ab`` bis zur nächsten Grenze."""

    ab: int = Field(ge=0)
    satz: Prozent


class Tarif(Streng):
    """Statutarischer Tarif mit Stufen-Semantik (FR-002, FR-026).

    Die Sätze müssen nicht monoton sein: der amtliche Bundestarif fällt am
    oberen Rand (13,2 % → 11,5 %). Geprüft wird stattdessen der Roundtrip
    gegen den ESTV-Export (FR-026).
    """

    name: str = Field(min_length=1)
    tarifart: Tarifart
    stufen: tuple[Tarifstufe, ...] = Field(min_length=1)


def _pruefe_beide_arten(tarife: tuple[Tarif, ...], feld: str) -> None:
    """Verlangt Grund- und Verheiratetentarif je einmal (FR-002(a))."""

    arten = [tarif.tarifart for tarif in tarife]
    if len(set(arten)) != len(arten):
        raise ValueError(f"{feld}: Tarifart kommt mehrfach vor")
    for pflicht in ("grundtarif", "verheiratetentarif"):
        if pflicht not in arten:
            raise ValueError(f"{feld}: Tarifart {pflicht} fehlt")


class TarifDatei(KantonsDatei):
    """Statutarische Tarife je Veranlagungsart (FR-002, FR-019).

    ``tarife`` sind die Kantonstarife, ``bundestarife`` der direkte
    Bundessteuertarif. Beide werden aus demselben ESTV-Export 1:1 übernommen
    (FR-002(c), FR-026) und tragen die Kopf-Metadaten dieser Datei.
    """

    tarife: tuple[Tarif, ...] = Field(min_length=1)
    bundestarife: tuple[Tarif, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _eine_je_art(self) -> TarifDatei:
        _pruefe_beide_arten(self.tarife, "tarife")
        _pruefe_beide_arten(self.bundestarife, "bundestarife")
        return self


class Steuerfuss(Streng):
    einkommen: float = Field(ge=0, allow_inf_nan=False)
    vermoegen: float = Field(ge=0, allow_inf_nan=False)


class Gemeinde(Streng):
    bfs_id: int = Field(gt=0)
    name: str = Field(min_length=1)
    einkommen: float = Field(ge=0, allow_inf_nan=False)
    vermoegen: float = Field(ge=0, allow_inf_nan=False)


class SteuerfuesseDatei(KantonsDatei):
    """Kantons- und Gemeindesteuerfüsse (FR-002(b), FR-029)."""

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


class SzenarioGemeinde(Streng):
    """Ein Gemeindesteuerfuss im Szenario (FR-019(a)).

    Nur die BFS-Nummer und die beiden Füsse sind drehbar; der Name kommt aus
    dem Baseline-Datenstand und ist deshalb kein Szenario-Feld.
    """

    bfs_id: int = Field(gt=0)
    einkommen: float = Field(ge=0, allow_inf_nan=False)
    vermoegen: float = Field(ge=0, allow_inf_nan=False)


class SzenarioAenderung(Streng):
    """Die FR-019-drehbaren Felder eines Szenarios.

    Ausschliesslich Tarifstufen des einfachen Kantonstarifs (Grund- und
    Verheiratetentarif) und Steuerfüsse (Kanton, Gemeinden) sind zulässig.
    Unbekannte Felder, insbesondere ``bundestarife``, ``abzuege`` oder
    ``sozialabgaben``, lehnt ``extra="forbid"`` ab (FR-019(a),(c)).
    """

    tarife: tuple[Tarif, ...] | None = None
    kantonssteuerfuss: Steuerfuss | None = None
    gemeindesteuerfuesse: tuple[SzenarioGemeinde, ...] = ()

    @model_validator(mode="after")
    def _aenderung(self) -> SzenarioAenderung:
        if self.tarife is not None:
            _pruefe_beide_arten(self.tarife, "tarife")
        ids = [gemeinde.bfs_id for gemeinde in self.gemeindesteuerfuesse]
        if len(set(ids)) != len(ids):
            raise ValueError("BFS-Nummer kommt im Szenario mehrfach vor")
        if self.tarife is None and self.kantonssteuerfuss is None and not ids:
            raise ValueError("Szenario braucht mindestens eine Änderung (FR-019)")
        return self


SzenarioName = Annotated[str, Field(min_length=1, pattern=r"^[A-Za-z0-9._-]+$")]


class SzenarioVorgabe(SzenarioAenderung):
    """Eingabevorlage zum Anlegen eines Szenarios.

    Die Vorlage nennt nur die Änderungen; Datenstand, Startwert, Hash und
    Zeitstempel ergänzt das Werkzeug beim Speichern (NFR-004).
    """

    name: SzenarioName | None = None
    beschreibung: str = ""


class SzenarioDatei(SzenarioAenderung):
    """Versioniertes Szenario-Artefakt (FR-021, NFR-004).

    Das Artefakt hält neben den Änderungen den Datenstand (Hash, Seed,
    Haushaltszahl, Kalibrierungsstand), den Parameterstand (Hash, Version) und
    den Erstellungszeitpunkt fest. Es ist die persistierte Quelle des Szenarios.
    """

    name: SzenarioName
    kanton: KantonCode
    referenzjahr: Jahr
    beschreibung: str = ""
    erstellt_am: datetime
    version: int = Field(ge=1)
    parameter_hash: str = Field(min_length=16)
    datenstand_hash: str = Field(min_length=16)
    seed: int = Field(ge=0)
    anzahl_haushalte: int = Field(gt=0)
    kalibrierung: str = Field(min_length=1)


class ErwarteteGemeinde(Streng):
    """Eine Gemeinde, die im Datenstand vorkommen muss (FR-029, E-004)."""

    bfs_id: int = Field(gt=0)
    name: str = Field(min_length=1)


class GemeindenErwartetDatei(KantonsDatei):
    """Erwartete Gemeindemenge des Kantons (FR-029, C-001, E-004).

    Die Liste ist der eingefrorene Abgleichsstand aus dem BFS-Register; fehlt
    eine Gemeinde in den Steuerfüssen, bricht der Lauf mit ihrem Namen ab.
    """

    zeilen: tuple[ErwarteteGemeinde, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _eindeutig(self) -> GemeindenErwartetDatei:
        ids = [gemeinde.bfs_id for gemeinde in self.zeilen]
        if len(set(ids)) != len(ids):
            raise ValueError("BFS-Nummer kommt mehrfach vor")
        namen = [gemeinde.name for gemeinde in self.zeilen]
        if len(set(namen)) != len(namen):
            raise ValueError("Gemeindename kommt mehrfach vor")
        return self


class Abzug(Streng):
    """Eine Abzugsposition des ESTV-Grunddaten-Exports (FR-003(a))."""

    id: str = Field(min_length=1)
    bezeichnung: str = Field(min_length=1)
    format: str = Field(min_length=1)
    betrag: Betrag
    prozent: Abzugsprozent
    minimum: Betrag
    maximum: Betrag

    @model_validator(mode="after")
    def _spanne(self) -> Abzug:
        if self.maximum > 0 and self.minimum > self.maximum:
            raise ValueError(f"Minimum {self.minimum} liegt über Maximum {self.maximum}")
        return self


class AbzuegeDatei(KantonsDatei):
    """Abzüge der natürlichen Personen, getrennt nach Kanton und Bund."""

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
    median_chf: float = Field(gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _median_unter_mittel(self) -> Verteilungszeile:
        if self.median_chf > self.mittel_chf:
            raise ValueError(f"Median {self.median_chf} liegt über Mittel {self.mittel_chf}")
        return self


class Verteilungsanteil(Streng):
    """Anteil der übrigen Einkünfte am Einkommen eines Dezils (A-011)."""

    dezil: int = Field(ge=1, le=10)
    anteil: float = Field(ge=0, le=1, allow_inf_nan=False)


def pruefe_dezile(zeilen: tuple[Verteilungszeile | Verteilungsanteil, ...]) -> None:
    """Verlangt jedes Dezil 1–10 genau einmal (FR-009)."""

    dezile = sorted(zeile.dezil for zeile in zeilen)
    if dezile != list(range(1, 11)):
        raise ValueError("jedes Dezil 1–10 muss genau einmal vorkommen")


class VerteilungDatei(KantonsDatei):
    """Einkommensverteilung je Dezil; eine Zeile je Dezil (FR-009)."""

    zeilen: tuple[Verteilungszeile, ...] = Field(max_length=10)

    @model_validator(mode="after")
    def _vollstaendig(self) -> VerteilungDatei:
        pruefe_dezile(self.zeilen)
        summe_eins(tuple(zeile.anteil for zeile in self.zeilen), "anteile")
        return self


class VerteilungUebrigeEinkuenfteDatei(KantonsDatei):
    """A-011-Parameter: Anteil der übrigen Einkünfte am Einkommen je Dezil.

    Der Anteil ist bewusst eine Quote des Haushaltseinkommens, keine Verteilung
    eines Aggregats: das Modell kennt keine Ebene, die ein solches Aggregat
    festlegen würde (FR-025, A-011).
    """

    zeilen: tuple[Verteilungsanteil, ...] = Field(max_length=10)

    @model_validator(mode="after")
    def _vollstaendig(self) -> VerteilungUebrigeEinkuenfteDatei:
        pruefe_dezile(self.zeilen)
        return self


class Konsumquote(Streng):
    """Konsumquote je Dezil und MWST-Satzgruppe (FR-005, A-006).

    ``quote`` ist der Anteil des Bruttoeinkommens, der in dieser Satzgruppe
    konsumiert wird. Die Summe über die drei Satzgruppen ist die Konsumquote
    des Dezils; sie darf über eins liegen (Entsparen, E-006) und wird nicht
    gedeckelt.
    """

    dezil: int = Field(ge=1, le=10)
    satzgruppe: Satzgruppe
    quote: float = Field(ge=0, allow_inf_nan=False)


Skalierungsfaktor = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class KonsumquotenDatei(KantonsDatei):
    """Konsumquoten je Dezil und Satzgruppe samt MWST-Sätzen (FR-005, A-006).

    Die Datei trägt neben den 30 Pflichtzeilen die drei MWST-Sätze und die
    Satzgruppen-Skalierungsfaktoren. Die Faktoren sind hier als Datendatei-Feld
    vorbereitet; angewendet werden sie in der Kalibrierung (#1.8), nicht in der
    Engine dieses Tickets. Die Summe je Dezil muss nicht steigend sein: flache
    HBS-Werte sind zulässig (NFR-010); nur ein Anstieg ist ein Datenfehler.
    """

    mwst_satz_normal: Prozent
    mwst_satz_reduktion: Prozent
    mwst_satz_sonder: Prozent
    skalierungsfaktor_normal: Skalierungsfaktor
    skalierungsfaktor_reduktion: Skalierungsfaktor
    skalierungsfaktor_sonder: Skalierungsfaktor
    zeilen: tuple[Konsumquote, ...] = Field(max_length=30)

    @model_validator(mode="after")
    def _vollstaendig(self) -> KonsumquotenDatei:
        paare = [(zeile.dezil, zeile.satzgruppe) for zeile in self.zeilen]
        if len(set(paare)) != len(paare):
            raise ValueError("Dezil/Satzgruppe kommt mehrfach vor")
        erwartet = {(dezil, satzgruppe) for dezil in range(1, 11) for satzgruppe in SATZGRUPPEN}
        if set(paare) != erwartet:
            raise ValueError("jedes Dezil braucht Normal-, Reduktions- und Sondersatz")
        summen = [
            sum(zeile.quote for zeile in self.zeilen if zeile.dezil == dezil)
            for dezil in range(1, 11)
        ]
        for dezil in range(1, 10):
            if summen[dezil - 1] < summen[dezil]:
                raise ValueError(
                    f"Konsumquote Dezil {dezil} ({summen[dezil - 1]}) darf nicht "
                    f"unter Dezil {dezil + 1} ({summen[dezil]}) liegen"
                )
        return self


class VerrechnungssteuerDatei(KantonsDatei):
    """Verrechnungssteuersatz als Parameter (FR-006, Q15)."""

    satz: Prozent

    @property
    def satz_anteil(self) -> float:
        """Satz als Bruchteil für die Engine (eine Umrechnungsstelle)."""

        return self.satz / 100.0


class Beitrag(Streng):
    """Ein Sozialversicherungsbeitrag mit Arbeitnehmer- und Arbeitgeberanteil.

    ``obergrenze`` ist die obere Bemessungsgrenze; ``null`` heisst ausdrücklich
    "keine Grenze" (FR-004(b)). ``mindestlohn`` ist die untere Grenze, ab der
    der Beitrag beginnt (UVG/KTG, A-003/A-004). Beide Felder sind Pflicht: eine
    Bemessungsgrenze bekommt keinen stillen Default (FR-025, FR-029).
    """

    id: BeitragId
    bezeichnung: str = Field(min_length=1)
    satz_an: Prozent
    satz_ag: Prozent
    obergrenze: Obergrenze | None = Field(description="Obere Bemessungsgrenze in CHF; null = keine")
    mindestlohn: float = Field(ge=0, allow_inf_nan=False)


class Erwerbsregel(Streng):
    """Beitragsregeln je Erwerbsstatus (FR-004(c), A-002, A-013).

    ``ahv``: ``geteilt`` = Arbeitnehmer und Arbeitgeber je eigener Satz;
    ``voll`` = der ganze Satz ist eigener Beitrag (Selbstständige, kein
    Arbeitgeberanteil); ``keine`` = kein Beitrag auf Erwerbseinkommen.
    """

    status: ErwerbsstatusName
    ahv: AhvRegel
    alv: bool
    uvg: bool
    ktg: bool


class SozialabgabenDatei(KantonsDatei):
    """Beitragssätze, Bemessungsgrenzen und Erwerbsstatus-Regeln (FR-004)."""

    beitraege: tuple[Beitrag, ...] = Field(min_length=1)
    regeln: tuple[Erwerbsregel, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _vollstaendig(self) -> SozialabgabenDatei:
        ids = [beitrag.id for beitrag in self.beitraege]
        if set(ids) != {"ahv_iv_eo", "alv", "uvg", "ktg"} or len(ids) != 4:
            raise ValueError("Beiträge müssen AHV/IV/EO, ALV, UVG und KTG je einmal nennen")
        status = [regel.status for regel in self.regeln]
        if set(status) != {"angestellt", "selbststaendig", "nichterwerbstaetig"}:
            raise ValueError("Regeln müssen alle drei Erwerbsstatus je einmal nennen")
        if len(status) != len(set(status)):
            raise ValueError("Erwerbsstatus kommt mehrfach vor")
        return self


class VermoegenstarifDatei(KantonsDatei):
    """Einfacher Vermögenstarif; Stufen-Semantik wie beim Einkommen (FR-002(e))."""

    stufen: tuple[Tarifstufe, ...] = Field(min_length=1)


class Vermoegensklasse(Streng):
    """Eine Vermögensklasse der Verteilungsstatistik (FR-002(e), Q9)."""

    klasse: int = Field(ge=1)
    anteil: float = Field(gt=0, le=1, allow_inf_nan=False)
    mittel_chf: float = Field(ge=0, allow_inf_nan=False)


class VermoegensverteilungDatei(KantonsDatei):
    """Vermögensverteilung als Verteilungs-Interim; unsicherste Säule (Q9)."""

    zeilen: tuple[Vermoegensklasse, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _vollstaendig(self) -> VermoegensverteilungDatei:
        klassen = sorted(zeile.klasse for zeile in self.zeilen)
        if klassen != list(range(1, len(klassen) + 1)):
            raise ValueError("Vermögensklassen müssen lückenlos ab 1 nummeriert sein")
        summe_eins(tuple(zeile.anteil for zeile in self.zeilen), "anteile")
        return self


class Anker(Streng):
    """Ein Kalibrierungsanker mit eigener Quelle und Proxy-Kennzeichnung (FR-016).

    ``belegt`` trägt einen Wert und die Modellfelder, gegen die verglichen wird;
    ``luecke`` nennt eine fehlende offizielle Vergleichsgrösse (FR-016(g));
    ``kommend`` ist ein noch nicht umgesetzter Posten (JP, Bundesaggregate).
    ``modell`` ist eine mit ``+`` verbundene Liste von Schlüsseln aus
    ``Totale.je_abgabeart()``; die Prüfung gegen die Engine macht
    :mod:`steuerschweiz.kalibrierung.anker`.
    """

    id: str = Field(min_length=1)
    kategorie: AnkerKategorie
    ebene: AnkerEbene
    abgabeart: str = Field(min_length=1)
    modell: str | None = None
    wert_chf: Betrag | None = None
    toleranz: float = Field(gt=0, allow_inf_nan=False)
    quelle: str = Field(min_length=1)
    jahr: Jahr
    proxy_jahr: Jahr | None = None
    stand: date
    status: AnkerStatus
    bemerkung: str = ""

    @field_validator("toleranz")
    @classmethod
    def _toleranz_nfr012(cls, wert: float) -> float:
        if wert > 0.05:
            raise ValueError("Toleranz darf höchstens 0.05 (5 %) betragen (NFR-012)")
        return wert

    @field_validator("modell", "wert_chf", "proxy_jahr", mode="before")
    @classmethod
    def _leer_als_none(cls, wert: object) -> object:
        """Leere CSV-Felder sind ``None``, kein Ersatzwert (FR-029)."""

        return None if wert in ("", None) else wert

    @model_validator(mode="after")
    def _status(self) -> Anker:
        if self.status == "belegt":
            if self.wert_chf is None or self.wert_chf <= 0:
                raise ValueError("belegt: wert_chf muss grösser als null sein")
            if not self.modell:
                raise ValueError("belegt: modell fehlt")
        else:
            if self.wert_chf is not None:
                raise ValueError(f"{self.status}: wert_chf muss leer bleiben")
            if not self.bemerkung:
                raise ValueError(f"{self.status}: bemerkung fehlt")
        return self


class AnkerDatei(KantonsDatei):
    """Anker-Tafel eines Kantons und Referenzjahrs (FR-016, FR-027)."""

    zeilen: tuple[Anker, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _vollstaendig(self) -> AnkerDatei:
        ids = [anker.id for anker in self.zeilen]
        if len(set(ids)) != len(ids):
            raise ValueError("Anker-ID kommt mehrfach vor")
        for anker in self.zeilen:
            if anker.proxy_jahr is None:
                if anker.jahr != self.referenzjahr:
                    raise ValueError(
                        f"{anker.id}: jahr {anker.jahr} ist nicht das Referenzjahr "
                        f"{self.referenzjahr}; proxy_jahr setzen"
                    )
            else:
                if anker.proxy_jahr != anker.jahr:
                    raise ValueError(f"{anker.id}: proxy_jahr muss dem jahr entsprechen")
                if anker.jahr == self.referenzjahr:
                    raise ValueError(
                        f"{anker.id}: proxy_jahr ist nur für ein abweichendes jahr zulässig"
                    )
        return self


class JpZeile(Streng):
    """Ein JP-Posten je Ebene und Abgabeart (FR-033, A-017).

    ``betrag_chf`` ist der kalibrierte Jahreswert der Baseline. Die Skalierung
    mit dem Steuerfuss geschieht in der Aggregation; die Datei nennt nur die
    Basis. Kantonszeilen tragen keine ``bfs_id``, Gemeindeszeilen genau eine.
    """

    ebene: JpEbene
    abgabeart: JpAbgabeart
    bfs_id: int | None = None
    betrag_chf: float = Field(ge=0, allow_inf_nan=False)
    quelle: str = Field(min_length=1)
    jahr: Jahr
    proxy_jahr: Jahr | None = None

    @field_validator("bfs_id", "proxy_jahr", mode="before")
    @classmethod
    def _leer_als_none(cls, wert: object) -> object:
        """Leere CSV-Felder sind ``None``, kein Ersatzwert (FR-029)."""

        return None if wert in ("", None) else wert

    @model_validator(mode="after")
    def _ebene_und_jahr(self) -> JpZeile:
        if self.ebene == "kanton" and self.bfs_id is not None:
            raise ValueError("kanton: bfs_id muss leer bleiben")
        if self.ebene == "gemeinde" and self.bfs_id is None:
            raise ValueError("gemeinde: bfs_id fehlt")
        if self.proxy_jahr is not None and self.proxy_jahr != self.jahr:
            raise ValueError("proxy_jahr muss dem jahr entsprechen")
        return self


class JpAufkommenDatei(KantonsDatei):
    """JP-Aggregatblock je Ebene und Abgabeart (FR-033, A-017).

    Die Datei nennt den kalibrierten Jahreswert je Kantons- und Gemeindeebene.
    Die Gemeindewerte tragen die BFS-Nummer; der Lader prüft sie gegen die
    erwartete Gemeindemenge (FR-029).
    """

    zeilen: tuple[JpZeile, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _vollstaendig(self) -> JpAufkommenDatei:
        schluessel = [(zeile.ebene, zeile.abgabeart, zeile.bfs_id) for zeile in self.zeilen]
        if len(set(schluessel)) != len(schluessel):
            raise ValueError("Ebene/Abgabeart/Gemeinde kommt mehrfach vor")
        kanton = [zeile for zeile in self.zeilen if zeile.ebene == "kanton"]
        if len(kanton) != 2 or {zeile.abgabeart for zeile in kanton} != {"gewinn", "kapital"}:
            raise ValueError("Kanton braucht Gewinn- und Kapitalsteuer je einmal")
        gemeinden: dict[int, set[str]] = {}
        for zeile in self.zeilen:
            if zeile.ebene != "gemeinde":
                continue
            if zeile.bfs_id is None:  # vom Schema ausgeschlossen; defensiv für Typen
                continue
            gemeinden.setdefault(zeile.bfs_id, set()).add(zeile.abgabeart)
        for bfs_id, arten in gemeinden.items():
            if arten != {"gewinn", "kapital"}:
                raise ValueError(f"Gemeinde {bfs_id}: Gewinn- und Kapitalsteuer fehlen")
        for zeile in self.zeilen:
            if zeile.proxy_jahr is None:
                if zeile.jahr != self.referenzjahr:
                    raise ValueError(
                        f"{zeile.ebene}/{zeile.abgabeart}: jahr {zeile.jahr} ist nicht das "
                        f"Referenzjahr {self.referenzjahr}; proxy_jahr setzen"
                    )
            elif zeile.jahr == self.referenzjahr:
                raise ValueError(
                    f"{zeile.ebene}/{zeile.abgabeart}: proxy_jahr bei Referenzjahr unzulässig"
                )
        return self


class BundesaggregatZeile(Streng):
    """Ein Bundesaggregat als kalibrierter Jahreswert (FR-034).

    Die Aggregate werden nicht pro Person verteilt und nicht hochgerechnet;
    ``betrag_chf`` ist der Jahreswert des Bundes.
    """

    abgabeart: Bundesabgabeart
    betrag_chf: float = Field(gt=0, allow_inf_nan=False)
    quelle: str = Field(min_length=1)
    jahr: Jahr
    proxy_jahr: Jahr | None = None

    @field_validator("proxy_jahr", mode="before")
    @classmethod
    def _leer_als_none(cls, wert: object) -> object:
        return None if wert in ("", None) else wert


class BundesaggregateDatei(KantonsDatei):
    """Mineralölsteuer inkl. LSVA, Zölle und übrige Bundesabgaben (FR-034)."""

    zeilen: tuple[BundesaggregatZeile, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _vollstaendig(self) -> BundesaggregateDatei:
        arten = [zeile.abgabeart for zeile in self.zeilen]
        if len(set(arten)) != len(arten):
            raise ValueError("Bundesabgabe kommt mehrfach vor")
        if set(arten) != set(BUNDESABGABEARTEN) or len(arten) != 3:
            raise ValueError(
                "Bundesaggregate müssen Mineralölsteuer inkl. LSVA, Zölle und "
                "übrige Bundesabgaben je einmal nennen"
            )
        for zeile in self.zeilen:
            if zeile.proxy_jahr is None:
                if zeile.jahr != self.referenzjahr:
                    raise ValueError(
                        f"{zeile.abgabeart}: jahr {zeile.jahr} ist nicht das Referenzjahr "
                        f"{self.referenzjahr}; proxy_jahr setzen"
                    )
            else:
                if zeile.proxy_jahr != zeile.jahr:
                    raise ValueError(f"{zeile.abgabeart}: proxy_jahr muss dem jahr entsprechen")
                if zeile.jahr == self.referenzjahr:
                    raise ValueError(
                        f"{zeile.abgabeart}: proxy_jahr ist nur für ein abweichendes jahr zulässig"
                    )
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
    sozialabgaben: SozialabgabenDatei
    vermoegenstarif: VermoegenstarifDatei
    vermoegensverteilung: VermoegensverteilungDatei
    verteilung_uebrige_einkuenfte: VerteilungUebrigeEinkuenfteDatei
    verrechnungssteuer: VerrechnungssteuerDatei
    jp_aufkommen: JpAufkommenDatei
    bundesaggregate: BundesaggregateDatei
    quellen: tuple[Quellenangabe, ...]

    @property
    def bundestarife(self) -> tuple[Tarif, ...]:
        """Bundestarife aus der Tarifdatei, ohne zweite Quelle (FR-002(c))."""

        return self.tarife.bundestarife


HebelId = Literal[
    "einkommensverteilung",
    "konsumquote_normal",
    "konsumquote_reduktion",
    "konsumquote_sonder",
]

KALIBRIERUNGSHEBEL: tuple[HebelId, ...] = (
    "einkommensverteilung",
    "konsumquote_normal",
    "konsumquote_reduktion",
    "konsumquote_sonder",
)
"""Das nutzerfreigegebene Faktor-Set (OD-04-Entscheid 2026-11-29, A-024).

Nur Modell-Inputs, nie ein Anker-Multiplikator; 1-%-Schritte sind multiplikativ.
"""


class Hebel(Streng):
    """Ein Kalibrierungshebel mit Quelle und Anker-Bezug (FR-016(f)).

    ``anker`` sind die Zielanker der Iteration; ``mitbewegte_anker`` sind
    Anker, die derselbe Hebel ebenfalls verändert, ohne Ziel zu sein (die
    Struktur-Offset-Anker). ``start`` und ``wert`` sind die Grenzen der
    Iteration, damit ein Lauf ohne Kalibrierung auf ``start`` beginnt.
    """

    id: HebelId
    quelle: str = Field(min_length=1)
    anker: tuple[str, ...] = Field(min_length=1)
    mitbewegte_anker: tuple[str, ...] = ()
    start: Skalierungsfaktor
    wert: Skalierungsfaktor
    schritte: int = Field(ge=0)
    bemerkung: str = ""


class Protokollzeile(Streng):
    """Eine ausgewertete Faktorstufe der Iteration (FR-016(f)).

    ``abweichungen`` nennt je Anker die relative Abweichung als Anteil
    (0.05 = 5 %). Die erste Zeile je Hebel ist der Startwert.
    """

    schritt: int = Field(ge=0)
    hebel: HebelId
    faktor: Skalierungsfaktor
    abweichungen: dict[str, float]


class Ankerbefund(Streng):
    """Endzustand eines Ankers mit Begründung (FR-016(g), NFR-012).

    ``abweichung`` ist bei Lücken und kommenden Posten ``None``; der Befund
    hält die Lücke bzw. den Struktur-Offset im Klartext fest.
    """

    anker: str = Field(min_length=1)
    abweichung: float | None = None
    bemerkung: str = ""


class Kalibrierung(KantonsDatei):
    """Kalibrierungsfaktoren und Iterationsprotokoll eines Kantons (FR-016)."""

    verfahren: str = Field(min_length=1)
    dauer_sekunden: float = Field(ge=0)
    hebel: tuple[Hebel, ...]
    protokoll: tuple[Protokollzeile, ...]
    befund: tuple[Ankerbefund, ...]

    @model_validator(mode="after")
    def _faktorenset(self) -> Kalibrierung:
        ids = [hebel.id for hebel in self.hebel]
        if len(ids) != len(set(ids)):
            raise ValueError("Hebel-ID kommt mehrfach vor")
        if set(ids) != set(KALIBRIERUNGSHEBEL):
            fehlend = sorted(set(KALIBRIERUNGSHEBEL) - set(ids))
            unbekannt = sorted(set(ids) - set(KALIBRIERUNGSHEBEL))
            raise ValueError(
                f"Hebel-Set unvollständig: fehlend {fehlend}, unbekannt {unbekannt} "
                "(OD-04/A-024: nur Modell-Inputs)"
            )
        return self

    def faktor(self, hebel: HebelId) -> float:
        """Endwert eines Hebels; jeder Hebel kommt genau einmal vor."""

        return next(eintrag.wert for eintrag in self.hebel if eintrag.id == hebel)

    def faktoren(self) -> dict[str, float]:
        """Alle Endwerte als Zuordnung für die Datenanwendung."""

        return {eintrag.id: eintrag.wert for eintrag in self.hebel}
