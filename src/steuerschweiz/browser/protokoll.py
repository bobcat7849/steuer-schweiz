"""Worker-Protokoll: Segment-Transfer einmalig, Anfragen ohne Bevölkerung.

Naht für Ticket #11.5: Beim Start gehen die Bevölkerungs-Arrays je Segment
**einmal** als transferable ArrayBuffers in den Worker und bleiben dort. Jede
weitere Anfrage enthält nur die Szenario-Parameter; keine Anfrage schreibt in
die Segment-Arrays. Übertragen werden ausschliesslich die Arrays, die die
Engine und die Metriken lesen (``ENGINE_FELDER`` plus ``gewicht``/``typ``).

Dieses Modul ist die Python-Fassung des Protokolls; ``pyodide-worker.js``
spiegelt dieselben Feldnamen und überträgt bei ``segment_nachricht`` die
ArrayBuffers, bei ``anfrage`` keine Arrays.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray

from steuerschweiz.aggregation.lauf import Quelle
from steuerschweiz.bevoelkerung import als_engine_eingabe
from steuerschweiz.engine import Bevoelkerung as EngineBevoelkerung
from steuerschweiz.engine.vermoegen import verteile_vermoegen

Array = NDArray[np.float64]
IntArray = NDArray[np.int64]

ENGINE_FELDER: tuple[str, ...] = (
    "einkommen",
    "uebrige_einkuenfte",
    "erwerbsstatus",
    "verheiratet",
    "kinder",
    "gemeinde",
    "dezil",
    "vermoegen",
)
"""Array-Felder der Engine-Eingabe, die ein Segment überträgt."""

METRIK_FELDER: tuple[str, ...] = ("gewicht", "typ")
"""Zusätzliche Generatorfelder für Hochrechnung und Metrik (c)."""

SEGMENT_FELDER: tuple[str, ...] = (*ENGINE_FELDER, *METRIK_FELDER)


class ProtokollFehler(ValueError):
    """Nachricht verletzt das Worker-Protokoll (z. B. Arrays in einer Anfrage)."""


def _als_array(wert: Any, dtype: Any) -> NDArray[Any]:
    """Numpy-Array aus Python-Liste, Buffer, Deskriptor oder Pyodide-``JsProxy``."""

    if isinstance(wert, Mapping) and "daten" in wert:
        daten = wert["daten"]
        nach_python = getattr(daten, "to_py", None)
        if callable(nach_python):
            daten = nach_python()
        return np.frombuffer(bytes(cast(Any, daten)), dtype=dtype).reshape(tuple(wert["shape"]))
    nach_python = getattr(wert, "to_py", None)
    if callable(nach_python):
        wert = nach_python()
    return np.asarray(wert, dtype=dtype)


_DTYPE_NAMEN = {
    np.dtype(np.float64): "float64",
    np.dtype(np.int64): "int64",
    np.dtype(np.bool_): "bool",
}


def _deskriptor(array: NDArray[Any]) -> dict[str, Any]:
    """Rohbytes plus dtype/Form; die JS-Seite baut daraus ein TypedArray."""

    return {
        "dtype": _DTYPE_NAMEN[array.dtype],
        "shape": list(array.shape),
        "daten": np.ascontiguousarray(array).tobytes(),
    }


@dataclass(frozen=True)
class Segment:
    """Ein zusammenhängender Haushaltsausschnitt als Engine-Eingabe."""

    eingabe: EngineBevoelkerung
    gewicht: Array
    typ: IntArray

    @property
    def anzahl(self) -> int:
        return int(self.eingabe.anzahl)

    def arrays(self) -> dict[str, NDArray[Any]]:
        """Alle übertragenen Arrays in fester Reihenfolge (dtype bleibt erhalten)."""

        werte: dict[str, NDArray[Any]] = {
            feld: np.ascontiguousarray(getattr(self.eingabe, feld)) for feld in ENGINE_FELDER
        }
        werte["gewicht"] = np.ascontiguousarray(self.gewicht)
        werte["typ"] = np.ascontiguousarray(self.typ)
        return werte

    @classmethod
    def aus_nachricht(cls, nachricht: Mapping[str, Any]) -> Segment:
        """Baut das Segment aus dem Nachrichten-Dict (dtype/Form geprüft)."""

        nach_python = getattr(nachricht, "to_py", None)
        if callable(nach_python):
            nachricht = cast(Mapping[str, Any], nach_python())
        arrays = nachricht.get("arrays")
        if not isinstance(arrays, Mapping):
            raise ProtokollFehler("Segment-Nachricht braucht das Feld 'arrays'")
        fehlend = [feld for feld in SEGMENT_FELDER if feld not in arrays]
        if fehlend:
            raise ProtokollFehler(f"Segment-Nachricht: Arrays fehlen: {', '.join(fehlend)}")
        eingabe = EngineBevoelkerung(
            einkommen=_als_array(arrays["einkommen"], np.float64),
            uebrige_einkuenfte=_als_array(arrays["uebrige_einkuenfte"], np.float64),
            erwerbsstatus=_als_array(arrays["erwerbsstatus"], np.int64),
            verheiratet=_als_array(arrays["verheiratet"], np.bool_),
            kinder=_als_array(arrays["kinder"], np.int64),
            gemeinde=_als_array(arrays["gemeinde"], np.int64),
            dezil=_als_array(arrays["dezil"], np.int64),
            vermoegen=_als_array(arrays["vermoegen"], np.float64),
        )
        anzahl = eingabe.anzahl
        for feld in ("gewicht", "typ"):
            if len(_als_array(arrays[feld], np.float64)) != anzahl:
                raise ProtokollFehler(f"Segment-Nachricht: {feld} passt nicht zur Haushaltszahl")
        return cls(
            eingabe=eingabe,
            gewicht=_als_array(arrays["gewicht"], np.float64),
            typ=_als_array(arrays["typ"], np.int64),
        )


def segment_nachricht(segment: Segment) -> dict[str, Any]:
    """Erste Nachricht je Worker: ArrayBuffers, kein Szenario."""

    return {"typ": "segment", "arrays": segment.arrays()}


def segment_transfer(segment: Segment) -> dict[str, Any]:
    """Erste Nachricht für die JS-Seite: Rohbytes je Array (transferierbar)."""

    return {
        "typ": "segment",
        "arrays": {feld: _deskriptor(array) for feld, array in segment.arrays().items()},
    }


def transfer_liste(segment: Segment) -> tuple[str, ...]:
    """Namen der ArrayBuffers, die ``postMessage`` als transferable erhält.

    Die JS-Seite bildet die Namen auf ``array.buffer`` ab; ein Eintrag je
    übertragenem Array. Ein Skalar (ndim 0) hat keinen übertragbaren Buffer und
    wird deshalb abgelehnt, statt still in der Liste zu erscheinen.
    """

    roh: dict[str, Any] = {feld: getattr(segment.eingabe, feld) for feld in ENGINE_FELDER}
    roh["gewicht"] = segment.gewicht
    roh["typ"] = segment.typ
    skalare = [feld for feld in SEGMENT_FELDER if np.ndim(roh[feld]) < 1]
    if skalare:
        raise ProtokollFehler(
            f"transfer_liste: nur Arrays mit ndim ≥ 1, Skalare: {', '.join(skalare)}"
        )
    return SEGMENT_FELDER


def anfrage(szenario: Mapping[str, Any] | None, *, kennung: int = 0) -> dict[str, Any]:
    """Folge-Anfrage: nur Szenario-Parameter, nie Bevölkerungs-Arrays."""

    return {
        "typ": "rechne",
        "kennung": kennung,
        "szenario": None if szenario is None else dict(szenario),
    }


def pruefe_anfrage(nachricht: Mapping[str, Any]) -> None:
    """Lehnt Anfragen mit Bevölkerungsdaten ab (Transfer nur beim Start)."""

    if nachricht.get("typ") != "rechne":
        raise ProtokollFehler("Anfrage: typ muss 'rechne' sein")
    if "arrays" in nachricht or "transfer" in nachricht:
        raise ProtokollFehler(
            "Anfrage: Bevölkerungs-Arrays gehören nur in die erste Segment-Nachricht"
        )


def segmentiere(quelle: Quelle, anzahl: int) -> tuple[Segment, ...]:
    """Teilt die Bevölkerung in ``anzahl`` zusammenhängende Segmente.

    Das Interim-Vermögen hängt vom Rang in der **gesamten** Bevölkerung ab
    (:func:`~steuerschweiz.engine.vermoegen.verteile_vermoegen`); es wird
    deshalb einmal global gerechnet und je Segment als explizites Array
    übergeben. Nur so ist der Segment-Lauf exakt der Volllauf.
    """

    if anzahl < 1:
        raise ValueError("segmentiere: anzahl muss mindestens 1 sein")
    bevoelkerung = quelle.bevoelkerung
    eingabe = als_engine_eingabe(bevoelkerung)
    brutto = eingabe.einkommen.sum(axis=1) + eingabe.uebrige_einkuenfte.sum(axis=1)
    vermoegen = verteile_vermoegen(brutto, quelle.datenstand.vermoegensverteilung)
    eingabe = replace(eingabe, vermoegen=vermoegen)

    haushalte = bevoelkerung.haushalte
    indizes = np.array_split(np.arange(len(haushalte.typ)), anzahl)
    segmente: list[Segment] = []
    for index in indizes:
        pos = np.asarray(index, dtype=np.int64)
        segmente.append(
            Segment(
                eingabe=EngineBevoelkerung(
                    einkommen=np.ascontiguousarray(eingabe.einkommen[pos]),
                    uebrige_einkuenfte=np.ascontiguousarray(eingabe.uebrige_einkuenfte[pos]),
                    erwerbsstatus=np.ascontiguousarray(eingabe.erwerbsstatus[pos]),
                    verheiratet=np.ascontiguousarray(eingabe.verheiratet[pos]),
                    kinder=np.ascontiguousarray(eingabe.kinder[pos]),
                    gemeinde=np.ascontiguousarray(eingabe.gemeinde[pos]),
                    dezil=np.ascontiguousarray(eingabe.dezil[pos]),
                    vermoegen=np.ascontiguousarray(vermoegen[pos]),
                ),
                gewicht=np.ascontiguousarray(haushalte.gewicht[pos]),
                typ=np.ascontiguousarray(haushalte.typ[pos]),
            )
        )
    return tuple(segmente)


__all__ = [
    "ENGINE_FELDER",
    "METRIK_FELDER",
    "SEGMENT_FELDER",
    "ProtokollFehler",
    "Segment",
    "anfrage",
    "pruefe_anfrage",
    "segment_nachricht",
    "segment_transfer",
    "segmentiere",
    "transfer_liste",
]
