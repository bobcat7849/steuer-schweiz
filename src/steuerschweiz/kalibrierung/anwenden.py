"""Hebel-Anwendung: Kalibrierungsfaktoren auf die Modell-Inputs (FR-016(f), OD-04).

Die Faktoren greifen ausschliesslich an den Eingangsgrössen an:

* die MWST-Satzgruppen-Skalierungsfaktoren an den Konsumquoten (A-006),
* der Verteilungs-Hebel an den Dezil-Mitteln und -Medians der
  Einkommensverteilung (FR-009). Er verschiebt die Einkommen und damit
  Einkommen *und* Steuern gemeinsam; ein Anker-Aufkommen wird nie direkt
  multipliziert.

Die Engine bleibt unverändert: sie liest die skalierten Datendateien als
Datenstand und rechnet wie im unkalibrierten Lauf.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace

from steuerschweiz.bevoelkerung.daten import GeneratorDaten
from steuerschweiz.daten.schema import (
    SATZGRUPPEN,
    Datenstand,
    Kalibrierung,
    KonsumquotenDatei,
    Satzgruppe,
    VerteilungDatei,
)

KONSUMFELD: dict[Satzgruppe, str] = {
    "normal": "skalierungsfaktor_normal",
    "reduktion": "skalierungsfaktor_reduktion",
    "sonder": "skalierungsfaktor_sonder",
}
"""Datenfeld je Satzgruppe (A-006); eine Quelle für Schema und Anwendung."""


def _pruefe_faktoren(werte: Iterable[float]) -> None:
    """Kein Faktor null oder negativ: eine Quote darf nicht umkehren."""

    for faktor in werte:
        if faktor <= 0:
            raise ValueError("Kalibrierungsfaktor muss grösser als null sein")


def skaliere_konsumquoten(
    datei: KonsumquotenDatei, faktoren: Mapping[Satzgruppe, float]
) -> KonsumquotenDatei:
    """Wendet die Satzgruppen-Faktoren auf die Konsumquoten an (A-006).

    Die Quote je Dezil und Satzgruppe wird mit ihrem Faktor multipliziert; die
    ``skalierungsfaktor_*``-Felder tragen danach den angewendeten Wert. Der
    Faktor wirkt über die Quote und damit auf Konsum und MWST gemeinsam.
    """

    if set(faktoren) != set(SATZGRUPPEN):
        raise ValueError(
            f"Konsumquoten-Faktoren müssen {sorted(SATZGRUPPEN)} nennen, nicht {sorted(faktoren)}"
        )
    _pruefe_faktoren(faktoren.values())
    if all(faktor == 1.0 for faktor in faktoren.values()):
        return datei
    zeilen = tuple(
        zeile.model_copy(update={"quote": zeile.quote * faktoren[zeile.satzgruppe]})
        for zeile in datei.zeilen
    )
    updates: dict[str, object] = {"zeilen": zeilen}
    for gruppe, feld in KONSUMFELD.items():
        updates[feld] = faktoren[gruppe]
    return datei.model_copy(update=updates)


def skaliere_einkommensverteilung(datei: VerteilungDatei, faktor: float) -> VerteilungDatei:
    """Skaliert Mittel und Median je Dezil mit dem Verteilungs-Hebel (FR-009).

    Mittel und Median werden gemeinsam skaliert; die Lognormal-Streuung
    (Verhältnis Mittel/Median) bleibt unverändert. Damit verschiebt der Hebel
    die Einkommensverteilung als Ganzes — Einkommen und Steuern gemeinsam.
    """

    _pruefe_faktoren([faktor])
    if faktor == 1.0:
        return datei
    zeilen = tuple(
        zeile.model_copy(
            update={
                "mittel_chf": zeile.mittel_chf * faktor,
                "median_chf": zeile.median_chf * faktor,
            }
        )
        for zeile in datei.zeilen
    )
    return datei.model_copy(update={"zeilen": zeilen})


def skalierte_eingaben(
    datenstand: Datenstand, generator_daten: GeneratorDaten, einkommensfaktor: float
) -> tuple[Datenstand, GeneratorDaten]:
    """Skaliert die Einkommensverteilung in Datenstand und Generator-Daten.

    Eine Stelle für den Verteilungs-Hebel: der Lauf wendet ihn über dieselbe
    Funktion an wie ``wende_an`` (FR-016(f)).
    """

    stand = datenstand.model_copy(
        update={
            "verteilung": skaliere_einkommensverteilung(datenstand.verteilung, einkommensfaktor)
        }
    )
    generator = replace(
        generator_daten,
        verteilung=skaliere_einkommensverteilung(generator_daten.verteilung, einkommensfaktor),
    )
    return stand, generator


def wende_an(
    kalibrierung: Kalibrierung, datenstand: Datenstand, generator_daten: GeneratorDaten
) -> tuple[Datenstand, GeneratorDaten]:
    """Liefert den kalibrierten Datenstand und die kalibrierten Generator-Daten.

    Beide Objekte werden neu gebaut; die geladenen Dateien bleiben unverändert.
    Die Faktoren stammen aus ``kalibrierung.yaml`` (FR-027).
    """

    faktoren = kalibrierung.faktoren()
    konsum: dict[Satzgruppe, float] = {
        gruppe: faktoren[f"konsumquote_{gruppe}"] for gruppe in SATZGRUPPEN
    }
    stand, generator = skalierte_eingaben(
        datenstand, generator_daten, faktoren["einkommensverteilung"]
    )
    stand = stand.model_copy(
        update={"konsumquoten": skaliere_konsumquoten(datenstand.konsumquoten, konsum)}
    )
    return stand, generator


__all__ = [
    "KONSUMFELD",
    "skalierte_eingaben",
    "skaliere_einkommensverteilung",
    "skaliere_konsumquoten",
    "wende_an",
]
