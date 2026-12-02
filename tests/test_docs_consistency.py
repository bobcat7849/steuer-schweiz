"""Docs-Konsistenz nach dem P-Entscheid (Ticket #19, QA-Design #11.8).

Reine Textprüfungen auf den Repo-Dokumenten; keine Fixtures, keine Dateninhalte.
"""

from __future__ import annotations

import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
GH_PAGES = WURZEL / "docs" / "architecture" / "gh-pages-vorschlag.md"
STACK = WURZEL / "docs" / "architecture" / "stack.md"
ANFORDERUNGEN = WURZEL / "docs" / "requirements.md"
ADR_002 = (
    WURZEL / "docs" / "architecture" / "decisions" / "ADR-002-live-rechnung-kompakte-engine.md"
)

LOESCHUNGS_MARKER = ("gelöscht", "kein Requirement", "ohne verbindliche", "nicht mehr")


def _text(pfad: Path) -> str:
    return pfad.read_text(encoding="utf-8")


def _absaetze(text: str) -> list[str]:
    return [absatz.strip() for absatz in re.split(r"\n\s*\n", text) if absatz.strip()]


def test_nfr_013_nur_als_geloescht_erwaehnt() -> None:
    """Keine verbindliche NFR-013-Formulierung mehr (QA-Design Szenario 1)."""

    text = _text(ANFORDERUNGEN)
    assert "NFR-013" in text

    for satz in re.split(r"(?<=[.:;])\s+", text.replace("\n", " ")):
        if "NFR-013" not in satz:
            continue
        assert "verbindlich" not in satz or any(marker in satz for marker in LOESCHUNGS_MARKER), (
            f"verbindliche NFR-013-Aussage: {satz}"
        )


def test_gh_pages_abschnitt_9_keine_verbindliche_nfr_013() -> None:
    """Auch der Nachtrag nennt NFR-013 nur noch als gelöscht (QA #19, Szenario 1)."""

    nachtrag = _text(GH_PAGES).split("## 9.", 1)[1]
    for satz in re.split(r"(?<=[.:;])\s+", nachtrag.replace("\n", " ")):
        if "NFR-013" not in satz:
            continue
        assert not re.search(r"\bverbindlich|\bbindet\b", satz) or any(
            marker in satz for marker in LOESCHUNGS_MARKER
        ), f"verbindliche NFR-013-Aussage im Nachtrag: {satz}"


def test_entscheid_absatz_nfr_013_geloescht() -> None:
    """Der Entscheid-Absatz vom 02.12.2026 steht in den Anforderungen."""

    absatz = next(
        (
            block
            for block in _absaetze(_text(ANFORDERUNGEN))
            if block.startswith("NFR-013 gelöscht")
        ),
        None,
    )
    assert absatz is not None
    assert "2026-12-02" in absatz
    assert "Pyodide" in absatz
    assert "kein Requirement" in absatz


def test_adr_002_amendment_invarianten_cache() -> None:
    """ADR-002 führt das Amendment «Memoisierung ≠ Update-Pfad»."""

    text = _text(ADR_002)
    assert "Amendment (2026-12-02, Invarianten-Cache)" in text
    assert "kein Update-Pfad" in text
    assert "identische Eingaben ergeben identische Ausgaben" in text


def test_od_08_npz_mit_sidecar() -> None:
    """OD-08 ist auf NPZ + Sidecar entschieden, nicht mehr offen."""

    zeile = next(zeile for zeile in _text(STACK).splitlines() if zeile.startswith("| OD-08"))
    assert "Entschieden" in zeile
    assert "NPZ" in zeile
    assert "Sidecar" in zeile


def test_stack_nennt_browser_schicht() -> None:
    """Die stack.md führt die Pages-App als eigene Browser-Schicht."""

    text = _text(STACK)
    assert "| Browser" in text
    assert "Pyodide 314.0.8" in text
    assert "web/pages/" in text
    assert "src/steuerschweiz/browser/" in text


def test_gh_pages_status_ist_entschieden() -> None:
    """Die Statuszeile nennt den Umsetzungsentscheid statt eines Vorschlags."""

    kopf = "\n".join(_text(GH_PAGES).splitlines()[:5])
    assert "Umsetzungsentscheid: Variante P (Nutzerentscheid 2026-12-02), Publikationsweg a" in kopf
