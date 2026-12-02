"""Bevölkerungs-Cache als NPZ plus Sidecar (Ticket #11.2, OD-08).

Der Cache ist die einmal erzeugte Engine-Eingabe samt den Generator-
Haushaltsfeldern, die :func:`~steuerschweiz.aggregation.szenario.vergleiche`
direkt liest. Er ersetzt beim Start die 5,06 s Erzeugung durch Laden
(gh-pages-vorschlag.md §9.1), ohne die Engine oder die Personenliste zu
speichern.

Array-Satz (n = Haushalte). Die Personenliste wird nur als Zähler gebraucht
(``aggregation/lauf.py:110``); ihre Felder werden beim Laden aus den
Haushaltsfeldern rekonstruiert.

======================  ==============  ==================================================
Feld                    Form/Dtype      Gelesen von
======================  ==============  ==================================================
``einkommen``           (n,) float64    ``generator.py:53``, ``adapter.py:91``
``uebrige_einkuenfte``  (n,) float64    ``generator.py:54``, ``adapter.py:91``
``erwerbsstatus``       (n, 2) int64    ``adapter.py:85–88``, ``engine/eingabe.py:49``
``kinder``              (n,) int64      ``adapter.py:97–103``, ``szenario.py:365``
``gemeinde``            (n,) int64      ``adapter.py:103``
``dezil``               (n,) int64      ``adapter.py:104``, ``messung.py:78``, ``szenario.py:372``
``erwachsene``          (n,) int64      ``adapter.py:87–92``, ``szenario.py:365``
``typ``                 (n,) int64      ``szenario.py:366,374``
``gewicht``             (n,) float64    ``messung.py:68``
``dezilgrenzen``        (9,) float64    ``Bevoelkerung.dezilgrenzen`` (nicht in ``vergleiche``)
``personen_anzahl``     () int64        ``aggregation/lauf.py:110`` (nur Zähler)
======================  ==============  ==================================================

``verheiratet``, ``personen.haushalt``, ``personen.kind``, ``personen.zivilstand``
und die Personen-Erwerbsstatus werden beim Laden deterministisch abgeleitet;
``ziel_dezil``, ``aequivalenzeinkommen``, ``spitzenschwanz`` und
``personen.alter`` braucht ``vergleiche`` nicht und werden als neutrale
Platzhalter geführt (der Cache ist eine Eingabe für ``vergleiche``, kein
vollständiges Generator-Protokoll).

Grösse der Referenzbevölkerung (ZH 2025, 700'000 Haushalte, 1'531'449
Personen, Sandbox 2026-12-02): roh 56,0 MB → komprimiert 13,5 MB (24 %);
Laufzeit des Exports inklusive Erzeugung 8,3 s. Messung reproduzierbar mit
``uv run python scripts/export_bevoelkerung_npz.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

import numpy as np
import numpy.typing as npt
import yaml
from pydantic import Field

from ..daten.lader import Dateifehler, lade_yaml
from ..daten.schema import Jahr, KantonCode, Streng
from ..erwerbsstatus import NICHTERWERBSTATIG
from .adapter import als_engine_eingabe
from .generator import Bevoelkerung, Haushalte, Personen

FELDER: tuple[str, ...] = (
    "einkommen",
    "uebrige_einkuenfte",
    "erwerbsstatus",
    "kinder",
    "gemeinde",
    "dezil",
    "erwachsene",
    "typ",
    "gewicht",
    "dezilgrenzen",
    "personen_anzahl",
)
"""Alle Pflichtfelder des NPZ; Reihenfolge = Schreibreihenfolge."""

_SIDE_FORMAT = "steuerschweiz-bevoelkerung"


class NpzFehler(ValueError):
    """NPZ oder Sidecar fehlen, sind unvollständig oder passen nicht zusammen."""


class BevoelkerungSidecar(Streng):
    """Provenienz des Bevölkerungs-Cache (NFR-004, FR-030).

    ``datenstand_hash`` und ``kalibrierungsstand`` kommen aus
    :mod:`steuerschweiz.aggregation.szenario`; der Lader vergleicht den Hash
    mit dem geladenen Datenstand und bricht bei Abweichung ab. ``parameter_hash``
    gibt es hier nicht: das ist der Hash der Szenario-Parameter, und eine
    Bevölkerung hat keine.
    """

    format: Literal["steuerschweiz-bevoelkerung"] = _SIDE_FORMAT
    format_version: Literal[1] = 1
    datei: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    kanton: KantonCode
    referenzjahr: Jahr
    seed: int = Field(ge=0)
    anzahl_haushalte: int = Field(gt=0)
    anzahl_personen: int = Field(gt=0)
    hochrechnung_personen: int = Field(gt=0)
    gemeinde_quelle: str = Field(min_length=1)
    datenstand_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    kalibrierungsstand: str = Field(min_length=1)
    erzeugt_am: datetime


@dataclass(frozen=True)
class NpzErgebnis:
    """Was ein Export geschrieben hat, samt gemessener Grössen."""

    sidecar: BevoelkerungSidecar
    roh_bytes: int
    datei_bytes: int


@dataclass(frozen=True)
class NpzArtefakt:
    """Geladener Cache: Bevölkerung und geprüfter Sidecar."""

    bevoelkerung: Bevoelkerung
    sidecar: BevoelkerungSidecar


def seitenwagen(pfad: Path | str) -> Path:
    """Sidecar-Pfad neben der NPZ (gleicher Stamm, Endung ``.yaml``)."""

    return Path(pfad).with_suffix(".yaml")


def _arrays(bevoelkerung: Bevoelkerung) -> dict[str, npt.NDArray]:
    haushalte = bevoelkerung.haushalte
    # Der Erwerbsstatus je Erwachsenem ist die einzige Personeninformation,
    # die der Adapter braucht; er kommt aus demselben Adapter wie beim Lauf und
    # wird beim Laden wieder auf die Personenliste verteilt.
    status = als_engine_eingabe(bevoelkerung).erwerbsstatus
    return {
        "einkommen": haushalte.einkommen,
        "uebrige_einkuenfte": haushalte.uebrige_einkuenfte,
        "erwerbsstatus": status,
        "kinder": haushalte.kinder,
        "gemeinde": haushalte.gemeinde,
        "dezil": haushalte.dezil,
        "erwachsene": haushalte.erwachsene,
        "typ": haushalte.typ,
        "gewicht": haushalte.gewicht,
        "dezilgrenzen": np.asarray(bevoelkerung.dezilgrenzen, dtype=np.float64),
        "personen_anzahl": np.asarray(len(bevoelkerung.personen.alter), dtype=np.int64),
    }


def exportiere(
    bevoelkerung: Bevoelkerung,
    pfad: Path | str,
    *,
    datenstand_hash: str,
    kalibrierungsstand: str,
    sidecar_pfad: Path | str | None = None,
    erzeugt_am: datetime | None = None,
) -> NpzErgebnis:
    """Schreibt NPZ und Sidecar; gleicher Seed und gleiche Arrays → gleiche Bytes.

    Die Sidecar-SHA-256 steht über den NPZ-Bytes, damit der Lader ein
    beschädigtes oder falsch gepaartes Artefakt erkennt (NFR-004).
    """

    ziel = Path(pfad)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    arrays = _arrays(bevoelkerung)
    # Reihenfolge aus FELDER halten, damit das Archiv reproduzierbar bleibt.
    np.savez_compressed(
        ziel,
        einkommen=arrays["einkommen"],
        uebrige_einkuenfte=arrays["uebrige_einkuenfte"],
        erwerbsstatus=arrays["erwerbsstatus"],
        kinder=arrays["kinder"],
        gemeinde=arrays["gemeinde"],
        dezil=arrays["dezil"],
        erwachsene=arrays["erwachsene"],
        typ=arrays["typ"],
        gewicht=arrays["gewicht"],
        dezilgrenzen=arrays["dezilgrenzen"],
        personen_anzahl=arrays["personen_anzahl"],
    )
    inhalt = ziel.read_bytes()
    sidecar = BevoelkerungSidecar(
        datei=ziel.name,
        sha256=sha256(inhalt).hexdigest(),
        kanton=bevoelkerung.kanton,
        referenzjahr=bevoelkerung.referenzjahr,
        seed=bevoelkerung.seed,
        anzahl_haushalte=len(bevoelkerung.haushalte.typ),
        anzahl_personen=len(bevoelkerung.personen.alter),
        hochrechnung_personen=bevoelkerung.hochrechnung_personen,
        gemeinde_quelle=bevoelkerung.gemeinde_quelle,
        datenstand_hash=datenstand_hash,
        kalibrierungsstand=kalibrierungsstand,
        erzeugt_am=erzeugt_am or datetime.now().astimezone(),
    )
    neben = Path(sidecar_pfad) if sidecar_pfad is not None else seitenwagen(ziel)
    neben.write_text(
        yaml.safe_dump(sidecar.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return NpzErgebnis(
        sidecar=sidecar,
        roh_bytes=sum(int(array.nbytes) for array in arrays.values()),
        datei_bytes=len(inhalt),
    )


def _lies_sidecar(pfad: Path | str, sidecar_pfad: Path | str | None) -> BevoelkerungSidecar:
    ziel = Path(pfad)
    neben = Path(sidecar_pfad) if sidecar_pfad is not None else seitenwagen(ziel)
    sidecar, fehler = lade_yaml(neben, BevoelkerungSidecar)
    if fehler:
        raise NpzFehler(_fehlertext(fehler))
    if sidecar is None:  # lade_yaml meldet eine fehlende Datei bereits
        raise NpzFehler(f"{neben}: Sidecar fehlt")
    return sidecar


def _fehlertext(fehler: list[Dateifehler]) -> str:
    return "Sidecar ungültig:\n" + "\n".join(str(eintrag) for eintrag in fehler)


def lade_sidecar(pfad: Path | str, sidecar_pfad: Path | str | None = None) -> BevoelkerungSidecar:
    """Liest und prüft nur den Sidecar (Kanton/Jahr für den Datenstand)."""

    return _lies_sidecar(pfad, sidecar_pfad)


def _pruefe_form(name: str, array: npt.NDArray, *, dtype: type, ndim: int) -> None:
    if array.dtype != np.dtype(dtype):
        raise NpzFehler(f"{name}: dtype {array.dtype}, erwartet {np.dtype(dtype)}")
    if array.ndim != ndim:
        raise NpzFehler(f"{name}: {array.ndim} Dimensionen, erwartet {ndim}")


def lade(
    pfad: Path | str,
    *,
    sidecar_pfad: Path | str | None = None,
    erwarteter_datenstand_hash: str | None = None,
) -> NpzArtefakt:
    """Lädt NPZ und Sidecar, prüft Hashes und rekonstruiert die Bevölkerung.

    Bricht ab, wenn der Sidecar fehlt oder unvollständig ist, die SHA-256 nicht
    zu den NPZ-Bytes passt, ein Pflichtarray fehlt oder einen falschen
    dtype/Form hat, oder ``erwarteter_datenstand_hash`` vom Sidecar abweicht.
    """

    ziel = Path(pfad)
    sidecar = _lies_sidecar(ziel, sidecar_pfad)
    if sidecar.datei != ziel.name:
        raise NpzFehler(
            f"Sidecar {sidecar.datei} passt nicht zur Datei {ziel.name} (falsch gepaart)"
        )
    if not ziel.is_file():
        raise NpzFehler(f"{ziel}: NPZ fehlt")
    ist_hash = sha256(ziel.read_bytes()).hexdigest()
    if ist_hash != sidecar.sha256:
        raise NpzFehler(
            f"{ziel}: SHA-256 {ist_hash[:12]}… weicht vom Sidecar "
            f"{sidecar.sha256[:12]}… ab (NPZ beschädigt oder falsch gepaart)"
        )
    if (
        erwarteter_datenstand_hash is not None
        and erwarteter_datenstand_hash != sidecar.datenstand_hash
    ):
        raise NpzFehler(
            "Bevölkerungs-Cache gehört zu einem anderen Datenstand: Sidecar "
            f"{sidecar.datenstand_hash[:12]}…, Daten {erwarteter_datenstand_hash[:12]}… "
            "(Cache neu exportieren)"
        )

    with np.load(ziel, allow_pickle=False) as archiv:
        vorhanden = set(archiv.files)
        fehlend = set(FELDER) - vorhanden
        fremd = vorhanden - set(FELDER)
        if fehlend:
            raise NpzFehler(f"{ziel}: Pflichtfelder fehlen: {sorted(fehlend)}")
        if fremd:
            raise NpzFehler(f"{ziel}: unbekannte Felder: {sorted(fremd)}")
        arrays = {name: archiv[name] for name in FELDER}

    _pruefe_form("einkommen", arrays["einkommen"], dtype=np.float64, ndim=1)
    _pruefe_form("uebrige_einkuenfte", arrays["uebrige_einkuenfte"], dtype=np.float64, ndim=1)
    _pruefe_form("erwerbsstatus", arrays["erwerbsstatus"], dtype=np.int64, ndim=2)
    _pruefe_form("kinder", arrays["kinder"], dtype=np.int64, ndim=1)
    _pruefe_form("gemeinde", arrays["gemeinde"], dtype=np.int64, ndim=1)
    _pruefe_form("dezil", arrays["dezil"], dtype=np.int64, ndim=1)
    _pruefe_form("erwachsene", arrays["erwachsene"], dtype=np.int64, ndim=1)
    _pruefe_form("typ", arrays["typ"], dtype=np.int64, ndim=1)
    _pruefe_form("gewicht", arrays["gewicht"], dtype=np.float64, ndim=1)
    _pruefe_form("dezilgrenzen", arrays["dezilgrenzen"], dtype=np.float64, ndim=1)
    _pruefe_form("personen_anzahl", arrays["personen_anzahl"], dtype=np.int64, ndim=0)

    bevoelkerung = _baue(arrays, sidecar)
    return NpzArtefakt(bevoelkerung=bevoelkerung, sidecar=sidecar)


def _baue(arrays: dict[str, npt.NDArray], sidecar: BevoelkerungSidecar) -> Bevoelkerung:
    n = len(arrays["typ"])
    for name in (
        "einkommen",
        "uebrige_einkuenfte",
        "kinder",
        "gemeinde",
        "dezil",
        "erwachsene",
        "gewicht",
    ):
        if len(arrays[name]) != n:
            raise NpzFehler(f"{name}: {len(arrays[name])} statt {n} Haushalte")
    if arrays["erwerbsstatus"].shape != (n, 2):
        raise NpzFehler("erwerbsstatus: Form muss (n, 2) sein")
    personen_anzahl = int(arrays["personen_anzahl"])
    if len(arrays["dezilgrenzen"]) != 9:
        raise NpzFehler("dezilgrenzen: neun Grenzen erwartet")
    if sidecar.anzahl_haushalte != n:
        raise NpzFehler(f"Sidecar nennt {sidecar.anzahl_haushalte} Haushalte, NPZ enthält {n}")
    if sidecar.anzahl_personen != personen_anzahl:
        raise NpzFehler(
            f"Sidecar nennt {sidecar.anzahl_personen} Personen, NPZ enthält {personen_anzahl}"
        )

    erwachsene = arrays["erwachsene"]
    kinder = arrays["kinder"]
    anzahl = erwachsene + kinder
    if int(anzahl.sum()) != personen_anzahl:
        raise NpzFehler(
            f"Haushaltsfelder ergeben {int(anzahl.sum())} Personen, NPZ nennt {personen_anzahl}"
        )
    # ``np.repeat`` rechnet auf wasm32 (Pyodide) intern mit int32; int64-
    # Wiederholungen sind dort nicht sicher castbar. Über ``np.intp`` bauen und
    # erst danach auf den Schema-Dtype heben — nativ identisch.
    anzahl_intp = anzahl.astype(np.intp)
    haushalt = np.repeat(np.arange(n, dtype=np.intp), anzahl_intp).astype(np.int64, copy=False)
    beginn = np.repeat(np.cumsum(anzahl_intp) - anzahl_intp, anzahl_intp).astype(
        np.int64, copy=False
    )
    position = np.arange(personen_anzahl, dtype=np.intp) - beginn.astype(np.intp)
    kind = position >= erwachsene[haushalt]
    verheiratet = erwachsene == 2
    personen_status = np.full(personen_anzahl, NICHTERWERBSTATIG, dtype=np.int64)
    erwachsen = ~kind
    personen_status[erwachsen] = arrays["erwerbsstatus"][haushalt[erwachsen], position[erwachsen]]
    haushalte = Haushalte(
        typ=arrays["typ"],
        gemeinde=arrays["gemeinde"],
        ziel_dezil=np.zeros(n, dtype=np.int64),
        dezil=arrays["dezil"],
        erwachsene=erwachsene,
        kinder=kinder,
        aequivalenzeinkommen=np.zeros(n, dtype=np.float64),
        einkommen=arrays["einkommen"],
        uebrige_einkuenfte=arrays["uebrige_einkuenfte"],
        spitzenschwanz=np.zeros(n, dtype=np.bool_),
        gewicht=arrays["gewicht"],
    )
    personen = Personen(
        haushalt=haushalt,
        alter=np.zeros(personen_anzahl, dtype=np.int64),
        erwerbsstatus=personen_status,
        zivilstand=np.where(verheiratet[haushalt] & ~kind, 1, 0).astype(np.int64),
        kind=kind,
    )
    return Bevoelkerung(
        kanton=sidecar.kanton,
        referenzjahr=sidecar.referenzjahr,
        seed=sidecar.seed,
        haushalte=haushalte,
        personen=personen,
        dezilgrenzen=tuple(float(wert) for wert in arrays["dezilgrenzen"]),
        gewicht=float(arrays["gewicht"][0]) if n else 0.0,
        hochrechnung_personen=sidecar.hochrechnung_personen,
        gemeinde_quelle=sidecar.gemeinde_quelle,
    )


__all__ = [
    "FELDER",
    "BevoelkerungSidecar",
    "NpzArtefakt",
    "NpzErgebnis",
    "NpzFehler",
    "exportiere",
    "lade",
    "lade_sidecar",
    "seitenwagen",
]
