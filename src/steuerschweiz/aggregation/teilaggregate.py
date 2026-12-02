"""Additive Teilaggregate und Merge für den verteilten Browser-Lauf (Ticket #11.4).

Ein Web-Worker rechnet je Bevölkerungsssegment dieselben Engine-Funktionen wie
der Volllauf (:func:`steuerschweiz.engine.simuliere`,
:func:`~steuerschweiz.aggregation.messung.dezilaufkommen`,
:func:`~steuerschweiz.aggregation.metriken.dezil_summen`,
:func:`~steuerschweiz.aggregation.metriken.gruppen_summen`). Übertragen werden
nur die additiven Rohsummen; der Haupt-Thread summiert sie und bildet die
Metriken mit denselben Python-Funktionen wie :func:`vergleiche`. Damit gibt es
kein zweites Orakel und keine JS-Aggregationslogik (ADR-002).

Die Teilung ist nur dann exakt, wenn kein Rechenschritt über Haushalte
aggregiert. Das ist bei der Engine der Fall; das Interim-Vermögen
(:func:`steuerschweiz.engine.vermoegen.verteile_vermoegen`) ordnet dagegen über
den Rang der gesamten Bevölkerung zu und wird deshalb vor der Segmentierung
einmal global gerechnet und je Segment als explizites Array übergeben.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from typing import Any

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.daten import AnkerDatei
from steuerschweiz.daten.schema import Datenstand, Kalibrierung, SzenarioDatei
from steuerschweiz.engine import Bericht, InvariantenCache, Szenario, Totale, simuliere
from steuerschweiz.engine import (
    Bevoelkerung as EngineBevoelkerung,
)

from .messung import dezilaufkommen, messe_aus
from .metriken import (
    DezilSummen,
    GruppenSummen,
    Metriken,
    aufkommen_je_dezil,
    dezil_summen,
    dezile_aus_summen,
    einnahmen_vergleich,
    gruppen_aus_summen,
    gruppen_summen,
    summiere_dezil_summen,
    summiere_gruppen_summen,
)
from .szenario import (
    SzenarioErgebnis,
    aenderungsliste,
    datenstand_hash,
    engine_szenario,
    kalibrierungsstand,
)

Array = NDArray[np.float64]
IntArray = NDArray[np.int64]


@dataclass(frozen=True)
class Teilaggregat:
    """Rohsummen eines Segments; der Merge addiert sie im Haupt-Thread."""

    anzahl_haushalte: int
    totale_baseline: Totale
    totale_szenario: Totale
    dezile_baseline: tuple[float, ...]
    dezile_szenario: tuple[float, ...]
    dezil_summen: DezilSummen
    gruppen_summen: GruppenSummen

    def als_dict(self) -> dict[str, Any]:
        """JSON-fähige Fassung für die Worker-Antwort (keine Numpy-Typen)."""

        return {
            "anzahl_haushalte": self.anzahl_haushalte,
            "totale_baseline": _totale_als_dict(self.totale_baseline),
            "totale_szenario": _totale_als_dict(self.totale_szenario),
            "dezile_baseline": list(self.dezile_baseline),
            "dezile_szenario": list(self.dezile_szenario),
            "dezil_summen": _summen_als_dict(self.dezil_summen),
            "gruppen_summen": _summen_als_dict(self.gruppen_summen),
        }

    @classmethod
    def aus_dict(cls, inhalt: Mapping[str, Any]) -> Teilaggregat:
        """Baut das Teilaggregat aus der JSON-Antwort eines Workers."""

        return cls(
            anzahl_haushalte=int(inhalt["anzahl_haushalte"]),
            totale_baseline=_totale_aus_dict(inhalt["totale_baseline"]),
            totale_szenario=_totale_aus_dict(inhalt["totale_szenario"]),
            dezile_baseline=tuple(float(wert) for wert in inhalt["dezile_baseline"]),
            dezile_szenario=tuple(float(wert) for wert in inhalt["dezile_szenario"]),
            dezil_summen=_summen_aus_dict(DezilSummen, inhalt["dezil_summen"]),
            gruppen_summen=_summen_aus_dict(GruppenSummen, inhalt["gruppen_summen"]),
        )


def _totale_als_dict(totale: Totale) -> dict[str, float]:
    return {feld.name: float(getattr(totale, feld.name)) for feld in fields(Totale)}


def _totale_aus_dict(inhalt: Mapping[str, Any]) -> Totale:
    return Totale(**{name: float(wert) for name, wert in inhalt.items()})


def _summen_als_dict(summen: DezilSummen | GruppenSummen) -> dict[str, Any]:
    return {
        feld.name: (
            float(getattr(summen, feld.name))
            if feld.name == "schwelle"
            else np.asarray(getattr(summen, feld.name)).tolist()
        )
        for feld in fields(type(summen))
    }


def _summen_aus_dict(
    typ: type[DezilSummen] | type[GruppenSummen], inhalt: Mapping[str, Any]
) -> Any:
    werte: dict[str, Any] = {}
    for feld in fields(typ):
        wert = inhalt[feld.name]
        if feld.name == "schwelle":
            werte[feld.name] = float(wert)
        else:
            dtype = np.int64 if "int" in np.asarray(wert).dtype.name else np.float64
            werte[feld.name] = np.asarray(wert, dtype=dtype)
    return typ(**werte)


def summiere_totale(teile: Sequence[Totale]) -> Totale:
    """Addiert die Totalzeilen mehrerer Segmente."""

    if not teile:
        return Totale(**{feld.name: 0.0 for feld in fields(Totale)})
    return Totale(
        **{
            feld.name: float(sum(getattr(teil, feld.name) for teil in teile))
            for feld in fields(Totale)
        }
    )


def summiere_dezile(teile: Sequence[Sequence[float]]) -> tuple[float, ...]:
    """Addiert die Dezilaufkommen mehrerer Segmente."""

    if not teile:
        return (0.0,) * 10
    ergebnis = np.zeros(len(teile[0]), dtype=np.float64)
    for teil in teile:
        ergebnis += np.asarray(teil, dtype=np.float64)
    return tuple(float(wert) for wert in ergebnis)


def berechne_teilaggregat(
    datenstand: Datenstand,
    eingabe: EngineBevoelkerung,
    gewichte: Array,
    dezile: IntArray,
    typen: IntArray,
    typ_anzahl: int,
    engineszenario: Szenario,
    *,
    schwelle: float,
    cache: InvariantenCache | None = None,
    basis_bericht: Bericht | None = None,
) -> Teilaggregat:
    """Rechnet ein Segment und liefert die additiven Teilaggregate.

    Baseline und Szenario laufen über :func:`simuliere` mit demselben Cache;
    die invarianten Blöcke des Segments werden damit einmal gehalten
    (ADR-002-Amendment). ``basis_bericht`` erlaubt dem Worker, die einmal
    geladene Baseline wiederzuverwenden. Gewichte, Dezile und Typen sind die
    Generatorfelder des Segments.
    """

    basis: Bericht = (
        basis_bericht
        if basis_bericht is not None
        else simuliere(Szenario.baseline(), datenstand, eingabe, cache=cache)
    )
    szenario: Bericht = simuliere(engineszenario, datenstand, eingabe, cache=cache)
    satz = datenstand.verrechnungssteuer.satz_anteil
    totale_baseline = Totale.aus(basis.haushalte, gewichte, verrechnungssteuer_satz=satz)
    totale_szenario = Totale.aus(szenario.haushalte, gewichte, verrechnungssteuer_satz=satz)
    personen = eingabe.personen
    return Teilaggregat(
        anzahl_haushalte=int(eingabe.anzahl),
        totale_baseline=totale_baseline,
        totale_szenario=totale_szenario,
        dezile_baseline=dezilaufkommen(basis, dezile, gewichte),
        dezile_szenario=dezilaufkommen(szenario, dezile, gewichte),
        dezil_summen=dezil_summen(basis.haushalte, szenario.haushalte, dezile, personen),
        gruppen_summen=gruppen_summen(
            szenario.haushalte.verfuegbar - basis.haushalte.verfuegbar,
            basis.haushalte.verfuegbar,
            dezile,
            typen,
            typ_anzahl,
            schwelle=schwelle,
        ),
    )


def fuehre_zusammen(
    *,
    datenstand: Datenstand,
    anker: AnkerDatei,
    kalibrierung: Kalibrierung | None,
    szenario: SzenarioDatei,
    teile: Sequence[Teilaggregat],
    typ_namen: Sequence[str],
) -> SzenarioErgebnis:
    """Merged die Worker-Teilaggregate zum vollen Szenario-Ergebnis.

    Der Merge ruft dieselben Python-Funktionen wie :func:`vergleiche`; die
    Abweichung zum Volllauf bleibt im NFR-001-Massstab (CHF 0.01).
    """

    if not teile:
        raise ValueError("Merge: mindestens ein Teilaggregat erwartet")
    engineszenario = engine_szenario(szenario, datenstand)
    wirksam = engineszenario.anwenden(datenstand)

    totale_baseline = summiere_totale([teil.totale_baseline for teil in teile])
    totale_szenario = summiere_totale([teil.totale_szenario for teil in teile])
    dezile_baseline = summiere_dezile([teil.dezile_baseline for teil in teile])
    dezile_szenario = summiere_dezile([teil.dezile_szenario for teil in teile])
    basis = messe_aus(datenstand, anker, totale_baseline, dezile_baseline)
    messung = messe_aus(
        datenstand,
        anker,
        totale_szenario,
        dezile_szenario,
        szenario_steuerfuesse=wirksam.steuerfuesse,
    )
    gruppen = summiere_gruppen_summen([teil.gruppen_summen for teil in teile])
    metriken = Metriken(
        einnahmen=einnahmen_vergleich(basis.kennzahlen, messung.kennzahlen),
        dezile=dezile_aus_summen(summiere_dezil_summen([teil.dezil_summen for teil in teile])),
        gewinn_verlierer=gruppen_aus_summen(gruppen, typ_namen),
        aufkommen_baseline=aufkommen_je_dezil(dezile_baseline),
        aufkommen_szenario=aufkommen_je_dezil(dezile_szenario),
    )
    return SzenarioErgebnis(
        szenario=szenario,
        bericht=None,
        messung=messung,
        metriken=metriken,
        aenderungen=aenderungsliste(szenario, datenstand),
        datenstand_hash=datenstand_hash(datenstand, kalibrierung),
        kalibrierungsstand=kalibrierungsstand(kalibrierung),
        basis=basis,
    )


__all__ = [
    "Teilaggregat",
    "berechne_teilaggregat",
    "fuehre_zusammen",
    "summiere_dezile",
    "summiere_totale",
]
