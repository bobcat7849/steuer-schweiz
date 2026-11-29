# Datenquellen 2025 — Verfügbarkeit und Proxy-Jahre

Referenzjahr des Projekts: **2025**. Stand der Prüfung: **2026-11-29**.
Kein Kalibrierungs- oder Tarifwert wird geschätzt; Generatorparameter und
Verteilungsproxys sind ausdrücklich markiert (Status-Kopf je Datei). Fehlt eine
Quelle für 2025, steht das neueste publizierte Jahr als Proxy, klar mit Quelle
und Jahr markiert.

| Quelle | Für 2025 | Publikation | Proxy | Verwendung |
| --- | --- | --- | --- | --- |
| ESTV-Grunddaten (Tarife, Steuerfüsse, Abzüge) | **verfügbar** | laufend | — | `data/zh/2025/*.yaml`, importiert |
| ZH-Jahresrechnung / Geschäftsbericht | **verfügbar** | Rechnung 13.03.2026, Geschäftsbericht 15.04.2026 | — | Anker Kantonssteuer NP; JP-Kantonszeilen (Geschäftsbericht 2025, Teil III Ziffer 2) |
| ESTV-Steuerstatistik 2025 (Faltblatt) | **verfügbar** | 01.06.2026 | — | VST national; DBST-Gesamtertrag 2025 (NP+JP), nicht NP-Anker; NP-Anker 2023 in `anker.csv` |
| EFV Erfolgsrechnung 2025 | **verfügbar** | Rechnung 2025 | — | Bundesaggregate MÖSt inkl. LSVA, Zölle, Stempel, Tabak, Spielbanken; `bundesaggregate.csv`, `anker.csv` |
| ESTV-Steuerstatistik NP/JP, Detail | **nicht für 2025** | Detail bis Steuerjahr 2023 (05.11.2026) | 2023 | Vorgesehener Ersetzungsweg für die AfS-2024-Gemeindewerte; nicht die aktuelle Quelle der Kantonszeilen (diese: ZH-Geschäftsbericht 2025, Teil III Ziffer 2) |
| AfS ZH `KANTON_ZUERICH_298.csv` (JP) / `_299.csv` (NP) (Amt für Statistik; Steuerertrag juristischer bzw. natürlicher Personen, Nettoertrag 2024) | **nicht für 2025** | 2024 | 2024 | JP-Gemeindesteuern (298), NP-Gemeindesteuern (299); `data/zh/2025/jp_aufkommen.csv`, `anker.csv` |
| BSV, Schweizerische Sozialversicherungsstatistik 2026 | **nicht für 2025** | 2024 | 2024 | SV-Beiträge gesamtschweizerisch; kantonale AN/AG-Aufteilung fehlt (Lücke, `anker.csv`) |
| ESTV-MWST-Statistik | **nicht für 2025** | 2024 (XLSX 21.09.2026) | 2024 | MWST je Satzgruppe |
| BFS-Einkommensverteilung SILC | **nicht für 2025** | 2024 (16.02.2026) | 2024 | Einkommensdezile |
| BFS-HABE (Konsumquoten, Ungleichheit) | **nicht für 2025** | 2023 | 2023 | Konsumquoten (Q5) |

## Was das für die Datendateien heisst

- `tarife.yaml`, `steuerfuesse.yaml`, `abzuege.yaml`: echte ESTV-Werte 2025
  (Kantonssteuerfuss 98 %, 160 Gemeinden). Der Kantonstarif und der Bundestarif
  (eigener Verheiratetentarif) stehen 1:1 aus dem Export in `tarife.yaml`,
  inklusive des fallenden oberen Rands des Bundestarifs (13,2 % → 11,5 %);
  die Sätze werden unverändert übernommen, auch als Export-Gleitkommazahl
  (z. B. 2.97 als 2.9699999999999998). Abzug
  `MaxTechnZinssatzEE_CHF_FINMA1000_EK` trägt im ESTV-Export den Prozentwert
  350; er wird unverändert durchgereicht, nicht als Satz gedeutet.
- `gemeinden_erwartet.csv`: Liste der erwarteten BFS-Gemeinden; eine fehlende
  Gemeinde in `steuerfuesse.yaml` bricht den Lauf mit ihrem Namen ab
  (FR-029, E-004, C-001).
- `verteilung_einkommen.csv`: **Platzhalter** (`status: platzhalter`). Die
  BFS-Zahlen 2024 sind Dezilgrenzen, nicht Dezilmittel; die Kuratierung auf
  `mittel_chf`/`median_chf` steht aus. Bis dahin keine offiziellen Werte.
- `konsumquoten.csv`: **gefüllt** (`status: platzhalter`), 30 Pflichtzeilen
  (Dezil × Normal/Reduktion/Sonder) auf Basis der BFS-HABE 2023 als Proxy für
  2025; Quintile auf Dezile interpoliert, Satzgruppen aus HABE-Kategorien
  abgeleitet (Q5, FR-005).
- `bevoelkerung.yaml`: **Platzhalter** (`status: platzhalter`); geschätzte
  Generatorparameter: Haushaltstypen, Alter, Erwerbsstatus, Spitzenschwanz,
  Toleranzen.
- `gemeinden_einkommen.csv`: **fehlt**; bis zur Ersetzung dient der
  Steuerfuss-Rang als Platzhalter (A-021). Ersetzungsweg gemäss Proxy-Politik:
  ESTV-Steuerstatistik 2023 als CSV `bfs_id,anteil,mittleres_reineinkommen`,
  Quelle und Proxy-Jahr im Dateikopf (FR-027).
- `verteilung_uebrige_einkuenfte.csv`: **neu**, A-011-Anteil je Dezil,
  `status: platzhalter`.
- `sozialabgaben.yaml`: Hinweis auf die Selbstständigen-Vereinfachung
  (AHV pauschal 10,6 %, A-019).
- `data/zh/2023/` bleibt als Historie liegen und wird nicht mehr geladen.

## Korrektur zur Ausgangslage

Die ZH-Jahresrechnung 2025 ist **abgeschlossen und publiziert** (Überschuss
727 Mio. Franken, Steuererträge 9,8 Mrd. Franken). Sie ist kein Proxy-Fall.

## Anker-Hinweise (Ticket #5, Review 2026-11-29)

- **kanton_np:** Der konsolidierte Anker (6'478 Mio) enthält Quellensteuern
  (~0,6 Mrd) und Nach-/Rückträge (1'059 Mio; fakturierter Ertrag der laufenden
  Periode 4'847 Mio). Die statische Mikrosimulation ohne Quellensteuer-Verfahren
  erreicht diese Komponenten strukturell nicht; der permanente Struktur-Offset
  (~25 % des Kantonsankers) ist über die Hebel-Kalibrierung aufzufangen, durch
  «laufende Periode»-Begleitwerte zu ergänzen oder als «Struktur-Offset (Hebel
  erschöpft)» auszuweisen (A-024). Hebel-Einsatz je Anker dokumentieren (FR-016).
- **gemeinde_np:** Nettoertrag des Rechnungsjahres; nicht mit dem konsolidierten
  Kantonsanker mischen.
- **Sozialversicherungen:** Kein kombinierter SV-Anker. Die SVA Zürich ist eine
  von vielen Ausgleichskassen; Verbandskassen erzeugen einen Bias. UVG/KTG sind
  Versicherergeschäft und kein staatlicher Anker.
