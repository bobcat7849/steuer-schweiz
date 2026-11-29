"""Geseedeter Generator der synthetischen Wohnbevölkerung (FR-009–FR-012).

Der Generator ist eine reine Numpy-Funktion über geprüfte Datendateien
(FR-025): gleicher Datenstand und gleicher Seed liefern dieselbe Bevölkerung
(FR-010, NFR-002). Die Ziehung erfolgt in fester Reihenfolge — Haushaltstyp,
Kinderzahl, Alter, Erwerbsstatus, Einkommen, Gemeindezuteilung —, damit der
Zufallsstrom reproduzierbar bleibt.

Einkommen: je Haushalt wird ein Dezil nach den Anteilen der Verteilungsdatei
gezogen und daraus ein lognormales, äquivalenzskaliertes Einkommen mit dem
Dezilmittel und -median der Datei erzeugt. Das oberste 1 % wird auf den
dokumentierten Faktor über dem Dezilmedian gehoben (FR-009(b)). Die übrigen
Einkünfte (A-011) folgen ohne eigenen Zufallszug aus dem gezogenen Dezil: ihr
Anteil am Haushaltseinkommen steht in ``verteilung_uebrige_einkuenfte.csv``.

Gemeinde-Index-Vertrag: ``Haushalte.gemeinde`` ist die Position in
``steuerfuesse.gemeinden`` des Datenstands — dieselbe Liste, aus der die Engine
ihre Steuerfüsse liest (FR-009(a), FR-002(b)).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from ..daten.schema import Verteilungszeile
from ..erwerbsstatus import KONFIG_CODES, NICHTERWERBSTATIG
from .daten import GemeindeZiel, GeneratorDaten
from .dezile import DEZILE, baseline_dezile, gewichtetes_quantil, weise_dezile_zu

ZIVILSTAND = ("ledig", "verheiratet")
"""Reihenfolge der Zivilstand-Codes (FR-007); A-020: nur diese beiden."""

AEQUIVALENZSKALA = (1.0, 0.5, 0.3)
"""OECD-modifizierte Äquivalenzskala; wird im Bericht ausgewiesen (FR-022(b))."""


@dataclass(frozen=True)
class Haushalte:
    """Haushaltsmerkmale als parallele Arrays."""

    typ: npt.NDArray[np.int64]
    gemeinde: npt.NDArray[np.int64]
    """Position in ``steuerfuesse.gemeinden`` des Datenstands (Index-Vertrag)."""

    ziel_dezil: npt.NDArray[np.int64]
    dezil: npt.NDArray[np.int64]
    erwachsene: npt.NDArray[np.int64]
    kinder: npt.NDArray[np.int64]
    aequivalenzeinkommen: npt.NDArray[np.float64]
    einkommen: npt.NDArray[np.float64]
    uebrige_einkuenfte: npt.NDArray[np.float64]
    spitzenschwanz: npt.NDArray[np.bool_]
    gewicht: npt.NDArray[np.float64]


@dataclass(frozen=True)
class Personen:
    """Personenmerkmale als parallele Arrays."""

    haushalt: npt.NDArray[np.int64]
    alter: npt.NDArray[np.int64]
    erwerbsstatus: npt.NDArray[np.int64]
    zivilstand: npt.NDArray[np.int64]
    kind: npt.NDArray[np.bool_]


@dataclass(frozen=True)
class Bevoelkerung:
    """Erzeugte Bevölkerung samt fixierten Baseline-Dezilgrenzen (FR-022)."""

    kanton: str
    referenzjahr: int
    seed: int
    haushalte: Haushalte
    personen: Personen
    dezilgrenzen: tuple[float, ...]
    gewicht: float
    hochrechnung_personen: int
    gemeinde_quelle: str


def _einkommensparameter(
    zeilen: tuple[Verteilungszeile, ...],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Median und Lognormal-Streuung je Dezil aus der Verteilungsdatei (FR-009).

    Vollständigkeit und ``mittel >= median > 0`` garantiert das Schema
    (``VerteilungDatei``/``Verteilungszeile``); hier wird nur noch gerechnet.
    """

    sortiert = sorted(zeilen, key=lambda zeile: zeile.dezil)
    mittel = np.array([zeile.mittel_chf for zeile in sortiert], dtype=np.float64)
    median = np.array([zeile.median_chf for zeile in sortiert], dtype=np.float64)
    sigma = np.sqrt(2.0 * np.log(mittel / median))
    return median, sigma


def _anteile_uebrige(daten: GeneratorDaten) -> npt.NDArray[np.float64]:
    """A-011-Anteil je Dezil in Dezilreihenfolge (Index 0 = Dezil 1)."""

    return np.array(
        [zeile.anteil for zeile in sorted(daten.uebrige_einkuenfte.zeilen, key=lambda z: z.dezil)],
        dtype=np.float64,
    )


def _ziehe_kinderzahlen(
    rng: np.random.Generator, typ: npt.NDArray[np.int64], verteilungen: list[np.ndarray]
) -> npt.NDArray[np.int64]:
    """Zieht die Kinderzahl je Haushalt aus der typabhängigen Verteilung (FR-012)."""

    gleichverteilt = rng.random(len(typ))
    kinder = np.zeros(len(typ), dtype=np.int64)
    for index, verteilung in enumerate(verteilungen):
        maske = typ == index
        if not maske.any():
            continue
        kumuliert = np.cumsum(verteilung)
        kumuliert[-1] = 1.0
        kinder[maske] = np.searchsorted(kumuliert, gleichverteilt[maske], side="right")
    return kinder


def _personenstruktur(
    erwachsene: npt.NDArray[np.int64], kinder: npt.NDArray[np.int64]
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.bool_]]:
    """Baut Haushaltsindex und Kinder-Maske je Person (Erwachsene zuerst)."""

    anzahl = erwachsene + kinder
    haushalt = np.repeat(np.arange(len(anzahl), dtype=np.int64), anzahl)
    beginn = np.repeat(np.cumsum(anzahl) - anzahl, anzahl)
    position = np.arange(int(anzahl.sum()), dtype=np.int64) - beginn
    return haushalt, position >= erwachsene[haushalt]


def _ziehe_alter(
    rng: np.random.Generator,
    daten: GeneratorDaten,
    haushalt: npt.NDArray[np.int64],
    ist_kind: npt.NDArray[np.bool_],
) -> npt.NDArray[np.int64]:
    """Zieht Personenalter und kalibriert das personengewichtete Mittel (FR-011)."""

    konfig = daten.konfiguration.alter
    erwachsenen_alter = np.clip(
        rng.normal(
            konfig.erwachsene.mittel,
            konfig.erwachsene.streuung,
            size=int((~ist_kind).sum()),
        ),
        konfig.erwachsene.minimum,
        konfig.erwachsene.maximum,
    )
    kinder_alter = rng.integers(
        konfig.kinder.minimum,
        konfig.kinder.maximum + 1,
        size=int(ist_kind.sum()),
    ).astype(np.float64)

    # Kalibrierung des Gesamtmittels: die Erwachsenen werden verschoben, bis
    # das personengewichtete Mittel dem Soll entspricht (FR-011). Die Stutzung
    # an den Altersgrenzen wird in wenigen Schritten nachgezogen.
    ziel_summe = konfig.mittel * (len(erwachsenen_alter) + len(kinder_alter))
    for _ in range(4):
        if len(erwachsenen_alter) == 0:
            break
        differenz = ziel_summe - kinder_alter.sum() - erwachsenen_alter.sum()
        if abs(differenz) < 1e-9:
            break
        erwachsenen_alter = np.clip(
            erwachsenen_alter + differenz / len(erwachsenen_alter),
            konfig.erwachsene.minimum,
            konfig.erwachsene.maximum,
        )

    alter = np.empty(len(haushalt), dtype=np.int64)
    alter[~ist_kind] = np.rint(erwachsenen_alter).astype(np.int64)
    alter[ist_kind] = np.rint(kinder_alter).astype(np.int64)
    return alter


def _ziehe_gemeinden(
    rng: np.random.Generator,
    daten: GeneratorDaten,
    aequivalenzeinkommen: npt.NDArray[np.float64],
) -> npt.NDArray[np.int64]:
    """Korrelierte Gemeindezuteilung über eine Gauss-Copula (FR-009(a)).

    Der Einkommensrang des Haushalts wird mit dem Einkommensrang der Gemeinde
    gekoppelt; die Ränder bleiben die Bevölkerungsanteile der Gemeinden und die
    Einkommensverteilung. ``rangkorrelation`` 0 ergibt eine unabhängige, 1 eine
    monotone Kopplung. Die empirischen Ränge statt der Normal-CDF halten die
    Gemeindeanteile exakt ein (FR-009(a)).

    Gekoppelt wird das äquivalenzskalierte Einkommen: das Bruttoeinkommen
    enthält die Haushaltsgrösse und würde grosse Haushalte allein dadurch in
    einkommensstarke Gemeinden ziehen.
    """

    anzahl = len(aequivalenzeinkommen)
    gemeinden: tuple[GemeindeZiel, ...] = daten.gemeinden
    ordnung = np.argsort(np.array([gemeinde.rang for gemeinde in gemeinden]), kind="stable")
    anteile = np.array([gemeinden[index].anteil for index in ordnung], dtype=np.float64)
    kumuliert = np.cumsum(anteile)
    kumuliert /= kumuliert[-1]

    log_einkommen = np.log(aequivalenzeinkommen)
    streuung = float(log_einkommen.std())
    standardisiert = (
        (log_einkommen - log_einkommen.mean()) / streuung if streuung > 0 else np.zeros(anzahl)
    )
    rho = daten.konfiguration.gemeinden.rangkorrelation
    latent = rho * standardisiert + np.sqrt(1.0 - rho * rho) * rng.normal(size=anzahl)
    raenge = np.argsort(latent, kind="stable").argsort(kind="stable")
    quantile = (raenge + 0.5) / anzahl
    index = np.searchsorted(kumuliert, quantile, side="right")
    return ordnung[np.clip(index, 0, len(ordnung) - 1)].astype(np.int64)


def _ziehe_status(
    rng: np.random.Generator,
    daten: GeneratorDaten,
    haushalt: npt.NDArray[np.int64],
    ist_kind: npt.NDArray[np.bool_],
    erwachsene: npt.NDArray[np.int64],
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Erwerbsstatus und Zivilstand je Person (FR-004(c), FR-007)."""

    anteile = np.array(daten.konfiguration.erwerbsstatus.anteile, dtype=np.float64)
    kumuliert = np.cumsum(anteile / anteile.sum())
    # Der Zug liegt in der Feldreihenfolge der Konfiguration; die Codes stehen
    # kanonisch in ``erwerbsstatus`` und werden hier nur zugeordnet (FR-004(c)).
    erwerb = np.array(KONFIG_CODES, dtype=np.int64)[
        np.searchsorted(kumuliert, rng.random(len(haushalt)), side="right")
    ]
    erwerb[ist_kind] = NICHTERWERBSTATIG

    verheiratet = erwachsene[haushalt] == 2
    zivilstand = np.where(verheiratet & ~ist_kind, 1, 0).astype(np.int64)
    return erwerb.astype(np.int64), zivilstand


def erzeuge(
    daten: GeneratorDaten,
    *,
    haushalte: int | None = None,
    seed: int | None = None,
) -> Bevoelkerung:
    """Erzeugt die synthetische Bevölkerung deterministisch (FR-010, NFR-002).

    ``haushalte`` und ``seed`` überschreiben die Datendatei; das ist die
    konfigurierbare Testgrösse. Es wird nichts hochgerechnet ausser dem
    Gewicht je Haushalt auf die Zielbevölkerung (FR-015).
    """

    konfiguration = daten.konfiguration
    anzahl = konfiguration.haushalte if haushalte is None else haushalte
    if anzahl <= 0:
        raise ValueError("haushalte muss grösser als null sein")
    startwert = konfiguration.seed if seed is None else seed
    if startwert < 0:
        raise ValueError("seed darf nicht negativ sein")
    rng = np.random.default_rng(startwert)

    median, sigma = _einkommensparameter(daten.verteilung.zeilen)

    # Haushaltstyp und Kinderzahl (FR-012).
    typen = konfiguration.haushaltstypen
    typanteile = np.array([typ.anteil for typ in typen], dtype=np.float64)
    typanteile /= typanteile.sum()
    typ = rng.choice(len(typen), size=anzahl, p=typanteile).astype(np.int64)
    erwachsene = np.array([haushaltstyp.erwachsene for haushaltstyp in typen], dtype=np.int64)[typ]
    kinder = _ziehe_kinderzahlen(
        rng, typ, [np.array(haushaltstyp.kinder, dtype=np.float64) for haushaltstyp in typen]
    )

    # Personen, Alter, Erwerbsstatus und Zivilstand.
    haushalt, ist_kind = _personenstruktur(erwachsene, kinder)
    alter = _ziehe_alter(rng, daten, haushalt, ist_kind)
    erwerbsstatus, zivilstand = _ziehe_status(rng, daten, haushalt, ist_kind, erwachsene)

    # Äquivalenzskaliertes Einkommen je Haushalt (FR-009).
    sortiert = sorted(daten.verteilung.zeilen, key=lambda zeile: zeile.dezil)
    anteile = np.array([zeile.anteil for zeile in sortiert], dtype=np.float64)
    ziel_dezil = rng.choice(
        np.arange(1, DEZILE + 1, dtype=np.int64), size=anzahl, p=anteile / anteile.sum()
    ).astype(np.int64)
    parameter = ziel_dezil - 1
    aequivalenz = np.exp(np.log(median)[parameter] + sigma[parameter] * rng.normal(size=anzahl))

    # Spitzenschwanz: oberste 1 % der Personen nach äquivalenzskaliertem
    # Einkommen; ihr Haushaltseinkommen wird auf den dokumentierten Faktor
    # über dem Dezilmedian gesetzt, mit Streuung um den Zielwert (FR-009(b)).
    personen_aequivalenz = aequivalenz[haushalt]
    schwelle = gewichtetes_quantil(
        personen_aequivalenz,
        np.ones(len(personen_aequivalenz), dtype=np.float64),
        1.0 - konfiguration.spitzenschwanz.anteil,
    )
    spitzenschwanz = np.zeros(anzahl, dtype=np.bool_)
    spitzenschwanz[np.unique(haushalt[personen_aequivalenz >= schwelle])] = True
    anzahl_spitze = int(spitzenschwanz.sum())
    if anzahl_spitze:
        zielwert = konfiguration.spitzenschwanz.faktor * float(median[DEZILE - 1])
        streuung = konfiguration.spitzenschwanz.streuung
        aequivalenz[spitzenschwanz] = zielwert * np.exp(
            streuung * rng.normal(size=anzahl_spitze) - streuung * streuung / 2.0
        )

    # Haushaltsbruttoeinkommen aus dem äquivalenzskalierten Einkommen (OECD-
    # modifizierte Skala; AEQUIVALENZSKALA).
    erste, weitere, kind = AEQUIVALENZSKALA
    skala = erste + weitere * (erwachsene - 1) + kind * kinder
    einkommen = aequivalenz * skala

    # Übrige Einkünfte (Kapitalerträge, A-011): ein Anteil am Haushaltseinkommen,
    # der vom gezogenen Dezil abhängt. Kein eigener Zufallszug — der Zufallsstrom
    # bleibt unverändert, die Ziehung also reproduzierbar (FR-010).
    uebrige_einkuenfte = einkommen * _anteile_uebrige(daten)[ziel_dezil - 1]

    # Korrelierte Gemeindezuteilung (FR-009(a)).
    gemeinde = _ziehe_gemeinden(rng, daten, aequivalenz)

    # Endstand nach dem Spitzenschwanz für die Dezilbildung.
    personen_aequivalenz = aequivalenz[haushalt]

    # Hochrechnung auf die Zielbevölkerung (FR-015); das Gewicht je Haushalt
    # und Person ist konstant, weil die Stichprobe eine Zufallsstichprobe ist.
    gewicht = konfiguration.hochrechnung.personen / len(personen_aequivalenz)

    # Fixierte, personengewichtete Baseline-Dezile (FR-022).
    dezilgrenzen, _ = baseline_dezile(
        personen_aequivalenz, np.full(len(personen_aequivalenz), gewicht, dtype=np.float64)
    )
    dezil = weise_dezile_zu(aequivalenz, dezilgrenzen)

    return Bevoelkerung(
        kanton=konfiguration.kanton,
        referenzjahr=konfiguration.referenzjahr,
        seed=startwert,
        haushalte=Haushalte(
            typ=typ,
            gemeinde=gemeinde,
            ziel_dezil=ziel_dezil,
            dezil=dezil,
            erwachsene=erwachsene,
            kinder=kinder,
            aequivalenzeinkommen=aequivalenz,
            einkommen=einkommen,
            uebrige_einkuenfte=uebrige_einkuenfte,
            spitzenschwanz=spitzenschwanz,
            gewicht=np.full(anzahl, gewicht, dtype=np.float64),
        ),
        personen=Personen(
            haushalt=haushalt,
            alter=alter,
            erwerbsstatus=erwerbsstatus,
            zivilstand=zivilstand,
            kind=ist_kind,
        ),
        dezilgrenzen=dezilgrenzen,
        gewicht=gewicht,
        hochrechnung_personen=konfiguration.hochrechnung.personen,
        gemeinde_quelle=daten.gemeinde_quelle,
    )
