# Pages-Fork der Oberfläche (Ticket #11.5)

`index.html` und `app.js` sind der Fork der lokalen FR-031-App. Die Originale
unter `src/steuerschweiz/web/static/` bleiben unverändert; dieser Ordner ist
ausserhalb von `src/` und wird nur für die Projekt-Site gebaut.

Unterschiede zum Original:

- `app.js` importiert `./browser/pyodide-loader.js` und rechnet über die
  Pyodide-Worker (`fork.bericht(...)`) statt über `POST /api/rechne`.
- `hole("daten")` ersetzt `GET /api/szenario` und `GET /api/gemeinden`;
  `hole("bericht", null)` ersetzt `GET /api/baseline`; der Stand kommt aus dem
  `kopf`/`anker` des Baseline-Berichts statt aus `GET /api/stand`.
- Alle URLs sind relativ (`style.css`, `app.js`, `browser/…`), weil die Site
  unter `/steuer-schweiz/` liegt. Eine leere `.nojekyll` gehört ins Site-Root.
- Nicht-Desktop-Geräte (grober Primärzeiger, Viewport ≤ 900 px, Worker-Boot-Fehler) sehen
  den Gerätehinweis statt eines Worker-Boots; unter 8 GB RAM laufen drei
  Worker statt vier.
- Alle Render-Funktionen sind unverändert übernommen. Der Python-Merge liefert
  die volle `als_json`-Struktur (`aggregation.bericht_json.als_json_verteilt`).
- `ladebalken.css` zeigt den Bootstrap-Fortschritt aus `pyodide-loader.js`
  (Phasen `pyodide`, `pakete`, `bevoelkerung`, `kalibrierung`) als Leiste;
  Wheel und `data.zip` melden Prozent aus `Content-Length`, ohne Header nur
  den Phasentext. Die Leiste verschwindet nach dem Bereit-Zustand.

Der Site-Bau kopiert zusätzlich `style.css` und `browser/{pyodide-loader.js,
pyodide-worker.js,manifest.json}` aus `src/steuerschweiz/web/static/` sowie
Wheel, `bevoelkerung.npz` (im `data.zip`) und `data.zip`. Der E2E-Test
`tests/e2e/test_uc_pages_fork.py` baut die Site in dieser Reihenfolge.
