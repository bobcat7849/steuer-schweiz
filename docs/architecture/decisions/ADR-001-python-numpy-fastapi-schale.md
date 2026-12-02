# ADR-001: Python/uv-Projekt mit Numpy-Engine und FastAPI-Weboberfläche als Schale

**Status:** Accepted (Freigabe durch Nutzer, 2026-11-29)
**Date:** 2026-11-28
**Requirements:** NFR-003, NFR-009, C-002, C-007

## Context

C-007 lässt die Technologie bewusst offen und verweist auf `docs/architecture/stack.md`; dieser Entscheid legt sie fest. Das System ist eine Mikrosimulation über rund 700'000 Haushalte (NFR-003 nennt die volle Grössenordnung 1,5 Mio Personen), deren fachliche Zahlen ausschliesslich aus versionierten Datendateien kommen (C-002) und die ohne Netzwerk laufen muss (NFR-009). Nach einer Parameteränderung soll die Oberfläche innert 5 s aktualisieren, ohne die Bevölkerung neu zu erzeugen (internes Ziel; ehemals NFR-013, gelöscht 2026-12-02). Der Prototyp (Wegwerf-Artefakt, Commit `4886729`) hat die Fachlogik als reines, DOM-freies Modul und die Seite als dünne Hülle darüber bewiesen; diese Trennung wird übernommen, die Fachlogik aus JavaScript nach Python/Numpy portiert.

## Decision

Ein Python-3.12-Projekt mit uv, ein Paket `steuerschweiz` (Modul- und Layertabelle in `docs/architecture/stack.md`). Rechenkern und Bevölkerungsgenerator als reine Numpy-Funktionen; Datenimport mit pydantic-Schemas über YAML- und CSV-Dateien, ohne Datenbank; Weboberfläche als FastAPI-App, die das statische Frontend ausliefert und die Engine im selben Prozess aufruft; ein CLI (`lauf`, `kalibriere`, `szenario`, `bericht`) hält die Engine ohne Oberfläche lauffähig (FR-032). Kein Frontend-Build-Schritt: HTML/JS/SVG wie im Prototyp.

## Consequences

- Eine Sprache, ein Prozess: Import, Generator, Engine, Kalibrierung, Aggregation und Oberfläche teilen dieselben Datenstrukturen; die Oberfläche kann keine zweiten Ergebnisse liefern (FR-032 by construction).
- Numpy/pandas/pydantic/pytest decken Mikrosimulation, Datenwrangling und Prüfung ab; keine JVM- und keine npm-Toolchain.
- Portierungsaufwand: Die getesteten Prototyp-Strukturen (Stufen `{ab, satz}`, `dezilAufkommen`, Anker-Tafel, JP-Skalierung) werden überführt; die Prototyp-Prüfskripte (`/tmp/check-steuer*.mjs`) liefern Erwartungswerte für die pytest-Fixtures.
- **Alternatives considered:** JavaScript-Engine des Prototyps behalten (verworfen: CLI-Lauf, Datenimport und Kalibrierungs-Iteration brauchen ohnehin Python; eine zweite Engine-Sprache wäre ein Doppelorakel gegen FR-032); Streamlit (verworfen: das Reaktivitätsmodell kollidiert mit der SVG-Stufenkurve als Kerninteraktion); SPA mit Build-Schritt (verworfen: Toolchain-Aufwand für eine einzelne Seite); Datenbank (verworfen: C-002 verlangt versionierte Dateien, C-008 schliesst jede Verwaltungsanbindung aus).
