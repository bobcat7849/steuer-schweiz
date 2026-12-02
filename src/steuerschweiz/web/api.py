"""FastAPI-Schicht der Weboberfläche (FR-031, FR-032).

Die App lädt beim Start Datenstand (kalibriert) und Bevölkerung genau einmal
in den Speicher; jede Anfrage rechnet danach mit derselben Engine-Funktion wie
das CLI (FR-032 by construction). Jede Antwort trägt ihre Server-Messung; die
Startzeit zählt nicht in die Messung.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Annotated, Any

import numpy as np
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from steuerschweiz.aggregation import (
    Lauf,
    SzenarioErgebnis,
    SzenarioFehler,
    aenderungsliste,
    als_json,
    engine_szenario,
    erstelle_szenario,
    fuehre_aus,
    kalibrierungsstand,
    vergleiche,
)
from steuerschweiz.aggregation.format import chf_genau
from steuerschweiz.aggregation.szenario import datenstand_hash, parameter_hash
from steuerschweiz.daten import lade_projekt
from steuerschweiz.daten.schema import (
    Datenstand,
    Gemeinde,
    Steuerfuss,
    SzenarioAenderung,
    SzenarioGemeinde,
    Tarif,
)

ZIEL_SEKUNDEN = 5.0
"""Internes Ziel der Live-Neuberechnung; kein verbindliches Requirement seit
2026-12-02 (ehemals NFR-013)."""

REFERENZHARDWARE = "4 Kerne, 16 GB"


class SzenarioEingabe(BaseModel):
    """Drehbare Felder eines Szenarios im Anfrage-Body (FR-019, FR-026).

    Wie ``SzenarioAenderung``, aber ohne die Pflicht «mindestens eine
    Änderung»: die Oberfläche sendet bei jedem Aufruf den vollständigen
    Zustand, auch wenn er der Baseline entspricht.
    """

    model_config = ConfigDict(extra="forbid")

    tarife: tuple[Tarif, ...] | None = None
    kantonssteuerfuss: Steuerfuss | None = None
    gemeindesteuerfuesse: tuple[SzenarioGemeinde, ...] = ()

    @model_validator(mode="after")
    def _pruefe(self) -> SzenarioEingabe:
        if self.tarife is not None:
            arten = [tarif.tarifart for tarif in self.tarife]
            if sorted(arten) != ["grundtarif", "verheiratetentarif"]:
                raise ValueError(
                    "Tarife brauchen Grund- und Verheiratetentarif je einmal (FR-002(a))"
                )
        ids = [gemeinde.bfs_id for gemeinde in self.gemeindesteuerfuesse]
        if len(set(ids)) != len(ids):
            raise ValueError("BFS-Nummer kommt im Szenario mehrfach vor")
        return self


@dataclass
class AppZustand:
    """Einmal geladener Lauf plus der aktuelle (nicht persistierte) Entwurf."""

    lauf: Lauf
    basis_bericht: dict[str, Any]
    start_dauer_sekunden: float
    gemeinden: tuple[Gemeinde, ...]
    gemeinde_anteile: tuple[float, ...]
    szenario: SzenarioEingabe | None = None
    sperre: Lock = field(default_factory=Lock)


def _gemeinde_anteile(lauf: Lauf) -> tuple[float, ...]:
    haushalte = lauf.bevoelkerung.haushalte
    anzahl = len(lauf.datenstand.steuerfuesse.gemeinden)
    zaehler = np.bincount(haushalte.gemeinde, minlength=anzahl).astype(np.float64)
    gesamt = float(zaehler.sum())
    return tuple(float(wert / gesamt) if gesamt else 0.0 for wert in zaehler)


def lade_zustand(
    *,
    kanton: str | None = None,
    jahr: int | None = None,
    basis: Path | str = Path("data"),
    haushalte: int | None = None,
    seed: int | None = None,
) -> AppZustand:
    """Lädt Datenstand, Kalibrierung und Bevölkerung genau einmal (Startzeit)."""

    start = perf_counter()
    if kanton is None or jahr is None:
        projekt = lade_projekt(Path(basis) / "projekt.yaml")
        kanton = kanton.upper() if kanton is not None else projekt.kanton
        jahr = jahr if jahr is not None else projekt.referenzjahr
    else:
        kanton = kanton.upper()
    lauf = fuehre_aus(kanton, jahr, basis=basis, haushalte=haushalte, seed=seed)
    return AppZustand(
        lauf=lauf,
        basis_bericht=als_json(lauf),
        start_dauer_sekunden=perf_counter() - start,
        gemeinden=lauf.datenstand.steuerfuesse.gemeinden,
        gemeinde_anteile=_gemeinde_anteile(lauf),
    )


def _ist_baseline(aenderung: SzenarioAenderung | None, datenstand: Datenstand) -> bool:
    if aenderung is None:
        return True
    if aenderung.tarife is not None and aenderung.tarife != datenstand.tarife.tarife:
        return False
    if (
        aenderung.kantonssteuerfuss is not None
        and aenderung.kantonssteuerfuss != datenstand.steuerfuesse.kantonssteuerfuss
    ):
        return False
    basis = {gemeinde.bfs_id: gemeinde for gemeinde in datenstand.steuerfuesse.gemeinden}
    for vorgabe in aenderung.gemeindesteuerfuesse:
        original = basis.get(vorgabe.bfs_id)
        if original is None:
            raise SzenarioFehler(f"Gemeinde BFS {vorgabe.bfs_id} fehlt im Datenstand (FR-029)")
        if (vorgabe.einkommen, vorgabe.vermoegen) != (original.einkommen, original.vermoegen):
            return False
    return True


def _als_aenderung(eingabe: SzenarioEingabe) -> SzenarioAenderung | None:
    """Baut die Engine-Änderung; ``None`` heisst «unverändert wie Baseline»."""

    if (
        eingabe.tarife is None
        and eingabe.kantonssteuerfuss is None
        and not eingabe.gemeindesteuerfuesse
    ):
        return None
    try:
        return SzenarioAenderung(
            tarife=eingabe.tarife,
            kantonssteuerfuss=eingabe.kantonssteuerfuss,
            gemeindesteuerfuesse=eingabe.gemeindesteuerfuesse,
        )
    except ValidationError as ausnahme:
        raise HTTPException(status_code=422, detail=_fehlertext(ausnahme.errors())) from ausnahme


def _rechne(zustand: AppZustand, eingabe: SzenarioEingabe | None) -> dict[str, Any]:
    """Rechnet das Szenario und liefert den Bericht mit Server-Messung."""

    with zustand.sperre:
        gespeichert = zustand.szenario
        aenderung = (
            _als_aenderung(eingabe)
            if eingabe is not None
            else (_als_aenderung(gespeichert) if gespeichert is not None else None)
        )
        start = perf_counter()
        ergebnis: SzenarioErgebnis | None = None
        if _ist_baseline(aenderung, zustand.lauf.datenstand):
            bericht = copy.deepcopy(zustand.basis_bericht)
        else:
            if aenderung is None:
                raise HTTPException(
                    status_code=500, detail="Interner Fehler: Szenario fehlt trotz Änderung"
                )
            datei = erstelle_szenario("web", aenderung, zustand.lauf, beschreibung="Webszenario")
            ergebnis = vergleiche(zustand.lauf, datei)
            bericht = als_json(zustand.lauf, ergebnis=ergebnis)
        dauer = perf_counter() - start
    bericht["meta"] = {
        "dauer_sekunden": round(dauer, 3),
        "budget_sekunden": ZIEL_SEKUNDEN,
        "referenzhardware": REFERENZHARDWARE,
        "messung": (
            "Server: Engine-Lauf (volle Bevölkerung, keine Stichprobe) plus "
            "Berichtserzeugung; ohne Übertragung und Browser-Render"
        ),
        "stichprobe": False,
        "seed": zustand.lauf.bevoelkerung.seed,
        "anzahl_haushalte": zustand.lauf.anzahl_haushalte,
        "innerhalb_budget": dauer <= ZIEL_SEKUNDEN,
        "parameter_hash": None if ergebnis is None else ergebnis.szenario.parameter_hash,
    }
    return bericht


def _szenario_antwort(
    datenstand: Datenstand,
    eingabe: SzenarioEingabe | None,
    aenderung: SzenarioAenderung | None,
) -> dict[str, Any]:
    tarife = (
        eingabe.tarife
        if eingabe is not None and eingabe.tarife is not None
        else datenstand.tarife.tarife
    )
    kanton = (
        eingabe.kantonssteuerfuss
        if eingabe is not None and eingabe.kantonssteuerfuss is not None
        else datenstand.steuerfuesse.kantonssteuerfuss
    )
    gemeinden = eingabe.gemeindesteuerfuesse if eingabe is not None else ()
    aenderungen = (
        []
        if aenderung is None
        else [
            {
                "bereich": eintrag.bereich,
                "schluessel": eintrag.schluessel,
                "basis": eintrag.basis,
                "szenario": eintrag.szenario,
            }
            for eintrag in aenderungsliste(aenderung, datenstand)
        ]
    )
    return {
        "tarife": [_tarif_dict(tarif) for tarif in tarife],
        "kantonssteuerfuss": kanton.model_dump(mode="json"),
        "gemeindesteuerfuesse": [gemeinde.model_dump(mode="json") for gemeinde in gemeinden],
        "aenderungen": aenderungen,
        "ist_baseline": _ist_baseline(aenderung, datenstand),
        "parameter_hash": None if aenderung is None else parameter_hash(aenderung),
    }


def _tarif_dict(tarif: Tarif) -> dict[str, Any]:
    return {
        "name": tarif.name,
        "tarifart": tarif.tarifart,
        "stufen": [{"ab": stufe.ab, "satz": stufe.satz} for stufe in tarif.stufen],
    }


def _deutsch(fehler: dict[str, Any]) -> str:
    typ = str(fehler.get("type", ""))
    ort = ".".join(str(teil) for teil in fehler.get("loc", ()) if teil != "body")
    texte = {
        "missing": "Pflichtwert fehlt (FR-029)",
        "extra_forbidden": "Feld ist nicht änderbar (FR-019)",
        "int_type": "ganze Zahl erwartet",
        "int_parsing": "ganze Zahl erwartet",
        "float_type": "Zahl erwartet",
        "float_parsing": "Zahl erwartet",
        "greater_than_equal": "Wert ist zu klein",
        "less_than_equal": "Wert ist zu gross",
        "literal_error": "unzulässiger Wert",
        "string_type": "Text erwartet",
        "string_too_short": "Text ist zu kurz",
    }
    text = texte.get(typ, str(fehler.get("msg", "ungültiger Wert")))
    return f"{ort}: {text}" if ort else text


def _fehlertext(fehler: Sequence[Mapping[str, Any]]) -> str:
    teile = [_deutsch(dict(eintrag)) for eintrag in fehler]
    return "Szenario ungültig — " + "; ".join(teile) if teile else "Szenario ungültig"


def _validiere_und_speichere(
    zustand: AppZustand, eingabe: SzenarioEingabe
) -> SzenarioAenderung | None:
    aenderung = _als_aenderung(eingabe)
    if aenderung is not None:
        try:
            engine_szenario(aenderung, zustand.lauf.datenstand)
        except SzenarioFehler:
            raise
        except ValueError as ausnahme:
            raise SzenarioFehler(str(ausnahme)) from ausnahme
    zustand.szenario = eingabe
    return aenderung


def _zustand(request: Request) -> AppZustand:
    zustand = getattr(request.app.state, "zustand", None)
    if not isinstance(zustand, AppZustand):
        raise HTTPException(status_code=500, detail="Anwendung ist nicht initialisiert")
    return zustand


STATIC = Path(__file__).parent / "static"


def create_app(
    *,
    kanton: str | None = None,
    jahr: int | None = None,
    basis: Path | str = Path("data"),
    haushalte: int | None = None,
    seed: int | None = None,
) -> FastAPI:
    """Baut die App; der Lauf wird im Lifespan einmal geladen (Startzeit)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.zustand = lade_zustand(
            kanton=kanton, jahr=jahr, basis=basis, haushalte=haushalte, seed=seed
        )
        yield

    app = FastAPI(title="Steuerbelastung und Steueraufkommen Schweiz", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def _validierungsfehler(
        _request: Request, ausnahme: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": _fehlertext(ausnahme.errors()),
                "fehler": [
                    {"feld": _deutsch(dict(eintrag)), "art": eintrag.get("type")}
                    for eintrag in ausnahme.errors()
                ],
            },
        )

    @app.exception_handler(SzenarioFehler)
    async def _szenariofehler(_request: Request, ausnahme: SzenarioFehler) -> JSONResponse:
        return JSONResponse(
            status_code=400, content={"detail": f"Szenario nicht anwendbar — {ausnahme}"}
        )

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/stand")
    def stand(request: Request) -> dict[str, Any]:
        zustand = _zustand(request)
        lauf = zustand.lauf
        belegt = [eintrag for eintrag in lauf.abgleich if eintrag.anker.status == "belegt"]
        return {
            "kanton": lauf.datenstand.kanton,
            "referenzjahr": lauf.datenstand.referenzjahr,
            "seed": lauf.bevoelkerung.seed,
            "haushalte": lauf.anzahl_haushalte,
            "personen": lauf.anzahl_personen,
            "hochrechnung_personen": lauf.bevoelkerung.hochrechnung_personen,
            "gewicht": lauf.bevoelkerung.gewicht,
            "datenstand_hash": datenstand_hash(lauf.datenstand, lauf.kalibrierung),
            "kalibrierungsstand": kalibrierungsstand(lauf.kalibrierung),
            "kalibrierung": zustand.basis_bericht["kalibrierung"],
            "quellen": zustand.basis_bericht["datenstand"]["quellen"],
            "anker": {
                "belegt": len(belegt),
                "ausserhalb": sum(1 for eintrag in belegt if eintrag.ausserhalb),
                "luecken": sum(1 for e in lauf.abgleich if e.anker.status == "luecke"),
                "kommend": sum(1 for e in lauf.abgleich if e.anker.status == "kommend"),
                "toleranz_anzeige": "±5 % je Anker (NFR-012)",
            },
            "gewinn_schwelle": chf_genau(lauf.gewinn_schwelle_chf),
            "start_dauer_sekunden": round(zustand.start_dauer_sekunden, 3),
            "budget_sekunden": ZIEL_SEKUNDEN,
            "referenzhardware": REFERENZHARDWARE,
            "stichprobe": False,
            "bezugsbasis": zustand.basis_bericht["bezugsbasis"],
            "inzidenz": zustand.basis_bericht["inzidenz"],
            "rundung": zustand.basis_bericht["rundung"],
            "einschraenkung": zustand.basis_bericht["einschraenkung"],
        }

    @app.get("/api/baseline")
    def baseline(request: Request) -> dict[str, Any]:
        return copy.deepcopy(_zustand(request).basis_bericht)

    @app.get("/api/gemeinden")
    def gemeinden(request: Request) -> dict[str, Any]:
        zustand = _zustand(request)
        return {
            "gemeinden": [
                {
                    "bfs_id": gemeinde.bfs_id,
                    "name": gemeinde.name,
                    "einkommen": gemeinde.einkommen,
                    "vermoegen": gemeinde.vermoegen,
                    "anteil": anteil,
                    "anteil_anzeige": f"{anteil * 100:.1f} % der Haushalte",
                }
                for gemeinde, anteil in zip(
                    zustand.gemeinden, zustand.gemeinde_anteile, strict=True
                )
            ]
        }

    @app.get("/api/szenario")
    def szenario_lesen(request: Request) -> dict[str, Any]:
        zustand = _zustand(request)
        with zustand.sperre:
            eingabe = zustand.szenario
            aenderung = _als_aenderung(eingabe) if eingabe is not None else None
        return _szenario_antwort(zustand.lauf.datenstand, eingabe, aenderung)

    @app.post("/api/szenario")
    def szenario_setzen(
        request: Request,
        eingabe: Annotated[SzenarioEingabe, Body()],
    ) -> dict[str, Any]:
        zustand = _zustand(request)
        with zustand.sperre:
            aenderung = _validiere_und_speichere(zustand, eingabe)
            gespeichert = zustand.szenario
        return _szenario_antwort(zustand.lauf.datenstand, gespeichert, aenderung)

    @app.post("/api/rechne")
    def rechne(
        request: Request,
        eingabe: Annotated[SzenarioEingabe | None, Body()] = None,
    ) -> dict[str, Any]:
        return _rechne(_zustand(request), eingabe)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


__all__ = ["AppZustand", "SzenarioEingabe", "create_app", "lade_zustand"]
