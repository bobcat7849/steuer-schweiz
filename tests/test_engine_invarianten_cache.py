"""Äquivalenz-Gate Invarianten-Cache gegen den Volllauf (ADR-002-Amendment).

Testdesign #14 (QA): generierte Tarif-/Fuss-Szenarien laufen einmal voll und
einmal über den Cache; die Berichtswerte sind im NFR-001-Massstab gleich
(CHF 0.01 je Berichtswert). Dazu: Cache-Hit-Nachweis über Zähler, Negativfall
invariant-relevanter Datenstandsänderung und Determinismus. Keine Assertion
gegen ``data/``; Bevölkerung aus dem Generator-Fixture mit festem Seed.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from steuerschweiz.aggregation import fuehre_aus, vergleiche
from steuerschweiz.aggregation.szenario import erstelle_szenario
from steuerschweiz.bevoelkerung import GeneratorDaten, als_engine_eingabe, erzeuge
from steuerschweiz.daten import lade_daten
from steuerschweiz.daten.schema import Datenstand, Steuerfuss, SzenarioAenderung, Tarif
from steuerschweiz.engine import Bevoelkerung, InvariantenCache, Szenario, simuliere

# NFR-001: höchstens CHF 0.01 Abweichung je Berichtswert.
TOLERANZ_CHF = 0.01


@pytest.fixture
def population(daten: GeneratorDaten) -> Bevoelkerung:
    """Bevölkerung aus dem Generator-Fixture, fester Seed (keine data/-Inhalte)."""

    return als_engine_eingabe(erzeuge(daten, haushalte=240, seed=17))


def _tarife_mit(
    datenstand: Datenstand,
    tarifart: str,
    *,
    index: int,
    ab: int | None = None,
    satz: float | None = None,
) -> tuple[Tarif, ...]:
    """Kopiert die Kantonstarife und ändert eine Stufe der genannten Art."""

    ergebnis: list[Tarif] = []
    for tarif in datenstand.tarife.tarife:
        if tarif.tarifart != tarifart:
            ergebnis.append(tarif)
            continue
        stufen = list(tarif.stufen)
        aktualisiert: dict[str, float | int] = {}
        if ab is not None:
            aktualisiert["ab"] = ab
        if satz is not None:
            aktualisiert["satz"] = satz
        stufen[index] = stufen[index].model_copy(update=aktualisiert)
        ergebnis.append(tarif.model_copy(update={"stufen": tuple(stufen)}))
    return tuple(ergebnis)


def _szenarien(datenstand: Datenstand) -> list[Szenario]:
    """Generierte reine Tarif-/Fuss-Szenarien (100-CHF-Raster plus Fuss-Kombinationen)."""

    szenarien = [Szenario.baseline()]
    for tarif in datenstand.tarife.tarife:
        for index in range(1, len(tarif.stufen)):
            for delta in (-100, 100):
                szenarien.append(
                    Szenario(
                        tarife=_tarife_mit(
                            datenstand,
                            tarif.tarifart,
                            index=index,
                            ab=tarif.stufen[index].ab + delta,
                        )
                    )
                )
        szenarien.append(
            Szenario(
                tarife=_tarife_mit(
                    datenstand,
                    tarif.tarifart,
                    index=1,
                    satz=tarif.stufen[1].satz + 0.5,
                )
            )
        )
    for einkommen in (90.0, 105.0):
        szenarien.append(
            Szenario(kantonssteuerfuss=Steuerfuss(einkommen=einkommen, vermoegen=100.0))
        )
    for faktor in (0.9, 1.1):
        szenarien.append(
            Szenario(
                gemeindesteuerfuesse=tuple(
                    gemeinde.model_copy(
                        update={
                            "einkommen": gemeinde.einkommen * faktor,
                            "vermoegen": gemeinde.vermoegen * faktor,
                        }
                    )
                    for gemeinde in datenstand.steuerfuesse.gemeinden
                )
            )
        )
    return szenarien


def _pruefe_gleich(links: Any, rechts: Any, pfad: str, *, genau: bool = False) -> None:
    """Vergleicht Berichtsobjekte rekursiv im Toleranzmass (oder bitgenau)."""

    if is_dataclass(links) and not isinstance(links, type):
        for feld in fields(links):
            _pruefe_gleich(
                getattr(links, feld.name),
                getattr(rechts, feld.name),
                f"{pfad}.{feld.name}",
                genau=genau,
            )
        return
    if isinstance(links, np.ndarray):
        assert isinstance(rechts, np.ndarray), pfad
        if genau:
            np.testing.assert_array_equal(links, rechts, err_msg=pfad)
        elif links.dtype.kind == "f":
            np.testing.assert_allclose(links, rechts, rtol=0.0, atol=TOLERANZ_CHF, err_msg=pfad)
        else:
            np.testing.assert_array_equal(links, rechts, err_msg=pfad)
        return
    if isinstance(links, float):
        assert isinstance(rechts, float), pfad
        if genau:
            assert links == rechts, pfad
        else:
            assert links == pytest.approx(rechts, abs=TOLERANZ_CHF), pfad
        return
    assert links == rechts, pfad


def test_aequivalenz_volllauf_und_memoisierung(
    datenstand: Datenstand, population: Bevoelkerung
) -> None:
    """Jedes generierte Tarif-/Fuss-Szenario stimmt mit dem Volllauf überein (NFR-001)."""

    cache = InvariantenCache()
    for szenario in _szenarien(datenstand):
        volllauf = simuliere(szenario, datenstand, population)
        memoisiert = simuliere(szenario, datenstand, population, cache=cache)
        _pruefe_gleich(volllauf, memoisiert, "bericht")

    # Erster Lauf füllt den Cache, alle weiteren sind Treffer.
    assert cache.fehlschlaege == 1
    assert cache.treffer == len(_szenarien(datenstand)) - 1


def test_reine_tarif_und_fuss_szenarien_treffen_den_cache(
    datenstand: Datenstand, population: Bevoelkerung
) -> None:
    """Der Beobachtungszähler zeigt Wiederwendung ohne Laufzeitmessung."""

    cache = InvariantenCache()
    simuliere(Szenario.baseline(), datenstand, population, cache=cache)
    assert (cache.treffer, cache.fehlschlaege) == (0, 1)

    szenarien = _szenarien(datenstand)[1:]
    for szenario in szenarien:
        simuliere(szenario, datenstand, population, cache=cache)

    assert cache.fehlschlaege == 1
    assert cache.treffer == len(szenarien)


def test_invariante_aenderung_erzwingt_volllauf(
    fixture_kopie: Path, datenstand: Datenstand, population: Bevoelkerung
) -> None:
    """Ein geänderter Sozialabgabesatz (FR-019(a)) läuft am Cache vorbei."""

    cache = InvariantenCache()
    vorher = simuliere(Szenario.baseline(), datenstand, population, cache=cache)
    assert cache.fehlschlaege == 1

    pfad = fixture_kopie / "tk" / "2023" / "sozialabgaben.yaml"
    text = pfad.read_text(encoding="utf-8")
    geaendert = text.replace("satz_an: 5.0", "satz_an: 6.0", 1)
    assert geaendert != text, "Fixture muss den AHV-Satz nennen"
    pfad.write_text(geaendert, encoding="utf-8")
    neuer_stand = lade_daten("TK", 2023, basis=fixture_kopie)

    volllauf = simuliere(Szenario.baseline(), neuer_stand, population)
    memoisiert = simuliere(Szenario.baseline(), neuer_stand, population, cache=cache)

    assert cache.fehlschlaege == 2, "geänderte invariante Eingabe muss neu rechnen"
    _pruefe_gleich(volllauf, memoisiert, "bericht")
    assert not np.allclose(volllauf.haushalte.sozial_an, vorher.haushalte.sozial_an)


def test_zwei_gecachte_laeufe_sind_bitidentisch(
    datenstand: Datenstand, population: Bevoelkerung
) -> None:
    """NFR-002: identische Eingaben ergeben exakt dieselben Ausgaben."""

    cache = InvariantenCache()
    szenario = _szenarien(datenstand)[-1]
    erster = simuliere(szenario, datenstand, population, cache=cache)
    zweiter = simuliere(szenario, datenstand, population, cache=cache)

    assert cache.treffer == 1
    _pruefe_gleich(erster, zweiter, "bericht", genau=True)


def test_vergleiche_nutzt_den_cache_des_laufs(fixture_basis: Path) -> None:
    """Der App-Pfad (``vergleiche``) reicht den Baseline-Cache weiter."""

    lauf = fuehre_aus("TK", 2023, basis=fixture_basis, haushalte=60, seed=7)
    assert lauf.invarianten.fehlschlaege == 1

    datenstand = lauf.datenstand
    tarif = datenstand.tarife.tarife[0]
    stufen = tuple(
        stufe.model_copy(update={"satz": stufe.satz + 0.5}) if position == 1 else stufe
        for position, stufe in enumerate(tarif.stufen)
    )
    aenderung = SzenarioAenderung(
        tarife=tuple(
            eintrag.model_copy(update={"stufen": stufen})
            if eintrag.tarifart == tarif.tarifart
            else eintrag
            for eintrag in datenstand.tarife.tarife
        )
    )
    datei = erstelle_szenario("cache", aenderung, lauf)

    vergleiche(lauf, datei)

    assert lauf.invarianten.fehlschlaege == 1
    assert lauf.invarianten.treffer == 1
