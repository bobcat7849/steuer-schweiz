"""CI-Äquivalenz-Gate: Browser-Merge gegen den nativen Volllauf (Ticket #11.6).

Das Gate beantwortet eine Frage: liefert der verteilte Browser-Pfad (Worker-
Teilaggregate plus Python-Merge im Haupt-Thread) dieselben Berichte wie
:func:`~steuerschweiz.aggregation.szenario.vergleiche` plus ``als_json``?
Geprüft wird je Szenario und je Berichtswert mit dem NFR-001-Massstab
CHF 0.01; die Baseline zusätzlich über einen quantisierten Hash ohne
zeitabhängige ``meta``-Felder. Das ist der einzige Beweis gegen die
Versionsstreuung von Pyodide-numpy, pydantic und PyYAML
(gh-pages-vorschlag.md §7.4, §9.4).

Szenario-Satz (deterministisch aus dem Datenstand, kein ``data/``-Inhalt als
Assertion; ``--basis`` wählt die Dateiwurzel):

* **Baseline** ohne Änderung.
* **Tarif** je Tarifart: Grenze 0 um +100 CHF (erster Grenzwert), Grenze 0
  um −100 CHF (Klemmung an 0), mittlere Grenze ±100 CHF, obere Grenze
  ±100 CHF, dazu eine absichtlich überlappende Grenze (Engine-Klemmung).
* **Fuss** Kanton: beide Füsse 0, nur Vermögensfuss 0, Einkommensfuss ±25,
  Vermögensfuss +25; Gemeinde: Einzelgemeinde (erste im Datenstand) beide
  Füsse 0, nur Vermögensfuss +25, Einkommensfuss +25; Kombination
  Kantonsfuss −25 mit Einzelgemeinde +25.

Die Laufzeit wird gemessen und im Ergebnis mitgeführt, aber nicht geprüft
(NFR-013 ist gelöscht; Mess-Orakel §9.1). Das Gate ist fail-closed: fehlt die
Browser-Ausgabe oder ist sie leer, gibt es keine grüne Bewertung.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from time import perf_counter
from typing import Any, Literal

from steuerschweiz.aggregation.bericht_json import als_json, als_json_verteilt
from steuerschweiz.aggregation.lauf import Lauf, Quelle
from steuerschweiz.aggregation.szenario import erstelle_szenario, vergleiche
from steuerschweiz.daten.schema import (
    Steuerfuss,
    SzenarioAenderung,
    SzenarioDatei,
    SzenarioGemeinde,
    Tarif,
)

from .arbeiter import Arbeiter, Haupt, erstelle_web_szenario
from .protokoll import segmentiere

TOLERANZ_CHF = 0.01
"""NFR-001-Massstab: höchstens ein Rappen je Berichtswert."""

RASTER_CHF = 100
"""Grenzverschiebung im Tarif-Raster der Oberfläche (§7.4:186)."""

ERSTELLT_AM = datetime(2026, 1, 1, 0, 0, 0)
"""Fester Zeitstempel, damit Szenario-Artefakte deterministisch bleiben."""

ZEITFELDER: frozenset[str] = frozenset({"dauer_sekunden", "budget_sekunden", "innerhalb_budget"})
"""Flüchtige ``meta``-Felder; der Baseline-Hash blendet sie aus."""

Art = Literal["baseline", "tarif", "fuss", "kombination"]
AbweichungsArt = Literal["wert", "struktur", "fehlend"]


@dataclass(frozen=True)
class GateFall:
    """Ein Szenario des Gate-Satzes; ``aenderung=None`` ist die Baseline."""

    name: str
    art: Art
    beschreibung: str
    aenderung: SzenarioAenderung | None


BrowserBericht = Callable[[GateFall, SzenarioDatei | None], Mapping[str, Any] | None]


@dataclass(frozen=True)
class Abweichung:
    """Eine Abweichung mit Pfad, beiden Werten und Delta (strukturierte Liste)."""

    pfad: str
    nativ: float | None
    browser: float | None
    delta: float | None
    art: AbweichungsArt = "wert"


@dataclass(frozen=True)
class SzenarioVergleich:
    """Vergleich eines Szenarios; leer heisst äquivalent."""

    fall: GateFall
    abweichungen: tuple[Abweichung, ...]


@dataclass(frozen=True)
class GateErgebnis:
    """Gesamtergebnis des Gates samt Baseline-Hash und gemessener Laufzeit."""

    szenarien: tuple[SzenarioVergleich, ...]
    baseline_hash_nativ: str
    baseline_hash_browser: str
    dauer_sekunden: float

    @property
    def abweichungen(self) -> tuple[Abweichung, ...]:
        """Alle Abweichungen aller Szenarien in Reihenfolge."""

        return tuple(
            abweichung for szenario in self.szenarien for abweichung in szenario.abweichungen
        )

    @property
    def hash_gleich(self) -> bool:
        """Baseline-Hash vorhanden und auf beiden Pfaden identisch."""

        return bool(self.baseline_hash_nativ) and (
            self.baseline_hash_nativ == self.baseline_hash_browser
        )

    @property
    def bestanden(self) -> bool:
        """Grün nur ohne Abweichung und mit gleichem Baseline-Hash (fail-closed)."""

        return not self.abweichungen and self.hash_gleich


def _tarife_mit_verschobener_grenze(
    tarife: Sequence[Tarif], tarifart: str, index: int, delta: int
) -> tuple[Tarif, ...]:
    """Verschiebt eine Tarifgrenze um ``delta`` CHF, nie unter null."""

    ergebnis: list[Tarif] = []
    for tarif in tarife:
        if tarif.tarifart != tarifart:
            ergebnis.append(tarif)
            continue
        stufen = list(tarif.stufen)
        stufe = stufen[index]
        stufen[index] = stufe.model_copy(update={"ab": max(0, stufe.ab + delta)})
        ergebnis.append(tarif.model_copy(update={"stufen": tuple(stufen)}))
    return tuple(ergebnis)


def _tarife_mit_geklemmter_grenze(
    tarife: Sequence[Tarif], tarifart: str, index: int
) -> tuple[Tarif, ...]:
    """Setzt eine Grenze absichtlich auf 0; die Engine klemmt die Überlappung."""

    ergebnis: list[Tarif] = []
    for tarif in tarife:
        if tarif.tarifart != tarifart:
            ergebnis.append(tarif)
            continue
        stufen = list(tarif.stufen)
        stufen[index] = stufen[index].model_copy(update={"ab": 0})
        ergebnis.append(tarif.model_copy(update={"stufen": tuple(stufen)}))
    return tuple(ergebnis)


def _kanton_fuss(
    lauf: Lauf, *, einkommen: float | None = None, vermoegen: float | None = None
) -> Steuerfuss:
    """Kantonsfuss aus der Baseline, gezielt überschrieben."""

    basis = lauf.datenstand.steuerfuesse.kantonssteuerfuss
    return Steuerfuss(
        einkommen=basis.einkommen if einkommen is None else einkommen,
        vermoegen=basis.vermoegen if vermoegen is None else vermoegen,
    )


def _gemeinde_fuss(
    lauf: Lauf, index: int, *, einkommen: float | None = None, vermoegen: float | None = None
) -> SzenarioGemeinde:
    """Ein Gemeindefuss aus der Baseline, gezielt überschrieben."""

    basis = lauf.datenstand.steuerfuesse.gemeinden[index]
    return SzenarioGemeinde(
        bfs_id=basis.bfs_id,
        einkommen=basis.einkommen if einkommen is None else einkommen,
        vermoegen=basis.vermoegen if vermoegen is None else vermoegen,
    )


def erzeuge_gate_szenarien(lauf: Lauf) -> tuple[GateFall, ...]:
    """Baut den dokumentierten Szenario-Satz aus dem Datenstand des Laufs."""

    tarife = lauf.datenstand.tarife.tarife
    faelle: list[GateFall] = [GateFall("baseline", "baseline", "Baseline (unverändert)", None)]

    for tarif in tarife:
        art = str(tarif.tarifart)
        mitte = len(tarif.stufen) // 2
        obere = len(tarif.stufen) - 1
        varianten: tuple[tuple[str, int, int], ...] = (
            ("grenze-0-plus-100", 0, RASTER_CHF),
            ("grenze-0-minus-100", 0, -RASTER_CHF),
            ("grenze-mitte-plus-100", mitte, RASTER_CHF),
            ("grenze-mitte-minus-100", mitte, -RASTER_CHF),
            ("grenze-obere-plus-100", obere, RASTER_CHF),
            ("grenze-obere-minus-100", obere, -RASTER_CHF),
        )
        for bezeichnung, index, delta in varianten:
            aenderung = SzenarioAenderung(
                tarife=_tarife_mit_verschobener_grenze(tarife, art, index, delta)
            )
            faelle.append(
                GateFall(
                    name=f"tarif-{art}-{bezeichnung}",
                    art="tarif",
                    beschreibung=f"{tarif.name}: Grenze {index} um {delta:+d} CHF",
                    aenderung=aenderung,
                )
            )
        faelle.append(
            GateFall(
                name=f"tarif-{art}-grenze-klemmung",
                art="tarif",
                beschreibung=f"{tarif.name}: überlappende Grenze (Engine-Klemmung)",
                aenderung=SzenarioAenderung(
                    tarife=_tarife_mit_geklemmter_grenze(tarife, art, mitte)
                ),
            )
        )

    kanton = lauf.datenstand.steuerfuesse.kantonssteuerfuss
    gemeinde = lauf.datenstand.steuerfuesse.gemeinden[0]
    faelle.extend(
        [
            GateFall(
                "fuss-kanton-beide-0",
                "fuss",
                "Kantonsfuss Einkommen und Vermögen 0",
                SzenarioAenderung(kantonssteuerfuss=_kanton_fuss(lauf, einkommen=0, vermoegen=0)),
            ),
            GateFall(
                "fuss-kanton-nur-vermoegen-0",
                "fuss",
                "Nur kantonaler Vermögensfuss 0",
                SzenarioAenderung(kantonssteuerfuss=_kanton_fuss(lauf, vermoegen=0)),
            ),
            GateFall(
                "fuss-kanton-einkommen-plus-25",
                "fuss",
                "Kantonsfuss Einkommen +25 Punkte",
                SzenarioAenderung(
                    kantonssteuerfuss=_kanton_fuss(lauf, einkommen=kanton.einkommen + 25)
                ),
            ),
            GateFall(
                "fuss-kanton-vermoegen-plus-25",
                "fuss",
                "Nur kantonaler Vermögensfuss +25 Punkte",
                SzenarioAenderung(
                    kantonssteuerfuss=_kanton_fuss(lauf, vermoegen=kanton.vermoegen + 25)
                ),
            ),
            GateFall(
                "fuss-kanton-einkommen-minus-25",
                "fuss",
                "Kantonsfuss Einkommen −25 Punkte",
                SzenarioAenderung(
                    kantonssteuerfuss=_kanton_fuss(lauf, einkommen=max(0.0, kanton.einkommen - 25))
                ),
            ),
            GateFall(
                f"fuss-gemeinde-{gemeinde.bfs_id}-beide-0",
                "fuss",
                f"Einzelgemeinde {gemeinde.name}: beide Füsse 0",
                SzenarioAenderung(
                    gemeindesteuerfuesse=(_gemeinde_fuss(lauf, 0, einkommen=0, vermoegen=0),)
                ),
            ),
            GateFall(
                f"fuss-gemeinde-{gemeinde.bfs_id}-nur-vermoegen-plus-25",
                "fuss",
                f"Einzelgemeinde {gemeinde.name}: nur Vermögensfuss +25",
                SzenarioAenderung(
                    gemeindesteuerfuesse=(
                        _gemeinde_fuss(lauf, 0, vermoegen=gemeinde.vermoegen + 25),
                    )
                ),
            ),
            GateFall(
                f"fuss-gemeinde-{gemeinde.bfs_id}-einkommen-plus-25",
                "fuss",
                f"Einzelgemeinde {gemeinde.name}: Einkommensfuss +25",
                SzenarioAenderung(
                    gemeindesteuerfuesse=(
                        _gemeinde_fuss(lauf, 0, einkommen=gemeinde.einkommen + 25),
                    )
                ),
            ),
            GateFall(
                f"kombination-kanton-minus-25-gemeinde-{gemeinde.bfs_id}-plus-25",
                "kombination",
                f"Kantonsfuss −25 mit Einzelgemeinde {gemeinde.name} +25",
                SzenarioAenderung(
                    kantonssteuerfuss=_kanton_fuss(lauf, einkommen=max(0.0, kanton.einkommen - 25)),
                    gemeindesteuerfuesse=(
                        _gemeinde_fuss(lauf, 0, einkommen=gemeinde.einkommen + 25),
                    ),
                ),
            ),
        ]
    )
    return tuple(faelle)


def _quelle_aus_lauf(lauf: Lauf) -> Quelle:
    """Baut die Browser-Eingaben aus dem nativen Lauf (kein NPZ-Umweg nötig)."""

    return Quelle(
        datenstand=lauf.datenstand,
        bevoelkerung=lauf.bevoelkerung,
        anker=lauf.anker,
        kalibrierung=lauf.kalibrierung,
        gewinn_schwelle_chf=lauf.gewinn_schwelle_chf,
        haushaltstypen=lauf.haushaltstypen,
    )


def _basis_szenario(haupt: Haupt) -> SzenarioDatei:
    """Baseline-Artefakt für ``teile_zusammen``; die Änderungsliste bleibt leer."""

    datenstand = haupt.quelle.datenstand
    return erstelle_web_szenario(
        haupt,
        {
            "tarife": [tarif.model_dump(mode="json") for tarif in datenstand.tarife.tarife],
            "kantonssteuerfuss": datenstand.steuerfuesse.kantonssteuerfuss.model_dump(mode="json"),
        },
        name="gate-baseline",
        beschreibung="Gate-Baseline",
    )


class _BrowserPfad:
    """Warme Worker plus Haupt-Thread-Merge für alle Gate-Fälle."""

    def __init__(self, haupt: Haupt, arbeiter: Sequence[Arbeiter]) -> None:
        self.haupt = haupt
        self.arbeiter = tuple(arbeiter)

    @classmethod
    def aus_lauf(cls, lauf: Lauf, anzahl_worker: int) -> _BrowserPfad:
        quelle = _quelle_aus_lauf(lauf)
        haupt = Haupt(quelle=quelle, segmente=segmentiere(quelle, anzahl_worker))
        arbeiter = tuple(
            Arbeiter(
                datenstand=quelle.datenstand,
                segment=segment,
                typ_anzahl=haupt.typ_anzahl,
                schwelle=quelle.gewinn_schwelle_chf,
            )
            for segment in haupt.segmente
        )
        return cls(haupt, arbeiter)

    def bericht(self, fall: GateFall, szenario: SzenarioDatei | None) -> dict[str, Any]:
        """Fährt den Worker-Pfad und merged im Haupt-Thread."""

        if szenario is None:
            szenario = _basis_szenario(self.haupt)
        teile = [arbeiter.rechne(fall.aenderung) for arbeiter in self.arbeiter]
        ergebnis = self.haupt.teile_zusammen(teile, szenario)
        return als_json_verteilt(
            self.haupt.quelle,
            ergebnis,
            mit_szenario=fall.aenderung is not None,
        )


def _szenario_fuer_fall(lauf: Lauf, fall: GateFall) -> SzenarioDatei | None:
    if fall.aenderung is None:
        return None
    return erstelle_szenario(
        fall.name,
        fall.aenderung,
        lauf,
        beschreibung=fall.beschreibung,
        erstellt_am=ERSTELLT_AM,
    )


def _vergleiche_wert(
    nativ: Any,
    browser: Any,
    pfad: str,
    abweichungen: list[Abweichung],
    toleranz: float,
) -> None:
    """Vergleicht rekursiv alle Berichtswerte; Zahlen mit CHF-Toleranz."""

    if isinstance(nativ, Mapping):
        if not isinstance(browser, Mapping):
            abweichungen.append(Abweichung(pfad, None, None, None, "struktur"))
            return
        for schluessel in sorted(set(nativ) | set(browser)):
            teil = f"{pfad}.{schluessel}" if pfad else str(schluessel)
            if schluessel not in nativ or schluessel not in browser:
                abweichungen.append(Abweichung(teil, None, None, None, "struktur"))
                continue
            _vergleiche_wert(nativ[schluessel], browser[schluessel], teil, abweichungen, toleranz)
        return
    if isinstance(nativ, (list, tuple)):
        if not isinstance(browser, (list, tuple)) or isinstance(browser, (str, bytes)):
            abweichungen.append(Abweichung(pfad, None, None, None, "struktur"))
            return
        if len(nativ) != len(browser):
            abweichungen.append(Abweichung(pfad, None, None, None, "struktur"))
            return
        for index, (links, rechts) in enumerate(zip(nativ, browser, strict=True)):
            _vergleiche_wert(links, rechts, f"{pfad}[{index}]", abweichungen, toleranz)
        return
    if isinstance(nativ, bool) or isinstance(browser, bool):
        if nativ != browser:
            abweichungen.append(Abweichung(pfad, None, None, None, "struktur"))
        return
    if isinstance(nativ, (int, float)) and isinstance(browser, (int, float)):
        delta = float(browser) - float(nativ)
        if abs(delta) > toleranz + 1e-9:
            abweichungen.append(Abweichung(pfad, float(nativ), float(browser), delta))
        return
    if nativ != browser:
        abweichungen.append(Abweichung(pfad, None, None, None, "struktur"))


def vergleiche_berichte(
    nativ: Mapping[str, Any] | None,
    browser: Mapping[str, Any] | None,
    *,
    toleranz: float = TOLERANZ_CHF,
) -> tuple[Abweichung, ...]:
    """Vergleicht zwei Berichte rekursiv; fehlende Browser-Ausgabe ist rot."""

    if not isinstance(browser, Mapping) or not browser:
        return (Abweichung("<bericht>", None, None, None, "fehlend"),)
    if not isinstance(nativ, Mapping) or not nativ:
        return (Abweichung("<bericht>", None, None, None, "fehlend"),)
    abweichungen: list[Abweichung] = []
    _vergleiche_wert(nativ, browser, "", abweichungen, toleranz)
    return tuple(abweichungen)


def _normalisiere(wert: Any) -> Any:
    """Entfernt Zeitfelder und quantisiert Zahlen auf den Gate-Massstab."""

    if isinstance(wert, Mapping):
        return {
            str(schluessel): _normalisiere(inhalt)
            for schluessel, inhalt in wert.items()
            if schluessel not in ZEITFELDER
        }
    if isinstance(wert, (list, tuple)):
        return [_normalisiere(inhalt) for inhalt in wert]
    if isinstance(wert, bool) or wert is None:
        return wert
    if isinstance(wert, (int, float)):
        return round(float(wert) + 0.0, 2)
    return wert


def baseline_hash(bericht: Mapping[str, Any] | None) -> str:
    """Stabiler Hash des ganzen Berichts ohne flüchtige ``meta``-Zeitfelder.

    Zahlen werden auf CHF 0.01 quantisiert: der Browser-Merge summiert in
    anderer Reihenfolge als der Volllauf, die Bit-Identität ist deshalb nicht
    garantiert (§7.4:186). Eine Abweichung oberhalb der Toleranz ändert den
    Hash weiterhin, weil sie die zweite Nachkommastelle verschiebt.
    """

    if not isinstance(bericht, Mapping) or not bericht:
        return ""
    kanonisch = json.dumps(
        _normalisiere(bericht), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return sha256(kanonisch.encode("utf-8")).hexdigest()


def pruefe_gate(
    lauf: Lauf,
    *,
    anzahl_worker: int = 4,
    szenarien: Sequence[GateFall] | None = None,
    browser_bericht: BrowserBericht | None = None,
) -> GateErgebnis:
    """Rechnet alle Szenarien nativ und im Browser-Pfad und bewertet sie.

    ``browser_bericht`` ist die Testnaht für Fail-closed und den
    Negativnachweis; ohne Injektion wird der echte Worker/Merge-Pfad aus dem
    Lauf gebaut. Die Baseline wird zusätzlich über :func:`baseline_hash`
    verglichen.
    """

    start = perf_counter()
    faelle = tuple(szenarien) if szenarien is not None else erzeuge_gate_szenarien(lauf)
    pfad = _BrowserPfad.aus_lauf(lauf, anzahl_worker) if browser_bericht is None else None
    ergebnisse: list[SzenarioVergleich] = []
    hash_nativ = ""
    hash_browser = ""
    for fall in faelle:
        szenario = _szenario_fuer_fall(lauf, fall)
        nativ = (
            als_json(lauf)
            if szenario is None
            else als_json(lauf, ergebnis=vergleiche(lauf, szenario))
        )
        if browser_bericht is not None:
            browser = browser_bericht(fall, szenario)
        else:
            assert pfad is not None
            browser = pfad.bericht(fall, szenario)
        ergebnisse.append(SzenarioVergleich(fall, vergleiche_berichte(nativ, browser)))
        if fall.aenderung is None:
            hash_nativ = baseline_hash(nativ)
            hash_browser = baseline_hash(browser)
    return GateErgebnis(
        szenarien=tuple(ergebnisse),
        baseline_hash_nativ=hash_nativ,
        baseline_hash_browser=hash_browser,
        dauer_sekunden=perf_counter() - start,
    )


__all__ = [
    "ERSTELLT_AM",
    "RASTER_CHF",
    "TOLERANZ_CHF",
    "Abweichung",
    "GateErgebnis",
    "GateFall",
    "SzenarioVergleich",
    "baseline_hash",
    "erzeuge_gate_szenarien",
    "pruefe_gate",
    "vergleiche_berichte",
]
