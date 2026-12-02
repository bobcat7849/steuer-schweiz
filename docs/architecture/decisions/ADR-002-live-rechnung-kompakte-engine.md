# ADR-002: Live-Neuberechnung über die kompakte vektorisierte Engine statt vorberechneter Dezil-Aggregate

**Status:** Accepted (Freigabe durch Nutzer, 2026-11-29)
**Date:** 2026-11-28
**Requirements:** NFR-001, NFR-003, FR-032

## Context

NFR-013 war zum Entscheidungszeitpunkt verbindlich: Nach einer Parameteränderung aktualisiert die Oberfläche innert höchstens 5 s auf der Referenzhardware (vier Kerne, 16 GB), ohne die synthetische Bevölkerung neu zu erzeugen. Die Bevölkerung umfasst rund 700'000 Haushalte. Zwei Wege stehen zur Wahl: vorberechnete Dezil-Aggregate mit einem Hand-Update-Pfad für Tarifänderungen, oder eine kompakte Engine, die jeden Lauf vollständig rechnet. FR-032 verlangt, dass Oberfläche und Engine ohne Oberfläche dieselben Ergebnisse liefern, und NFR-001 Reproduzierbarkeit auf CHF 0.01 pro Person — ein zweiter, schneller Rechenpfad wäre ein zweites Orakel, das gegen beides driften kann.

## Decision

Die kompakte Engine: Bei jeder Änderung ein voller vektorisierter Numpy-Lauf über alle rund 700'000 Haushalte. Budget-Abschätzung (float64, eine Spalte = 700k × 8 B ≈ 5.6 MB, speicherbandbreitenbegrenzte Elementaroperationen zu 1–4 ms): Sozialabgaben, Abzüge, Vermögenssteuer und MWST rund 40 Operationen; Kantontarif 13 Stufen und Bundestarif 11 Stufen je 2–3 Operationen (rund 70); Aggregation über `np.bincount` entlang der fixierten Baseline-Dezilgrenzen rund 10 — zusammen grob 0.2–0.5 s pro Lauf plus HTTP-Auftrag unter 0.1 s. Die Dezilgrenzen und ihre Sortierung werden einmal beim Laden der Bevölkerung fixiert und nie neu geordnet (FR-022). Das interne 5-s-Ziel bleibt damit mit etwa zehnfacher Reserve erfüllt; die Messung auf der Referenzhardware wird weiterhin ausgewiesen. Die Oberfläche ruft exakt die Engine-Funktion, die auch der CLI ruft.

## Consequences

- Ein Orakel: Oberfläche und CLI rechnen identisch (FR-032 by construction); kein Inkrementalpfad, der abdriften kann. Der Prototyp führt dieselbe Regel vor («eine Quelle, keine zweite Rechnung» für die Dezil-Summe).
- Arbeitssatz rund 40 Spalten zu je 5.6 MB plus Baseline-Kopie, grob 0.5–1 GB — unkritisch bei 16 GB.
- Volle Läufe sind billig genug für die Kalibrierungs-Iteration und zehn Szenarien (NFR-003 mit grosser Reserve).
- Die Abschätzung wird bei der Umsetzung der Oberfläche gemessen; überschreitet der Lauf 1 s, greifen erst float32 und Chunking. Eine reduzierte Stichprobe nur für die Oberfläche bliebe ein zweites Orakel gegen FR-032 und ist ohne ausdrücklichen Nutzerentscheid ausgeschlossen (OD-01). Gemessen 2026-11-29, volle Referenzbevölkerung (700'000 Haushalte, keine Stichprobe): Server 2,84–3,22 s, Antwort+Render 2,85 s, externe Messung 3,57 s auf i7-8565U (4C/8T, 14 GB) vs. Referenzhardware 4 Kerne/16 GB; das interne 5-s-Ziel mit ~35 % Reserve erfüllt.
- **Alternatives considered:** Vorberechnete Dezil-Aggregate mit Hand-Update-Pfad (verworfen: die Haushaltssteuer ist je Stufe nichtlinear, exakte Ergebnisse für beliebige Stufenänderungen erfordern den Engine-Lauf ohnehin — der Update-Pfad wäre das zweite, driftende Orakel); reduzierte Stichprobe in der Oberfläche wie im Prototyp mit 4'000 Haushalten (verworfen: die Ergebnisse wichen vom CLI-Lauf ab und frassen die Reserve von NFR-012, das je Anker auf Bevölkerungsebene gilt).

## Amendment (2026-12-02)

NFR-013 wurde per Nutzerentscheid 2026-12-02 aus den Anforderungen gelöscht (Variante P — Engine als Pyodide im Browser). Die 5 s bleiben internes Budget-Ziel der Live-Neuberechnung, kein verbindliches Requirement; die Entscheidung dieses ADR (kompakte Engine, voller Lauf, ein Orakel) bleibt unverändert gültig.

## Amendment (2026-12-02, Invarianten-Cache)

Szenario-invariante Engine-Ausgaben (Sozialabgaben, Abzüge und steuerbare Einkommen, MWST, einfache Vermögenssteuer samt Grenzanteilen von Sozialabgaben und Berufskosten) werden je Bevölkerung einmal gerechnet und wiederverwendet; je Interaktion laufen nur Tarif, Grenzsatz, Steuerfussfaktoren und Aggregation. Das ist **kein Update-Pfad** im Sinne des oben verworfenen Orakels: es gibt keine zweite Rechenlogik und kein Delta, sondern ausschliesslich die gespeicherten Ausgaben derselben Engine-Funktionen — identische Eingaben ergeben identische Ausgaben (NFR-002). Der Cache-Schlüssel umfasst alle Eingaben der invarianten Blöcke (`sozialabgaben`, `abzuege`, `konsumquoten`, `vermoegenstarif`, `vermoegensverteilung`, Bevölkerung und Vermögen); reine Tarif-/Fuss-Szenarien (FR-019) invalidieren nicht, drehbare Sozialabgabesätze (FR-019(a)) erzwingen den Volllauf. Ein Äquivalenz-Gate (`tests/test_engine_invarianten_cache.py`) beweist die Übereinstimmung mit dem Volllauf im NFR-001-Massstab (CHF 0.01 je Berichtswert).
