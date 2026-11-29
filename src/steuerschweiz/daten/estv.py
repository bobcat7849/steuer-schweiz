"""Umwandlung der ESTV-Grunddaten-Exporte in die versionierten Dateien.

Einleseweg (OD-02, Implementation-Detail): Die Grunddaten des ESTV-
Steuerrechners werden als JSON über die Export-Endpunkte bezogen und hier
offline in die Schemas von :mod:`steuerschweiz.daten.schema` überführt.

Endpunkte (POST, Body ``{"TaxYear": <jahr>, "TaxGroupID": <kanton>}``)::

    .../c3b67379_ESTV/API_exportManyTaxScales       -> Tarife (Kanton und Bund)
    .../c3b67379_ESTV/API_exportManySimpleRates     -> Steuerfüsse
    .../c3b67379_ESTV/API_exportManyDeductions      -> Abzüge

Die statutarischen Tarife werden 1:1 übernommen und per Roundtrip gegen die
Exporttabelle geprüft; eine Monotonieprüfung der Sätze findet nicht statt
(FR-026). Die Rohdaten werden nicht weiterveröffentlicht (C-009); committet
werden nur die kuratierten Dateien unter ``data/``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from .schema import AbzuegeDatei, Abzug, Gemeinde, SteuerfuesseDatei, Steuerfuss, Tarif, TarifDatei

ESTV_QUELLE = "ESTV-Steuerrechner, Grunddaten-Export"

# Group-Werte der Einkommenssteuertarife im Export; jeder andere Wert ist ein
# unerwartetes Format und bricht den Import ab (FR-026).
GRUPPEN = {
    "LEDIG_ALLEINE,LEDIG_KONKUBINAT,LEDIG_OHNE_KINDER": "grundtarif",
    "LEDIG_ALLEINE,LEDIG_KONKUBINAT,VERHEIRATET,LEDIG_MIT_KINDER": "verheiratetentarif",
}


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


def _tarifart(gruppe: object) -> str:
    """Bildet den ``Group``-Wert des Exports auf die Tarifart ab (FR-002(a))."""

    if not isinstance(gruppe, str):
        raise EstvFehler("Tarifeintrag ohne Group")
    if gruppe not in GRUPPEN:
        raise EstvFehler(f"Unerwartete Group im Tarifeintrag: {gruppe}")
    return GRUPPEN[gruppe]


def _tarifzeilen(tabelle: object) -> list[dict[str, Any]]:
    """Prüft die Form einer ESTV-Tariftabelle und liefert ihre Zeilen."""

    if not isinstance(tabelle, list) or not tabelle:
        raise EstvFehler("Tariftabelle fehlt oder ist leer")
    zeilen: list[dict[str, Any]] = []
    for nummer, zeile in enumerate(tabelle, start=1):
        if not isinstance(zeile, dict):
            raise EstvFehler(f"Tarifzeile {nummer} ist kein Objekt")
        zeilen.append(zeile)
    return zeilen


def stufen_aus_zuercher_tabelle(tabelle: object) -> list[dict[str, object]]:
    """Wandelt eine ESTV-``ZUERICH``-Tabelle in ``{ab, satz}``-Stufen.

    In ``ZUERICH``-Tabellen ist ``Amount`` die Breite der Stufe, nicht ihre
    untere Grenze; die Grenzen werden kumuliert. Die letzte Stufe läuft bis
    unendlich, ihre Breite ist ohne Bedeutung.
    """

    zeilen = _tarifzeilen(tabelle)
    stufen: list[dict[str, object]] = []
    grenze = 0
    for nummer, zeile in enumerate(zeilen, start=1):
        if nummer > 1:
            breite = zeilen[nummer - 2].get("Amount")
            if not isinstance(breite, int) or breite < 1:
                raise EstvFehler(f"Tarifzeile {nummer - 1} hat keine gültige Breite")
            grenze += breite
        satz = zeile.get("Percent")
        if not isinstance(satz, int | float):
            raise EstvFehler(f"Tarifzeile {nummer} hat keinen gültigen Satz")
        stufen.append({"ab": grenze, "satz": float(satz)})
    return stufen


def stufen_aus_bund_tabelle(tabelle: object) -> list[dict[str, object]]:
    """Wandelt eine ESTV-``BUND``-Tabelle in ``{ab, satz}``-Stufen.

    In ``BUND``-Tabellen ist ``Amount`` die untere Grenze der Stufe, nicht ihre
    Breite. Die Sätze steigen nicht durchgehend: der obere Rand fällt von
    13,2 % auf 11,5 %; die Sätze werden 1:1 übernommen (FR-002(c), FR-026).
    """

    zeilen = _tarifzeilen(tabelle)
    stufen: list[dict[str, object]] = []
    vorige = -1
    for nummer, zeile in enumerate(zeilen, start=1):
        grenze = zeile.get("Amount")
        if not isinstance(grenze, int) or grenze < 0:
            raise EstvFehler(f"Tarifzeile {nummer} hat keine gültige Grenze")
        if grenze <= vorige:
            raise EstvFehler(
                f"Tarifzeile {nummer}: Grenze {grenze} ist nicht aufsteigend (vorige {vorige})"
            )
        satz = zeile.get("Percent")
        if not isinstance(satz, int | float):
            raise EstvFehler(f"Tarifzeile {nummer} hat keinen gültigen Satz")
        stufen.append({"ab": grenze, "satz": float(satz)})
        vorige = grenze
    if stufen[0]["ab"] != 0:
        raise EstvFehler(f"erste Tarifstufe muss bei 0 beginnen, nicht bei {stufen[0]['ab']}")
    return stufen


def pruefe_roundtrip(tarif: Tarif, tabelle: object, *, breiten: bool) -> None:
    """Vergleicht den Tarif mit der ESTV-Tabelle, aus der er stammt (FR-026).

    Der gebaute Stufensatz wird zurück in ESTV-Zeilen geschrieben und Zeile für
    Zeile mit der Quelle verglichen; jede manipulierte Grenze oder jeder
    manipulierte Satz bricht ab. ``breiten`` nennt die Bedeutung von
    ``Amount``: ``True`` = Breite der Stufe (``ZUERICH``-Tabellen), ``False`` =
    untere Grenze (``BUND``-Tabellen). Die letzte Stufe läuft bis unendlich;
    ihre Breite ist in der Quelle ohne Bedeutung und wird nicht verglichen.
    """

    zeilen = _tarifzeilen(tabelle)
    stufen = tarif.stufen
    if len(zeilen) != len(stufen):
        raise EstvFehler(f"{tarif.name}: {len(stufen)} Stufen, der Export nennt {len(zeilen)}")
    if stufen[0].ab != 0:
        raise EstvFehler(f"{tarif.name}: erste Stufe beginnt bei {stufen[0].ab}, nicht bei 0")
    for nummer, (zeile, stufe) in enumerate(zip(zeilen, stufen, strict=True), start=1):
        if not breiten or nummer < len(stufen):
            erwartet = stufen[nummer].ab - stufe.ab if breiten else stufe.ab
            if zeile.get("Amount") != erwartet:
                raise EstvFehler(
                    f"{tarif.name}: Stufe {nummer} ergibt Grenze {erwartet}, "
                    f"der Export nennt {zeile.get('Amount')}"
                )
        if zeile.get("Percent") != stufe.satz:
            raise EstvFehler(
                f"{tarif.name}: Stufe {nummer} hat Satz {stufe.satz}, "
                f"der Export nennt {zeile.get('Percent')}"
            )


def _tarife(
    export: object,
    kanton: str,
    *,
    ziel: str,
    tabelle_typ: str,
    breiten: bool,
    umwandeln: Callable[[object], list[dict[str, object]]],
    namen: dict[str, str],
) -> tuple[Tarif, ...]:
    """Liest die Tarife einer Ebene (``KANTON`` oder ``BUND``) aus dem Export."""

    eintraege = [
        eintrag
        for eintrag in _antwort(export)
        if _location(eintrag).get("Canton") == kanton
        and eintrag.get("Target") == ziel
        and eintrag.get("TaxType") == "EINKOMMENSSTEUER"
        and eintrag.get("TableType") == tabelle_typ
    ]
    if not eintraege:
        raise EstvFehler(f"Kein {tabelle_typ}-Einkommenssteuertarif für {kanton} im Export")

    tabellen: dict[str, list[object]] = {}
    for eintrag in eintraege:
        tabellen.setdefault(_tarifart(eintrag.get("Group")), []).append(eintrag.get("Table"))

    tarife: list[Tarif] = []
    for art in ("grundtarif", "verheiratetentarif"):
        gefunden = tabellen.get(art)
        if not gefunden:
            raise EstvFehler(f"{tabelle_typ}: Tarifart {art} fehlt im Export")
        erste = gefunden[0]
        if any(tabelle != erste for tabelle in gefunden[1:]):
            raise EstvFehler(
                f"{tabelle_typ}: Tarif {art} unterscheidet sich zwischen den Gemeinden"
            )
        tarif = Tarif.model_validate(
            {"name": namen[art], "tarifart": art, "stufen": umwandeln(erste)}
        )
        pruefe_roundtrip(tarif, erste, breiten=breiten)
        tarife.append(tarif)
    return tuple(tarife)


def tarife_aus_estv(export: object, kanton: str, referenzjahr: int, stand: date) -> TarifDatei:
    """Liest Kantons- und Bundestarife aus ``API_exportManyTaxScales``."""

    return TarifDatei(
        quelle=f"{ESTV_QUELLE} API_exportManyTaxScales (Kanton {kanton})",
        referenzjahr=referenzjahr,
        stand=stand,
        kanton=kanton,
        tarife=_tarife(
            export,
            kanton,
            ziel="KANTON",
            tabelle_typ="ZUERICH",
            breiten=True,
            umwandeln=stufen_aus_zuercher_tabelle,
            namen={"grundtarif": "Grundtarif", "verheiratetentarif": "Verheiratetentarif"},
        ),
        bundestarife=_tarife(
            export,
            kanton,
            ziel="BUND",
            tabelle_typ="BUND",
            breiten=False,
            umwandeln=stufen_aus_bund_tabelle,
            namen={
                "grundtarif": "Bundes-Grundtarif",
                "verheiratetentarif": "Bundes-Verheiratetentarif",
            },
        ),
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

    # Erst typ- und vorhandenheitsprüfen, dann sortieren: ein fehlender oder
    # fremder BfsID darf den Sortierschlüssel nicht verfälschen (FR-029).
    orte: list[tuple[int, str, dict[str, Any]]] = []
    for nummer, eintrag in enumerate(eintraege, start=1):
        ort = _location(eintrag)
        bfs_id = ort.get("BfsID")
        name = ort.get("BfsName")
        if not isinstance(bfs_id, int) or not isinstance(name, str) or not name:
            raise EstvFehler(
                f"Steuerfuss-Eintrag {nummer} hat keine gültige BFS-Nummer oder keinen Namen"
            )
        orte.append((bfs_id, name, eintrag))

    gesehen: set[int] = set()
    gemeinden: list[Gemeinde] = []
    for bfs_id, name, eintrag in sorted(orte, key=lambda ort: (ort[0], ort[1])):
        einkommen = eintrag.get("IncomeRateCity")
        vermoegen = eintrag.get("FortuneRateCity")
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
        if not isinstance(ebene, str):
            raise EstvFehler("Abzugseintrag ohne Target")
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
