import shutil
from pathlib import Path

import pytest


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
