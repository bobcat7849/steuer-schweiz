"""Kalibrierungsverfahren: Hebel-Iteration gegen die Anker-Tafel (FR-016(f), NFR-012).

Der Lauf kalibriert ausschliesslich über Modell-Inputs (OD-04, A-024):

1. **Einkommensverteilung** — ein Skalierungsfaktor auf die Dezil-Mittel und
   -Medians (FR-009). Er verschiebt Einkommen und Steuern gemeinsam. Zielanker
   ist die direkte Bundessteuer der natürlichen Personen; Kantons- und
   Gemeindesteuer bewegen sich mit, bleiben aber Struktur-Offset (A-024) und
   werden nicht mit Faktor-Gewalt verschoben.
2. **MWST-Satzgruppen** — je Satzgruppe ein Skalierungsfaktor auf die
   Konsumquoten (A-006), Zielanker ist die eigene MWST-Ankerzeile.

Die Iteration läuft in 1-%-Schritten (``iteration.iteriere``) und schreibt je
ausgewerteter Stufe Hebel, Faktor und Abweichungen ins Protokoll. Der Endlauf
misst alle Anker erneut mit denselben Funktionen wie ``uv run simuliere``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from time import perf_counter

import numpy as np

from steuerschweiz.aggregation.messung import Messung, messe
from steuerschweiz.bevoelkerung import (
    Bevoelkerung,
    GeneratorDaten,
    als_engine_eingabe,
    erzeuge,
    lade_generator_daten,
)
from steuerschweiz.daten import AnkerDatei, Datenstand, lade_anker, lade_daten
from steuerschweiz.daten.schema import (
    SATZGRUPPEN,
    Ankerbefund,
    Hebel,
    HebelId,
    Kalibrierung,
    Protokollzeile,
    Satzgruppe,
)
from steuerschweiz.engine import Szenario, simuliere
from steuerschweiz.engine.bericht import Bericht as EngineBericht
from steuerschweiz.engine.mwst import berechne_mwst
from steuerschweiz.kalibrierung.anwenden import (
    skaliere_konsumquoten,
    skalierte_eingaben,
)
from steuerschweiz.kalibrierung.iteration import HebelZiel, IterationsErgebnis, iteriere

ZIELNAMEN: dict[HebelId, str] = {
    "einkommensverteilung": "direkte_bundessteuer",
    "konsumquote_normal": "mwst_normal",
    "konsumquote_reduktion": "mwst_reduktion",
    "konsumquote_sonder": "mwst_sonder",
}
"""Ersatz-Ankername je Hebel, wenn der Zielanker als Lücke fehlt (FR-016(g))."""

MITBEWEGTE_ANKER: tuple[tuple[str, str], ...] = (
    ("kanton", "kantonssteuer_np"),
    ("gemeinde", "gemeindesteuer_np"),
)
"""Struktur-Offset-Anker des Verteilungs-Hebels, über Ebene/Abgabeart aufgelöst."""


@dataclass(frozen=True)
class Kalibrierlauf:
    """Ergebnis der Kalibrierung samt Endlauf für die Anker-Tafel."""

    kalibrierung: Kalibrierung
    datenstand: Datenstand
    generator_daten: GeneratorDaten
    bevoelkerung: Bevoelkerung
    engine_bericht: EngineBericht
    messung: Messung
    dauer_sekunden: float
    """Gemessene Dauer in voller Präzision; die Datendatei trägt eine Dezimale."""

    @property
    def befund(self) -> tuple[Ankerbefund, ...]:
        return self.kalibrierung.befund


def _ziele(anker: AnkerDatei) -> dict[HebelId, tuple[str, ...]]:
    """Löst die Zielanker je Hebel aus der Anker-Tafel auf (FR-016, FR-028).

    Die Zuordnung läuft über Abgabeart und Kategorie, nicht über kantonale
    Anker-IDs: ein weiterer Kanton kommt allein über Datendateien dazu. Fehlt
    ein Zielanker als Lücke, bleibt sein Hebel auf dem Startwert und der
    Bericht weist die Lücke aus (FR-016(g)); der Lauf bricht nicht ab.
    """

    belegt = [eintrag for eintrag in anker.zeilen if eintrag.status == "belegt"]
    belegt = [eintrag for eintrag in belegt if eintrag.wert_chf is not None]
    ziele: dict[HebelId, tuple[str, ...]] = {}
    for hebel in ZIELNAMEN:
        if hebel == "einkommensverteilung":
            treffer = [
                eintrag.id
                for eintrag in belegt
                if eintrag.kategorie == "np" and eintrag.abgabeart == "direkte_bundessteuer"
            ]
        else:
            abgabeart = ZIELNAMEN[hebel]
            treffer = [eintrag.id for eintrag in belegt if eintrag.abgabeart == abgabeart]
        if treffer:
            ziele[hebel] = (treffer[0],)
    return ziele


def _mitbewegte_anker(anker: AnkerDatei) -> tuple[str, ...]:
    """Struktur-Offset-Anker des Verteilungs-Hebels (A-024), kantonale IDs bleiben Daten."""

    ids: list[str] = []
    for ebene, abgabeart in MITBEWEGTE_ANKER:
        treffer = next(
            (
                eintrag.id
                for eintrag in anker.zeilen
                if eintrag.ebene == ebene
                and eintrag.abgabeart == abgabeart
                and eintrag.status == "belegt"
            ),
            None,
        )
        if treffer is not None:
            ids.append(treffer)
    return tuple(ids)


def _abweichungen(messung: Messung) -> dict[str, float]:
    """Relative Abweichungen alle belegten Anker (Lücken/kommend ausgelassen)."""

    return {
        abgleich.anker.id: abgleich.abweichung
        for abgleich in messung.abgleich
        if abgleich.abweichung is not None
    }


def _messe_verteilung(
    hebel: HebelId,
    faktoren: dict[str, float],
    *,
    datenstand: Datenstand,
    generator_daten: GeneratorDaten,
    anker: AnkerDatei,
    haushalte: int | None,
    seed: int | None,
) -> dict[str, float]:
    """Misst einen Kandidaten des Verteilungs-Hebels über den vollen Engine-Lauf."""

    stand, generator = skalierte_eingaben(datenstand, generator_daten, faktoren[hebel])
    bevoelkerung = erzeuge(generator, haushalte=haushalte, seed=seed)
    bericht = simuliere(Szenario.baseline(), stand, als_engine_eingabe(bevoelkerung))
    return _abweichungen(messe(stand, bevoelkerung, bericht, anker))


def _messe_mwst(
    hebel: HebelId,
    faktoren: dict[str, float],
    *,
    datenstand: Datenstand,
    brutto: np.ndarray,
    dezil: np.ndarray,
    gewichte: np.ndarray,
    anker: AnkerDatei,
    basis: dict[str, float],
) -> dict[str, float]:
    """Misst einen Kandidaten eines Satzgruppen-Hebels an der Engine-MWST.

    Das Einkommen bleibt fest (die MWST hängt am Bruttoeinkommen und am
    fixierten Dezil); der Hebel wirkt allein über die Konsumquote der
    Satzgruppe, deshalb genügt die Engine-MWST auf demselben Haushaltsbestand.
    """

    gruppen: dict[Satzgruppe, float] = {
        gruppe: faktoren[f"konsumquote_{gruppe}"] for gruppe in SATZGRUPPEN
    }
    datei = skaliere_konsumquoten(datenstand.konsumquoten, gruppen)
    mwst = berechne_mwst(brutto, dezil, datei)
    werte = {
        "mwst_normal": float(np.sum(mwst.normal * gewichte)),
        "mwst_reduktion": float(np.sum(mwst.reduktion * gewichte)),
        "mwst_sonder": float(np.sum(mwst.sonder * gewichte)),
    }
    abweichungen = dict(basis)
    for art, wert in werte.items():
        name = _anker_id(anker, art)
        if name is None:
            continue
        ziel = _ankerwert(anker, name)
        if ziel is None:  # Lücke: kein Wert, keine Abweichung (FR-016(g))
            continue
        abweichungen[name] = (wert - ziel) / ziel
    return abweichungen


def _anker_id(anker: AnkerDatei, abgabeart: str) -> str | None:
    """Anker-ID zu einer Abgabeart (FR-028: kantonale IDs bleiben Daten)."""

    return next(
        (
            eintrag.id
            for eintrag in anker.zeilen
            if eintrag.abgabeart == abgabeart
            and eintrag.status == "belegt"
            and eintrag.wert_chf is not None
        ),
        None,
    )


def _ankerwert(anker: AnkerDatei, name: str) -> float | None:
    return next((eintrag.wert_chf for eintrag in anker.zeilen if eintrag.id == name), None)


def _hebel(
    eintrag: IterationsErgebnis,
    hebel: HebelId,
    anker: tuple[str, ...],
    *,
    mitbewegt: tuple[str, ...],
    verfuegbar: bool,
) -> Hebel:
    """Baut die Hebel-Zeile der Datendatei aus dem Iterationsergebnis."""

    quellen = {
        "einkommensverteilung": "verteilung_einkommen.csv#mittel_chf,median_chf",
        "konsumquote_normal": "konsumquoten.csv#skalierungsfaktor_normal",
        "konsumquote_reduktion": "konsumquoten.csv#skalierungsfaktor_reduktion",
        "konsumquote_sonder": "konsumquoten.csv#skalierungsfaktor_sonder",
    }
    if hebel == "einkommensverteilung":
        bemerkung = (
            "Skaliert die Dezil-Mittel und -Medians; ändert Einkommen und Steuern "
            "gemeinsam (kein Anker-Multiplikator). Zielanker ist die direkte "
            "Bundessteuer der natürlichen Personen; die mitbewegten Anker sind "
            "Struktur-Offset (A-024)."
        )
        bewegte = mitbewegt
    else:
        gruppe = hebel.removeprefix("konsumquote_")
        bemerkung = (
            f"Satzgruppen-Skalierungsfaktor (A-006) auf die Konsumquoten; wirkt auf "
            f"Konsum und MWST der Satzgruppe {gruppe} gemeinsam."
        )
        bewegte = ()
    if not verfuegbar:
        bemerkung += (
            " Zielanker fehlt als belegte Ankerzeile (FR-016(g)); Hebel bleibt auf "
            "dem Startwert, keine Schätzung (FR-029)."
        )
    return Hebel(
        id=hebel,
        quelle=quellen[hebel],
        anker=anker,
        mitbewegte_anker=bewegte,
        start=1.0,
        wert=eintrag.faktoren.get(hebel, 1.0),
        schritte=eintrag.schritte.get(hebel, 0),
        bemerkung=bemerkung,
    )


def _befund(messung: Messung) -> tuple[Ankerbefund, ...]:
    """Endzustand je Anker; ausserhalb stehende Anker tragen ihre Begründung.

    Der Anker liefert die fachlichen Fakten in ``bemerkung`` (Anker-Datei);
    der Code setzt nur das generische Urteil und den erreichten Modellwert
    davor. So bleiben kantonale Zahlen in den Daten (FR-028, A-024).
    """

    befund: list[Ankerbefund] = []
    for abgleich in messung.abgleich:
        anker = abgleich.anker
        if anker.status != "belegt":
            befund.append(
                Ankerbefund(
                    anker=anker.id,
                    abweichung=None,
                    bemerkung=(
                        "Lücke FR-016(g): keine belastbare Vergleichsgrösse"
                        if anker.status == "luecke"
                        else "kommend: noch kein Modellposten"
                    ),
                )
            )
        elif not abgleich.ausserhalb:
            befund.append(Ankerbefund(anker=anker.id, abweichung=abgleich.abweichung, bemerkung=""))
        else:
            fakten = anker.bemerkung.strip()
            bemerkung = (
                f"Struktur-Offset, Hebel erschöpft: {fakten}"
                if fakten
                else (
                    "Struktur-Offset, Hebel erschöpft: kein Hebel für diesen Anker "
                    "(FR-016(g)); keine Faktor-Gewalt."
                )
            )
            if abgleich.modellwert is not None:
                bemerkung += (
                    f" Erreichter Modellwert: CHF {abgleich.modellwert / 1_000_000:.0f} Mio "
                    "(Boden der Erreichbarkeit)."
                )
            befund.append(
                Ankerbefund(
                    anker=anker.id,
                    abweichung=abgleich.abweichung,
                    bemerkung=bemerkung,
                )
            )
    return tuple(befund)


def kalibriere(
    kanton: str,
    referenzjahr: int,
    *,
    basis: Path | str = Path("data"),
    haushalte: int | None = None,
    seed: int | None = None,
    max_schritte: int = 1000,
) -> Kalibrierlauf:
    """Führt die Hebel-Iteration aus und liefert den kalibrierten Endlauf.

    Die Iteration beginnt bei den Startwerten 1.0 und Wiederholung erzeugt
    dieselben Faktoren und dasselbe Protokoll (NFR-001, NFR-002).
    """

    start = perf_counter()
    datenstand = lade_daten(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    generator_daten = lade_generator_daten(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    anker = lade_anker(kanton=kanton, referenzjahr=referenzjahr, basis=basis)
    aufgeloest = _ziele(anker)
    mitbewegt = _mitbewegte_anker(anker)

    ziele = tuple(
        HebelZiel(
            hebel=hebel,
            anker=namen,
            start=1.0,
        )
        for hebel, namen in aufgeloest.items()
    )

    def messe_hebel(hebel: HebelId, faktoren: dict[str, float]) -> dict[str, float]:
        if hebel == "einkommensverteilung":
            return _messe_verteilung(
                hebel,
                faktoren,
                datenstand=datenstand,
                generator_daten=generator_daten,
                anker=anker,
                haushalte=haushalte,
                seed=seed,
            )
        raise ValueError("MWST-Hebel wird am festen Haushaltsbestand gemessen")

    verteilung = iteriere(
        [ziel for ziel in ziele if ziel.hebel == "einkommensverteilung"],
        messe_hebel,
        max_schritte=max_schritte,
    )

    # Endlauf des Verteilungs-Hebels: fester Haushaltsbestand für die MWST-Iteration.
    verteilungsfaktor = verteilung.faktoren.get("einkommensverteilung", 1.0)
    stand, generator = skalierte_eingaben(datenstand, generator_daten, verteilungsfaktor)
    bevoelkerung = erzeuge(generator, haushalte=haushalte, seed=seed)
    bericht = simuliere(Szenario.baseline(), stand, als_engine_eingabe(bevoelkerung))
    messung = messe(stand, bevoelkerung, bericht, anker)
    basis_abweichungen = _abweichungen(messung)

    def messe_mwst(hebel: HebelId, faktoren: dict[str, float]) -> dict[str, float]:
        return _messe_mwst(
            hebel,
            faktoren,
            datenstand=datenstand,
            brutto=bericht.haushalte.brutto,
            dezil=bevoelkerung.haushalte.dezil,
            gewichte=bevoelkerung.haushalte.gewicht,
            anker=anker,
            basis=basis_abweichungen,
        )

    mwst_ziele = [ziel for ziel in ziele if ziel.hebel != "einkommensverteilung"]
    mwst = iteriere(
        mwst_ziele,
        messe_mwst,
        max_schritte=max_schritte,
        schritt_start=len(verteilung.protokoll),
    )

    faktoren: dict[str, float] = {hebel: 1.0 for hebel in ZIELNAMEN}
    faktoren.update(verteilung.faktoren)
    faktoren.update(mwst.faktoren)
    protokoll = tuple(
        Protokollzeile(
            schritt=eintrag.schritt,
            hebel=eintrag.hebel,
            faktor=eintrag.faktor,
            abweichungen=dict(eintrag.abweichungen),
        )
        for eintrag in (*verteilung.protokoll, *mwst.protokoll)
    )

    # Endlauf mit allen Faktoren; die Anker-Tafel wird mit denselben Funktionen
    # wie ``uv run simuliere`` gemessen (FR-032).
    konsum: dict[Satzgruppe, float] = {
        gruppe: faktoren[f"konsumquote_{gruppe}"] for gruppe in SATZGRUPPEN
    }
    endstand, generator = skalierte_eingaben(datenstand, generator_daten, verteilungsfaktor)
    endstand = endstand.model_copy(
        update={"konsumquoten": skaliere_konsumquoten(datenstand.konsumquoten, konsum)}
    )
    endbevoelkerung = erzeuge(generator, haushalte=haushalte, seed=seed)
    endbericht = simuliere(Szenario.baseline(), endstand, als_engine_eingabe(endbevoelkerung))
    endmessung = messe(endstand, endbevoelkerung, endbericht, anker)

    dauer = perf_counter() - start
    kalibrierung = Kalibrierung(
        quelle=(
            "Kalibrierung: Faktor-Iteration über die Anker-Tafel (FR-016(f), NFR-012); "
            "Erzeugnis von 'uv run kalibriere'"
        ),
        referenzjahr=referenzjahr,
        stand=date.today(),
        status="verbindlich",
        kanton=kanton,
        verfahren=(
            "1-%-Schritte (multiplikativ 1.01): je Hebel wird ein Schritt nur übernommen, "
            "wenn er die grösste relative Abweichung der Zielanker senkt; Stopp bei "
            "Toleranz (NFR-012) oder Sättigung. Reihenfolge: Einkommensverteilung "
            "(Zielanker direkte Bundessteuer der natürlichen Personen), danach "
            "MWST-Satzgruppen (je eigener Anker). Die MWST wird bei festem kalibriertem "
            "Haushaltsbestand mit der Engine-MWST je Satzgruppe ausgewertet."
        ),
        dauer_sekunden=round(dauer, 1),
        hebel=tuple(
            _hebel(
                IterationsErgebnis(
                    faktoren=faktoren,
                    schritte={**verteilung.schritte, **mwst.schritte},
                    protokoll=(),
                ),
                hebel,
                aufgeloest.get(hebel, (ZIELNAMEN[hebel],)),
                mitbewegt=mitbewegt,
                verfuegbar=hebel in aufgeloest,
            )
            for hebel in ZIELNAMEN
        ),
        protokoll=protokoll,
        befund=_befund(endmessung),
    )
    return Kalibrierlauf(
        kalibrierung=kalibrierung,
        datenstand=endstand,
        generator_daten=generator,
        bevoelkerung=endbevoelkerung,
        engine_bericht=endbericht,
        messung=endmessung,
        # Die Kalibrierungsdauer im Artefakt ist auf 0.1 s gerundet; die
        # Gesamtdauer darf die gerundete Teildauer nicht unterschreiten.
        dauer_sekunden=max(dauer, kalibrierung.dauer_sekunden),
    )


__all__ = [
    "Kalibrierlauf",
    "MITBEWEGTE_ANKER",
    "ZIELNAMEN",
    "kalibriere",
]
