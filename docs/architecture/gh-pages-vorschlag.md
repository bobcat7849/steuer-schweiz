# Vorschlag: Publikation auf GitHub Pages

**Status:** Umsetzungsentscheid: Variante P (Nutzerentscheid 2026-12-02), Publikationsweg a. Abschnitte 1–8 bleiben historische Entscheidungsdokumentation; NFR-013 ist gelöscht (`64b5e2b`), die 5 s sind internes Ziel.
**Repo:** `bobcat7849/steuer-schweiz` (privat). **Pilot:** Kanton Zürich, Referenzjahr 2025.

## 1. Ausgangslage — verifizierte Fakten

- **Pages liefert nur statische Dateien** (GitHub-Docs: «static site hosting service»). Die heutige Oberfläche ist aber eine FastAPI-Schale: Bei jeder Änderung läuft die Engine als voller Numpy-Lauf über die Bevölkerung — `POST /api/rechne` → `vergleiche()` → `simuliere()` (`api.py:172–209`, `szenario.py:341–383`), gemessen 2,84–3,22 s bei ~700'000 Haushalten (ADR-002:20). Nur die Baseline wird kurzgeschlossen (Deep-Copy des Startberichts, `api.py:184–185`).
- **Was die Panels zeigen, ist ein Berichts-JSON**, kein Rechenangebot: gemessen 46–56 KB pro Antwort (Baseline 45'864 B, Szenario 54'898–55'766 B; Messung 2026-12-02, 5'000 Haushalte, dieselbe `als_json`-Struktur wie im Volllauf). Kleine Dateien — das ist der Hebel für Pages.
- **Der Szenario-Raum ist kontinuierlich und riesig:** 2 Tarife à 13 Stufen (`tarife.yaml:9–64`), Grenzen in 100-CHF-Raster und Sätze in 0,1-%-Raster (`app.js:71–81`), dazu Kantonssteuerfuss und 160 Gemeindefüsse je 0–200 in 1er-Schritten (`index.html:66–88`, `steuerfuesse.yaml`). Schon die 26 Stufen-Sätze allein ergeben 1001^26 ≈ 10^78 Kombinationen — ein Vollraster ist ausgeschlossen. ADR-002:20 verwirft vorberechnete Aggregate ausserdem als «zweites, driftendes Orakel» gegen FR-032.
- **Frontend hängt an absoluten Pfaden:** `/static/…` (`index.html:8,193`) und `/api/…` (`app.js:574–590, 327–331`). Unter einer Projekt-Site `https://<user>.github.io/steuer-schweiz/` brechen absolute Pfade; alle URLs müssen relativ werden.
- **Privates Repo:** GitHub Free liefert Pages nur aus öffentlichen Repos (Wechsel auf privat unpublish die Site). Private Quell-Repos brauchen GitHub Pro (persönlich, ~US$4/Monat) oder Team; die Site bleibt dabei immer öffentlich. Zugriffsbeschränkte Pages-Sites gibt es nur mit Enterprise Cloud.
- **Actions-Runner `ubuntu-latest`** hat 4 vCPU / 16 GB — entspricht der Referenzhardware aus NFR-003/ADR-002; der Lauf im Build ist also repräsentativ.

## 2. Empfehlung

**Option 1 in zwei Stufen** (Stufe 1 ist der brauchbare Kern von Option 3):

1. **Stufe 1 — Berichte + Dokumentation statisch (0,5–1 PT).** Actions rendert `ergebnisse/zh/2025/*.md` und `docs/datenquellen-2025.md` zu HTML und publiziert sie. Sofortiger Nutzen, kein Risiko.
2. **Stufe 2 — Statischer Szenario-Explorer (zusätzliche 2–4 PT).** Actions rechnet die kuratierten Szenarien aus `data/zh/2025/szenarien/` (heute: `progression-2025.yaml`) mit derselben Engine durch und hostet die Berichts-JSONs plus ein schreibgeschütztes Frontend (Fork von `app.js`). Die Oberfläche — Panels, Stufenkurve, Anker-Tafel — steht damit öffentlich auf Pages; «interaktiv» heisst dort: Szenario aus einer Liste wählen und vergleichen, nicht freies Editieren.

**Begründung.** Freies Editieren mit Live-Neuberechnung (FR-031(c), NFR-013, Budget 5 s in `api.py:51`) braucht zwingend den Python-Prozess — auf Pages unmöglich. Der Explorer ist kein zweites Orakel, denn die Zahlen entstehen im Build aus exakt denselben `fuehre_aus`/`vergleiche`-Aufrufen wie im CLI und in der Web-App (FR-032 bleibt konstruiert erfüllt); anders als der von ADR-002 verworfene Hand-Update-Pfad drifft nichts, weil nichts im Browser gerechnet wird. Die Berichts-JSONs sind klein genug für jede Szenario-Anzahl, die realistisch kuratiert wird (50 Szenarien ≈ 2,8 MB). Option 2 scheitert am verbindlichen NFR-013 (Begründung unten), Option 3 als Alleinlösung lässt die gewünschte Oberfläche weg und scheitert am Hosting-Markt, wenn die App öffentlich laufen soll.

**Bedingung privates Repo — drei Wege, empfohlen Weg c:**

| Weg | Konsequenz |
| --- | --- |
| a) Repo öffnen | Gratis; veröffentlicht aber auch `data/` und Quellcode. C-009 (`requirements.md:273`) betrifft unveränderte ESTV-Rohdaten — die kuratierten Dateien sind eigene Transformation — trotzdem ein bewusster Entscheid. |
| b) GitHub Pro (~US$4/Monat) | Quellrepo bleibt privat; Pages-Site bleibt trotzdem öffentlich im Internet. |
| c) **Öffentliches Publikations-Repo (empfohlen)** | Privates Quellrepo unverändert; Actions pusht nur die generierte Site in ein öffentliches Repo `steuer-schweiz-pages`, das dort Pages aktiviert hat. Kein Plan, kein Datenexport: veröffentlicht werden nur Rechenergebnisse (= eigene Arbeit nach C-009) plus das Lesefrontend. Ein PAT-Secret mit `contents:write` auf dem Zielrepo nötig. |

## 3. Optionen im Detail

### Option 1 — Vorberechnete Szenario-Daten + statischer Explorer (empfohlen)

**Diskretisierung:** nicht mathematisch (der Raum ist zu gross, Abschnitt 1), sondern **kuratiert**: jede Szenario-Datei unter `data/zh/2025/szenarien/` (Format existiert, FR-021/FR-019) wird im Build einmal durchgerechnet. Neue öffentliche Szenarien entstehen per Commit + Workflow-Lauf — gleich wie heute im CLI (`uv run bericht --szenario <name>`).

**Kein zweites Orakel:** Export und Web-App rufen dieselben Funktionen (`fuehre_aus` in `lauf.py:104–146`, `vergleiche` in `szenario.py:341–383`) — dieselbe Engine, dieselbe Kalibrierung, derselbe Seed, ausgewiesen über `datenstand_hash`/`parameter_hash` (NFR-004 bleibt erfüllt, die Werte wandern in `stand.json`). NFR-009 bleibt erfüllt: gerechnet wird offline im Build aus den Repo-Daten.

### Option 2 — Engine im Browser (Pyodide/WASM): verworfen

Pyodide führt zwar denselben Python-Code aus (kein Doppelorakel wie eine JS-Portierung, die ADR-001:19 ohnehin verwirft), aber:

- **NFR-013 vermutlich verletzt:** der Lauf dauert nativ auf 4 Kernen schon 2,84–3,22 s (ADR-002:20); WASM ist einthreadig und ohne BLAS-Tuning, realistisch 1,5–3× langsamer → 4–10 s je Interaktion. Der 5-Sekunden-Wert ist verbindlich (`requirements.md:261`).
- **Payload:** Bevölkerungs-Arrays ≈ 107 MB roh (gemessen 762'984 B bei 5'000 Haushalten × 140); als Download ~30–60 MB komprimiert plus Pyodide-Laufzeit, oder Generierung im Browser in Minutenordnung. Beides unbrauchbar für eine öffentliche Demo-Seite.
- **Aufwand 5–10 PT** für Wheel-Build, numpy-Pinning, Worker-Aufteilung — mit ungewissem Ergebnis. Nicht empfehlen.

### Option 3 — Pages nur für Dokumentation/Berichte; App bleibt woanders

Als **Stufe 1** vollständig enthalten (siehe Empfehlung). Als Voll-Variante («interaktive App öffentlich hosten») scheitert es am Markt: Render Free bietet 512 MB / 0,1 CPU (App-Arbeitssatz laut ADR-002:18 rund 0,5–1 GB) und schläft nach 15 min; HF Spaces verlangt seit 2026 für Docker/Gradio-Spaces einen Bezahlplan (PRO). Es bleibt: **lokal laufen lassen** (`uv run steuerschweiz web --kanton zh`, `stack.md:126` — FR-032-konform, null Aufwand) oder eine kleine VM ab ~CHF 10–25/Monat (z. B. 1 vCPU/2 GB). Kein kostenloser Weg passt auf die Spezifikation.

## 4. Benötigte Schritte (Stufe 2)

### 4.1 Workflow `.github/workflows/pages.yml`

```yaml
name: pages
on:
  push: { branches: [main] }
  workflow_dispatch:
permissions: { contents: read, pages: write, id-token: write }
concurrency: { group: "pages", cancel-in-progress: true }
jobs:
  bauen:
    runs-on: ubuntu-latest          # 4 vCPU / 16 GB = Referenzhardware (NFR-003)
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5     # aktuelles Major-Release verwenden
        with: { python-version: "3.12" }
      - run: uv sync
      - run: uv run validate
      - run: uv run pytest -m "not e2e"
      - run: uv run python scripts/export_pages.py --ziel _site
      - uses: actions/upload-pages-artifact@v3
        with: { path: _site }
  veroeffentlichen:
    needs: bauen
    runs-on: ubuntu-latest
    environment: { name: github-pages }
    steps:
      - uses: actions/deploy-pages@v4   # Weg a/b; Weg c siehe unten
```

Weg c (privates Quellrepo): `veroeffentlichen` ersetzt `deploy-pages` durch einen Push des Artifacts in das öffentliche `steuer-schweiz-pages`-Repo (z. B. `peaceiris/actions-gh-pages@v4` mit `external_repository` und PAT-Secret). Laufzeit: Basellauf von NFR-003 gedeckt (≤ 5 min) plus ~3–5 s je Szenario — weit unter jedem Runner-Limit.

### 4.2 Export-Skript `scripts/export_pages.py`

CLI-Einstiegspunkt (keine Fachlogik im Skript, nur Orchestrierung — Konvention aus `docs/architecture/stack.md`):

1. `fuehre_aus("zh", 2025)` **einmal** laden (Bevölkerung + Kalibrierung + Baseline).
2. Für jede `data/zh/2025/szenarien/*.yaml`: `erstelle_szenario` → `vergleiche` → `als_json` (identisch zu `api.py:191–193`); dazu die Szenario-Parameter (Tarife, Füsse, Änderungsliste — die Struktur von `GET /api/szenario`, `api.py:241–248`).
3. Schreiben nach `_site/`:

```
_site/
├── index.html, static/        read-only-Frontend (Kopie/Fork, keine Änderung an src/)
├── stand.json                 entspricht GET /api/stand (inkl. datenstand_hash, seed, NFR-008-Texte)
├── gemeinden.json             entspricht GET /api/gemeinden
├── szenarien/index.json       Liste: Name, Beschreibung, Änderungsliste je Szenario
├── szenarien/baseline.json    Baseline-Bericht
└── szenarien/<name>.json      Parameter + Bericht je kuratiertem Szenario
```

Berichte (Stufe 1): `ergebnisse/zh/2025/*.md` + `docs/datenquellen-2025.md` mit einem Markdown-Renderer (z. B. python-markdown als Dev-Abhängigkeit) zu `_site/bericht/*.html`.

### 4.3 Frontend: `app.js`/`index.html` auf JSON umstellen

Der Fork ändert nur die Datenquelle und entfernt die Editoren; alle Render-Funktionen bleiben unangetastet:

- **Datenquelle:** `init()` (`app.js:573–590`, heute `hole("/api/stand")` etc.) lädt `stand.json`, `gemeinden.json`, `szenarien/index.json`; statt `POST /api/rechne` (`app.js:320–352`) wählt eine Liste/Dropdown ein Szenario und lädt `szenarien/<name>.json` → `rendere(bericht)` (`app.js:539–546`) — Render-Code `app.js:361–537` und `zeichneGraph` (`app.js:132–162`) unverändert; die Szenario-Kurve kommt aus dem geladenen JSON statt aus lokalen Stufen-Edits.
- **Entfernen/Stilllegen:** Drag-Interaktion (`app.js:174–206`, Listener `app.js:625–630`), Stufen-Inputs (`app.js:237–249, 606–610`), Fuss-Slider (`app.js:296–305, 611–623`), `payload()`/`planen()` (`app.js:307–318`) — FR-031(d) wird damit «alles schreibgeschützt» von der Anzeige-Seite her erfüllt.
- **Statuszeile:** «Berechnet in … s» ersetzen durch Build-Vermerk («Berechnet im GitHub-Actions-Build vom <Datum>, Server-Messung X s auf Referenzhardware») — die `meta`-Felder im JSON sind Build-Messungen; Budget-Aussage (NFR-013) nur bezogen auf den Build.
- **Pfade (base path):** Projekt-Site liegt unter `/steuer-schweiz/`, also alle URLs relativ setzen: `index.html` `static/style.css` statt `/static/style.css` (`index.html:8,193`); fetches `stand.json`, `szenarien/<name>.json` relativ. Kein Build-Schritt nötig (bleibt bei stack.md:17 «kein Build-Schritt»); falls Jekyll auf Pages dazwischenfunkt: leere `.nojekyll`-Datei ins Site-Root.
- **Originale unberührt lassen:** `src/steuerschweiz/web/static/` und die E2E-Tests (`tests/e2e/test_uc08_oberflaeche.py`) bleiben wie sie sind — der Explorer ist ein separates Artefakt, sonst müsste die FR-031-App gegen zwei Deployment-Ziele getestet werden.

### 4.4 Pages-Einstellungen

Repo-Settings → Pages → Source: **GitHub Actions** (Weg a/b) bzw. Pages im Publikations-Repo aktivieren (Weg c). Größenlimits unkritisch (Pages: ~1 GB Site, 100 MB je Datei; wir brauchen ~3 MB).

## 5. Grenzen auf Pages

- **Keine freie Parameteränderung, keine Live-Neuberechnung** (FR-031(c), NFR-013): an den Python-Prozess gebunden, bleibt lokal (`uv run steuerschweiz web`). Der Explorer ist Anzeige-Artefakt, kein Ersatz.
- **Kein Sitzungsstand:** `POST /api/szenario` entfällt; der Explorer ist zustandslos, jede Auswahl ein Datei-Laden.
- **Neue Szenarien nur per Commit** + Workflow-Lauf (Minuten); Aktualität = Build-Zeitpunkt. Daten- oder Kalibrierungsänderungen erfordern ebenfalls einen Rebuild — der Snapshot-Charakter ist im `stand.json` ausgewiesen.
- **Keine Server-Validierung im Browser:** Die pydantic-Prüfung (422-Fälle, `api.py:65–82`) entfällt, weil nichts eingegeben wird — die kuratierten Dateien sind bereits durch `engine_szenario` im Build geprüft (`api.py:284–296`-Äquivalent im Skript).

## 6. Aufwandsschätzung

| Option | Aufwand | Ergebnis |
| --- | --- | --- |
| 1, Stufe 1 (Berichte + Doku) | 0,5–1 PT | Öffentliche Seite mit gerenderten Berichten; Basis für Stufe 2 |
| 1, Stufe 2 (Szenario-Explorer) | +2–4 PT (Export-Skript 0,5–1; Frontend-Fork 1–2; Workflow 0,25; Doku 0,5) | Lesende Oberfläche auf Pages, Szenario-Auswahl und -Vergleich |
| 2 (Pyodide/WASM) | 5–10 PT, hohes Risiko | Verworfen: NFR-013 vermutlich verletzt, ~107 MB Arrays oder minutenlanger Start |
| 3 voll (App extern hosten) | 0,5–1 PT Einrichtung + ~CHF 10–25/Monat | FR-031-konforme App öffentlich — kein kostenloser Host erfüllt die Spezifikation |

## 7. Zerlegung: vorrechnen vs. live simulieren

**Kurzantwort:** teilweise — **Steuerfüsse lassen sich exakt vorrechnen und im Browser live simulieren; Tarifänderungen nicht.** Ein Explorer könnte damit mehr als kuratierte Szenarien wählen: freie Fuss-Regler mit exakter Live-Rechnung; die Tarif-Dimension bleibt kuratiert. Keine Anforderung ändert sich dadurch (FR-031/NFR-013 bleiben an die lokale App gebunden); der Abschnitt präzisiert Abschnitt 5, er widerspricht ihm nicht.

### 7.1 Befund im Code: drei Eingaben, zwei Wirkungsarten

Drehbar sind genau drei Felder (`SzenarioEingabe`, `api.py:57–69`); alles andere lehnt `extra="forbid"` ab (`schema.py:174–181`) — «weitere Regler» existieren im Eingabemodell nicht.

| Eingabe | Wirkung in der Engine | zerlegbar? |
| --- | --- | --- |
| Kantonssteuerfuss (Einkommen/Vermögen) | reiner Multiplikator auf der je Haushalt vorberechneten einfachen Kantonssteuer vor Füssen (`haushalt.py:180–181, 193–199`) | **ja, exakt** |
| Gemeindefüsse (160 × Einkommen/Vermögen) | Multiplikator je Haushaltsgemeinde (`haushalt.py:182–187, 196, 198–199`) | **ja, exakt** |
| Tarifstufen (2 Tarife à 13 Stufen) | stückweise linear je Haushalt, Grenzen und Sätze frei (`tarif.py:57–93`, `schema.py:84–88`) | **nein** |

- **Warum die Füsse exakt gehen:** Der Kantonstarif liefert zuerst das Grundsteuermass `einfach_kanton` je Haushalt, die Füsse multiplizieren dahinter (Faktormodell C-006, `haushalt.py:168–201`) — Progression und Füsse **interagieren nicht**; der Grund-/Verheiratetetentarif-Unterschied sitzt im vorberechneten Mass (`haushalt.py:168–172`), nicht im Faktor. «Resultat = Basis × Faktor» stimmt pro Haushalt exakt (je Ebene ein Faktor), für Aggregate als Zellsummenformel (7.3). Invariant gegen beide Fuss-Regler: Bundestarif (bewusst nicht drehbar, `simulation.py:26–31`), Sozialabgaben (`sozial.py:78–82`), MWST (`mwst.py:58–60`), Vermögenstarif und -verteilung (`vermoegen.py:28–31`, `simulation.py:103–110`); der JP-Block ist selbst schon reine Fuss-Skalierung (`jp.py:64–112`).
- **Warum die Tarife nicht gehen:** `steuerbar_kanton` bliebe zwar unverändert (Abzüge hängen nicht am Kantonstarif, `haushalt.py:151–166`), aber `einfacher_tarif` rechnet je Stufe `max(min(x, bis) − von, 0) × satz` (`tarif.py:85–93`) mit freien Knicken. Exakt wäre nur `max(x − g, 0)` je Haushalt für jedes denkbare `g` — das ist die volle Bevölkerungs-Verteilung. Eine Perzentil-/Histogramm-Basistabelle wäre eine Näherung: Sie verletzt die Exaktheit (NFR-001, FR-032-Geist) und wäre genau das von ADR-002:21 verworfene «Dezil-Aggregat mit Update-Pfad».

### 7.2 Vorberechnet im Build: gewichtete Zellsummen, kein Histogramm

Die zerlegbare Basistabelle ist **kein** Perzentil-/Histogramm-Artefakt (Näherung), sondern gewichtete Summen der Engine-Grundgrössen je **Gruppe × Gemeinde × Gewichtungsart** — exakt, weil die Füsse lineare Multiplikatoren sind:

- **Gruppen:** 10 Dezile + 4 Haushaltstypen + Total (`metriken.py:38`, `bevoelkerung.yaml:22–38`); Zuordnung fixiert aus der Baseline (FR-022, `metriken.py:17–19`).
- **Gemeinden:** 160 (`steuerfuesse.yaml`).
- **Gewichtungsarten:** Hochrechnungsgewicht (Totale und Dezilaufkommen, `bericht.py:127–182`, `messung.py:40–50`), Personen (Dezilbelastung, `metriken.py:287–295`), ungewichtet (Gewinner-/Verlierer-Summen, `metriken.py:356–358`).
- **Grundgrössen je Zelle:** Einkommensmass `einfach_kanton`, Vermögensmass `einfach_vermoegen`, kantonaler Grenzterm (`haushalt.py:226–232`) — erzeugt im Build aus demselben `fuehre_aus`-Lauf mit Engine-Funktionen (`tarif.einfacher_tarif` auf `steuerbar_kanton`, `np.bincount` entlang der fixierten Gruppen) — dazu fuss-invariante Gruppensummen (DBST, Sozial, MWST, Brutto, verfügbare Basis …) und die JP-Basiswerte (322 Zahlen, `jp.py:97–112`).

Umfang ≈ 20–25 Tsd. Zahlen ≈ **0,4–0,5 MB als JSON in voller Präzision (~0,2 MB binär)** — zu messen beim Export; die Baseline-Antwort kommt hinzu (≈46 KB, Abschnitt 1). Vergleich: Bevölkerungs-Arrays für echte Browser-Rechnung bräuchten ≈107 MB (Abschnitt 3, Option 2) — die Basistabelle ist rund 200× kleiner und ersetzt in der Fuss-Dimension Kuratierung durch Exaktheit: Sie deckt alle Kombinationen ab, die das API zulässt (UI-Raster 201 Werte je Fuss, `index.html:66–88`), nicht N kuratierte JSONs.

### 7.3 Live im Browser: Formel und Kosten

```text
Eingabe (Nutzer): kE, kV (Kanton), gE[m], gV[m] je Gemeinde — Werte ≥ 0 (schema.py:134–135, 170–171)
Basis (Build):    E, V, A je [Gruppe][Gemeinde][Gewicht]; Invarianten I[Gruppe]; JP-Basis; Anker
                  (X[g][·] = Σm X[g][m]; Δx = Szenario-Wert − Baseline-Wert)

steuern(g)    = I.dbst(g) + kE·E[g][·] + Σm gE[m]·E[g][m] + kV·V[g][·] + Σm gV[m]·V[g][m]
belastung(g)  = steuern(g) + I.sozial(g) + I.mwst(g)          (haushalt.py:245)
verfuegbar(g) = I.brutto(g) − I.sozialAn(g) − steuern(g)       (haushalt.py:250)
grenz(g)      = (kE·A[g][·] + Σm gE[m]·A[g][m] + I.grenz(g)) / I.personen(g)   (haushalt.py:226–243)
delta(g)      = −(ΔkE·E_roh[g][·] + Σm ΔgE[m]·E_roh[g][m] + ΔkV·V_roh[g][·] + Σm ΔgV[m]·V_roh[g][m])
jp            = Σ_zeile betrag_zeile · fuss_zeile / fussBasis_zeile            (jp.py:83–112)
ankerModell   = je_abgabeart/je_ebene aus denselben Summen                     (kennzahlen.py:65–84)
```

Damit live **exakt**: Einnahmen (a) samt Blocksummen und E-007-Rundungszeilen, `aufkommen_dezile`, Dezilbelastung (b) mit Durchschnitts- und Grenzsätzen, Anker-Modellwerte und -Abweichungen, Gewinner-/Verlierer-Summen, Ø Δ und Δ % (`metriken.py:349–369`). Rechenlast ≈ 3–4 M Multiplikationen je Interaktion — Millisekunden in JS; das 5-s-Budget (`api.py:51`) bleibt mit grossem Abstand eingehalten, formal bindet NFR-013 allerdings die lokale App. Füsse «auf» einem kuratierten Tarif-Szenario wären nur mit dessen eigener Basistabelle exakt (Export optional je Szenario, +≈0,5 MB); Standardumfang ist die Baseline.

### 7.4 Ausgeschlossen und Orakel-Risiko

- **Tarif-Regler:** bleibt kuratiert per Commit (Abschnitte 3 und 5). Eine live-Rechnung daran wäre der JS-Port der Engine — das zweite Orakel, das ADR-001:19 (zweite Engine-Sprache) und ADR-002:21 (Update-Pfad) ausschliessen.
- **Gewinner-/Verlierer-Zähler** (`metriken.py:366–368`): Schwellenvergleiche **je Haushalt** über die Punktmenge (Einkommensmass, Vermögensmass) je Gemeinde. Keine kleine Tabelle zählt das exakt für alle Fuss-Richtungen; exakt wären nur Mikro-Spalten (~11 MB roh) plus JS-Zähllogik — echte Rechnung im Browser und damit ein Nutzerentscheid nach dem Vorbild OD-01. Ohne diesen Entscheid: Zähler im Live-Modus ausblenden (mit Hinweis), vorhanden nur in den kuratierten Szenario-JSONs.
- **Restrisiko der Fuss-Rekomposition:** Sie portet keine Steuerlogik (keine Tarif-, Abzugs-, Sozial- oder MWST-Regeln), aber die Aggregations-Semantik (Gewichtungen, Gruppenmasken) läge doppelt vor. Guardrails: (1) Basistabelle nur aus Engine-Funktionen im Build; (2) CI-Äquivalenz-Gate — ~20 generierte Fuss-Szenarien (inkl. Grenzfälle Fuss 0, nur Vermögen, Einzelgemeinde) je einmal mit `vergleiche()` und einmal mit einer Python-Referenz der Browserformel gerechnet, CHF-0.01-Übereinstimmung je Berichtswert (NFR-001-Massstab; Float-Assoziierung verhindert Bit-Identität, die Mathematik ist identisch); dasselbe Assert gegen das JS im Workflow; (3) Metadaten ehrlich: `dauer_sekunden` → «Live im Browser», `parameter_hash` → portiert oder durch Live-Kennzeichnung ersetzt.

**Einordnung und Aufwand:** Die Empfehlung aus Abschnitt 2 bleibt unverändert; die Zerlegung wäre eine optionale **Stufe 3** auf Stufe 2 (+2–3 PT: Export der Basistabelle 0,5–1; JS-Formel mit Reaktivierung nur der Fuss-Regler — Tarif-Editor und Drag bleiben aus, vgl. 4.3 — 1–1,5; CI-Äquivalenz 0,5). Die FR-031(d)-Oberfläche dreht ohnehin nur Kanton plus eine gewählte Gemeinde (`index.html:62`) — vier Slider, von der Basistabelle voll abgedeckt. Entscheid des Nutzers: Stufe 3 bauen — ja/nein.

## 8. Offene Entscheide (Nutzer)

1. **Publikationsweg** aus Abschnitt 2 (a öffnen / b Pro / c Publikations-Repo, empfohlen c).
2. **Explorer als zusätzliches Anzeige-Artefakt bestätigen** — die Anforderungen brauchen dafür keine Änderung (FR-031 bleibt von der lokalen App erfüllt), aber die veröffentlichte Seite ist bewusst nur lesend.
3. **Soll die interaktive App überhaupt öffentlich erreichbar sein** (Option 3 voll, kostenpflichtig) oder bleibt sie lokal?

## 9. Live-Varianten mit Progression (Nachtrag)

**Nutzerentscheid 2026-12-02 (bindend):** Gefordert ist neu eine öffentlich erreichbare Seite, auf der der Endbenutzer die Steuerprogression live einstellt und das Ergebnis sofort sieht (FR-031(c), NFR-013, Budget `api.py:51`). Kuratierte Szenario-Stufen (Abschnitt 2, Stufe 2) genügen dem nicht mehr; Kantons-/Gemeindefüsse sind Nebensache — in beiden Varianten liefert sie derselbe Prozess gratis mit. Zwei Varianten: **B** — die bestehende FastAPI-App öffentlich hosten; **P** — die Engine läuft als Pyodide im Browser. Stufe 1 (Berichte statisch) bleibt unabhängig davon sinnvoll. Abschnitt 3 (Option 2 «Pyodide verworfen») wird hier präzisiert, nicht angetastet; Entscheide 1–2 aus Abschnitt 8 gelten weiter, Entscheidung 3 beantwortet der Nutzer mit einer der beiden Varianten. NFR-013 wurde am selben Tag gelöscht (`64b5e2b`); die 5 s sind internes Ziel ohne verbindliche Zusage.

### 9.1 Neue Messungen (2026-12-02, read-only, volle Referenzbevölkerung)

Messen ohne Codeänderung: 700'000 Haushalte, Seed 20251129 (`bevoelkerung.yaml:12–14`), Sandbox 4 Kerne / 8 GB — **nicht** die Referenzhardware aus NFR-003 (`requirements.md:251`, 16 GB); gegen ADR-002:20 (2,84–3,22 s Server auf Referenzhardware) ist die Sandbox grob 20–30 % langsamer pro Kern, alle Schlüsse unten bleiben dadurch konservativ.

| Messung | Wert |
| --- | --- |
| App-Start `fuehre_aus` (Daten, Kalibrierung, Bevölkerung, Baseline) | 8,2 s |
| — davon Bevölkerungs-Erzeugung (`erzeuge`) | 5,06 s |
| — davon Baseline-Engine-Lauf (`simuliere`) | 2,30 s |
| `vergleiche()` mit 100-CHF-Grenzenverschiebung (58'000→58'100) | 3,81 s |
| `sozialabgaben` / Abzüge ×2 / MWST / Vermögen (szenario-invariant) | 710 / 102 / 83 / 7 ms |
| `einfacher_tarif` ×4 / `grenzsatz` ×4 (tarifabhängig) | 267 / 243 ms |
| 1 gewichtete Aggregation (`np.bincount`) | 2 ms |
| Engine-Eingabe roh / als `np.savez_compressed` | 56,7 MB / 17,9 MB (32 %) |

- **Payload präzisiert:** Die Engine-Eingabe misst 81 B je Haushalt (8 Arrays, volle float64/int64-Präzision). Die frühere Schätzung «≈107 MB roh» (Abschnitt 3, Option 2) bezog die volle Generatorstruktur inkl. 1,5-Mio-Personenliste; für `vergleiche()` nötig sind Engine-Eingabe **plus** Generator-Haushaltsfelder (`szenario.py:359–362`), die Personenliste selbst nur als Zähler (`lauf.py:96`). Zu shippen (NPZ, komprimiert): realistisch ~20–25 MB; exakt beim Export messen. Eine float32-Hälfung (≈9 MB) wäre ein Ergebnis-Eingriff und scheidet aus (NFR-001, FR-032-Geist).
- **Grenzenfenster (100-CHF-Raster ist real, `app.js:76`):** Verschiebt man eine Grundtarif-Grenze um +100 CHF, liegen im Fenster [b, b+100) je Grenze nur 40–430 Haushalte (0,00–0,14 % der jeweiligen Gruppe; bei 58'000: 371 Haushalte = 0,05 % aller). **Aber:** alle Haushalte oberhalb der Grenze ändern ihren Betrag um die Konstante 100×(satz_i − satz_{i+1}) — bei 58'000→58'100 sind das 123'727 Ledige (17,7 % aller Haushalte; gemessen: 124'098 Haushalte mit geändertem einfachem Kantonssteuerbetrag).

### 9.2 Vorfrage: muss bei jeder Stufenänderung jeder Haushalt neu durch den Tarif?

**Wie es heute rechnet: ja.** `einfacher_tarif` läuft über alle Stufen und alle Haushalte (`tarif.py:85–93`), und `einfach_kanton` fliessen in Steuern, Belastung, Verfügbares und alle Aggregate **jedes** Haushalts (`haushalt.py:168–172, 193–250`). Das steuerbare Einkommen hängt nicht am Kantonstarif (`haushalt.py:151–166`) — die Abzüge sind keine Szenario-Parameter (FR-019).

**Was die Mathematik hergibt:** Eine Grenzenverschiebung ändert die Steuer nur im Fenster (einkommensabhängig, 0,05 % der Haushalte) und oberhalb als **Konstante** (17,7 %); unterhalb ändert sich nichts. Ein exakter Delta-Pfad wäre also kein «nur 371 Haushalte neu rechnen», sondern Fenster-Neuberechnung plus konstanter Vektoradd über alle Oberhalb-Stehenden plus Korrektur aller Gruppen-/Gewichtungsaggregate. Genau ein solcher Update-Pfad ist das von ADR-002:21 verworfene **zweite, driftende Orakel** (vgl. FR-032, NFR-001).

**Hebel-Bewertung:** Der falsche Hebel. Die tarifabhängige Rechnung kostet nur 267 + 243 ms von 3,81 s; der Löwenanteil ist szenario-invariant (Sozialabgaben 710 ms, Abzüge 102 ms, MWST 83 ms) plus Aggregation (~1,5 s `messe`+`berechne_metriken`, aus 3,81 − 2,30 s). Der orakelfreie Hebel ist **kein** Inkremental-Pfad, sondern Memoisierung: steuerbare Einkommen, Sozialabgaben, MWST und Vermögen sind bei reinen Tarif-/Fussänderungen identisch mit der Baseline — dieselben Engine-Funktionen, einmal beim Laden gerechnet, je Interaktion nur Tarif, Grenzsatz, Faktoren und Aggregation neu. Das ist kein zweiter Rechenweg (identische Eingaben → identische Ausgaben, NFR-002), verlangt aber eine Restrukturierung von `berechne_haushalte`, ein Äquivalenz-Gate gegen den Volllauf (NFR-001-Massstab) und eine Invalidierung, sobald Phase 2 Sozialabgabesätze drehbar macht (FR-019(a)). Ersparnis ~0,9 s nativ (3,81 → ~2,9 s); in Variante P doppelt wirksam (Ø 4 Worker: ~1 s). Aufwand 1–2 PT — nur bauen, wenn Mobile ein Ziel wird.

### 9.3 Variante B — Server hosten (bestehende App unverändert)

**Anforderungslage:** FR-031 und FR-032 bleiben by construction erfüllt (derselbe Prozess, `api.py:3–6`); ADR-001/ADR-002 unverändert. NFR-013 (`requirements.md:261`) bindet das 5-s-Budget formal an die Referenzhardware — für die Cloud-Instanz ist eine Zusatznotiz nötig (9.5). Der App-Arbeitssatz liegt laut ADR-002:18 bei 0,5–1 GB → Free-Tiers mit 512 MB (Render, Railway Free) und Fly-256/512-MB-Machines scheiden aus; realistisch 1 vCPU / 2 GiB. Der Lauf ist elementweise und praktisch single-threaded (np-Ketten, `np.bincount`; ADR-002:13): 1 dedizierter vCPU hält ~3–4 s, 0.1 shared CPU nicht. Serialisierung: `zustand.sperre` (`api.py:175`) rechnet eine Anfrage je Instanz — für eine Demo genügend, für Gleichzeitigkeitslast nicht gebaut.

**Marktstand 2026-12-02 (alle Preise verifiziert, Ursprungswährung, ohne Kurssicherung):**

| Anbieter | Angebot | Preis/Monat | Einschätzung |
| --- | --- | --- | --- |
| Google Cloud Run (request-basiert) | Free Tier: 2 M Requests, 180'000 vCPU-s, 360'000 GiB-s je Billing-Konto (`cloud.google.com/run/pricing`, `cloud.google.com/free/docs/free-cloud-features`) | **$0**; eine Interaktion ≈ 3,8 vCPU-s + 7,6 GiB-s → ~47'000 Interaktionen frei | Scale-to-Null; Kaltstart = Container-Boot + App-Init 8,2 s (9.1) → erste Antwort ~10–15 s. Keep-alive-Ping (alle 10 min) hält die Instanz warm: Idle ist bei request-basierter Abrechnung kostenlos («Idle instances that are not minimum instances are not charged»), der Ping verbraucht ~450 vCPU-s/Monat → weiterhin $0. Min-instances=1 (1 vCPU/2 GiB) als robuste Variante: 2,63 M s × $0.0000075 ≈ **$20**. Frankfurt/Zürich sind Tier-2-Regionen (+40 %/vCPU-s; Free-Tier-Deckung entsprechend kleiner) — für die Demo belanglos. |
| Fly.io | shared-cpu-1x 1 GB $6.70, shared-cpu-2x/2 GB $13.39, +RAM $6/GB (`docs.fly.io/about/pricing`); Free plan seit 2026-11-23: $5 Nutzung/Monat mit Karte, Überlauf → PAYG ab erster Cent (`docs.fly.io/about/free-plan`) | 1 GB knapp, 2 GB **$13.39** | Machine-Start Sekunden + App-Init 8,2 s → Kaltstart ~10 s. Firma solide (Series D $25 M, 2026-07-24, GPU-Sunset als Fokussierung; `fly.io/news/fly-io-launches-computers-for-agents/`, axios.com) — aber Strategie liegt jetzt bei Agent-Compute. |
| Railway | Free: $0, Services schlafen nach 5–10 min, max 1 vCPU / **0.5 GB** je Service (`docs.railway.com/pricing/free-plan`); Hobby $5 inkl. $5 Nutzung, RAM $10/GB (`docs.railway.com/pricing/plans`) | ~**$15–17** (1.5 GB gehalten) | Free zu klein; RAM-Preis macht Railway teuer. (Ein Blog nennt Free=$1/Monat — die offizielle Doku sagt $5; Quelle Doku.) |
| Render | Free 512 MB / 0.1 CPU, Spin-down nach 15 min, Aufwachen ~1 Min (`render.com/docs/free`); 0.5c-512mb $7, 1 CPU/2 GB **$25** (`render.com/pricing`) | **$25** | Free zu klein; kleinste passende Instanz ist $25. |
| PythonAnywhere | Free: 1 Web-App/1 Worker/512 MB Disk, **unbenutzte Web-Apps verfallen nach 1 Monat** (`help.pythonanywhere.com/pages/FreeAccountsFeatures`, `blog.pythonanywhere.com/221`); Hacker $5 entfällt seit 2026-01, Developer **$10** (`blog.pythonanywhere.com/222`) | $10 | Für eine Dauerdemo ungeeignet (Verfall + Arbeitssatz); keine RAM-Angabe je Worker. |
| Hetzner (VM, Selbstbetrieb) | CX23 (2 vCPU/4 GB) €5.49 netto (€5.99 mit IPv4), CAX11 €5.99; CX22 seit 2026-01 nicht mehr bestellbar; Cost-Optimized-Linie aktuell «not available» (DRAM-Knappheit), CPX11 (2 vCPU/2 GB) €5.49 (`hetzner.com/cloud/cost-optimized/`, `docs.hetzner.cloud/changelog`, vpsdex.com 2026-12-01, cloudtally.eu 2026-11-10) | **€5.5–6** + TLS/Updates selbst | Günstigste Rechenkraft, aber Betriebsdienst + eingeschränkte Verfügbarkeit gerade jetzt. |
| Azure Container Apps | Free grant 180'000 vCPU-s / 360'000 GiB-s / 2 M Requests je Subscription; scale-to-zero; min replica idle ~$12 (0.5 vCPU/1 GiB-Beispiel); Kaltstart kleine Container 1–3 s + App-Init (`azure.microsoft.com/en-us/pricing/details/container-apps/`, learn/billing, leanopstech.com) | $0 mit Kaltstart; ~$12 warm | Wie Cloud Run, Verwaltungs-/Abrechnungskomfort geringer. |

**Aufwand B:** 0,75–1,5 PT (Container mit uv/uvicorn 0,25–0,5; Deploy/Region/Konfiguration 0,25; Keep-alive-Job 0,25; Doku und Risikonotizen 0,25). Keine Änderung an Engine oder Frontend. Optional OD-08-Cache (Bevölkerungs-NPZ ~18 MB im Image, Start 8,2 → ~4 s) +0,5–1 PT — empfohlen, ersetzt die 5,06-s-Erzeugung durch ~1 s Laden und ist dasselbe Artefakt wie der Browser-Payload in Variante P.

**Risiken B:** Kaltstart-Restrisiko trotz Ping (nach Deploy/Neustart; erste Anfrage ~10–15 s bzw. ~5 s mit OD-08-Cache); öffentlicher, unauthentifizierter Endpunkt — `POST /api/rechne` kostet je Aufruf ~3–4 s CPU, unlimitiertes Hämmern ist billig erzeugbar (Rate-Limit ergänzen oder als Demo-Risiko akzeptieren); NFR-009 verletzt nichts (die App braucht kein Netz, sie wird nur erreichbar); C-009 unberührt (veröffentlicht werden Rechenergebnisse, keine ESTV-Rohdaten, `requirements.md:273`).

### 9.4 Variante P — Engine als Pyodide im Browser (GitHub Pages bleibt Host)

**Verifizierte Fakten:** Pyodide 314.0.8 (2026-11-13, Python 3.14.2; pyodide.org) liefert **dieselbe Importkette der Engine**: numpy 2.4.6, pydantic 2.12.5, pydantic_core 2.41.5, pyyaml 6.0.3 sind in der Distribution (`pyodide.org/en/stable/usage/packages-in-pyodide.html`) — `steuerschweiz` (ohne `web`) läuft unverändert; FastAPI entfällt (der Worker ruft `vergleiche`/`als_json` direkt, das Strukturäquivalent von `api.py:191–193`). Kein Doppelorakel wie bei der von ADR-001:19 verworfenen JS-Engine: eine Sprache, ein Codestand. **BLAS-Frage: irrelevant** — die Engine rechnet Elementaroperationen und `np.bincount`, keine Matrixprodukte (`tarif.py:85–93`, `haushalt.py`); ob Pyodides numpy OpenBLAS nutzt (offen, pyodide issue #3763), berührt diese Last nicht. **Threads:** Pyodide kennt keine pthreads (`pyodide.org/en/stable/usage/faq.html`), Parallelität läuft über das dokumentierte Web-Worker-Muster (`usage/webworker.html`): 3–4 Worker-Instanzen rechnen je ein Bevölkerungs-Segment (Slices einmal per transferable ArrayBuffer übergeben, bleibt in der Worker), Merge der Teilaggregate im Haupt-Thread. **SharedArrayBuffer/COOP/COEP wird damit gar nicht gebraucht**; GitHub Pages setzt zwar keine Header, aber coi-serviceworker erreicht Cross-Origin-Isolation auf Pages per Service Worker (`github.com/gzuidhof/coi-serviceworker`, Fork `aletheia-works/coi-serviceworker`, 2026-11) — nur relevant, falls später wasm-Threads.
**Payload:** Pyodide-Kern 6.8 MB + numpy-Wheel 2.9 MB (beide CDN-cachebar; GitHub-Releases-API: `pyodide-core-314.0.8.tar.bz2` 6'759'200 B; numpy 2.4.6-Wheel 2'918'759 B, anaconda.org) + Bevölkerung ~20–25 MB komprimiert (9.1) + Datendateien ~0.3 MB (`data/`, in das Pyodide-Dateisystem gelegt → `lade_daten` unverändert). Erster Besuch: ~30 MB Download und interaktiv nach ~20–40 s (Boot + Baseline-Lauf); Folgebesuche via HTTP-Cache schnell; danach jede Interaktion **ohne Netzwerk** (NFR-009 bleibt erfüllt, jetzt sogar im Betrieb sichtbar).
**Zeitbudget NFR-013 (5 s, `api.py:51`):** Ein voller Lauf ist nativ 3,81 s (Sandbox, 9.1; Referenz 2,84–3,22 s ADR-002:20). WASM single-thread realistisch 1,5–2× → 1 Worker 5,7–7,6 s: über Budget. Aufgeteilt auf 4 Worker (je 175k Haushalte) plus Merge/Metriken im Haupt-Thread: **~3,5–5 s auf einem 4-Kern-Desktop** — erreichbar, aber eng; mit dem Invarianten-Cache aus 9.2 (~1,4 s WASM-Ersparnis) ~2,5–4 s. Mobile/altere Geräte (2–3× langsamer, RAM für 4 Worker-Instanzen) fallen ausserhalb → Fallback 1 Worker mit «langsamer»-Hinweis oder Geräteaussage. Die Option-2-Abschätzung «4–10 s» (Abschnitt 3) bestätigt sich für 1 Worker und wird durch Worker-Aufteilung auf Desktop entkräftet — die Aussage gilt nur noch für schwache Clients.
**Reduzieren/rewiegen der Bevölkerung:** verändert Ergebnisse → das von ADR-002:21 und OD-01 (`stack.md:143`) ausgeschlossene zweite Orakel; nur mit ausdrücklichem Nutzerentscheid (ausgewiesene Demo-Stichprobe). Für Desktop unnötig, weil 4 Worker + volle Population im Budget bleiben.
**Aufwand P:** 4–7 PT (Boot/Loader + NPZ-Export 0,5–1; Worker-Treiber mit Slice-Transfer und Merge 1–1,5; Frontend-Fork `app.js` — POST `/api/rechne` (`app.js:320–352`) ersetzt durch Worker-Aufruf, Render unverändert — 1–1,5; CI-Äquivalenz-Gate Browser-Lauf = nativer Lauf, NFR-001-Massstab, plus Baseline-Hash-Vergleich 0,5–1; optional Invarianten-Cache 9.2 +1–2; Doku 0,5). Empfehlung: 0,5-PT-Spike (1 Worker, 100k Haushalte, Zeit messen) vor dem Restaufwand.
**Risiken P:** NFR-013 spricht von «Referenzhardware» (Laptop, NFR-003) — im Browser ist das der Client des Besuchers; ohne Nutzerentscheid ist das Budget dort formal nicht verankert. Versionsstreuung (Pyodide-numpy vs. Repo-numpy, pydantic 2.12.5 vs. Repo-Pin) ist numerisch unkritisch, aber nur das Äquivalenz-Gate beweist es; NFR-004-Metadaten ehrlich ausweisen («Live im Browser, Pyodide 314.0.8, numpy 2.4.6»). iOS/Safari-RAM für mehrere Worker testen. Erste-Load-Komfort (~30 MB, ~20–40 s) ist für eine öffentliche Demo grenzwertig — Cache-abhängig.

### 9.5 Bewertung gegen die Anforderungen und Empfehlung

| Kriterium | Variante B | Variante P |
| --- | --- | --- |
| Aufwand | 0,75–1,5 PT (+0,5–1 OD-08-Cache) | 4–7 PT |
| Laufende Kosten | $0 (Cloud Run + Keep-alive) bis ~$20 immer-warm; Alternativen €5.5–25 | $0 (Pages) |
| Interaktionszeit | 3–4 s auf definierter Instanz (Referenz: 2,84–3,22 s ADR-002:20) | Desktop ~2,5–5 s; Mobile ausserhalb |
| Erster Zugriff | Kaltstart-Rest ~10–15 s (mit OD-08 ~5 s) | ~30 MB, ~20–40 s |
| Orakel-Risiko | keins (derselbe Prozess, ADR-002:17) | keins, solange keine Reduktion und kein Delta-Pfad (9.2); gesichert durch CI-Gate |
| NFR-013-Konflikt | Hardware-Notiz für die Instanzklasse nötig | Hardware-Deutung «Client» nötig (Nutzerentscheid) |
| Anforderungen/ADRs | keine Änderung; NFR-013-Zusatznotiz (stack.md oder Risk-Akzeptanz); ADR-001/002 unverändert | NFR-013-Umdeutung als Anforderungs-Ergänzung; ADR-002 nur berühren, falls der Invarianten-Cache gebaut wird (Amendment: Memoisierung ≠ Update-Pfad); OD-01/OD-08-Verweise |

**Empfehlung: Variante B zuerst bauen.** Sie ist mit 0,75–1,5 PT in Tagen statt Wochen öffentlich, hält FR-031/FR-032 by construction, und ihr einziger echter Preis ist die Hosting-Wahl ($0 mit Keep-alive-Restrisiko auf Cloud Run oder ~CHF 5–25/Monat immer-warm) — bezahlt in Geld statt in Komplexität. Konkret: Cloud Run request-basiert, Europa-Region, OD-08-NPZ im Image, GitHub-Actions-Ping alle 10 min; falls das Ping-Arrangement missfällt, min-instances=1 (~$20) oder Hetzner (€5.5–6, Selbstbetrieb). Variante P danach als gratuite Pages-Ergänzung — sie profitiert vom OD-08-Artefakt, und dann liegt mit B eine Vergleichsmessung für das CI-Gate bereit. P zuerst nur, wenn laufende Serverkosten oder ein öffentlicher Endpunkt kategorisch ausgeschlossen sind; in dem Fall zuerst den 0,5-PT-Spike.

**Überholt (2026-12-02):** Der Nutzer entschied für Variante P, Weg a. Diese Empfehlung bleibt als Abwägung dokumentiert, ist aber kein geltender Plan mehr.

### 9.6 Nutzerentscheide (2026-12-02)

1. **Variante P, Publikationsweg a** (Repo öffentlich, Pages aus GitHub Actions); Variante B entfällt. Nur Desktop — Mobile nein, keine Bevölkerungsreduktion.
2. **NFR-013 gelöscht** statt auf Client-Hardware umgedeutet (Commit `64b5e2b`); die 5 s bleiben internes Ziel ohne verbindliche Zusage.
3. **Invarianten-Cache gebaut** (9.2); **Pyodide 314.0.8** samt numpy 2.4.6 gepinnt.
4. **Stufe 1 und Stufe 2 entfallen** (keine Berichtsseiten, keine kuratierten Szenario-JSONs); Stufe 3 (Fuss-Regler) ist mit der vollen Engine im Browser gegenstandslos.

### 9.7 Umsetzungsstand (2026-12-02)

Gebaut; alle Zahlen sind Messungen vom 2026-12-02, keine Zusagen:

- **Bevölkerungs-NPZ:** 13,5 MB komprimiert statt der geschätzten 20–25 MB (9.1, 9.4); Export in `scripts/export_bevoelkerung_npz.py`, Laden mit `datenstand_hash`-Prüfung über das Sidecar.
- **Invarianten-Cache:** ~70 % Ersparnis auf der 200k-Fixture; ADR-002-Amendment «Memoisierung ≠ Update-Pfad».
- **Browser-Layer:** `src/steuerschweiz/browser/` (Slice-Transfer, Worker-Protokoll, Python-Merge); der Merge liefert das volle `als_json` über `als_json_verteilt` — keine JS-Rechenlogik.
- **Frontend:** Fork unter `web/pages/` (relative Pfade, `.nojekyll`); die Originale unter `src/steuerschweiz/web/static/` bleiben unverändert.
- **Versionen:** Pyodide 314.0.8, numpy 2.4.6, pydantic 2.12.5, pydantic_core 2.41.5, pyyaml 6.0.3 exakt gepinnt (`web/static/browser/manifest.json`).
- **Worker:** 4 als Vorgabe, 3 als RAM-Rückfall (< 8 GB); Desktop-Guard (Touch, Viewport ≤ 900 px) zeigt den Gerätehinweis statt eines Boots.
- **Spike-Messungen (#15, 100'000 Haushalte):** Pyodide-Boot ~5 s, NPZ + Daten ~5,7 s, Anfrage 0,42 s (Baseline) / 0,27 s (Szenario), Merge 0,07 s. Bei 700'000 Haushalten dominiert damit das NPZ-Laden den Erstaufruf, nicht die Rechnung.
