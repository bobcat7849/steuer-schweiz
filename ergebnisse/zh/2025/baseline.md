# Steuerbelastung und Steueraufkommen — Kanton ZH 2025

- **Bericht:** Baseline
- **Datenstand:** Kanton ZH, Referenzjahr 2025, 13 Dateien
- **Datenstand-Hash:** `cafe448e192b12af…`
- **Kalibrierungsstand:** 4 Hebel, 166 Schritte, Stand 2026-11-29
- **Parameterstand:** Baseline (unverändert)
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

| Ebene | Abgabeart | CHF |
|---|---|---|
| bund | Direkte Bundessteuer | 2'951'709'000 |
| kanton | Kantonssteuer NP (Einkommen) | 4'044'695'000 |
| kanton | Kantonssteuer NP (Vermögen) | 85'284'000 |
| gemeinde | Gemeindesteuer NP (Einkommen) | 4'064'391'000 |
| gemeinde | Gemeindesteuer NP (Vermögen) | 83'775'000 |
| bund | MWST Normalsatz | 4'356'864'000 |
| bund | MWST Reduktionssatz | 225'041'000 |
| bund | MWST Sondersatz | 20'991'000 |
| bund | Verrechnungssteuer brutto | 1'744'078'000 |
| bund | Verrechnungssteuer Rückfluss | -1'744'078'000 |
| sozialwerk | AHV/IV/EO Arbeitnehmer | 3'868'512'000 |
| sozialwerk | AHV/IV/EO Arbeitgeber | 3'075'172'000 |
| sozialwerk | ALV Arbeitnehmer | 544'849'000 |
| sozialwerk | ALV Arbeitgeber | 544'849'000 |
| versicherer | UVG Arbeitnehmer | 583'250'000 |
| versicherer | UVG Arbeitgeber | 583'250'000 |
| versicherer | KTG Arbeitnehmer | 243'021'000 |
| versicherer | KTG Arbeitgeber | 243'021'000 |
| **Summe Block** |  | **25'518'675'000** |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 25'518'675'210.42; gerundete Zeilen CHF 25'518'674'000; Differenz CHF -1'210.42.

### Block 2 — JP-Aggregatblock (kalibrierte Jahreswerte, A-017)

| Ebene | Abgabeart | CHF |
|---|---|---|
| kanton | JP-Gewinnsteuer Kanton | 1'258'000'000 |
| kanton | JP-Kapitalsteuer Kanton | 170'000'000 |
| gemeinde | JP-Gewinnsteuer Gemeinde | 1'614'874'000 |
| gemeinde | JP-Kapitalsteuer Gemeinde | 218'226'000 |
| **Summe Block** |  | **3'261'100'000** |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 3'261'100'000.00; gerundete Zeilen CHF 3'261'100'000; Differenz CHF +0.00.

### Block 3 — Bundesaggregate (nationale Jahreswerte, FR-034)

| Ebene | Abgabeart | CHF |
|---|---|---|
| bund | Mineralölsteuer inkl. LSVA | 6'129'468'000 |
| bund | Zölle | 778'434'000 |
| bund | Übrige Bundesabgaben | 4'901'250'000 |
| **Summe Block** |  | **11'809'151'000** |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 11'809'151'376.00; gerundete Zeilen CHF 11'809'152'000; Differenz CHF +624.00.

**Total Aufkommen:** CHF 40'588'927'000 = NP pro Person CHF 25'518'675'000 + JP CHF 3'261'100'000 + Bundesaggregate CHF 11'809'151'000.

### Je Ebene (FR-017)

| Ebene | CHF |
|---|---|
| bund | 19'363'757'000 |
| kanton | 5'557'979'000 |
| gemeinde | 5'981'265'000 |
| sozialwerk | 8'033'383'000 |
| versicherer | 1'652'543'000 |

Rundung (NFR-007, E-007), Baseline: Summe roh CHF 40'588'926'586.42; gerundete Zeilen CHF 40'588'927'000; Differenz CHF +413.58.

## Aufkommen je Dezil (FR-023(a))

Zerlegung des pro-Person-Aufkommens (NP-Mikrosimulation plus Beitragsaufkommen inklusive MWST; ohne JP-Block und Bundesaggregate, FR-033(a), FR-034(a)). Die Dezile sind einmal auf der Baseline fixiert und personengewichtet (FR-022). Die Anteile sind Anzeige-Rundungen auf zwei Stellen; ihre Summe ist mit dem Grössten-Rest-Verfahren exakt 100.00 % (E-007).

| Dezil | Aufkommen (Mrd CHF) | Anteil | Balken |
|---|---|---|---|
| 1 | 0.474 | 1.86 % | █ |
| 2 | 0.803 | 3.15 % | ██ |
| 3 | 1.052 | 4.12 % | ███ |
| 4 | 1.266 | 4.96 % | ███ |
| 5 | 1.513 | 5.93 % | ████ |
| 6 | 1.792 | 7.02 % | ████ |
| 7 | 2.132 | 8.35 % | █████ |
| 8 | 2.640 | 10.35 % | ██████ |
| 9 | 3.757 | 14.72 % | █████████ |
| 10 | 10.090 | 39.54 % | ████████████████████████ |
| **Total** | **25.519** | **100.00 %** |  |

Bezugsbasis: Summe der Dezilaufkommen = pro-Person-Aufkommen (CHF 25'518'675'000). JP-Aggregatblock und Bundesaggregate sind nicht pro Person verteilt.
Die Mrd-Spalte ist auf drei Nachkommastellen angezeigt; die Summe der angezeigten Mrd-Werte kann deshalb um bis zu 0.005 Mrd abweichen (E-007). Exakt: CHF 25'518'675'210.42.

## Metrik (b) — Effektive Durchschnittsbelastung je Dezil (FR-023(b))

**Bezugsbasis (FR-001(e)):** Ø-Belastung je Person enthält Steuern, Arbeitnehmer- und Arbeitgeberanteil der Sozialabgaben und MWST. Ø-Satz = Totalbelastung / Bruttoeinkommen. Grenz-Satz = Belastung einer zusätzlichen Einheit Erwerbseinkommen (Durchschnitts- und Grenzbelastung, FR-001(c)). Die Sicht «nur direkte Steuern» enthält direkte Bundes-, Kantons- und Gemeindesteuern inklusive Vermögenssteuer, ohne MWST und ohne Sozialabgaben.

**Gruppierung (FR-022(b)):** zehn Einkommensdezile, einmal auf der Baseline fixiert, personengewichtet; Äquivalenzskala OECD-modifiziert (1.0 / 0.5 / 0.3). Szenarien ordnen nie neu (FR-022(a)).

| Dezil | Haushalte | Personen | Ø Brutto/Person CHF | Ø Belastung/Person | Ø-Satz % | Grenz-Satz % | Direkte Steuern % |
|---|---|---|---|---|---|---|---|
| 1 | 69'860 | 153'145 | 32'406.12 | 7'768.75 | 23.97 % | 30.15 % | 0.33 % |
| 2 | 70'008 | 153'146 | 54'281.59 | 12'977.88 | 23.91 % | 35.14 % | 1.88 % |
| 3 | 70'047 | 153'146 | 69'151.13 | 17'001.30 | 24.59 % | 37.28 % | 3.51 % |
| 4 | 70'015 | 153'145 | 81'954.77 | 20'526.80 | 25.05 % | 38.96 % | 4.92 % |
| 5 | 69'785 | 153'144 | 94'775.56 | 24'715.51 | 26.08 % | 40.74 % | 6.26 % |
| 6 | 70'117 | 153'144 | 108'303.89 | 29'181.36 | 26.94 % | 41.40 % | 7.61 % |
| 7 | 69'999 | 153'145 | 124'681.57 | 34'853.01 | 27.95 % | 42.66 % | 9.03 % |
| 8 | 69'778 | 153'148 | 148'289.39 | 43'411.28 | 29.27 % | 45.18 % | 11.01 % |
| 9 | 70'080 | 153'143 | 194'049.28 | 61'938.03 | 31.92 % | 48.56 % | 14.73 % |
| 10 | 70'311 | 153'143 | 420'028.32 | 164'501.41 | 39.16 % | 50.97 % | 24.84 % |

## Metrik (c) — Gewinner und Verlierer (FR-023(c))

Kein Szenario: Die Gewinner-/Verliereranalyse erscheint im Szenariobericht.

## Anker-Tafel (FR-016, NFR-012)

| Anker | Kategorie | Ebene/Abgabeart | Modell CHF | Anker CHF | Abweichung | Status |
|---|---|---|---|---|---|---|
| dbst_np | np | bund/direkte_bundessteuer | 2'951'709'000 | 3'076'258'000 | -4.05 % | ok |
| kanton_np | np | kanton/kantonssteuer_np | 4'129'979'000 | 6'478'000'000 | -36.25 % | AUSSERHALB |
| gemeinde_np | np | gemeinde/gemeindesteuer_np | 4'148'165'000 | 6'850'700'000 | -39.45 % | AUSSERHALB |
| sv_an | np | sozialwerk/sozialbeitraege_an | — | — | — | Lücke |
| sv_ag | np | sozialwerk/sozialbeitraege_ag | — | — | — | Lücke |
| mwst_normal | np | bund/mwst_normal | 4'356'864'000 | 4'565'000'000 | -4.56 % | ok |
| mwst_reduktion | np | bund/mwst_reduktion | 225'041'000 | 236'000'000 | -4.64 % | ok |
| mwst_sonder | np | bund/mwst_sonder | 20'991'000 | 20'000'000 | +4.96 % | ok |
| vst_netto | np | bund/verrechnungssteuer | — | — | — | Lücke |
| jp_gewinn_kanton | jp | kanton/jp_gewinnsteuer | 1'258'000'000 | 1'258'000'000 | 0.00 % | ok |
| jp_gewinn_gemeinde | jp | gemeinde/jp_gewinnsteuer | 1'614'874'000 | 1'614'433'000 | +0.03 % | ok |
| jp_kapital_kanton | jp | kanton/jp_kapitalsteuer | 170'000'000 | 170'000'000 | 0.00 % | ok |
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

Baseline — keine Änderung (Referenzfall).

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
