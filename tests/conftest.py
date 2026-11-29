import shutil
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from steuerschweiz.bevoelkerung import GeneratorDaten, lade_generator_daten
from steuerschweiz.daten import lade_daten
from steuerschweiz.daten.schema import Datenstand
from steuerschweiz.engine import (
    ANGESTELLT,
    NICHTERWERBSTATIG,
    Bevoelkerung,
    Szenario,
    simuliere,
)
from steuerschweiz.engine.bericht import Bericht

Rechnen = Callable[[Datenstand, Bevoelkerung], Bericht]


@pytest.fixture
def fixture_basis() -> Path:
    """Wurzel der Testkanton-Fixtures (kein Zugriff auf data/, NFR-010)."""

    return Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture_kopie(tmp_path: Path, fixture_basis: Path) -> Path:
    """Veränderbare Kopie der Fixtures, damit Tests sie beschädigen dürfen."""

    ziel = tmp_path / "basis"
    shutil.copytree(fixture_basis, ziel)
    return ziel


def baue_bevoelkerung(
    *,
    einkommen: list[tuple[float, float]],
    uebrige_einkuenfte: list[tuple[float, float]] | None = None,
    erwerbsstatus: list[tuple[int, int]] | None = None,
    verheiratet: list[bool] | None = None,
    kinder: list[int] | None = None,
    gemeinde: list[int] | None = None,
    dezil: list[int] | None = None,
    vermoegen: list[float] | None = None,
    ohne_vermoegen: bool = False,
) -> Bevoelkerung:
    """Baut die Array-Schnittstelle der Engine aus lesbaren Listen.

    Ohne ausdrücklichen Status gilt: eigenes Erwerbseinkommen → angestellt,
    sonst nichterwerbstätig. Ohne übrige Einkünfte sind sie null; ohne
    Dezilliste liegt der Fixture-Haushalt in Dezil 5 (mittlere Konsumquote);
    ohne Vermögensliste ist das Vermögen null, mit ``ohne_vermoegen`` liefert
    die Engine das Interim der Verteilungsdatei.
    """

    anzahl = len(einkommen)
    status = (
        erwerbsstatus
        if erwerbsstatus is not None
        else [
            tuple(ANGESTELLT if e > 0 else NICHTERWERBSTATIG for e in zeile) for zeile in einkommen
        ]
    )
    return Bevoelkerung(
        einkommen=np.array(einkommen, dtype=np.float64).reshape(-1, 2),
        uebrige_einkuenfte=np.array(
            uebrige_einkuenfte if uebrige_einkuenfte is not None else [(0.0, 0.0)] * anzahl,
            dtype=np.float64,
        ).reshape(-1, 2),
        erwerbsstatus=np.array(status, dtype=np.int64).reshape(-1, 2),
        verheiratet=np.array(
            verheiratet if verheiratet is not None else [False] * anzahl, dtype=np.bool_
        ),
        kinder=np.array(kinder if kinder is not None else [0] * anzahl, dtype=np.int64),
        gemeinde=np.array(gemeinde if gemeinde is not None else [0] * anzahl, dtype=np.int64),
        dezil=np.array(dezil if dezil is not None else [5] * anzahl, dtype=np.int64),
        vermoegen=None
        if ohne_vermoegen
        else np.array(vermoegen if vermoegen is not None else [0.0] * anzahl, dtype=np.float64),
    )


@pytest.fixture
def bevoelkerung_bauen() -> Callable[..., Bevoelkerung]:
    """Fixture-Fabrik für Bevölkerungen (Schnittstelle siehe ``baue_bevoelkerung``)."""

    return baue_bevoelkerung


@pytest.fixture
def engine_basis() -> Path:
    """Fixture-Daten der Engine mit den Werten des Referenzjahrs 2025."""

    return Path(__file__).parent / "fixtures" / "engine"


@pytest.fixture
def datenstand(engine_basis: Path) -> Datenstand:
    """Geprüfter Datenstand der Fixture (kein Zugriff auf data/, keine Daten-Assertion)."""

    return lade_daten("ZH", 2025, basis=engine_basis)


@pytest.fixture
def rechnen() -> Rechnen:
    """Rechnet ein Baseline-Szenario auf Datenstand und Bevölkerung."""

    def rechne(daten: Datenstand, bevoelkerung: Bevoelkerung) -> Bericht:
        return simuliere(Szenario.baseline(), daten, bevoelkerung)

    return rechne


@pytest.fixture
def daten(fixture_basis: Path) -> GeneratorDaten:
    """Geprüfte Generator-Daten des Testkantons (Fixture, FR-028)."""

    return lade_generator_daten("TK", 2023, basis=fixture_basis)


@pytest.fixture
def daten_laden() -> Callable[[Path], GeneratorDaten]:
    """Lädt Generator-Daten aus einer beliebigen Basis (z. B. einer Kopie)."""

    def laden(basis: Path) -> GeneratorDaten:
        return lade_generator_daten("TK", 2023, basis=basis)

    return laden
