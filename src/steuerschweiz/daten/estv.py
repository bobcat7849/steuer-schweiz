"""Umwandlung der ESTV-Grunddaten-Exporte in die versionierten Dateien.

Einleseweg (OD-02, Implementation-Detail): Die Grunddaten des ESTV-
Steuerrechners werden als JSON über die Export-Endpunkte bezogen und hier
offline in die Schemas von :mod:`steuerschweiz.daten.schema` überführt.

Endpunkte (POST, Body ``{"TaxYear": <jahr>, "TaxGroupID": <kanton>}``)::

    .../c3b67379_ESTV/API_exportManyTaxScales       -> Tarife
    .../c3b67379_ESTV/API_exportManySimpleRates     -> Steuerfüsse
    .../c3b67379_ESTV/API_exportManyDeductions      -> Abzüge

Die Rohdaten werden nicht weiterveröffentlicht (C-009); committet werden nur
die kuratierten Dateien unter ``data/``.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .schema import AbzuegeDatei, Abzug, Gemeinde, SteuerfuesseDatei, Steuerfuss, Tarif, TarifDatei

ESTV_QUELLE = "ESTV-Steuerrechner, Grunddaten-Export"


class EstvFehler(Exception):
    """Der ESTV-Export hat eine unerwartete Form."""


def _antwort(export: object) -> list[dict[str, Any]]:
    if not isinstance(export, dict):
        raise EstvFehler("Export ist kein JSON-Objekt")
    antwort = export.get("response")
    if not isinstance(antwort, list) or not antwort:
        raise EstvFehler("Export enthält keine response-Liste")
    for eintrag in antwort:
        if not isinstance(eintrag, dict):
            raise EstvFehler("response enthält einen Eintrag, der kein Objekt ist")
    return antwort


def _location(eintrag: dict[str, Any]) -> dict[str, Any]:
    ort = eintrag.get("Location")
    if not isinstance(ort, dict):
        raise EstvFehler("Eintrag ohne Location")
    return ort


def stufen_aus_zuercher_tabelle(tabelle: object) -> list[dict[str, object]]:
    """Wandelt eine ESTV-``ZUERICH``-Tabelle in ``{ab, satz}``-Stufen.

    In ``ZUERICH``-Tabellen ist ``Amount`` die Breite der Stufe, nicht ihre
    untere Grenze; die Grenzen werden kumuliert. Die letzte Stufe läuft bis
    unendlich, ihre Breite ist ohne Bedeutung.
    """

    if not isinstance(tabelle, list) or not tabelle:
        raise EstvFehler("Tariftabelle fehlt oder ist leer")
    stufen: list[dict[str, object]] = []
    grenze = 0
    for nummer, zeile in enumerate(tabelle, start=1):
        if not isinstance(zeile, dict):
            raise EstvFehler(f"Tarifzeile {nummer} ist kein Objekt")
        if nummer > 1:
            breite = tabelle[nummer - 2].get("Amount")
            if not isinstance(breite, int) or breite < 1:
                raise EstvFehler(f"Tarifzeile {nummer - 1} hat keine gültige Breite")
            grenze += breite
        satz = zeile.get("Percent")
        if not isinstance(satz, int | float):
            raise EstvFehler(f"Tarifzeile {nummer} hat keinen gültigen Satz")
        stufen.append({"ab": grenze, "satz": float(satz)})
    return stufen


def tarife_aus_estv(export: object, kanton: str, referenzjahr: int, stand: date) -> TarifDatei:
    """Liest den Kantonstarif aus ``API_exportManyTaxScales``."""

    eintraege = [
        eintrag
        for eintrag in _antwort(export)
        if _location(eintrag).get("Canton") == kanton
        and eintrag.get("Target") == "KANTON"
        and eintrag.get("TaxType") == "EINKOMMENSSTEUER"
        and eintrag.get("TableType") == "ZUERICH"
    ]
    if not eintraege:
        raise EstvFehler(f"Kein ZUERICH-Kantonstarif für {kanton} im Export")

    tabellen: dict[str, list[Any]] = {}
    for eintrag in eintraege:
        gruppe = eintrag.get("Group")
        if not isinstance(gruppe, str):
            raise EstvFehler("Tarifeintrag ohne Group")
        art = "verheiratetentarif" if "VERHEIRATET" in gruppe else "grundtarif"
        tabelle = eintrag.get("Table")
        tabellen.setdefault(art, []).append(tabelle)

    tarife: list[Tarif] = []
    for art, gefunden in tabellen.items():
        erste = gefunden[0]
        if any(tabelle != erste for tabelle in gefunden[1:]):
            raise EstvFehler(f"Tarif {art} unterscheidet sich zwischen den Gemeinden")
        name = "Grundtarif" if art == "grundtarif" else "Verheiratetentarif"
        tarife.append(
            Tarif.model_validate(
                {"name": name, "tarifart": art, "stufen": stufen_aus_zuercher_tabelle(erste)}
            )
        )
    if len(tarife) != 2:
        raise EstvFehler(f"Erwartet Grund- und Verheiratetentarif, gefunden: {len(tarife)}")

    return TarifDatei(
        quelle=f"{ESTV_QUELLE} API_exportManyTaxScales (Kanton {kanton})",
        referenzjahr=referenzjahr,
        stand=stand,
        kanton=kanton,
        tarife=tuple(tarife),
    )


def steuerfuesse_aus_estv(
    export: object, kanton: str, referenzjahr: int, stand: date
) -> SteuerfuesseDatei:
    """Liest Kantons- und Gemeindesteuerfüsse aus ``API_exportManySimpleRates``."""

    eintraege = [
        eintrag for eintrag in _antwort(export) if _location(eintrag).get("Canton") == kanton
    ]
    if not eintraege:
        raise EstvFehler(f"Keine Steuerfüsse für {kanton} im Export")

    kantonssaetze = {
        (eintrag.get("IncomeRateCanton"), eintrag.get("FortuneRateCanton")) for eintrag in eintraege
    }
    if len(kantonssaetze) != 1:
        raise EstvFehler(f"Kantonssteuerfuss ist nicht einheitlich: {list(kantonssaetze)}")
    einkommen_kanton, vermoegen_kanton = kantonssaetze.pop()
    if not isinstance(einkommen_kanton, int | float) or not isinstance(
        vermoegen_kanton, int | float
    ):
        raise EstvFehler("Kantonssteuerfuss fehlt")

    gesehen: set[int] = set()
    gemeinden: list[Gemeinde] = []
    for eintrag in sorted(
        eintraege,
        key=lambda e: (_location(e).get("BfsID", 0), _location(e).get("BfsName", "")),
    ):
        ort = _location(eintrag)
        bfs_id = ort.get("BfsID")
        name = ort.get("BfsName")
        einkommen = eintrag.get("IncomeRateCity")
        vermoegen = eintrag.get("FortuneRateCity")
        if not isinstance(bfs_id, int) or not isinstance(name, str) or not name:
            raise EstvFehler("Gemeinde ohne BFS-Nummer oder Namen")
        if not isinstance(einkommen, int | float) or not isinstance(vermoegen, int | float):
            raise EstvFehler(f"Gemeinde {name} hat keinen Steuerfuss (FR-029)")
        if bfs_id in gesehen:
            raise EstvFehler(f"BFS-Nummer {bfs_id} kommt mehrfach vor")
        gesehen.add(bfs_id)
        gemeinden.append(
            Gemeinde(
                bfs_id=bfs_id,
                name=name,
                einkommen=float(einkommen),
                vermoegen=float(vermoegen),
            )
        )

    return SteuerfuesseDatei(
        quelle=f"{ESTV_QUELLE} API_exportManySimpleRates (Kanton {kanton})",
        referenzjahr=referenzjahr,
        stand=stand,
        kanton=kanton,
        kantonssteuerfuss=Steuerfuss(
            einkommen=float(einkommen_kanton), vermoegen=float(vermoegen_kanton)
        ),
        gemeinden=tuple(gemeinden),
    )


def _abzuege(tabelle: object) -> tuple[Abzug, ...]:
    if not isinstance(tabelle, list) or not tabelle:
        raise EstvFehler("Abzugstabelle fehlt oder ist leer")
    abzuege: list[Abzug] = []
    for nummer, zeile in enumerate(tabelle, start=1):
        if not isinstance(zeile, dict):
            raise EstvFehler(f"Abzugszeile {nummer} ist kein Objekt")
        name = zeile.get("Name")
        if not isinstance(name, dict):
            raise EstvFehler(f"Abzugszeile {nummer} hat keinen Namen")
        werte = {
            "id": name.get("ID"),
            "bezeichnung": name.get("DE"),
            "format": zeile.get("Format"),
            "betrag": zeile.get("Amount"),
            "prozent": zeile.get("Percent"),
            "minimum": zeile.get("Minimum"),
            "maximum": zeile.get("Maximum"),
        }
        if not all(isinstance(wert, str | int | float) for wert in werte.values()):
            raise EstvFehler(f"Abzugszeile {nummer} hat einen fehlenden Pflichtwert")
        abzuege.append(Abzug.model_validate(werte))
    return tuple(abzuege)


def abzuege_aus_estv(export: object, kanton: str, referenzjahr: int, stand: date) -> AbzuegeDatei:
    """Liest die Abzüge aus ``API_exportManyDeductions``."""

    eintraege = [
        eintrag
        for eintrag in _antwort(export)
        if _location(eintrag).get("Canton") == kanton
        and eintrag.get("TaxType") == "EINKOMMENSSTEUER"
        and eintrag.get("Target") in {"KANTON", "BUND"}
    ]
    if not eintraege:
        raise EstvFehler(f"Keine Abzüge für {kanton} im Export")

    je_ebene: dict[str, list[Any]] = {}
    for eintrag in eintraege:
        ebene = eintrag.get("Target")
        assert isinstance(ebene, str)
        je_ebene.setdefault(ebene, []).append(eintrag.get("Table"))

    for ebene, tabellen in je_ebene.items():
        if any(tabelle != tabellen[0] for tabelle in tabellen[1:]):
            raise EstvFehler(f"Abzüge {ebene} unterscheiden sich zwischen den Gemeinden")
    for pflicht in ("KANTON", "BUND"):
        if pflicht not in je_ebene:
            raise EstvFehler(f"Abzüge für Ebene {pflicht} fehlen")

    return AbzuegeDatei(
        quelle=f"{ESTV_QUELLE} API_exportManyDeductions (Kanton {kanton})",
        referenzjahr=referenzjahr,
        stand=stand,
        kanton=kanton,
        abzuege_kanton=_abzuege(je_ebene["KANTON"][0]),
        abzuege_bund=_abzuege(je_ebene["BUND"][0]),
    )
