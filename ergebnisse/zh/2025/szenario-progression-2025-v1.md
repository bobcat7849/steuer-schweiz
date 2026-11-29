# Steuerbelastung und Steueraufkommen — Kanton ZH 2025

- **Bericht:** Szenario `progression-2025` (Version 1)
- **Datenstand:** Kanton ZH, Referenzjahr 2025, 13 Dateien
- **Datenstand-Hash:** `cafe448e192b12af…`
- **Kalibrierungsstand:** 4 Hebel, 166 Schritte, Stand 2026-11-29
- **Parameterstand:** Szenario `progression-2025` Version 1, Hash `eaac75867a0da89d…`
- **Startwert (Seed):** 20251129
- **Hochrechnung:** 700'000 Haushalte, 1'531'449 Personen (Modell) auf 1'580'000 Personen, Gewicht 1.0317 je Person

## Bezugsbasis (FR-001(e))

Jede Belastungs- und Einkommenszahl nennt ihre Bezugsbasis. Es gelten folgende Definitionen:

| Bezugsbasis | Definition |
|---|---|
| Totalbelastung | Steuern plus Arbeitnehmer- und Arbeitgeberanteil der Sozialabgaben plus MWST; ohne Bundesaggregate |
| Bruttoeinkommen | Erwerbseinkommen plus übrige Einkünfte (A-011) |
| Verfügbares Einkommen | Bruttoeinkommen minus Arbeitnehmeranteil minus Steuern; ohne MWST und ohne Arbeitgeberanteil |
| Durchschnittsbelastung | Totalbelastung geteilt durch Bruttoeinkommen |
| Grenzbelastung | Belastung einer zusätzlichen Einheit Erwerbseinkommen aus Steuern, Sozialabgaben und MWST auf dem Grenzkonsum |

## Datenstand (FR-027, FR-030)

| Datei | Quelle | Referenzjahr | Stand | Status |
|---|---|---|---|---|
| tarife.yaml | ESTV-Steuerrechner, Grunddaten-Export API_exportManyTaxScales (Kanton ZH) | 2025 | 2026-11-29 | verbindlich |
| steuerfuesse.yaml | ESTV-Steuerrechner, Grunddaten-Export API_exportManySimpleRates (Kanton ZH) | 2025 | 2026-11-29 | verbindlich |
| abzuege.yaml | ESTV-Steuerrechner, Grunddaten-Export API_exportManyDeductions (Kanton ZH) | 2025 | 2026-11-29 | verbindlich |
| verteilung_einkommen.csv | Platzhalter — BFS SILC 2024 / HABE 2023 als Proxy-Jahr (SILC 2025 noch nicht publiziert); Dezilmittel noch nicht kuratiert, Werte sind KEINE offiziellen BFS-Zahlen | 2025 | 2026-11-29 | platzhalter |
| konsumquoten.csv | BFS-HABE 2023 (Proxy für 2025 gemäss Proxy-Politik); Annahme: Quintile der Bruttoeinkommensverteilung auf Dezile interpoliert und Satzgruppen aus den HABE-Ausgabenkategorien (Nahrungsmittel = Reduktion, Gast/Beherbergung = Normal/Sonder, übrige Waren und Dienste = Normal) abgeleitet. Nicht steuerbare Ausgaben (Wohnen, Gesundheit) sind proportional auf die Satzgruppen verteilt; die Satzgruppen-Skalierungsfaktoren korrigieren dies in #1.8. Tiefstes Dezil 1.02 = dokumentierte Entsparen-Annahme (E-006, BFS: unterste Einkommensklasse gibt oft mehr aus als einnimmt). | 2025 | 2026-11-29 | platzhalter |
| gemeinden_erwartet.csv | BFS-Gemeindeverzeichnis (BFS-Nr. und Gemeindename), Liste eingefroren aus dem ESTV-Export 2025 | 2025 | 2026-11-29 | verbindlich |
| sozialabgaben.yaml | BSV, Beiträge an die Sozialversicherungen 2025: AHV/IV/EO 5,3 % AN + 5,3 % AG ohne Obergrenze; ALV 1,1 % / 1,1 % bis 148 200; UVG und KTG als Durchschnittssätze (A-003, A-004), UVG-Mindestlohn 22 680; Selbstständige pauschal 10,6 % statt BSV-Skala (A-019) | 2025 | 2026-11-29 | verbindlich |
| vermoegenstarif.yaml | Interim — Steuergesetz Kanton Zürich § 47 (einfache Vermögenssteuer 1 ‰); der ESTV-Grunddaten-Export enthält keinen Vermögenstarif, die Kuratierung aus einem ESTV-Vermögensmodul steht aus (FR-002(e), Q9) | 2025 | 2026-11-29 | platzhalter |
| verteilung_vermoegen.csv | Interim-Annahme bis zum Import der ESTV-Vermögensverteilungsstatistik; Werte sind KEINE offiziellen ESTV-Zahlen (FR-002(e), Q9, C-002) | 2025 | 2026-11-29 | platzhalter |
| verteilung_uebrige_einkuenfte.csv | Platzhalter — A-011-Anteil der übrigen Einkünfte (Kapitalerträge) am Haushaltseinkommen je Dezil; Kuratierung aus ESTV-/BFS-Detaildaten steht aus, Werte sind KEINE offiziellen Zahlen | 2025 | 2026-11-29 | platzhalter |
| verrechnungssteuer.yaml | ESTV, Verrechnungssteuer 35 % auf Kapitalerträgen (Art. 13 VStG); ESTV-Steuerstatistik 2025: Eingänge 40'498 Mio, Rückerstattung 32'394 Mio, Ertrag 6'104 Mio (national) | 2025 | 2026-11-29 | verbindlich |
| jp_aufkommen.csv | Kanton Zürich, Geschäftsbericht 2025 Teil III; Amt für Statistik Kanton Zürich, KANTON_ZUERICH_298.csv | 2025 | 2026-11-29 | verbindlich |
| bundesaggregate.csv | Eidgenössische Finanzverwaltung EFV, Erfolgsrechnung 2023–2025 (Rechnung 2025) | 2025 | 2026-11-29 | verbindlich |
| anker.csv | Kuratierte Anker-Tafel Kanton Zürich, Referenzjahr 2025 (ESTV, ZH-Geschäftsbericht, Amt für Statistik, BSV) | 2025 | 2026-11-29 | verbindlich |

## Metrik (a) — Einnahmen je Ebene und Abgabeart (FR-023(a))

Bezugsbasis: hochgerechnete Jahreswerte je Abgabeart. NP-Mikrosimulation, JP-Aggregatblock und Bundesaggregate bleiben getrennt; der Total addiert sie (FR-033(a), FR-034(a)). Die Verrechnungssteuer erscheint brutto und mit gleich hohem Rückfluss, netto null (Q15, FR-006).

### Block 1 — NP-Mikrosimulation und Beitragsaufkommen (FR-015)

| Ebene | Abgabeart | Baseline CHF | Szenario CHF | Δ CHF | Δ % |
|---|---|---|---|---|---|
| bund | Direkte Bundessteuer | 2'951'709'000 | 2'951'709'000 | 0 | 0.00 % |
| kanton | Kantonssteuer NP (Einkommen) | 4'044'695'000 | 3'912'385'000 | -132'311'000 | -3.27 % |
| kanton | Kantonssteuer NP (Vermögen) | 85'284'000 | 85'284'000 | 0 | 0.00 % |
| gemeinde | Gemeindesteuer NP (Einkommen) | 4'064'391'000 | 4'055'353'000 | -9'038'000 | -0.22 % |
| gemeinde | Gemeindesteuer NP (Vermögen) | 83'775'000 | 83'775'000 | 0 | 0.00 % |
| bund | MWST Normalsatz | 4'356'864'000 | 4'356'864'000 | 0 | 0.00 % |
| bund | MWST Reduktionssatz | 225'041'000 | 225'041'000 | 0 | 0.00 % |
| bund | MWST Sondersatz | 20'991'000 | 20'991'000 | 0 | 0.00 % |
| bund | Verrechnungssteuer brutto | 1'744'078'000 | 1'744'078'000 | 0 | 0.00 % |
| bund | Verrechnungssteuer Rückfluss | -1'744'078'000 | -1'744'078'000 | 0 | 0.00 % |
| sozialwerk | AHV/IV/EO Arbeitnehmer | 3'868'512'000 | 3'868'512'000 | 0 | 0.00 % |
| sozialwerk | AHV/IV/EO Arbeitgeber | 3'075'172'000 | 3'075'172'000 | 0 | 0.00 % |
| sozialwerk | ALV Arbeitnehmer | 544'849'000 | 544'849'000 | 0 | 0.00 % |
| sozialwerk | ALV Arbeitgeber | 544'849'000 | 544'849'000 | 0 | 0.00 % |
| versicherer | UVG Arbeitnehmer | 583'250'000 | 583'250'000 | 0 | 0.00 % |
| versicherer | UVG Arbeitgeber | 583'250'000 | 583'250'000 | 0 | 0.00 % |
| versicherer | KTG Arbeitnehmer | 243'021'000 | 243'021'000 | 0 | 0.00 % |
| versicherer | KTG Arbeitgeber | 243'021'000 | 243'021'000 | 0 | 0.00 % |
| **Summe Block** |  | **25'518'675'000** | **25'377'327'000** | **-141'348'000** | -0.55 % |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 25'518'675'210.42; gerundete Zeilen CHF 25'518'674'000; Differenz CHF -1'210.42.
Rundung (NFR-007, E-007), Szenario: Summe roh CHF 25'377'326'727.92; gerundete Zeilen CHF 25'377'326'000; Differenz CHF -727.92.
Rundung (NFR-007, E-007), Δ: Summe roh CHF -141'348'482.50; gerundete Zeilen CHF -141'349'000; Differenz CHF -517.50.

### Block 2 — JP-Aggregatblock (kalibrierte Jahreswerte, A-017)

| Ebene | Abgabeart | Baseline CHF | Szenario CHF | Δ CHF | Δ % |
|---|---|---|---|---|---|
| kanton | JP-Gewinnsteuer Kanton | 1'258'000'000 | 1'219'490'000 | -38'510'000 | -3.06 % |
| kanton | JP-Kapitalsteuer Kanton | 170'000'000 | 164'796'000 | -5'204'000 | -3.06 % |
| gemeinde | JP-Gewinnsteuer Gemeinde | 1'614'874'000 | 1'614'874'000 | 0 | 0.00 % |
| gemeinde | JP-Kapitalsteuer Gemeinde | 218'226'000 | 218'226'000 | 0 | 0.00 % |
| **Summe Block** |  | **3'261'100'000** | **3'217'386'000** | **-43'714'000** | -1.34 % |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 3'261'100'000.00; gerundete Zeilen CHF 3'261'100'000; Differenz CHF +0.00.
Rundung (NFR-007, E-007), Szenario: Summe roh CHF 3'217'385'714.29; gerundete Zeilen CHF 3'217'386'000; Differenz CHF +285.71.
Rundung (NFR-007, E-007), Δ: Summe roh CHF -43'714'285.71; gerundete Zeilen CHF -43'714'000; Differenz CHF +285.71.

### Block 3 — Bundesaggregate (nationale Jahreswerte, FR-034)

| Ebene | Abgabeart | Baseline CHF | Szenario CHF | Δ CHF | Δ % |
|---|---|---|---|---|---|
| bund | Mineralölsteuer inkl. LSVA | 6'129'468'000 | 6'129'468'000 | 0 | 0.00 % |
| bund | Zölle | 778'434'000 | 778'434'000 | 0 | 0.00 % |
| bund | Übrige Bundesabgaben | 4'901'250'000 | 4'901'250'000 | 0 | 0.00 % |
| **Summe Block** |  | **11'809'151'000** | **11'809'151'000** | **0** | 0.00 % |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 11'809'151'376.00; gerundete Zeilen CHF 11'809'152'000; Differenz CHF +624.00.
Rundung (NFR-007, E-007), Szenario: Summe roh CHF 11'809'151'376.00; gerundete Zeilen CHF 11'809'152'000; Differenz CHF +624.00.
Rundung (NFR-007, E-007), Δ: Summe roh CHF 0.00; gerundete Zeilen CHF 0; Differenz CHF +0.00.

| Block | Baseline CHF | Szenario CHF | Δ CHF | Δ % |
|---|---|---|---|---|
| Block 1 | 25'518'675'000 | 25'377'327'000 | -141'348'000 | -0.55 % |
| Block 2 | 3'261'100'000 | 3'217'386'000 | -43'714'000 | -1.34 % |
| Block 3 | 11'809'151'000 | 11'809'151'000 | 0 | 0.00 % |
| **Total Aufkommen** | **40'588'927'000** | **40'403'864'000** | **-185'063'000** | -0.46 % |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 40'588'926'586.42; gerundete Zeilen CHF 40'588'926'000; Differenz CHF -586.42.
Rundung (NFR-007, E-007), Szenario: Summe roh CHF 40'403'863'818.21; gerundete Zeilen CHF 40'403'864'000; Differenz CHF +181.79.
Rundung (NFR-007, E-007), Δ: Summe roh CHF -185'062'768.21; gerundete Zeilen CHF -185'062'000; Differenz CHF +768.21.

### Je Ebene (FR-017)

| Ebene | Baseline CHF | Szenario CHF | Δ CHF | Δ % |
|---|---|---|---|---|
| bund | 19'363'757'000 | 19'363'757'000 | 0 | 0.00 % |
| kanton | 5'557'979'000 | 5'381'954'000 | -176'025'000 | -3.17 % |
| gemeinde | 5'981'265'000 | 5'972'228'000 | -9'038'000 | -0.15 % |
| sozialwerk | 8'033'383'000 | 8'033'383'000 | 0 | 0.00 % |
| versicherer | 1'652'543'000 | 1'652'543'000 | 0 | 0.00 % |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 40'588'926'586.42; gerundete Zeilen CHF 40'588'927'000; Differenz CHF +413.58.
Rundung (NFR-007, E-007), Szenario: Summe roh CHF 40'403'863'818.21; gerundete Zeilen CHF 40'403'865'000; Differenz CHF +1'181.79.
Rundung (NFR-007, E-007), Δ: Summe roh CHF -185'062'768.21; gerundete Zeilen CHF -185'063'000; Differenz CHF -231.79.

## Aufkommen je Dezil (FR-023(a))

Zerlegung des pro-Person-Aufkommens (NP-Mikrosimulation plus Beitragsaufkommen inklusive MWST; ohne JP-Block und Bundesaggregate, FR-033(a), FR-034(a)). Die Dezile sind einmal auf der Baseline fixiert und personengewichtet (FR-022). Die Anteile sind Anzeige-Rundungen auf zwei Stellen; ihre Summe ist mit dem Grössten-Rest-Verfahren exakt 100.00 % (E-007).

| Dezil | Aufkommen (Mrd CHF) | Anteil | Balken |
|---|---|---|---|
| 1 | 0.474 | 1.87 % | █ |
| 2 | 0.802 | 3.16 % | ██ |
| 3 | 1.050 | 4.14 % | ███ |
| 4 | 1.262 | 4.97 % | ███ |
| 5 | 1.508 | 5.94 % | ████ |
| 6 | 1.785 | 7.03 % | ████ |
| 7 | 2.121 | 8.36 % | █████ |
| 8 | 2.623 | 10.34 % | ██████ |
| 9 | 3.732 | 14.71 % | █████████ |
| 10 | 10.019 | 39.48 % | ████████████████████████ |
| **Total** | **25.377** | **100.00 %** |  |

Bezugsbasis: Summe der Dezilaufkommen = pro-Person-Aufkommen (CHF 25'377'327'000). JP-Aggregatblock und Bundesaggregate sind nicht pro Person verteilt.
Die Mrd-Spalte ist auf drei Nachkommastellen angezeigt; die Summe der angezeigten Mrd-Werte kann deshalb um bis zu 0.005 Mrd abweichen (E-007). Exakt: CHF 25'377'326'727.92.

## Metrik (b) — Effektive Durchschnittsbelastung je Dezil (FR-023(b))

**Bezugsbasis (FR-001(e)):** Ø-Belastung je Person enthält Steuern, Arbeitnehmer- und Arbeitgeberanteil der Sozialabgaben und MWST. Ø-Satz = Totalbelastung / Bruttoeinkommen. Grenz-Satz = Belastung einer zusätzlichen Einheit Erwerbseinkommen (Durchschnitts- und Grenzbelastung, FR-001(c)). Die Sicht «nur direkte Steuern» enthält direkte Bundes-, Kantons- und Gemeindesteuern inklusive Vermögenssteuer, ohne MWST und ohne Sozialabgaben.

**Gruppierung (FR-022(b)):** zehn Einkommensdezile, einmal auf der Baseline fixiert, personengewichtet; Äquivalenzskala OECD-modifiziert (1.0 / 0.5 / 0.3). Szenarien ordnen nie neu (FR-022(a)).

| Dezil | Haushalte | Personen | Ø Brutto/Person CHF | Ø Belastung/Person Basis | Ø Belastung/Person Szenario | Ø-Satz Basis % | Ø-Satz Szenario % | Grenz-Satz Basis % | Grenz-Satz Szenario % | Direkte Steuern Basis % | Direkte Steuern Szenario % |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 69'860 | 153'145 | 32'406.12 | 7'768.75 | 7'767.23 | 23.97 % | 23.97 % | 30.15 % | 30.12 % | 0.33 % | 0.33 % |
| 2 | 70'008 | 153'146 | 54'281.59 | 12'977.88 | 12'963.99 | 23.91 % | 23.88 % | 35.14 % | 35.04 % | 1.88 % | 1.86 % |
| 3 | 70'047 | 153'146 | 69'151.13 | 17'001.30 | 16'969.12 | 24.59 % | 24.54 % | 37.28 % | 37.14 % | 3.51 % | 3.46 % |
| 4 | 70'015 | 153'145 | 81'954.77 | 20'526.80 | 20'474.48 | 25.05 % | 24.98 % | 38.96 % | 38.80 % | 4.92 % | 4.85 % |
| 5 | 69'785 | 153'144 | 94'775.56 | 24'715.51 | 24'639.98 | 26.08 % | 26.00 % | 40.74 % | 40.55 % | 6.26 % | 6.18 % |
| 6 | 70'117 | 153'144 | 108'303.89 | 29'181.36 | 29'074.71 | 26.94 % | 26.85 % | 41.40 % | 41.14 % | 7.61 % | 7.51 % |
| 7 | 69'999 | 153'145 | 124'681.57 | 34'853.01 | 34'698.09 | 27.95 % | 27.83 % | 42.66 % | 42.29 % | 9.03 % | 8.91 % |
| 8 | 69'778 | 153'148 | 148'289.39 | 43'411.28 | 43'184.86 | 29.27 % | 29.12 % | 45.18 % | 44.88 % | 11.01 % | 10.86 % |
| 9 | 70'080 | 153'143 | 194'049.28 | 61'938.03 | 61'590.36 | 31.92 % | 31.74 % | 48.56 % | 48.31 % | 14.73 % | 14.55 % |
| 10 | 70'311 | 153'143 | 420'028.32 | 164'501.41 | 163'398.31 | 39.16 % | 38.90 % | 50.97 % | 50.65 % | 24.84 % | 24.58 % |

## Metrik (c) — Gewinner und Verlierer (FR-023(c))

**Bezugsbasis (FR-001(e)):** Nettoänderung des verfügbaren Einkommens (Bruttoeinkommen minus Arbeitnehmeranteil minus Steuern; ohne MWST und ohne Arbeitgeberanteil). Δ % = aggregierte Nettoänderung / aggregiertes verfügbares Baseline-Einkommen derselben Gruppe. Gewinn oder Verlust ab CHF 1.00 je Haushalt; kleinere Änderungen sind neutral. Die Gruppen sind die fixierten Baseline-Dezile (FR-022(a)) und die Haushaltstypen der Ziehung.

Gesamt: 700'000 Haushalte (Modellstichprobe), Ø Δ CHF +195.72, Δ +0.21 % des verfügbaren Baseline-Einkommens; 663'158 Gewinner, 0 Verlierer, 36'842 neutral.

### Je Dezil

| Dezil | Haushalte | Ø Δ CHF | Δ % des verfügbaren Baseline-Einkommens | Gewinner | Verlierer | Neutral |
|---|---|---|---|---|---|---|
| 1 | 69'860 | +2.26 | +0.01 % | 33'170 | 0 | 36'690 |
| 2 | 70'008 | +14.78 | +0.03 % | 69'856 | 0 | 152 |
| 3 | 70'047 | +30.91 | +0.06 % | 70'047 | 0 | 0 |
| 4 | 70'015 | +48.24 | +0.08 % | 70'015 | 0 | 0 |
| 5 | 69'785 | +67.98 | +0.10 % | 69'785 | 0 | 0 |
| 6 | 70'117 | +95.04 | +0.12 % | 70'117 | 0 | 0 |
| 7 | 69'999 | +146.30 | +0.16 % | 69'999 | 0 | 0 |
| 8 | 69'778 | +229.71 | +0.22 % | 69'778 | 0 | 0 |
| 9 | 70'080 | +337.71 | +0.26 % | 70'080 | 0 | 0 |
| 10 | 70'311 | +980.30 | +0.39 % | 70'311 | 0 | 0 |

### Je Haushaltstyp

| Haushaltstyp | Haushalte | Ø Δ CHF | Δ % des verfügbaren Baseline-Einkommens | Gewinner | Verlierer | Neutral |
|---|---|---|---|---|---|---|
| alleinstehend | 251'535 | +176.64 | +0.28 % | 244'627 | 0 | 6'908 |
| ehepaar_ohne_kinder | 203'107 | +169.01 | +0.18 % | 193'020 | 0 | 10'087 |
| ehepaar_mit_kindern | 196'445 | +233.60 | +0.18 % | 179'715 | 0 | 16'730 |
| alleinerziehend | 48'913 | +252.60 | +0.28 % | 45'796 | 0 | 3'117 |

**Bezugsbasis (FR-001(e), FR-022):** Die Gruppierung ist die personengewichtete Baseline-Dezilzuordnung und wird im Szenario nicht neu sortiert. Ø Δ und die Gewinner-/Verlierer-Zähler sind ungewichtet über die Modell-Haushalte gerechnet («Modellstichprobe»); Δ % ist die aggregierte Nettoänderung geteilt durch das aggregierte verfügbare Baseline-Einkommen derselben Gruppe.

## Anker-Tafel (FR-016, NFR-012)

Die Abweichungen des Szenarios sind gewollt: Die Anker sind Ziele der Baseline-Kalibrierung; das Szenario verändert Parameter und weicht deshalb systematisch ab. Die Tafel dient der Rückführbarkeit (NFR-004).

| Anker | Kategorie | Ebene/Abgabeart | Modell CHF | Anker CHF | Abweichung | Status |
|---|---|---|---|---|---|---|
| dbst_np | np | bund/direkte_bundessteuer | 2'951'709'000 | 3'076'258'000 | -4.05 % | ok |
| kanton_np | np | kanton/kantonssteuer_np | 3'997'668'000 | 6'478'000'000 | -38.29 % | AUSSERHALB |
| gemeinde_np | np | gemeinde/gemeindesteuer_np | 4'139'128'000 | 6'850'700'000 | -39.58 % | AUSSERHALB |
| sv_an | np | sozialwerk/sozialbeitraege_an | — | — | — | Lücke |
| sv_ag | np | sozialwerk/sozialbeitraege_ag | — | — | — | Lücke |
| mwst_normal | np | bund/mwst_normal | 4'356'864'000 | 4'565'000'000 | -4.56 % | ok |
| mwst_reduktion | np | bund/mwst_reduktion | 225'041'000 | 236'000'000 | -4.64 % | ok |
| mwst_sonder | np | bund/mwst_sonder | 20'991'000 | 20'000'000 | +4.96 % | ok |
| vst_netto | np | bund/verrechnungssteuer | — | — | — | Lücke |
| jp_gewinn_kanton | jp | kanton/jp_gewinnsteuer | 1'219'490'000 | 1'258'000'000 | -3.06 % | ok |
| jp_gewinn_gemeinde | jp | gemeinde/jp_gewinnsteuer | 1'614'874'000 | 1'614'433'000 | +0.03 % | ok |
| jp_kapital_kanton | jp | kanton/jp_kapitalsteuer | 164'796'000 | 170'000'000 | -3.06 % | ok |
| jp_kapital_gemeinde | jp | gemeinde/jp_kapitalsteuer | 218'226'000 | 218'167'000 | +0.03 % | ok |
| mineraloel | bundesaggregat | bund/mineraloelsteuer_lsva | 6'129'468'000 | 6'129'468'000 | 0.00 % | ok |
| zoelle | bundesaggregat | bund/zoelle | 778'434'000 | 778'434'000 | 0.00 % | ok |
| uebrige_bundesabgaben | bundesaggregat | bund/uebrige_bundesabgaben | 4'901'250'000 | 4'901'250'000 | 0.00 % | ok |

Lücken (FR-016(g), keine erfundenen Werte):

- **sv_an** (sozialwerk/sozialbeitraege_an): BSV, Schweizerische Sozialversicherungsstatistik 2026; keine kantonale Aufteilung der AHV/IV/EO-, ALV-, UVG- und KTG-Beiträge nach Arbeitnehmer- und Arbeitgeberanteil publiziert (2024, Proxy 2024) — Lücke FR-016(g): BSV weist nur gesamtschweizerische Beitragssummen aus; SVA Zürich 2024 nennt AHV/IV/EO 4'788.9 Mio und ALV 822.0 Mio ohne AN/AG-Split und ohne Verbandskassen.
- **sv_ag** (sozialwerk/sozialbeitraege_ag): BSV, Schweizerische Sozialversicherungsstatistik 2026; keine kantonale Aufteilung der AHV/IV/EO-, ALV-, UVG- und KTG-Beiträge nach Arbeitnehmer- und Arbeitgeberanteil publiziert (2024, Proxy 2024) — Lücke FR-016(g): kein kantonales BSV-Aggregat für den Arbeitgeberanteil; keine Schätzung aus dem Bundeswert (FR-016(d), FR-029).
- **vst_netto** (bund/verrechnungssteuer): ESTV, Steuerstatistik 2025, Verrechnungssteuer: Eingänge 40'498 Mio, Rückerstattung 32'394 Mio, Ertrag 6'104 Mio (national) (2025) — VST kommt aus der NP-Mikrosimulation (Kapitalerträge) und wird hochgerechnet, nicht als nicht hochgerechnetes Bundesaggregat geführt (FR-034(c)); deshalb Kategorie np. Der nationale Ertrag 6'104 Mio enthält ausländische und juristische Empfänger; kein ZH-Anteil und keine belastbare kantonale Aufteilung publiziert — Lücke FR-016(g).

Quelle und Jahr je Anker (FR-016(e), FR-027):

- dbst_np: ESTV, Statistische Kennzahlen direkte Bundessteuer: Natürliche Personen 2023, Datei statistik-dbst-np-mit-und-ohne-belastung-2023.xlsx, Blatt Kantone - Cantons, Zeile Zürich Total (Steuerbetrag) (2023, Proxy 2023, Stand 2026-11-29)
- kanton_np: Kanton Zürich, Geschäftsbericht 2025, Teil III Finanzbericht, Erläuterung Ziffer 2 (§ 19 RLV): konsolidierte Staatssteuern natürliche Personen (2025, Stand 2026-11-29)
- gemeinde_np: Amt für Statistik Kanton Zürich, KANTON_ZUERICH_299.csv, Steuerertrag von natürlichen Personen [Mio.Fr.] (Nettoertrag Rechnungsjahr), Zeile Zürich - ganzer Kanton (2024, Proxy 2024, Stand 2026-11-29)
- sv_an: BSV, Schweizerische Sozialversicherungsstatistik 2026; keine kantonale Aufteilung der AHV/IV/EO-, ALV-, UVG- und KTG-Beiträge nach Arbeitnehmer- und Arbeitgeberanteil publiziert (2024, Proxy 2024, Stand 2026-11-29)
- sv_ag: BSV, Schweizerische Sozialversicherungsstatistik 2026; keine kantonale Aufteilung der AHV/IV/EO-, ALV-, UVG- und KTG-Beiträge nach Arbeitnehmer- und Arbeitgeberanteil publiziert (2024, Proxy 2024, Stand 2026-11-29)
- mwst_normal: ESTV-MWST-Statistik 2024 (Proxy): nationaler MWST-Ertrag 26'930 Mio; Aufteilung nach den Bruttosteueranteilen Normalsatz 65'741/69'414 der ESTV-Statistik; ZH-Schlüssel 17,90 % = Bevölkerungsanteil ZH an der Schweiz (BFS STATPOP 31.12.2024, provisorisch, Publikation 03.04.2025: 1'619'499/9'048'900) als Proxy für den Konsumanteil (2024, Proxy 2024, Stand 2026-11-29)
- mwst_reduktion: ESTV-MWST-Statistik 2024 (Proxy): nationaler MWST-Ertrag 26'930 Mio; Aufteilung nach den Bruttosteueranteilen Reduktion 3'392/69'414; ZH-Schlüssel 17,90 % = Bevölkerungsanteil (BFS STATPOP 31.12.2024, provisorisch, 1'619'499/9'048'900) (2024, Proxy 2024, Stand 2026-11-29)
- mwst_sonder: ESTV-MWST-Statistik 2024 (Proxy): nationaler MWST-Ertrag 26'930 Mio; Aufteilung nach den Bruttosteueranteilen Sondersatz 281/69'414; ZH-Schlüssel 17,90 % = Bevölkerungsanteil (BFS STATPOP 31.12.2024, provisorisch, 1'619'499/9'048'900) (2024, Proxy 2024, Stand 2026-11-29)
- vst_netto: ESTV, Steuerstatistik 2025, Verrechnungssteuer: Eingänge 40'498 Mio, Rückerstattung 32'394 Mio, Ertrag 6'104 Mio (national) (2025, Stand 2026-11-29)
- jp_gewinn_kanton: Kanton Zürich, Geschäftsbericht 2025, Teil III Finanzbericht, Erläuterung Ziffer 2 (§ 19 RLV): fakturierter Ertrag der Steuerperiode 2025, Staatssteuern juristische Personen: Gewinnsteuern 1'258 Mio (2025, Stand 2026-11-29)
- jp_gewinn_gemeinde: Amt für Statistik Kanton Zürich, KANTON_ZUERICH_298.csv, Steuerertrag von juristischen Personen [Mio.Fr.] (Nettoertrag Rechnungsjahr), Zeile Zürich - ganzer Kanton, 2024 (Proxy); Aufteilung Gewinn/Kapital nach dem kantonalen Verhältnis 1'258 : 170 (GB 2025) (2024, Proxy 2024, Stand 2026-11-29)
- jp_kapital_kanton: Kanton Zürich, Geschäftsbericht 2025, Teil III Finanzbericht, Erläuterung Ziffer 2 (§ 19 RLV): fakturierter Ertrag der Steuerperiode 2025, Staatssteuern juristische Personen: Kapitalsteuern 170 Mio (2025, Stand 2026-11-29)
- jp_kapital_gemeinde: Amt für Statistik Kanton Zürich, KANTON_ZUERICH_298.csv, Steuerertrag von juristischen Personen [Mio.Fr.] (Nettoertrag Rechnungsjahr), Zeile Zürich - ganzer Kanton, 2024 (Proxy); Aufteilung Gewinn/Kapital nach dem kantonalen Verhältnis 1'258 : 170 (GB 2025) (2024, Proxy 2024, Stand 2026-11-29)
- mineraloel: Eidgenössische Finanzverwaltung EFV, Erfolgsrechnung 2023–2025 (Rechnung 2025): Mineralölsteuer 4'433'423'088.82 + Schwerverkehrsabgabe 1'696'044'788.25 (2025, Stand 2026-11-29)
- zoelle: Eidgenössische Finanzverwaltung EFV, Erfolgsrechnung 2023–2025 (Rechnung 2025): Zölle 778'433'618.43 (2025, Stand 2026-11-29)
- uebrige_bundesabgaben: Eidgenössische Finanzverwaltung EFV, Erfolgsrechnung 2023–2025 (Rechnung 2025): Stempelabgaben 2'568'043'185.43 + Tabaksteuer 1'981'508'353.17 + Spielbankenabgabe 351'698'342.26 (2025, Stand 2026-11-29)

## Änderungsliste gegenüber Baseline (FR-019, FR-021)

Progression: Grundtarif ab 58'000 auf 7.5 %, Einkommensfuss 95 %, Vermögensfuss 98.0 %

| Bereich | Schlüssel | Baseline | Szenario |
|---|---|---|---|
| Tarifstufe | Grundtarif ab CHF 58'000 | 8.00 % | 7.50 % |
| Kantonssteuerfuss | Einkommen | 98.00 % | 95.00 % |

## Inzidenz je Abgabeart (FR-018)

- **MWST:** vollständige Überwälzung auf den Konsumenten (A-005); die Belastung ist der im Konsumpreis enthaltene Steueranteil.
- **Direkte Steuern:** volle Last beim Veranlagten (natürliche Person bzw. Haushalt).
- **Sozialabgaben:** Arbeitnehmer- und Arbeitgeberanteil getrennt; der Arbeitgeberanteil zählt zur Gesamtbelastung (Q11), ist aber überwälzungsneutral ausgewiesen.
- **Bundesaggregate:** nicht pro Person verteilt und nicht in die Haushaltsbelastung eingerechnet (FR-034(a)).
- **Verrechnungssteuer:** pro Person netto null; brutto als Bundeseinnahme mit gleich hohem Rückfluss (Q15, FR-006).

## Rundung und Rückführbarkeit (NFR-004, NFR-007, E-007)

- Geldbeträge erscheinen im Schweizer Format: Tausendertrennzeichen Apostroph, Dezimalpunkt.
- Einzelbeträge sind auf CHF 0.01, Aggregate auf CHF 1'000 gerundet.
- Die Anzeige der Dezilanteile ist mit dem Grössten-Rest-Verfahren auf exakt 100.00 % ausgeglichen (E-007); die Rohwerte bleiben unverändert.
- Die Rundungsdifferenz jeder gerundeten Summe steht unter der jeweiligen Tabelle (E-007).
- Rückführbarkeit: Datenstand-Hash, Parameterstand (Szenario-Hash und Version) und Startwert stehen im Kopf; der Erstellungszeitpunkt steht im Szenario-Artefakt (FR-030, NFR-004).

## Einschränkung (FR-021(a), Q4)

Statische Mikrosimulation mit derselben synthetischen Bevölkerung, keine Verhaltensreaktionen wie Wegzüge, Arbeitsangebot oder Konsumanpassungen (Q4, A-015). Die Ergebnisse sind Modellrechnungen und keine Steuerveranlagung (C-004).
