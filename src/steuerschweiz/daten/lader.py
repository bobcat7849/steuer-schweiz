"""Lädt und prüft die versionierten Eingabedateien (FR-025–FR-030).

Der Lader sammelt alle Fehler, meldet sie mit Datei und Position und liefert
bei irgendeinem Fehler keinen Datenstand: kein Teilresultat, kein Ersatzwert
(FR-026(a), FR-029).
"""

from __future__ import annotations

import csv
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from .schema import (
    AbzuegeDatei,
    Datenstand,
    GemeindenErwartetDatei,
    KonsumquotenDatei,
    Projektkonfiguration,
    Quellenangabe,
    SteuerfuesseDatei,
    TarifDatei,
    VerteilungDatei,
)


class Dateifehler(BaseModel):
    """Ein Fehler an einer Datei und Position (FR-026)."""

    model_config = ConfigDict(frozen=True)

    datei: str
    position: str
    meldung: str

    def __str__(self) -> str:
        return f"{self.datei}:{self.position}: {self.meldung}"


class Datenfehler(Exception):
    """Import abgebrochen; enthält alle gesammelten Dateifehler."""

    def __init__(self, fehler: list[Dateifehler]) -> None:
        self.fehler = tuple(fehler)
        super().__init__("\n".join(str(f) for f in self.fehler))


_MELDUNGEN = {
    "Field required": "Pflichtwert fehlt",
    "Extra inputs are not permitted": "unbekanntes Feld",
    "Input should be a valid integer": "ungültige Zahl",
    "Input should be a valid number": "ungültige Zahl",
    "Input should be a valid string": "ungültiger Text",
}


def _meldung(text: str) -> str:
    """Übersetzt die häufigen pydantic-Meldungen (NFR-008, FR-029)."""

    if text in _MELDUNGEN:
        return _MELDUNGEN[text]
    praefix = "Value error, "
    if text.startswith(praefix):
        return text[len(praefix) :]
    return text


def _position(ort: list[str], praefix: str, zeilen_offset: int | None) -> str:
    """Bildet den pydantic-Fehlerort auf die Position in der Datei ab."""

    if zeilen_offset is not None:
        if len(ort) >= 2 and ort[0] == "zeilen" and ort[1].isdigit():
            # Zeilennummer aus dem CSV: Kopfzeile plus Offset plus Index.
            position = f"Zeile {int(ort[1]) + zeilen_offset + 2}"
            if len(ort) > 2:
                position += "." + ".".join(ort[2:])
            return position
        return ".".join(ort) or "<datei>"
    ort_text = ".".join(ort)
    return f"{praefix}.{ort_text}" if praefix and ort_text else praefix or ort_text or "<datei>"


def _fehler_aus(
    datei: str,
    ausnahme: ValidationError,
    *,
    praefix: str = "",
    zeilen_offset: int | None = None,
) -> list[Dateifehler]:
    """Übersetzt einen ValidationError in Dateifehler mit Datei und Position."""

    fehler: list[Dateifehler] = []
    for eintrag in ausnahme.errors(include_url=False):
        ort = [str(teil) for teil in eintrag["loc"]]
        fehler.append(
            Dateifehler(
                datei=datei,
                position=_position(ort, praefix, zeilen_offset),
                meldung=_meldung(eintrag["msg"]),
            )
        )
    return fehler


def _lade_yaml[Modell: BaseModel](
    pfad: Path, modell: type[Modell]
) -> tuple[Modell | None, list[Dateifehler]]:
    datei = pfad.as_posix()
    if not pfad.is_file():
        return None, [Dateifehler(datei=datei, position="<datei>", meldung="Datei fehlt")]
    try:
        inhalt = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    except yaml.YAMLError as ausnahme:
        marke = getattr(ausnahme, "problem_mark", None)
        position = f"Zeile {marke.line + 1}" if marke is not None else "<datei>"
        return None, [
            Dateifehler(datei=datei, position=position, meldung=str(ausnahme).replace("\n", " "))
        ]
    if not isinstance(inhalt, dict):
        return None, [
            Dateifehler(
                datei=datei,
                position="<datei>",
                meldung="oberste Ebene muss ein YAML-Objekt sein",
            )
        ]
    try:
        return modell.model_validate(inhalt), []
    except ValidationError as ausnahme:
        return None, _fehler_aus(datei, ausnahme)


def _csv_kopf(text: str) -> tuple[dict[str, str], list[str], int]:
    """Trennt die ``#``-Metadaten vom CSV-Rumpf; liefert Kopf, Zeilen, Offset."""

    zeilen = text.splitlines()
    kopf: dict[str, str] = {}
    nummer = 0
    while nummer < len(zeilen):
        zeile = zeilen[nummer].strip()
        if not zeile:
            nummer += 1
            continue
        if not zeile.startswith("#"):
            break
        rumpf = zeile[1:].strip()
        if ":" in rumpf:
            schluessel, wert = rumpf.split(":", 1)
            kopf[schluessel.strip().lower()] = wert.strip()
        nummer += 1
    return kopf, zeilen[nummer:], nummer


def _lade_csv[Modell: BaseModel](
    pfad: Path, modell: type[Modell]
) -> tuple[Modell | None, list[Dateifehler]]:
    datei = pfad.as_posix()
    if not pfad.is_file():
        return None, [Dateifehler(datei=datei, position="<datei>", meldung="Datei fehlt")]
    kopf, zeilen, offset = _csv_kopf(pfad.read_text(encoding="utf-8"))
    if not zeilen:
        return None, [Dateifehler(datei=datei, position="Zeile 1", meldung="CSV-Kopfzeile fehlt")]

    gelesen: list[dict[str, object]] = []
    leser = csv.DictReader(zeilen)
    for zeile in leser:
        if not any(wert not in (None, "") for wert in zeile.values()):
            continue
        gelesen.append(dict(zeile))

    try:
        return modell.model_validate({**kopf, "zeilen": gelesen}), []
    except ValidationError as ausnahme:
        return None, _fehler_aus(datei, ausnahme, zeilen_offset=offset)


def _pruefe_kopf(
    datei: str,
    inhalt: (
        TarifDatei
        | SteuerfuesseDatei
        | AbzuegeDatei
        | VerteilungDatei
        | KonsumquotenDatei
        | GemeindenErwartetDatei
    ),
    kanton: str,
    referenzjahr: int,
) -> list[Dateifehler]:
    fehler: list[Dateifehler] = []
    if inhalt.kanton != kanton:
        fehler.append(
            Dateifehler(
                datei=datei,
                position="kanton",
                meldung=f"Datei nennt Kanton {inhalt.kanton}, erwartet {kanton}",
            )
        )
    if inhalt.referenzjahr != referenzjahr:
        fehler.append(
            Dateifehler(
                datei=datei,
                position="referenzjahr",
                meldung=(
                    f"Datei nennt Referenzjahr {inhalt.referenzjahr}, erwartet {referenzjahr}"
                ),
            )
        )
    return fehler


def _pruefe_gemeinden(
    datei: str,
    steuerfuesse: SteuerfuesseDatei,
    erwartet: GemeindenErwartetDatei,
) -> list[Dateifehler]:
    """Vergleicht die importierten Gemeinden mit der erwarteten Menge.

    Eine fehlende Gemeinde bricht mit ihrem Namen ab (FR-029, E-004); eine
    Gemeinde ausserhalb des erwarteten Registers ist ebenso ein Datenfehler
    (C-001).
    """

    fehler: list[Dateifehler] = []
    vorhanden = {gemeinde.bfs_id: gemeinde.name for gemeinde in steuerfuesse.gemeinden}
    soll = {gemeinde.bfs_id: gemeinde.name for gemeinde in erwartet.zeilen}
    for bfs_id, name in soll.items():
        if bfs_id not in vorhanden:
            fehler.append(
                Dateifehler(
                    datei=datei,
                    position="gemeinden",
                    meldung=f"Gemeinde fehlt: {name} (BFS {bfs_id})",
                )
            )
    for bfs_id, name in vorhanden.items():
        if bfs_id not in soll:
            fehler.append(
                Dateifehler(
                    datei=datei,
                    position="gemeinden",
                    meldung=f"unerwartete Gemeinde: {name} (BFS {bfs_id})",
                )
            )
    return fehler


def lade_projekt(pfad: Path | str = Path("data/projekt.yaml")) -> Projektkonfiguration:
    """Liest die Projektkonfiguration (Kanton, Referenzjahr)."""

    pfad = Path(pfad)
    konfiguration, fehler = _lade_yaml(pfad, Projektkonfiguration)
    if fehler:
        raise Datenfehler(fehler)
    assert konfiguration is not None
    return konfiguration


def lade_daten(
    kanton: str,
    referenzjahr: int,
    basis: Path | str = Path("data"),
) -> Datenstand:
    """Lädt alle Datendateien eines Kantons und Referenzjahrs (FR-025–FR-030)."""

    ordner = Path(basis) / kanton.lower() / str(referenzjahr)
    fehler: list[Dateifehler] = []

    tarife, dateifehler = _lade_yaml(ordner / "tarife.yaml", TarifDatei)
    fehler.extend(dateifehler)
    steuerfuesse, dateifehler = _lade_yaml(ordner / "steuerfuesse.yaml", SteuerfuesseDatei)
    fehler.extend(dateifehler)
    abzuege, dateifehler = _lade_yaml(ordner / "abzuege.yaml", AbzuegeDatei)
    fehler.extend(dateifehler)
    verteilung, dateifehler = _lade_csv(ordner / "verteilung_einkommen.csv", VerteilungDatei)
    fehler.extend(dateifehler)
    konsumquoten, dateifehler = _lade_csv(ordner / "konsumquoten.csv", KonsumquotenDatei)
    fehler.extend(dateifehler)
    erwartete_gemeinden, dateifehler = _lade_csv(
        ordner / "gemeinden_erwartet.csv", GemeindenErwartetDatei
    )
    fehler.extend(dateifehler)

    if steuerfuesse is not None and erwartete_gemeinden is not None:
        fehler.extend(
            _pruefe_gemeinden(
                (ordner / "steuerfuesse.yaml").as_posix(), steuerfuesse, erwartete_gemeinden
            )
        )

    quellen: list[Quellenangabe] = []
    for dateiname, inhalt in (
        ("tarife.yaml", tarife),
        ("steuerfuesse.yaml", steuerfuesse),
        ("abzuege.yaml", abzuege),
        ("verteilung_einkommen.csv", verteilung),
        ("konsumquoten.csv", konsumquoten),
        ("gemeinden_erwartet.csv", erwartete_gemeinden),
    ):
        if inhalt is None:
            continue
        datei = (ordner / dateiname).as_posix()
        fehler.extend(_pruefe_kopf(datei, inhalt, kanton, referenzjahr))
        quellen.append(
            Quellenangabe(
                datei=dateiname,
                quelle=inhalt.quelle,
                referenzjahr=inhalt.referenzjahr,
                stand=inhalt.stand,
                status=inhalt.status,
            )
        )

    if fehler:
        raise Datenfehler(fehler)
    assert tarife is not None
    assert steuerfuesse is not None
    assert abzuege is not None
    assert verteilung is not None
    assert konsumquoten is not None

    return Datenstand(
        kanton=kanton,
        referenzjahr=referenzjahr,
        tarife=tarife,
        steuerfuesse=steuerfuesse,
        abzuege=abzuege,
        verteilung=verteilung,
        konsumquoten=konsumquoten,
        quellen=tuple(quellen),
    )
