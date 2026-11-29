"""Lädt und prüft die versionierten Eingabedateien (FR-025–FR-030).

Der Lader sammelt alle Fehler, meldet sie mit Datei und Position und liefert
bei irgendeinem Fehler keinen Datenstand: kein Teilresultat, kein Ersatzwert
(FR-026(a), FR-029).

``lade_yaml``, ``lade_csv`` und ``pruefe_kopf`` sind die gemeinsamen Helfer für
jede Datendatei: der Generator lädt seine Dateien mit denselben Meldungen und
Positionen und ohne eigene Kopie der Maschinerie.
"""

from __future__ import annotations

import csv
from collections.abc import Mapping
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from .schema import (
    AbzuegeDatei,
    AnkerDatei,
    BundesaggregateDatei,
    Datenstand,
    GemeindenErwartetDatei,
    JpAufkommenDatei,
    Kalibrierung,
    KantonsDatei,
    KonsumquotenDatei,
    Projektkonfiguration,
    Quellenangabe,
    SozialabgabenDatei,
    SteuerfuesseDatei,
    SzenarioDatei,
    SzenarioVorgabe,
    TarifDatei,
    VermoegenstarifDatei,
    VermoegensverteilungDatei,
    VerrechnungssteuerDatei,
    VerteilungDatei,
    VerteilungUebrigeEinkuenfteDatei,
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


def lade_yaml[Modell: BaseModel](
    pfad: Path, modell: type[Modell], *, pflicht: bool = True
) -> tuple[Modell | None, list[Dateifehler]]:
    """Liest eine YAML-Datei; ``pflicht=False`` erlaubt ihre Abwesenheit."""

    datei = pfad.as_posix()
    if not pfad.is_file():
        if pflicht:
            return None, [Dateifehler(datei=datei, position="<datei>", meldung="Datei fehlt")]
        return None, []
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


def lade_csv[Modell: BaseModel](
    pfad: Path, modell: type[Modell], *, pflicht: bool = True
) -> tuple[Modell | None, list[Dateifehler]]:
    """Liest eine CSV mit ``#``-Metadaten; ``pflicht=False`` erlaubt Abwesenheit."""

    datei = pfad.as_posix()
    if not pfad.is_file():
        if pflicht:
            return None, [Dateifehler(datei=datei, position="<datei>", meldung="Datei fehlt")]
        return None, []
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


def pruefe_kopf(
    datei: str, inhalt: KantonsDatei, kanton: str, referenzjahr: int
) -> list[Dateifehler]:
    """Prüft Kanton und Referenzjahr einer Datendatei (FR-026, C-005)."""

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


def _erwartet[Modell](inhalt: Modell | None, dateiname: str) -> Modell:
    """Verlangt einen geladenen Inhalt; ohne ihn bricht der Lauf ab (FR-029).

    Ersetzt das frühere ``assert``: eine fehlende Datei ist ein Datenfehler mit
    Datei und Position, kein Programmierfehler.
    """

    if inhalt is None:
        raise Datenfehler([Dateifehler(datei=dateiname, position="<datei>", meldung="Datei fehlt")])
    return inhalt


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


def _pruefe_jp_gemeinden(
    datei: str,
    jp: JpAufkommenDatei,
    erwartet: GemeindenErwartetDatei,
) -> list[Dateifehler]:
    """Vergleicht die JP-Gemeinden mit der erwarteten Menge (FR-029, E-004).

    Jede erwartete Gemeinde braucht eine Gewinn- und eine Kapitalzeile; eine
    Gemeinde ausserhalb des Registers ist ein Datenfehler (C-001).
    """

    fehler: list[Dateifehler] = []
    vorhanden: set[int] = set()
    for zeile in jp.zeilen:
        if zeile.ebene != "gemeinde":
            continue
        if zeile.bfs_id is None:  # vom Schema ausgeschlossen; defensiv für Typen
            continue
        vorhanden.add(zeile.bfs_id)
    soll = {gemeinde.bfs_id: gemeinde.name for gemeinde in erwartet.zeilen}
    for bfs_id, name in soll.items():
        if bfs_id not in vorhanden:
            fehler.append(
                Dateifehler(
                    datei=datei,
                    position="zeilen",
                    meldung=f"JP-Gemeinde fehlt: {name} (BFS {bfs_id})",
                )
            )
    for bfs_id in vorhanden:
        if bfs_id not in soll:
            fehler.append(
                Dateifehler(
                    datei=datei,
                    position="zeilen",
                    meldung=f"unerwartete JP-Gemeinde: BFS {bfs_id}",
                )
            )
    return fehler


def lade_projekt(pfad: Path | str = Path("data/projekt.yaml")) -> Projektkonfiguration:
    """Liest die Projektkonfiguration (Kanton, Referenzjahr)."""

    pfad = Path(pfad)
    konfiguration, fehler = lade_yaml(pfad, Projektkonfiguration)
    if fehler:
        raise Datenfehler(fehler)
    return _erwartet(konfiguration, pfad.as_posix())


def lade_anker(
    kanton: str,
    referenzjahr: int,
    basis: Path | str = Path("data"),
) -> AnkerDatei:
    """Lädt die Anker-Tafel eines Kantons und Referenzjahrs (FR-016, FR-027)."""

    pfad = Path(basis) / kanton.lower() / str(referenzjahr) / "anker.csv"
    anker, fehler = lade_csv(pfad, AnkerDatei)
    if anker is not None:
        fehler.extend(pruefe_kopf(pfad.as_posix(), anker, kanton, referenzjahr))
    if fehler:
        raise Datenfehler(fehler)
    return _erwartet(anker, pfad.as_posix())


def kalibrierung_pfad(kanton: str, referenzjahr: int, basis: Path | str = Path("data")) -> Path:
    """Ablage der Kalibrierungsfaktoren eines Kantons und Referenzjahrs."""

    return Path(basis) / kanton.lower() / str(referenzjahr) / "kalibrierung.yaml"


def lade_kalibrierung(
    kanton: str,
    referenzjahr: int,
    basis: Path | str = Path("data"),
    *,
    pflicht: bool = False,
) -> Kalibrierung | None:
    """Liest die Kalibrierungsfaktoren; ``None`` heisst "nicht kalibriert".

    Die Datei ist optional: fehlt sie, rechnet der Lauf mit den Startwerten des
    Faktoren-Sets (FR-029: kein Ersatzwert, aber eine zulässige Abwesenheit).
    """

    pfad = kalibrierung_pfad(kanton, referenzjahr, basis)
    kalibrierung, fehler = lade_yaml(pfad, Kalibrierung, pflicht=pflicht)
    if kalibrierung is not None:
        fehler.extend(pruefe_kopf(pfad.as_posix(), kalibrierung, kanton, referenzjahr))
    if fehler:
        raise Datenfehler(fehler)
    return kalibrierung


def schreibe_kalibrierung(pfad: Path, kalibrierung: Kalibrierung) -> None:
    """Schreibt die Faktoren deterministisch als YAML (Erzeugnis der Kalibrierung)."""

    pfad.parent.mkdir(parents=True, exist_ok=True)
    inhalt = kalibrierung.model_dump(mode="json")
    text = yaml.safe_dump(inhalt, sort_keys=False, allow_unicode=True)
    pfad.write_text(text, encoding="utf-8")


def szenario_pfad(
    kanton: str,
    referenzjahr: int,
    name: str,
    basis: Path | str = Path("data"),
    *,
    szenarien: Path | str | None = None,
) -> Path:
    """Ablage eines Szenario-Artefakts (FR-021, NFR-004)."""

    ordner = (
        Path(szenarien)
        if szenarien is not None
        else Path(basis) / kanton.lower() / str(referenzjahr) / "szenarien"
    )
    return ordner / f"{name}.yaml"


def lade_szenario_vorgabe(pfad: Path | str) -> SzenarioVorgabe:
    """Liest die Änderungsvorlage eines Szenarios (nur FR-019-Felder)."""

    pfad = Path(pfad)
    vorgabe, fehler = lade_yaml(pfad, SzenarioVorgabe)
    if fehler:
        raise Datenfehler(fehler)
    return _erwartet(vorgabe, pfad.as_posix())


def lade_szenario(
    kanton: str,
    referenzjahr: int,
    name: str,
    basis: Path | str = Path("data"),
    *,
    szenarien: Path | str | None = None,
) -> SzenarioDatei:
    """Lädt ein gespeichertes Szenario-Artefakt und prüft sein Kopf-Feld."""

    pfad = szenario_pfad(kanton, referenzjahr, name, basis, szenarien=szenarien)
    szenario, fehler = lade_yaml(pfad, SzenarioDatei)
    if szenario is not None:
        if szenario.name != name:
            fehler.append(
                Dateifehler(
                    datei=pfad.as_posix(),
                    position="name",
                    meldung=f"Datei nennt Szenario {szenario.name}, erwartet {name}",
                )
            )
        if szenario.kanton != kanton:
            fehler.append(
                Dateifehler(
                    datei=pfad.as_posix(),
                    position="kanton",
                    meldung=f"Datei nennt Kanton {szenario.kanton}, erwartet {kanton}",
                )
            )
        if szenario.referenzjahr != referenzjahr:
            fehler.append(
                Dateifehler(
                    datei=pfad.as_posix(),
                    position="referenzjahr",
                    meldung=(
                        f"Datei nennt Referenzjahr {szenario.referenzjahr}, erwartet {referenzjahr}"
                    ),
                )
            )
    if fehler:
        raise Datenfehler(fehler)
    return _erwartet(szenario, pfad.as_posix())


SZENARIO_FELDER: tuple[str, ...] = (
    "name",
    "kanton",
    "referenzjahr",
    "beschreibung",
    "erstellt_am",
    "version",
    "parameter_hash",
    "datenstand_hash",
    "seed",
    "anzahl_haushalte",
    "kalibrierung",
    "tarife",
    "kantonssteuerfuss",
    "gemeindesteuerfuesse",
)
"""Feldreihenfolge des Szenario-Artefakts; eine Quelle für Schreiben und Test."""


def _ordne_szenario(inhalt: Mapping[str, object]) -> dict[str, object]:
    """Ordnet die Artefaktfelder und bricht bei fehlenden oder fremden Feldern ab."""

    fehlend = [feld for feld in SZENARIO_FELDER if feld not in inhalt]
    unbekannt = sorted(set(inhalt) - set(SZENARIO_FELDER))
    if fehlend or unbekannt:
        raise ValueError(
            f"Szenario-Datei: fehlende Felder {fehlend}, unbekannte Felder {unbekannt}"
        )
    return {feld: inhalt[feld] for feld in SZENARIO_FELDER}


def schreibe_szenario(pfad: Path | str, szenario: SzenarioDatei) -> None:
    """Schreibt ein Szenario-Artefakt deterministisch als YAML (FR-021).

    Die Metadaten stehen zuerst, die Änderungen danach; das ist lesbarer und
    macht den Datenstand im Kopf der Datei sichtbar (NFR-004). Fehlt ein Feld
    der festen Reihenfolge oder kommt ein fremdes Feld hinzu, bricht das
    Schreiben ab (kein stilles Weglassen).
    """

    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    geordnet = _ordne_szenario(szenario.model_dump(mode="json"))
    text = yaml.safe_dump(geordnet, sort_keys=False, allow_unicode=True)
    pfad.write_text(text, encoding="utf-8")


def lade_daten(
    kanton: str,
    referenzjahr: int,
    basis: Path | str = Path("data"),
) -> Datenstand:
    """Lädt alle Datendateien eines Kantons und Referenzjahrs (FR-025–FR-030)."""

    ordner = Path(basis) / kanton.lower() / str(referenzjahr)
    fehler: list[Dateifehler] = []

    tarife, dateifehler = lade_yaml(ordner / "tarife.yaml", TarifDatei)
    fehler.extend(dateifehler)
    steuerfuesse, dateifehler = lade_yaml(ordner / "steuerfuesse.yaml", SteuerfuesseDatei)
    fehler.extend(dateifehler)
    abzuege, dateifehler = lade_yaml(ordner / "abzuege.yaml", AbzuegeDatei)
    fehler.extend(dateifehler)
    verteilung, dateifehler = lade_csv(ordner / "verteilung_einkommen.csv", VerteilungDatei)
    fehler.extend(dateifehler)
    konsumquoten, dateifehler = lade_csv(ordner / "konsumquoten.csv", KonsumquotenDatei)
    fehler.extend(dateifehler)
    erwartete_gemeinden, dateifehler = lade_csv(
        ordner / "gemeinden_erwartet.csv", GemeindenErwartetDatei
    )
    fehler.extend(dateifehler)
    sozialabgaben, dateifehler = lade_yaml(ordner / "sozialabgaben.yaml", SozialabgabenDatei)
    fehler.extend(dateifehler)
    vermoegenstarif, dateifehler = lade_yaml(ordner / "vermoegenstarif.yaml", VermoegenstarifDatei)
    fehler.extend(dateifehler)
    vermoegensverteilung, dateifehler = lade_csv(
        ordner / "verteilung_vermoegen.csv", VermoegensverteilungDatei
    )
    fehler.extend(dateifehler)
    uebrige_einkuenfte, dateifehler = lade_csv(
        ordner / "verteilung_uebrige_einkuenfte.csv", VerteilungUebrigeEinkuenfteDatei
    )
    fehler.extend(dateifehler)
    verrechnungssteuer, dateifehler = lade_yaml(
        ordner / "verrechnungssteuer.yaml", VerrechnungssteuerDatei
    )
    fehler.extend(dateifehler)
    jp_aufkommen, dateifehler = lade_csv(ordner / "jp_aufkommen.csv", JpAufkommenDatei)
    fehler.extend(dateifehler)
    bundesaggregate, dateifehler = lade_csv(ordner / "bundesaggregate.csv", BundesaggregateDatei)
    fehler.extend(dateifehler)

    if steuerfuesse is not None and erwartete_gemeinden is not None:
        fehler.extend(
            _pruefe_gemeinden(
                (ordner / "steuerfuesse.yaml").as_posix(), steuerfuesse, erwartete_gemeinden
            )
        )
    if jp_aufkommen is not None and erwartete_gemeinden is not None:
        fehler.extend(
            _pruefe_jp_gemeinden(
                (ordner / "jp_aufkommen.csv").as_posix(), jp_aufkommen, erwartete_gemeinden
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
        ("sozialabgaben.yaml", sozialabgaben),
        ("vermoegenstarif.yaml", vermoegenstarif),
        ("verteilung_vermoegen.csv", vermoegensverteilung),
        ("verteilung_uebrige_einkuenfte.csv", uebrige_einkuenfte),
        ("verrechnungssteuer.yaml", verrechnungssteuer),
        ("jp_aufkommen.csv", jp_aufkommen),
        ("bundesaggregate.csv", bundesaggregate),
    ):
        if inhalt is None:
            continue
        datei = (ordner / dateiname).as_posix()
        fehler.extend(pruefe_kopf(datei, inhalt, kanton, referenzjahr))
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

    return Datenstand(
        kanton=kanton,
        referenzjahr=referenzjahr,
        tarife=_erwartet(tarife, "tarife.yaml"),
        steuerfuesse=_erwartet(steuerfuesse, "steuerfuesse.yaml"),
        abzuege=_erwartet(abzuege, "abzuege.yaml"),
        verteilung=_erwartet(verteilung, "verteilung_einkommen.csv"),
        konsumquoten=_erwartet(konsumquoten, "konsumquoten.csv"),
        sozialabgaben=_erwartet(sozialabgaben, "sozialabgaben.yaml"),
        vermoegenstarif=_erwartet(vermoegenstarif, "vermoegenstarif.yaml"),
        vermoegensverteilung=_erwartet(vermoegensverteilung, "verteilung_vermoegen.csv"),
        verteilung_uebrige_einkuenfte=_erwartet(
            uebrige_einkuenfte, "verteilung_uebrige_einkuenfte.csv"
        ),
        verrechnungssteuer=_erwartet(verrechnungssteuer, "verrechnungssteuer.yaml"),
        jp_aufkommen=_erwartet(jp_aufkommen, "jp_aufkommen.csv"),
        bundesaggregate=_erwartet(bundesaggregate, "bundesaggregate.csv"),
        quellen=tuple(quellen),
    )
