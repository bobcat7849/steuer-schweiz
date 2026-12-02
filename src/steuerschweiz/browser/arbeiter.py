"""Worker-Handler und Haupt-Thread-Merge des Browser-Fork (Ticket #11.4).

Der Worker hält Datenstand und Segment, rechnet die Baseline einmal und danach
je Anfrage nur Tarif und Steuerfüsse über dieselben Engine-Funktionen wie die
API. Zurück gehen additive Teilaggregate (:class:`Teilaggregat`); der
Haupt-Thread ruft :func:`~steuerschweiz.aggregation.teilaggregate.fuehre_zusammen`
mit denselben Python-Funktionen wie :func:`vergleiche` (kein JS-Merge).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any

import numpy as np

from steuerschweiz.aggregation.bericht_json import als_json_verteilt
from steuerschweiz.aggregation.lauf import (
    Quelle,
    gemeinde_anteile,
    lade_datenstand,
    lade_quelle_aus_npz,
)
from steuerschweiz.aggregation.szenario import SzenarioErgebnis, engine_szenario
from steuerschweiz.aggregation.teilaggregate import (
    Teilaggregat,
    berechne_teilaggregat,
    fuehre_zusammen,
)
from steuerschweiz.daten.schema import Datenstand, SzenarioAenderung, SzenarioDatei
from steuerschweiz.engine import Bericht, InvariantenCache, Szenario, simuliere

from .protokoll import Segment, segment_nachricht, segment_transfer, segmentiere


@dataclass
class Arbeiter:
    """Zustand eines Workers: Datenstand, Segment und warme Baseline."""

    datenstand: Datenstand
    segment: Segment
    typ_anzahl: int
    schwelle: float
    cache: InvariantenCache = field(default_factory=InvariantenCache, repr=False)
    _basis: Bericht | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Baseline je Slice einmal beim Laden cachen (Cache bleibt warm)."""

        self._basis = simuliere(
            Szenario.baseline(), self.datenstand, self.segment.eingabe, cache=self.cache
        )

    def rechne(self, aenderung: SzenarioAenderung | Mapping[str, Any] | None) -> Teilaggregat:
        """Rechnet ein Szenario (``None`` = Baseline) auf dem Segment."""

        if aenderung is None:
            szenario = Szenario.baseline()
        else:
            geprueft = (
                SzenarioAenderung.model_validate(dict(aenderung))
                if isinstance(aenderung, Mapping)
                else aenderung
            )
            szenario = engine_szenario(geprueft, self.datenstand)
        return berechne_teilaggregat(
            self.datenstand,
            self.segment.eingabe,
            self.segment.gewicht,
            self.segment.eingabe.dezil,
            self.segment.typ,
            self.typ_anzahl,
            szenario,
            schwelle=self.schwelle,
            cache=self.cache,
            basis_bericht=self._basis,
        )

    def rechne_json(self, text: str) -> str:
        """JS-Einstieg: Szenario-JSON hinein, Teilaggregat-JSON hinaus."""

        inhalt = json.loads(text)
        return json.dumps(self.rechne(inhalt).als_dict(), ensure_ascii=False)


@dataclass(frozen=True)
class Haupt:
    """Haupt-Thread-Zustand: geprüfte Quelle plus fertig segmentierte Slices."""

    quelle: Quelle
    segmente: tuple[Segment, ...]

    @property
    def typ_anzahl(self) -> int:
        return len(self.quelle.haushaltstypen)

    def nachrichten(self) -> tuple[dict[str, Any], ...]:
        """Erste Nachricht je Worker; die JS-Seite überträgt die ArrayBuffers."""

        return tuple(segment_nachricht(segment) for segment in self.segmente)

    def transfer_nachrichten(self) -> tuple[dict[str, Any], ...]:
        """Erste Nachrichten mit Rohbytes für ``postMessage`` (JS-Seite)."""

        return tuple(segment_transfer(segment) for segment in self.segmente)

    def arbeiter(self, index: int) -> Arbeiter:
        """Arbeiter für ein Segment im selben Prozess (Spike, Ein-Worker-Fallback)."""

        return Arbeiter(
            datenstand=self.quelle.datenstand,
            segment=self.segmente[index],
            typ_anzahl=self.typ_anzahl,
            schwelle=self.quelle.gewinn_schwelle_chf,
        )

    def arbeiter_parameter(self) -> dict[str, Any]:
        """Skalare, die jeder Worker neben dem Segment braucht."""

        return {
            "kanton": self.quelle.datenstand.kanton,
            "jahr": self.quelle.datenstand.referenzjahr,
            "typ_anzahl": self.typ_anzahl,
            "schwelle": self.quelle.gewinn_schwelle_chf,
        }

    def teile_zusammen(
        self,
        teile: Sequence[Mapping[str, Any] | Teilaggregat],
        szenario: SzenarioDatei,
    ) -> SzenarioErgebnis:
        """Merged die Worker-Antworten in Python zum Szenario-Ergebnis."""

        aggregate = [
            teil if isinstance(teil, Teilaggregat) else Teilaggregat.aus_dict(teil)
            for teil in teile
        ]
        return fuehre_zusammen(
            datenstand=self.quelle.datenstand,
            anker=self.quelle.anker,
            kalibrierung=self.quelle.kalibrierung,
            szenario=szenario,
            teile=aggregate,
            typ_namen=self.quelle.haushaltstypen,
        )

    def teile_zusammen_json(self, teile_json: str, aenderung_json: str) -> str:
        """JS-Einstieg: Worker-Antworten als JSON, Ergebnis als JSON.

        Geliefert werden die drei Metriken nach FR-023 plus Messung und
        Provenienz; die Anzeige-Formatierung bleibt #11.5.
        ``als_json`` braucht einen vollen ``Lauf``, den der Haupt-Thread im
        Browser nicht hält (kein Engine-Bericht).
        """

        teile = json.loads(teile_json)
        szenario = erstelle_web_szenario(self, json.loads(aenderung_json))
        ergebnis = self.teile_zusammen(teile, szenario)
        metriken = ergebnis.metriken
        einnahmen = metriken.einnahmen
        return json.dumps(
            {
                "szenario": ergebnis.szenario.model_dump(mode="json"),
                "datenstand_hash": ergebnis.datenstand_hash,
                "kalibrierungsstand": ergebnis.kalibrierungsstand,
                "aenderungen": _als_json(ergebnis.aenderungen),
                "messung": _als_json(ergebnis.messung),
                "einnahmen": {
                    "zeilen": [
                        {
                            **_als_json(zeile),
                            "delta": zeile.delta,
                            "delta_prozent": zeile.delta_prozent,
                        }
                        for zeile in einnahmen.zeilen
                    ],
                    "total_baseline": einnahmen.total_baseline,
                    "total_szenario": einnahmen.total_szenario,
                    "je_ebene": _als_json(einnahmen.je_ebene()),
                },
                "dezilbelastung": _als_json(metriken.dezile),
                "gewinn_verlierer": _als_json(metriken.gewinn_verlierer),
                "aufkommen_baseline": _als_json(metriken.aufkommen_baseline),
                "aufkommen_szenario": _als_json(metriken.aufkommen_szenario),
            },
            ensure_ascii=False,
        )

    def bericht_json(self, teile_json: str, aenderung_json: str) -> str:
        """Vollständiger Bericht wie ``als_json`` für den Fork (Ticket #11.5).

        ``aenderung_json`` ist ``null`` für die Baseline; dann wird der
        Baseline-Zustand des Datenstands als Szenario-Vorlage gebaut, und die
        Änderungsliste bleibt leer. Der Bericht kommt aus demselben
        Python-Merge wie :func:`fuehre_zusammen`; der Render-Code des Forks
        liest ihn unverändert (keine Logik-Kopie in JS).
        """

        teile = [Teilaggregat.aus_dict(teil) for teil in json.loads(teile_json)]
        roh = json.loads(aenderung_json)
        aenderung = self._basis_aenderung() if roh is None else roh
        szenario = erstelle_web_szenario(self, aenderung)
        ergebnis = self.teile_zusammen(teile, szenario)
        bericht = als_json_verteilt(
            self.quelle,
            ergebnis,
            mit_szenario=bool(ergebnis.aenderungen),
        )
        return json.dumps(bericht, ensure_ascii=False)

    def daten_json(self) -> str:
        """Startdaten des Forks statt ``GET /api/szenario`` und ``/api/gemeinden``.

        Tarife und Kantonssteuerfuss kommen aus dem Datenstand, die
        Gemeindeverteilung aus derselben Funktion wie die lokale App. Keine
        Änderung am Szenario-Zustand und kein Rechenlauf.
        """

        datenstand = self.quelle.datenstand
        anteile = gemeinde_anteile(self.quelle)
        return json.dumps(
            {
                "tarife": [tarif.model_dump(mode="json") for tarif in datenstand.tarife.tarife],
                "kantonssteuerfuss": datenstand.steuerfuesse.kantonssteuerfuss.model_dump(
                    mode="json"
                ),
                "gemeinden": [
                    {
                        **gemeinde.model_dump(mode="json"),
                        "anteil": anteil,
                        "anteil_anzeige": f"{anteil * 100:.1f} % der Haushalte",
                    }
                    for gemeinde, anteil in zip(
                        datenstand.steuerfuesse.gemeinden, anteile, strict=True
                    )
                ],
            },
            ensure_ascii=False,
        )

    def _basis_aenderung(self) -> dict[str, Any]:
        """Vollständiger Baseline-Zustand wie im Payload der Oberfläche."""

        datenstand = self.quelle.datenstand
        return {
            "tarife": [tarif.model_dump(mode="json") for tarif in datenstand.tarife.tarife],
            "kantonssteuerfuss": datenstand.steuerfuesse.kantonssteuerfuss.model_dump(mode="json"),
        }


def lade_haupt(
    pfad: Path | str,
    *,
    basis: Path | str = Path("data"),
    anzahl_worker: int = 4,
    sidecar_pfad: Path | str | None = None,
) -> Haupt:
    """Lädt NPZ und Daten im Haupt-Thread und segmentiert für ``anzahl_worker``."""

    if anzahl_worker < 1:
        raise ValueError("lade_haupt: anzahl_worker muss mindestens 1 sein")
    quelle = lade_quelle_aus_npz(pfad, basis=basis, sidecar_pfad=sidecar_pfad)
    return Haupt(quelle=quelle, segmente=segmentiere(quelle, anzahl_worker))


def baue_arbeiter(
    nachricht: Mapping[str, Any],
    *,
    kanton: str,
    jahr: int,
    basis: Path | str = Path("/data"),
    typ_anzahl: int,
    schwelle: float,
) -> Arbeiter:
    """Worker-Einstieg aus JavaScript: Segment aus der Nachricht, Daten vom FS."""

    datenstand, _generator, _kalibrierung = lade_datenstand(kanton, jahr, basis=basis)
    return Arbeiter(
        datenstand=datenstand,
        segment=Segment.aus_nachricht(nachricht),
        typ_anzahl=typ_anzahl,
        schwelle=schwelle,
    )


def _als_json(wert: Any) -> Any:
    """Macht Dataclasses, pydantic-Modelle und Numpy-Skalare JSON-fähig."""

    if is_dataclass(wert) and not isinstance(wert, type):
        return {feld.name: _als_json(getattr(wert, feld.name)) for feld in fields(type(wert))}
    model_dump = getattr(wert, "model_dump", None)
    if callable(model_dump):
        return model_dump(mode="json")
    if isinstance(wert, Mapping):
        return {str(schluessel): _als_json(inhalt) for schluessel, inhalt in wert.items()}
    if isinstance(wert, (list, tuple)):
        return [_als_json(inhalt) for inhalt in wert]
    if isinstance(wert, np.integer):
        return int(wert)
    if isinstance(wert, np.floating):
        return float(wert)
    return wert


def lade_haupt_js(pfad: str, basis: str, anzahl_worker: int) -> Haupt:
    """Positionsargumente für Pyodide (``lade_haupt`` ist Keyword-Only)."""

    return lade_haupt(pfad, basis=basis, anzahl_worker=anzahl_worker)


def baue_arbeiter_js(
    nachricht: Mapping[str, Any],
    kanton: str,
    jahr: int,
    typ_anzahl: int,
    schwelle: float,
    basis: str = "/data",
) -> Arbeiter:
    """Positionsargumente für Pyodide (``baue_arbeiter`` hat Keyword-Only)."""

    return baue_arbeiter(
        nachricht,
        kanton=kanton,
        jahr=jahr,
        basis=basis,
        typ_anzahl=typ_anzahl,
        schwelle=schwelle,
    )


def erstelle_web_szenario(
    haupt: Haupt,
    aenderung: Mapping[str, Any],
    *,
    name: str = "web",
    beschreibung: str = "Webszenario",
) -> SzenarioDatei:
    """Baut das Szenario-Artefakt im Browser aus den Query-Parametern."""

    from steuerschweiz.aggregation.szenario import erstelle_szenario

    geprueft = SzenarioAenderung.model_validate(dict(aenderung))
    return erstelle_szenario(name, geprueft, haupt.quelle, beschreibung=beschreibung)


__all__ = [
    "Arbeiter",
    "Haupt",
    "baue_arbeiter",
    "baue_arbeiter_js",
    "erstelle_web_szenario",
    "lade_haupt",
    "lade_haupt_js",
]
