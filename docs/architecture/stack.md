# Stack — Steuerbelastung und Steueraufkommen Schweiz

**Für den Agenten:** vor Codearbeit lesen. Record der technischen Schichten (AI Unified Process); Befehle unten.
**Status:** Verbindlich (freigegeben durch den Nutzer, 2026-11-29). Architektur-Entscheide: ADR-001 (Stack), ADR-002 (Live-Performance), beide Accepted. OD-02, OD-03, OD-04, OD-05 und OD-06 entschieden. Die Fach-Entscheide Q1–Q15 samt Prototyp-Korrekturen stehen verbindlich in `docs/requirements.md` Abschnitt 9 und werden hier nicht erneut begründet.
**Pilot:** Kanton Zürich mit allen Gemeinden (C-001). **Referenzjahr:** 2025; Proxy-Jahre je Quelle dokumentiert (`docs/datenquellen-2025.md`).
**Stand:** 2026-12-02

## Layers

| Layer       | Technology                                                          | Skill | Test skill | Location                     |
|-------------|---------------------------------------------------------------------|-------|------------|------------------------------|
| Migration   | –                                                                   | –     | –          | –                            |
| Persistence | –                                                                   | –     | –          | –                            |
| Client      | –                                                                   | –     | –          | –                            |
| Service     | Python 3.12+ (uv-Projekt), Numpy/pandas, pydantic                    | –     | –          | `src/steuerschweiz/`         |
| API         | FastAPI, interner JSON-Dienst der Oberfläche                        | –     | –          | `src/steuerschweiz/web/`     |
| UI          | Statisches HTML/JS/SVG, von FastAPI ausgeliefert, kein Build-Schritt | –     | –          | `src/steuerschweiz/web/static/` |
| Browser     | Pyodide 314.0.8 im Web-Worker (numpy 2.4.6), statische Pages-App    | –     | –          | `web/pages/`, `src/steuerschweiz/browser/` |
| E2E         | Playwright                                                          | –     | –          | `tests/e2e/`                 |

- Keine Datenbank, daher kein Migration- und kein Persistence-Layer: alle fachlichen Zahlen liegen als versionierte Datendateien unter `data/` (FR-025, C-002, C-005); Lader und Schemas sind das Service-Modul `steuerschweiz.daten`.
- Kein Client-Layer: der Lauf rechnet ohne Netzwerk (NFR-009). ESTV-Grunddaten-Export ist der entschiedene Offline-Importpfad (OD-02); der Einleseweg ist Implementation-Detail von Ticket #2.
- Keine Layer-Skills installiert: `/use-case-implement` baut diese Layer aus eigenem Wissen. Test-Spalte `–` heisst hier «kein installiertes Layer-Skill», nicht «keine Tests» — getestet wird mit pytest in-process (Service, API) und Playwright gegen die laufende App (E2E). Für E2E ist das Plugin `aiup-playwright` (Test-Skill `playwright-e2e-test`, tests against running application) zu installieren.
- Browser-Layer (Variante P, Nutzerentscheid 2026-12-02): Pages-App nur Desktop; 4 Worker, 3 als RAM-Rückfall; Merge in Python (`steuerschweiz.browser`), keine JS-Rechenlogik; Äquivalenz-Gate `scripts/gate_baue_aquivalenz.py` ([#11.6]); E2E `tests/e2e/test_uc_pages_*.py` — falls Playwright seinen Node nicht findet: `PLAYWRIGHT_NODEJS_PATH=/usr/bin/node`.

**Fachschichten des Projekts, auf die Layer gemappt:**

| Fachschicht                  | Technologie-Entscheid                                                                                          | Ort                        |
|------------------------------|-----------------------------------------------------------------------------------------------------------------|-----------------------------|
| Datenimport                  | pydantic-Schemas und Laden aller Dateiarten in `steuerschweiz.daten` (dreizehn je Kanton/Jahr, zuzüglich `data/projekt.yaml`); YAML (Parameter) und CSV (Verteilungen, Tabellen); Validierung mit Abbruch, Quelle/Referenzjahr/Proxy-Jahr/Stand je Datei; `uv run validate` prüft alle | `steuerschweiz.daten`       |
| Bevölkerungsgenerator        | Numpy, geseedeter Generator (NFR-002); Lognormal je Dezil, Spitzenschwanz, korrelierte Gemeindezuteilung          | `steuerschweiz.bevoelkerung` |
| Steuer-/Simulations-Engine   | reine Funktionsschicht: `simuliere(szenario, datenstand, bevoelkerung)` — kein Parameter-Objekt, kein IO; DOM-frei, vektorisiert (im Prototyp als reines Modul bewiesen) | `steuerschweiz.engine`      |
| Kalibrierung                 | eigener Modulschritt: Engine-Läufe gegen die Anker-Tafel, Faktor-Iteration in 1-%-Schritten multiplikativ (FR-016(f), NFR-012) | `steuerschweiz.kalibrierung` |
| Szenario-/Metrik-Aggregation | Numpy/pandas-Aggregation, Bericht als Markdown, Szenarien als Dateien versioniert                               | `steuerschweiz.aggregation`  |
| Weboberfläche                | FastAPI + statisches Frontend als Schale über der Engine (SVG-Stufenkurve mit ziehbaren Punkten, Prototyp-erprobt) | `steuerschweiz.web`         |

**Integration layer:**

| Use case offered through | Tested in | Test skill |
|--------------------------|-----------|------------|
| UI                       | API       | – (pytest + FastAPI TestClient, in-process) |
| API                      | API       | – (pytest + FastAPI TestClient, in-process) |
| Service                  | Service   | – (pytest, in-process; CLI-Läufe nach FR-032) |

**E2E scope:** Use cases and test cases: Browser-Test für UC-08; die TC-*-Journeys folgen, sobald Testfälle definiert sind.

## Module layout

```
steuer-schweiz/
├── data/                          versionierte Eingabedateien (committet), je Datei quelle/referenzjahr/stand (FR-027)
│   ├── projekt.yaml               Projektkonfiguration: Kanton und Referenzjahr (OD-03, FR-030)
│   ├── zh/<referenzjahr>/         dreizehn Dateiarten: tarife.yaml (inkl. Bundestarife), steuerfuesse.yaml
│   │                              (Kantons-/Gemeindesteuerfüsse), abzuege.yaml, verteilung_einkommen.csv,
│   │                              konsumquoten.csv, gemeinden_erwartet.csv, sozialabgaben.yaml,
│   │                              vermoegenstarif.yaml, verteilung_vermoegen.csv,
│   │                              verteilung_uebrige_einkuenfte.csv (A-011), verrechnungssteuer.yaml,
│   │                              bevoelkerung.yaml, kalibrierung.yaml (jahr-spezifische Faktoren);
│   │                              Anker, JP-Basiswerte, Bundesaggregate folgen mit #1.4–#1.7
│   └── <testkanton>/…             NFR-010/FR-028: zweiter Kanton allein mit Dateien
├── src/steuerschweiz/
│   ├── daten/        FR-025–FR-030: Schemas, Lader, Quellen-Abgleich der Tarife, Pflichtwert-Abbruch, Datenstand
│   ├── bevoelkerung/ FR-009–FR-013: Generator mit Seed, Spitzenschwanz, korrelierte Gemeindezuteilung,
│   │                             Soll/Ist-Validierungsbericht, Baseline-Dezilgrenzen (FR-022, dezile.py)
│   ├── engine/       FR-001–FR-008: reine Rechenkern-Funktionen (vektorisiert, ohne IO)
│   ├── kalibrierung/ FR-016, NFR-012: Anker-Abgleich, Iteration in 1-%-Schritten multiplikativ
│   ├── aggregation/  FR-014–FR-024, FR-033, FR-034: Aufkommen je Ebene/Art/Empfänger, Dezile,
│   │                             JP-Block, Bundesaggregate, Szenarien, Bericht
│   ├── browser/      Variante P: Pyodide-Worker-Protokoll, Slice-Transfer, Merge
│   ├── web/          FR-031: FastAPI-App (api.py) und static/ (HTML/JS/SVG)
│   └── cli.py        FR-032: lauf, kalibriere, szenario, bericht
├── web/pages/            Pages-Fork der Oberfläche (relative Pfade; Originale unter src/steuerschweiz/web/static bleiben)
├── dist/bevoelkerung/    Bevölkerungs-Cache (NPZ + Sidecar, OD-08; nicht committet)
├── ergebnisse/           Szenario-Versionierung und Berichte (FR-021, FR-030)
└── tests/                pytest; tests/e2e/ (Playwright)
```

**Startpunkt Prototyp, kein Doppel-Bau.** Der Prototyp (Wegwerf-Artefakt, Commit `4886729`) hat die Fachlogik als reines, DOM-freies Modul und die Seite als dünne Hülle bewiesen. Seine getestete Struktur wird überführt:

| Getestete Prototyp-Struktur                                                        | Ziel-Modul             |
|------------------------------------------------------------------------------------|------------------------|
| Stufen-Semantik `{ab, satz}`, `einfacherTarif` (Klemmen überlappender Grenzen; keine Monotonieprüfung) | `engine.tarif`   |
| `steuerfall`: Sozialabgaben → Abzüge → steuerbar → einfacher Tarif × Steuerfüsse (C-006) | `engine.haushalt` |
| `mitMwst`: drei Satzgruppen, Steueranteil satz/(100+satz) (A-005)                    | `engine.mwst`          |
| `setzeDezile`: personengewichtet, auf der Baseline fixiert (FR-022)                  | `aggregation.dezile` — Zielzustand; Baseline-Bildung in `bevoelkerung.dezile`, Übergang in #1.8 dokumentiert |
| `dezilAufkommen`: nur pro-Person-Anteile, eine Quelle für zwei Panels                 | `aggregation.aufkommen` |
| `kennzahlen`: NP/JP/Bundesaggregate getrennt, `totalProPerson` vs. `totalAggregat`   | `aggregation.kennzahlen` |
| `jpAufkommen`: Skalierung mit dem Steuerfuss, Basis konstant (A-017)                 | `aggregation.jp`       |
| Anker-Tafel (je Ebene/Steuerart, Abweichung, ±5 %; Struktur-Offset A-024)                                  | `kalibrierung.anker`  |
| SVG-Stufenkurve, ziehbare Punkte, erste Grenze fest 0, Klemmung (Monotoniewarnung nicht übernommen) | `web/static`           |

Neu gegenüber dem Prototyp: Vermögenssteuer (Q9), Erwerbsstatus (FR-004(c)), Alter, korrelierte Gemeindezuteilung (FR-009(a), im Prototyp noch unabhängig), Kalibrierungs-Iteration (FR-016(f)), Import aus Dateien statt Codekonstanten (FR-025), CLI-Läufe und Szenario-Versionierung.

## Datenfluss

1. **Import (offline):** `data/` → Schema- und Quellenprüfung, Abbruch bei Fehler oder fehlendem Pflichtwert (FR-026, FR-029) → Datenstand (FR-027, FR-030). Kein Netz zur Laufzeit (NFR-009).
2. **Bevölkerung:** Verteilungen + Seed → Generator → Adapter: Einkommens-Split je Erwachsenem (dokumentierte Annahme) und übrige Einkünfte als eigener Kanal — steuerlich gezählt, nicht beitragspflichtig (A-011) → Engine-`Bevoelkerung` → Soll/Ist-Validierungsbericht (FR-013), Baseline-Dezilgrenzen fixiert (FR-022, `bevoelkerung.dezile`). Deterministisch (FR-010, NFR-002); kein Cache im Code, Format offen (OD-08).
3. **Baseline und Kalibrierung:** Engine-Lauf → Abgleich je Anker gegen die Tafel (NFR-012, ±5 % je Anker; Struktur-Offset-Ausnahme A-024) → Faktor-Iteration in 1-%-Schritten multiplikativ (FR-016(f)) → Faktoren nach `data/<kanton>/<referenzjahr>/kalibrierung.yaml` → finaler Basislauf, vollständig in höchstens fünf Minuten (NFR-003).
4. **Szenario:** Szenario-Kopie des Datenstands; ausschliesslich Tarifstufen des einfachen Kantonstarifs und Steuerfüsse sind änderbar (FR-019) → Engine-Lauf auf derselben Bevölkerung und denselben Dezilgrenzen (FR-020, FR-022) → drei Metriken (FR-023) → versioniertes Ergebnis und Bericht (FR-021, NFR-004–NFR-007).
5. **Web (Schale):** Beim Start lädt die App Bevölkerung und Baseline einmal in den Speicher. Jede Änderung → `POST /api/rechne` → exakt dieselbe Engine-Funktion wie im CLI (FR-032 by construction) → Metriken-JSON → Panels aktualisieren sich ohne manuellen Neuaufruf (FR-031(a)). Zielgrösse intern 5 s pro Lauf (ehemals NFR-013, gelöscht 2026-12-02 — kein Requirement mehr); Messwerte und Begründung in ADR-002.
6. **Browser (Variante P):** GitHub Pages lädt Pyodide 314.0.8, die NPZ und `data/`; 4 Worker rechnen je ein Segment, der Haupt-Thread merged in Python (`steuerschweiz.browser`) und liefert dasselbe `als_json` (FR-032). Nur Desktop; nach dem ersten Laden kein Netz mehr (NFR-009).

## API contract

Interner JSON-Dienst der Oberfläche, kein öffentlicher Vertrag, code-first (das von FastAPI erzeugte OpenAPI-Dokument ist Ausgabe, nie Input). Endpunkte:

- `GET /api/stand` — Datenstand: Quellen, Referenzjahr, Proxy-Jahr, Seed, Version der Kalibrierungsfaktoren (FR-030, NFR-004).
- `GET /api/baseline` — Baseline-Parameter und Baseline-Metriken.
- `POST /api/rechne` — Body: Szenario-Parameter (Tarifstufen, Steuerfüsse; pydantic-geprüft). Response: drei Metriken nach FR-023, Anker-Abweichungen, Bezugsbasis je Zahl (FR-001(e)).
- `GET /api/gemeinden` — Gemeinden mit Steuerfuss und Anteil für die Regler.
- `GET /api/szenario` — aktuelles Szenario der Sitzung mit Änderungsliste gegenüber der Baseline (FR-021).
- `POST /api/szenario` — Szenario setzen und validieren; nur Tarifstufen und Steuerfüsse (FR-019).

Fehler-Codes: 422 = Body-Validierung — fehlende Pflichtwerte ohne Ersatzwert (FR-029) und gesperrte Felder (FR-019: nur Tarifstufen und Steuerfüsse sind änderbar); 400 = fachlich nicht anwendbar (z. B. unbekannte Gemeinde). Tarifstufen werden ohne Monotonieprüfung übernommen; der Lauf rechnet weiter (FR-026, FR-031(c)).

## Commands

| Purpose            | Command |
|--------------------|---------|
| Build              | `uv sync` |
| Datenvalidierung   | `uv run validate` (Schema-/Plausibilitätsprüfung der Datendateien) |
| Unit tests         | `uv run pytest` |
| Integration tests  | `uv run pytest` (in-process, gleiche Suite) |
| End-to-end tests   | `uv run pytest -m e2e` (einmalig `uv run playwright install chromium`; Default-Suite läuft mit `-m 'not e2e'`) |
| Lint und Format    | `uv run ruff check` · `uv run ruff format --check` |
| Typen              | `uv run pyright` |
| Voller Szenario-Lauf mit Anker-Tafel | `uv run simuliere --kanton zh [--jahr JJJJ] [--seed N] [--haushalte K]` · Alias: `uv run steuerschweiz lauf` (dieselben Optionen) |
| Kalibrierung der Anker iterieren (1-%-Schritte, Protokoll in kalibrierung.yaml) | `uv run kalibriere --kanton zh [--jahr JJJJ]` |
| Szenario anlegen, speichern, vergleichen | `uv run szenario --kanton zh --name <name> [--datei <vorlage.yaml>] [--tarifstufe grundtarif:58000:7.5] [--kantonssteuerfuss-einkommen 95] [--gemeindesteuerfuss 261:119:119] [--laden]` |
| Markdown-Bericht (Baseline/Szenarien) | `uv run bericht [--kanton zh] [--szenario <name> [--szenario <name> …]]` |
| Live-App           | `uv run steuerschweiz web --kanton zh` |

## Markers

Jedes Layer-Skill pflegt eigene Zeilen hier; noch ist keines installiert. Nicht von Hand editieren, sondern das Layer-Skill erneut laufen lassen.

| Layer | Skill | Kind | Marker to grep for |
|-------|-------|------|--------------------|
| All   | –     | Code | `# UC-XXX BR-YYY:` direkt über der Funktion, die die Regel erzwingt |
| E2E   | pytest-playwright | Test | `# UC-XXX BR-YYY:` direkt über dem Testschritt, der die Regel prüft (`@pytest.mark.e2e`, `tests/e2e/`) |

## Offene Designfragen

Nicht entschieden, ausser wo ein Entscheid vermerkt ist; jede Antwort wird ADR-Update, Anforderungen-Notiz oder Ticket-Detail.

| ID   | Frage | Kontext |
|------|-------|---------|
| OD-01 | Performance-Strategie Live-Rekalkulation bei ~700'000 Haushalten | **Entschieden (2026-12-02, Variante P):** voller vektorisierter Lauf (ADR-002), gemessen 2,84–3,22 s; Invarianten-Cache gebaut (ADR-002-Amendment). Keine reduzierte Stichprobe — sie wäre ein zweites Oracle gegen FR-032. |
| OD-02 | ESTV-Import-Pfad | **Entschieden (2026-11-29):** ESTV-Grunddaten-Export (Grunddaten-Modul des ESTV-Steuerrechners); Rohdaten werden nicht unverändert weiterveröffentlicht (C-009). Wie der Export eingelesen wird — JSON-Endpunkte oder kuratierte Dateien — ist Implementation-Detail von Ticket #2, keine offene Designfrage. Die Laufzeit bleibt offline (NFR-009). |
| OD-03 | Referenzjahr (Q8) | **Entschieden (2026-11-29):** Referenzjahr 2025 für ESTV-Grunddaten und ZH-Jahresrechnung. Quellen ohne 2025-Publikation laufen als markierte Proxy-Jahre (u. a. BFS SILC 2024, BFS-HABE 2023, ESTV-MWST 2024, ESTV-Steuerstatistik-Detail 2023); Quelle und Proxy-Jahr je Datendatei (FR-027), Details in `docs/datenquellen-2025.md`; Ersetzung bei Erscheinen der 2025er-Publikation. |
| OD-04 | Kalibrierungs-Workflow und -Hebel | **Entschieden (2026-11-29, Nutzerentscheid):** Workflow als wiederholbares Werkzeug (CLI-Schritt `kalibriere`, Teil des Basislaufs — umgesetzt in Ticket #8). Hebelmenge endgültig freigegeben: Verteilungsmittel-Skalierung + drei Satzgruppen-Faktoren (A-006); kein direkter Multiplikator auf ein Anker-Aufkommen. 1-%-Schritte multiplikativ (FR-016(f)). Anker mit strukturellem Offset gelten mit Ausweis als erfüllt (A-024). |
| OD-05 | Verheiratetentarif (A-016) | **Entschieden (2026-11-29, Datenbefund):** Der ESTV-Export liefert einen expliziten ZH-Verheirateten-Tarif (eigene Stufentabelle, kein Splitting). Das Modell rechnet mit dem expliziten Verheirateten-Tarif aus der Datendatei; ein Splitting-Faktor existiert nicht. |
| OD-06 | E2E-Umfang | **Entschieden (2026-11-29, Nutzerentscheid):** Use cases and test cases — Browser-Test für UC-08 (umgesetzt in `tests/e2e/test_uc08_oberflaeche.py`); TC-*-Journeys folgen, sobald Testfälle definiert sind. |
| OD-07 | Frontend-Anteil | Vorschlag: statisches HTML/JS/SVG ohne Build-Schritt (Prototyp-erprobt). Alternative: HTMX oder ein kleines Framework, falls gewünscht. |
| OD-08 | Bevölkerungs-Cache-Format | **Entschieden (2026-12-02, Variante P):** NPZ + Sidecar-YAML (nur Numpy; pyarrow fehlt in der Pyodide-Distribution); Laden mit `datenstand_hash`-Prüfung. Gemessen 13,5 MB komprimiert. |
