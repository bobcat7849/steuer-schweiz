# Anforderungen — Steuerbelastung und Steueraufkommen Schweiz

**Status:** Verbindlich (freigegeben durch den Nutzer nach Prototyp-Verifikation). Die Entscheide Q1–Q15, die Prototyp-Korrekturen und die Entscheide zu JP-Aggregatblock, MWST-Satzgruppen, Kalibrierungsverfahren, Kirchensteuer-Ausschluss, Oberflächen-Abgrenzung und Bundesaggregaten sind bindend.
**Pilot:** Kanton Zürich, mit allen Gemeinden.
**Referenzjahr:** 2025; Proxy-Jahre je Quelle dokumentiert (Details: `docs/datenquellen-2025.md`).
**Sprache:** Deutsch.

## 1. Zweck

Das System berechnet die jährliche Steuer- und Abgabenbelastung natürlicher Personen in der Schweiz und rechnet sie zusammen mit einem Aggregatblock juristischer Personen auf das Aufkommen von Staat und Sozialwerken hoch. Sein Hauptzweck ist die Simulation von Änderungen der Steuerprogression: Der Nutzer verändert Tarife und sieht, wie sich Aufkommen und Verteilung über die Bevölkerung verändern.

**Ziele**

- Z1: Gesamtbelastung eines Haushalts über alle Steuerarten und Sozialabgaben ausweisen.
- Z2: Aufkommen je Abgabeart und Empfänger aggregieren.
- Z3: Progressionsszenarien simulieren und mit der Baseline vergleichen.
- Z4: Verteilungswirkung sichtbar machen (Dezile, Gewinner/Verlierer).
- Z5: Weitere Kantone allein durch Daten ergänzen, ohne die Berechnungslogik zu ändern.

**Nicht-Ziele**

- Keine Steuerveranlagung und keine Steuerberatung.
- Keine mikro-simulierte Unternehmenspopulation; JP-Steuern nur als Aggregatblock.
- Kein interaktiver Einzelfall- oder Haushaltsrechner und keine geführten Durchläufe; das Werkzeug rechnet ausschliesslich die Bevölkerungs-Simulation.
- Keine Verarbeitung echter Steuerdaten natürlicher Personen.

## 2. Umfang

### 2.1 Im Umfang (vom Nutzer bestätigt)

Der Umfang umfasst steuerseitig alle Steuern, die Einnahmen von Bund, Kanton und Gemeinden sind; dazu kommen die Sozialabgaben.

| Abgabeart | Ebene / Empfänger | Bemessungsgrundlage | Wer trägt die Last |
| --- | --- | --- | --- |
| Direkte Bundessteuer | Bund | Einkommen | Person bzw. Haushalt |
| Einkommenssteuer | Kanton Zürich | Einkommen | Person bzw. Haushalt |
| Einkommenssteuer | Gemeinde | Einkommen | Person bzw. Haushalt |
| Vermögenssteuer | Kanton, Gemeinde | Vermögen | Person bzw. Haushalt |
| Gewinnsteuer JP | Kanton, Gemeinde | Gewinn | Juristische Person |
| Kapitalsteuer JP | Kanton, Gemeinde | Kapital | Juristische Person |
| MWST | Bund | Konsum | Konsument |
| Mineralölsteuer inkl. LSVA | Bund | Aggregat (kalibrierter Jahreswert) | Nicht pro Person verteilt |
| Zölle | Bund | Aggregat (kalibrierter Jahreswert) | Nicht pro Person verteilt |
| Übrige Bundesabgaben (Stempel-, Tabak-, Spielbankenabgabe) | Bund | Aggregat (kalibrierter Jahreswert) | Nicht pro Person verteilt |
| Verrechnungssteuer | Bund | Kapitalertrag | Empfänger, pro Person netto null (Q15) |
| AHV/IV/EO | Sozialwerk | Lohn | Arbeitnehmer und Arbeitgeber |
| ALV | Sozialwerk | Lohn bis Bemessungsgrenze | Arbeitnehmer und Arbeitgeber |
| UVG | Versicherer | Lohn bis Bemessungsgrenze | Arbeitnehmer (NBUV) und Arbeitgeber (BUV) |
| KTG | Versicherer | Lohn bis Bemessungsgrenze | Arbeitnehmer und Arbeitgeber |

Die Gesamtbelastung eines Haushalts enthält Steuern, Arbeitnehmer- und Arbeitgeberanteil der Sozialabgaben; im Bericht werden die beiden Anteile getrennt ausgewiesen (Q11). Das verfügbare Einkommen ist das Bruttoeinkommen minus Arbeitnehmeranteil minus Steuern. Die Bundesaggregate zählen nur zum Aufkommen, nicht zur Haushaltsbelastung. Die MWST ist die einzige Konsumsteuer mit Pro-Person-Modell; die übrigen Bundes-Konsum- und Verkehrsabgaben bleiben Aggregate.

Das Aufkommen wird getrennt ausgewiesen: Steueraufkommen (Bund, Kanton, Gemeinde) und Beitragsaufkommen (AHV/IV/EO, ALV, UVG, KTG); innerhalb des Steueraufkommens bleiben NP-Mikrosimulation, JP-Aggregatblock und Bundesaggregate getrennt (FR-033, FR-034). UVG- und KTG-Prämien fliessen an Versicherer, nicht an den Staat. Die Verrechnungssteuer erscheint als Bruttoeinnahme des Bundes mit einer Rückflussposition (Q15).

### 2.2 Nicht im Umfang

Berufliche Vorsorge (BVG), Erbschafts- und Schenkungssteuer, Grundstückgewinnsteuer, Motorfahrzeug- und Hundesteuer, Sonderfälle der Quellensteuer. Das BVG bleibt dauerhaft ausserhalb des Modells (Q3); die Vermögenssteuer ist ab Version 1 enthalten (Q9). Kirchensteuern sind kein Einnahmeposten der kantonalen Verwaltung und bleiben ausserhalb des Scope. Nicht im Umfang ist die pro-Person-Verteilung von Mineralölsteuer inkl. LSVA, Zöllen und übrigen Bundesabgaben; diese bleiben Aggregate (FR-034).

### 2.3 Korrekturen an der Vorgabe

- **AHV/IV/EO kennt keine Obergrenze.** Der Beitrag wird auf dem gesamten massgebenden Lohn erhoben. Obergrenzen gelten bei ALV und UVG, nicht bei der AHV. Die Vorgabe "AHV: max. Lohn" trifft nicht zu.
- **Der Kanton Zürich erhebt einen eigenen Kantonssteuerfuss.** Die direkte Steuer der Verwaltung ist der einfache Tarif mal die Summe aus Kantonssteuerfuss und Gemeindesteuerfuss. Die Vorgabe nannte nur die Gemeinde. Der kantonale Steuerfuss ist veränderlich (zuletzt gesenkt) und wird als eigener Parameter geführt.

Belege: Steuergesetz Kanton Zürich §§ 2 Abs. 2, 35, 47; BSV, "Beiträge an die Sozialversicherungen im Überblick".

### 2.4 Datenbasis

Eingabedaten sind öffentliche, aggregierte Statistiken: ESTV-Grunddaten (Gemeindesteuerfüsse, Kantonstarife, Abzüge, Steuerjahre 2010–2025), Einkommens- und Haushaltsverteilung (BFS), Konsumquoten je Einkommensdezil und MWST-Satzgruppe mit Satzgruppen-Skalierungsfaktoren (BFS/HBS), Vermögensverteilung (ESTV-Verteilungsstatistik), Bevölkerungsstruktur und mittleres Reineinkommen je Gemeinde (BFS, ESTV-Statistik), Beitragssätze und Bemessungsgrenzen (BSV), Kalibrierungsanker getrennt für natürliche Personen, juristische Personen und Bundesaggregate, je Ebene und Abgabeart, mit Quelle (ESTV, BSV, ESTV-MWST-Statistik, Jahresrechnung Kanton Zürich); JP-Anteile aus ESTV-Steuerstatistik und Jahresrechnung; Bundesaggregate (Mineralölsteuer/LSVA, Zölle, übrige Bundesabgaben) aus ESTV/EZV-Statistik und Jahresrechnung Bund. Jede Datei trägt Quelle, Referenzjahr, Proxy-Jahr (falls abweichend) und Stand, per FR-027.

### 2.5 Verworfene Optionen

- **Transfermodellierung:** Sozialtransfers und Umverteilung werden nicht modelliert. Die Verteilungswirkung wird über die Metriken (b) und (c) aus FR-023 gezeigt; ein Transfermodul ist ausdrücklich nicht im Umfang.
- **JP-Mikrosimulation:** Eine synthetische Firmenpopulation wird nicht erzeugt; juristische Personen gehen nur als Aggregatblock in die Rechnung ein (FR-033). Die Option ist mangels öffentlicher Mikrodaten verworfen.
- **Einzelfall-/Haushaltsrechner:** Eine interaktive Einzelfallrechnung in der Oberfläche ist verworfen; das Werkzeug rechnet ausschliesslich die Bevölkerungs-Simulation. Die Haushaltsebene im Modell bleibt unverändert.
- **Geführte Durchläufe:** Guided Tours sind nicht im Umfang.
- **Pro-Person-Verteilung der Bundesaggregate:** Eine Verteilung von Mineralölsteuer inkl. LSVA, Zöllen und übrigen Bundesabgaben über Konsumquoten ist verworfen; sie bleiben Aggregate (FR-034).

## 3. Glossar

| Begriff | Bedeutung |
| --- | --- |
| **Einfacher Tarif** | Gesetzlich festgelegter Steuertarif, der mit Steuerfüssen vervielfacht wird. |
| **Steuerfuss** | Prozentsatz, mit dem der einfache Tarif vervielfacht wird; je Ebene (Kanton, Gemeinde) eigener Wert. |
| **Verheiratetentarif** | Eigene Stufentabelle für gemeinsam veranlagte Paare; im Kanton Zürich aus dem ESTV-Export (A-016). |
| **Einfache Staatssteuer** | Steuerbetrag nach einfachem Tarif, vor Anwendung der Steuerfüsse. |
| **Progressiver Tarif** | Tarif, dessen Grenzsteuersatz mit steigendem Einkommen zunimmt. |
| **Grenzsteuersatz** | Anteil der letzten zusätzlichen Einkommenseinheit, der an Steuern und Abgaben abgeht. |
| **Durchschnittssteuersatz** | Gesamtbelastung geteilt durch das Bruttoeinkommen. |
| **Bruttoeinkommen** | Einkommen vor Steuern und Sozialabgaben. |
| **Verfügbares Einkommen** | Bruttoeinkommen minus Arbeitnehmeranteil der Sozialabgaben minus Steuern. |
| **Steuerbares Einkommen** | Einkommen nach den gesetzlich zulässigen Abzügen und Freibeträgen. |
| **Sozialabzug** | Gesetzlicher Abzug vom Einkommen (z. B. Kinder-, Versicherungs-, Säule-3a-Abzug). |
| **Bemessungsgrenze** | Einkommensgrenze, bis zu der ein Beitragssatz gilt. |
| **Synthetische Bevölkerung** | Künstlich erzeugte Menge von Haushalten und Personen, die den Verteilungen der realen Bevölkerung entspricht. |
| **Dezil** | Zehntel der Bevölkerung, einmal auf der Baseline nach äquivalenzskaliertem Einkommen fixiert. |
| **Konsumquote** | Anteil des Einkommens, der konsumiert wird; je Einkommensdezil und MWST-Satzgruppe als Datendatei (Q5). |
| **Steuerinzidenz** | Frage, wer eine Steuer wirtschaftlich trägt. |
| **Verrechnungssteuer** | Abzug auf Kapitalerträgen; für inländische natürliche Personen rückforderbar, im Modell pro Person netto null (Q15). |
| **Haushalt (Veranlagungseinheit)** | Einheit aus einer oder zwei erwachsenen Personen und ihren Kindern; Grundlage der Steuerberechnung (Q1). |
| **Äquivalenzskala** | Umrechnung der Haushaltsgrösse auf ein vergleichbares Pro-Kopf-Einkommen. |
| **Aufkommen** | Summe der Einnahmen aus Steuern und Sozialabgaben; umfasst Steueraufkommen und Beitragsaufkommen. |
| **Steueraufkommen** | Einnahmen aus Steuern bei Bund, Kanton und Gemeinde. |
| **Beitragsaufkommen** | Einnahmen der Sozialwerke und Versicherer aus Sozialabgaben. |
| **Bundesaggregat** | Kalibrierte Jahreseinnahme des Bundes, die nicht pro Person verteilt wird. |
| **Mineralölsteuer inkl. LSVA** | Bundesabgabe auf Treibstoffen; LSVA = leistungsabhängige Schwerverkehrsabgabe. |
| **Übrige Bundesabgaben** | Sammelzeile aus Stempel-, Tabak- und Spielbankenabgabe. |
| **Baseline** | Unveränderter Ausgangszustand (Tarife, Datenstand), gegen den Szenarien verglichen werden. |
| **Kalibrierung** | Justieren des Modells auf bekannte reale Werte über Kalibrierungsfaktoren. |
| **Toleranz** | Erlaubte Abweichung zwischen Modell-Baseline und realem Wert je Anker; ±5 % (NFR-012), Ausnahme Struktur-Offset (A-024). |
| **Kalibrierungsanker** | Grösse, gegen die kalibriert wird (z. B. Kantonssteuer NP, MWST-Satzgruppe, JP-Gewinnsteuer), mit eigener Quelle und Toleranz. |
| **Szenario** | Menge geänderter Tarifstufen und Steuerfüsse, die auf die Baseline angewendet wird. |
| **Referenzjahr** | Steuerperiode, deren Recht und Parameter gelten. |
| **Hochrechnung** | Skalierung der Stichprobe auf die Gesamtbevölkerung mit Gewichten. |

## 4. Funktionale Anforderungen

### User Story 1 — Belastung eines Haushalts berechnen

Als Nutzer will ich die gesamte jährliche Belastung eines beschriebenen Haushalts sehen, damit ich beurteilen kann, wie stark Steuern und Abgaben seine Mitglieder treffen.

#### Funktionale Anforderungen

- **FR-001**: Das System MUSS im Bevölkerungsmodell die gesamte jährliche Belastung eines Haushalts aus Steuern und Sozialabgaben als Betrag ausweisen und pro Kopf zuordnen (Q1).
  - (a) getrennt nach Abgabeart und Ebene (Bund, Kanton, Gemeinde, Sozialversicherung)
  - (b) als Betrag und als Anteil des Bruttoeinkommens
  - (c) mit durchschnittlichem und marginalem Belastungssatz
  - (d) mit getrenntem Arbeitnehmer- und Arbeitgeberanteil (Q11)
  - (e) jede Belastungs- oder Einkommenszahl nennt ihre Bezugsbasis: Totalbelastung inklusive Arbeitgeberanteil oder verfügbares Einkommen ohne Arbeitgeberanteil
- **FR-002**: Das System MUSS die direkten Steuern nach dem geltenden Tarif und den Steuerfüssen der zuständigen Ebenen berechnen.
  - (a) Grund- oder Verheiratetentarif nach Zivilstand, Haushalt und Kindern; der Verheiratetentarif ist eine eigene Stufentabelle aus der Datendatei (A-016)
  - (b) Kantons- und Gemeindesteuer als Vielfaches des einfachen Tarifs
  - (c) Die direkte Bundessteuer wird mit dem Bundestarif berechnet; Bund und Kanton haben eigene Tarife und eigene Abzüge. Die direkte Bundessteuer ist in Version 1 nicht Szenario-Parameter (Q3)
  - (d) Das steuerbare Einkommen wird nach FR-003 ermittelt
  - (e) Vermögenssteuer nach dem Vermögenstarif; die Vermögensverteilung stammt aus der ESTV-Verteilungsstatistik und wird als unsicherste Säule gekennzeichnet (Q9)
- **FR-003**: Das System MUSS das steuerbare Einkommen aus dem Bruttoeinkommen ableiten, indem es die im Tarif vorgesehenen Abzüge und Freibeträge anwendet.
  - (a) Abzüge und Freibeträge, einschliesslich Verheirateten- und Kinderabzug, sind Datendateien je Referenzjahr und Kanton
  - (b) Der Arbeitnehmeranteil der Sozialabgaben ist abziehbar
  - (c) Das System MUSS jede angewendete Position in der Belastungsaufstellung nennen
- **FR-004**: Das System MUSS die Sozialabgaben je Beitragssatz und Bemessungsgrenze berechnen.
  - (a) Arbeitnehmer- und Arbeitgeberanteil getrennt; beide zählen zur Gesamtbelastung (Q11)
  - (b) Überschreitet das Einkommen eine Bemessungsgrenze, gilt der Satz nur bis zur Grenze
  - (c) Erwerbsstatus (angestellt, selbstständig, nicht erwerbstätig) folgt eigenen Regeln
- **FR-005**: Das System MUSS die MWST-Belastung über Konsumquoten je Einkommensdezil berechnen (Q5).
  - (a) Die Konsumquoten sind nach MWST-Satzgruppen (Normal-, Reduktions- und Sondersatz) aufgeschlüsselt und liegen als Datendatei vor
  - (b) Die MWST wird je Satzgruppe gegen das tatsächliche Aufkommen validiert (ESTV-MWST-Statistik); die Konsumquoten tragen Satzgruppen-Skalierungsfaktoren
  - (c) Die Validierung erfolgt je Satzgruppe, nicht nur gegen einen Gesamtwert
  - (d) Die Belastung ist der im Konsumpreis enthaltene Steueranteil
- **FR-006**: Das System MUSS die Verrechnungssteuer pro Person netto null ausweisen und als Bruttoeinnahme des Bundes mit Rückflussposition darstellen (Q15).
- **FR-007**: Das System MUSS alle für die Berechnung nötigen Haushalts- und Personenmerkmale erfassen: Erwerbseinkommen beider Partner, Kinder, Wohngemeinde, Alter, Zivilstand, Erwerbsstatus, übrige Einkünfte und Vermögen (Q1).
  - (a) Fehlt ein Pflichtmerkmal, MUSS das System die Berechnung mit einer Meldung ablehnen
- **FR-008**: Das System MUSS bei Einkommen oder Vermögen von null oder darunter eine Belastung von null ausweisen und die Berechnung fortsetzen.

### User Story 2 — Synthetische Bevölkerung erzeugen

Als Nutzer will ich eine synthetische Bevölkerung, die der Zürcher Einkommens- und Haushaltsstruktur entspricht, damit ich Aufkommen und Verteilung berechnen kann, ohne echte Steuerdaten zu verwenden.

#### Funktionale Anforderungen

- **FR-009**: Das System MUSS die synthetische Bevölkerung in Version 1 aus BFS-Aggregaten (Einkommensdezile × Haushaltstypen) nach dokumentierten Annahmen selbst erzeugen (Q7).
  - (a) Die Ziehung von Gemeinde und Einkommen ist korreliert: Die Gemeindeverteilung folgt den Bevölkerungsanteilen, das Einkommen dem mittleren Reineinkommen je Gemeinde (ESTV-Statistik als Datendatei); keine unabhängige Ziehung (Q10)
  - (b) Die Einkommensverteilung enthält einen explizit modellierten Spitzenschwanz: oberstes 1 %, Faktor 2–6 über dem Dezilmedian
  - (c) eqasim-switzerland ist eine Option für Version 2; BFS-Mikrodaten werden nicht verwendet (Q7)
- **FR-010**: Das System MUSS dieselbe Bevölkerung aus demselben Datenstand und demselben Startwert reproduzierbar erzeugen.
- **FR-011**: Das System MUSS die erzeugte Bevölkerung an Randverteilungen kalibrieren: Einkommen inklusive Spitzenschwanz, Alter, Haushaltstyp, Gemeinde und Erwerbsstatus.
- **FR-012**: Das System MUSS Haushalte mit gemeinsam veranlagten Partnern und Kindern abbilden.
- **FR-013**: Das System MUSS einen Validierungsbericht mit Soll- und Ist-Wert je Merkmal ausgeben.
  - (a) Überschreitet eine Abweichung die Toleranz, gilt der Lauf als nicht validiert

### User Story 3 — Steuereinnahmen berechnen

Als Nutzer will ich das gesamte Aufkommen aus der synthetischen Bevölkerung berechnen, damit ich die fiskalische Wirkung von Tarifänderungen beurteilen kann.

#### Funktionale Anforderungen

- **FR-014**: Das System MUSS das Aufkommen je Abgabeart und Ebene aggregieren.
- **FR-015**: Das System MUSS die Ergebnisse der NP-Mikrosimulation mit Gewichten auf die Gesamtbevölkerung hochrechnen; JP-Aggregatblock und Bundesaggregate sind bereits Jahreswerte (FR-033, FR-034).
- **FR-016**: Das System MUSS das berechnete Aufkommen je Kalibrierungsanker gegen die offizielle Vergleichsgrösse des Referenzjahres kalibrieren und die absolute und relative Abweichung ausweisen.
  - (a) NP-Anker sind je Ebene und Abgabeart definiert: direkte Bundessteuer (ESTV-Statistik), Kantonssteuer der natürlichen Personen (Jahresrechnung Kanton Zürich), Gemeindesteuern, MWST je Satzgruppe (Normal-, Reduktions-, Sondersatz; ESTV-MWST-Statistik) und Sozialversicherungsbeiträge (BSV)
  - (b) JP-Anker sind je Ebene definiert: Gewinnsteuer und Kapitalsteuer (ESTV-Steuerstatistik, Jahresrechnung)
  - (c) Bundesaggregate sind je Abgabeart definiert: Mineralölsteuer inkl. LSVA, Zölle und übrige Bundesabgaben (ESTV/EZV-Statistik, Jahresrechnung Bund)
  - (d) NP-Anker, JP-Anker und Bundesaggregate sind getrennt; gemischte Aggregate sind kein zulässiger Anker
  - (e) Jeder Anker trägt eine eigene Quellenangabe
  - (f) Das Kalibrierungsverfahren iteriert die Kalibrierungsfaktoren in 1-%-Schritten (multiplikativ: Faktor 1,01^n je Schritt, voll im Protokoll), bis jeder Anker innerhalb der Toleranz liegt
  - (g) Fehlt ein Anker, nennt der Bericht die Lücke
- **FR-017**: Das System MUSS das Aufkommen dem Empfänger zuordnen: Bund, Kanton, Gemeinde, Sozialwerk oder Versicherer.
- **FR-018**: Das System MUSS die Annahme zur Steuerinzidenz je Abgabeart ausweisen, insbesondere die vollständige Überwälzung der MWST auf den Konsumenten.
- **FR-033**: Das System MUSS die Steuern juristischer Personen als Aggregatblock in die Einnahmenrechnung aufnehmen: Gewinnsteuer und Kapitalsteuer je Ebene (Kanton, Gemeinde), geschätzt aus ESTV-Statistik und Jahresrechnung und kalibriert nach FR-016.
  - (a) Die Einnahmen werden als Summe aus NP-Mikrosimulation, JP-Aggregatblock und Bundesaggregaten ausgewiesen; die drei Teile bleiben im Bericht getrennt (FR-034)
  - (b) JP-Tarife sind in Version 1 nicht Szenario-Parameter (Q3); Änderungen der Steuerfüsse wirken proportional auf den JP-Block (A-017)
  - (c) Eine synthetische Firmenpopulation wird nicht erzeugt (Abschnitt 2.5)
- **FR-034**: Das System MUSS die Bundesaggregate Mineralölsteuer inkl. LSVA, Zölle und übrige Bundesabgaben (Stempel-, Tabak- und Spielbankenabgabe) als eigene, kalibrierte Einnahmezeilen führen.
  - (a) Die Aggregate werden nicht pro Person verteilt und nicht in die Haushaltsbelastung eingerechnet
  - (b) Die MWST bleibt die einzige Konsumsteuer mit Pro-Person-Modell (FR-005)
  - (c) Die Aggregate sind Jahreswerte und werden nicht hochgerechnet

### User Story 4 — Progressionsszenario anlegen und simulieren

Als Nutzer will ich Tarife ändern und die Folgen durchrechnen, damit ich Aufkommens- und Verteilungswirkungen vergleichen kann.

#### Funktionale Anforderungen

- **FR-019**: Das System MUSS Tarifstufen und Steuerfüsse in ein Szenario kopieren und dort ändern, ohne die Baseline zu verändern.
  - (a) In Version 1 sind ausschliesslich die Tarifstufen des einfachen Kantonstarifs Zürich (Grenzen und Sätze) und alle Steuerfüsse (Kanton, Gemeinden) änderbar; Bundestarif und Sozialabgabesätze folgen in Phase 2 (Q3)
  - (b) Das BVG ist nicht Teil des Modells (Q3)
  - (c) Abzugsparameter sind Datendateien und Annahmen, keine Szenario-Parameter
- **FR-020**: Das System MUSS ein Szenario auf die synthetische Bevölkerung anwenden und Belastung und Aufkommen neu berechnen.
- **FR-021**: Das System MUSS jedes Szenario mit seiner Änderungsliste, dem Datenstand und dem Ergebnis versioniert festhalten.
  - (a) Der Bericht nennt die Einschränkung: statische Mikrosimulation mit derselben Bevölkerung, ohne Verhaltensreaktionen wie Wegzüge oder Arbeitsangebot (Q4)
- **FR-022**: Das System MUSS die Einkommensdezile einmal auf der Baseline fixieren: äquivalenzskaliertes Einkommen, personengewichtet (Q6).
  - (a) Szenariovergleiche ordnen nie neu; dieselben Dezilgrenzen gelten für Baseline und alle Szenarien
  - (b) Gruppierung und Äquivalenzskala werden im Bericht ausgewiesen
- **FR-023**: Das System MUSS Baseline und Szenario mit genau drei Metriken vergleichen (Q6):
  - (a) Einnahmen gegliedert nach Steueraufkommen je Ebene (Bund, Kanton, Gemeinde) und Abgabeart (direkte Bundessteuer, Kantonssteuer NP, Gemeindesteuer NP, MWST je Satzgruppe, Mineralölsteuer inkl. LSVA, Zölle, übrige Bundesabgaben, JP-Block mit Gewinn- und Kapitalsteuer) sowie nach Beitragsaufkommen (Sozialabgaben mit Arbeitnehmer- und Arbeitgeberanteil getrennt); NP-Mikrosimulation, JP-Aggregatblock und Bundesaggregate getrennt, dazu der Total
  - (b) effektive Durchschnittsbelastung pro Einkommensdezil, zusätzlich die Sicht "nur direkte Steuern"
  - (c) Gewinner-/Verliereranalyse als Nettoänderung des verfügbaren Einkommens je Dezil und Haushaltstyp
- **FR-024**: Das System MUSS mehrere Szenarien nebeneinander vergleichen.

### User Story 5 — Daten importieren und prüfen

Als Datenverantwortlicher will ich Tarife, Steuerfüsse und Verteilungen als geprüfte Dateien einlesen, damit die Rechnung auf nachvollziehbaren Daten beruht.

#### Funktionale Anforderungen

- **FR-025**: Das System MUSS alle fachlichen Zahlen aus versionierten Eingabedateien laden; keine Tarif-, Steuerfuss- oder Verteilungswerte dürfen im Code stehen.
- **FR-026**: Das System MUSS Eingabedaten gegen ein definiertes Schema prüfen und Fehler mit Datei und Position melden. Statutarische Tarife (Bund, Kanton) werden 1:1 aus dem ESTV-Export übernommen und per Roundtrip gegen die Quelle geprüft; eine Monotonieprüfung findet nicht statt.
  - (a) Bei einem Schemafehler MUSS der Lauf abbrechen
- **FR-027**: Das System MUSS je Eingabedatei Quelle, Referenzjahr, Proxy-Jahr (falls abweichend) und Stand erfassen und im Ergebnis ausweisen.
- **FR-028**: Das System MUSS einen weiteren Kanton allein durch Datendateien ergänzen, ohne die Berechnungslogik zu ändern.
- **FR-029**: Fehlt ein Pflichtwert (z. B. der Steuerfuss einer Gemeinde), MUSS das System den Lauf abbrechen und den fehlenden Wert melden; es darf keinen Ersatzwert annehmen.
- **FR-030**: Das System MUSS den Datenstand eines Laufs im Ergebnis ausweisen.

### User Story 6 — Szenarien interaktiv bedienen

Als Nutzer will ich Tarife und Steuerfüsse in einer Weboberfläche ändern und den Vergleich sofort sehen, damit ich Varianten ohne Umweg über Dateien prüfen kann.

#### Funktionale Anforderungen

- **FR-031**: Das System MUSS in Version 1 eine interaktive Weboberfläche bereitstellen, in der Tarifstufen und Steuerfüsse über Schieberegler oder Felder geändert werden können (Q13).
  - (a) Der Vergleich Baseline gegen Szenario zeigt die drei Metriken aus FR-023 und aktualisiert sich ohne manuellen Neuaufruf
  - (b) Die Oberfläche mischt Totalbelastung und verfügbares Einkommen nicht und zeigt die Bezugsbasis je Zahl
  - (c) Die Tarifstufen des einfachen Tarifs werden als Stufenkurve (Einkommen × Grenzsteuersatz) dargestellt; die Stufenpunkte sind mit der Maus in Grenze und Satz verschiebbar; beim Ziehen greift eine Klemmung; es gibt keine Monotoniewarnung und keinen Monotoniezwang; jede Änderung löst eine Neuberechnung aus, die Baseline-Kurve bleibt sichtbar; numerische Eingabefelder dürfen parallel bestehen
  - (d) Ausschliesslich Tarifstufen und Steuerfüsse sind änderbar; alle übrigen Parameter, insbesondere Abzüge, sind schreibgeschützt (per FR-019)
  - (e) Das Einnahmen-Panel folgt der Gliederung aus FR-023(a) und zeigt NP-Teil, JP-Teil und Bundesaggregate getrennt sowie den Total
  - (f) Die Oberfläche enthält keine Einzelfall- oder Haushaltseingabe und keine geführten Durchläufe
- **FR-032**: Die Simulations-Engine MUSS ohne Oberfläche lauffähig sein und dieselben Ergebnisse liefern wie die Oberfläche (Q13).

## 5. Nicht-funktionale Anforderungen

- **NFR-001**: Gleicher Datenstand und gleicher Startwert MÜSSEN dasselbe Ergebnis liefern; die Abweichung zu einem Referenzlauf beträgt höchstens CHF 0.01 pro Person.
- **NFR-002**: Das System MUSS deterministisch rechnen; Zufall ist ausschliesslich über einen ausgewiesenen Startwert zulässig.
- **NFR-003**: Ein vollständiger Lauf einschliesslich Erzeugung und Kalibrierung der synthetischen Bevölkerung (Grössenordnung 1,5 Mio. Personen) MUSS auf einem Laptop mit vier Kernen und 16 GB Arbeitsspeicher in höchstens fünf Minuten abgeschlossen sein; zehn Szenarien auf derselben Bevölkerung in höchstens dreissig Minuten.
- **NFR-004**: Jede ausgewiesene Kennzahl MUSS auf Datenstand, Parameterstand und Startwert zurückführbar sein.
- **NFR-005**: Jede Belastungs- und Aufkommensaufstellung MUSS jede Abgabeart aus Abschnitt 2.1 enthalten, auch wenn der Betrag null ist.
- **NFR-006**: Jede Aufkommensrechnung MUSS je Abgabeart einen Abgleich gegen die offizielle Vergleichsgrösse enthalten oder die fehlende Vergleichsgrösse nennen; ohne diesen Abgleich gilt die Rechnung als unvollständig.
- **NFR-007**: Geldbeträge werden im Schweizer Format ausgegeben (Tausendertrennzeichen Apostroph, Dezimalpunkt). Einzelbeträge werden auf CHF 0.01, Aggregate auf CHF 1'000 gerundet; Rundungsdifferenzen zwischen Summe und Aggregat werden ausgewiesen.
- **NFR-008**: Oberfläche und Berichte sind auf Deutsch.
- **NFR-009**: Die Berechnung MUSS ohne Netzwerkzugriff lauffähig sein.
- **NFR-010**: Ein zweiter Kanton MUSS allein mit Datendateien verarbeitet werden; der Nachweis erfolgt mit einem Testkanton, der ohne Änderung der Berechnungslogik durchläuft.
- **NFR-011**: Ein Szenario MUSS in höchstens fünf Bedienschritten angelegt und gestartet werden können; der Vergleich liegt in einem Bericht vor.
- **NFR-012**: Jeder Kalibrierungsanker, einschliesslich jeder MWST-Satzgruppe, jedes JP-Ankers und jedes Bundesaggregats, weicht höchstens ±5 % von seiner offiziellen Vergleichsgrösse ab; die Grenze gilt je Anker, nicht global (Q2). Anker, die Posten enthalten, die das Modell strukturell nicht erzeugen kann (A-024), gelten mit ausgewiesenem Struktur-Offset als erfüllt.

## 6. Constraints

- **C-001**: Pilot ist der Kanton Zürich mit allen Gemeinden; weitere Kantone folgen später (Q10).
- **C-002**: Tarife, Steuerfüsse, Beitragssätze, Verteilungen und Konsumquoten sind Parameterdaten, keine Codekonstanten, per FR-025.
- **C-003**: Datenbasis sind ausschliesslich öffentlich zugängliche, aggregierte Statistiken. Es werden keine Mikrodaten und keine Personendaten verarbeitet.
- **C-004**: Die Ergebnisse sind Modellrechnungen. Sie ersetzen keine Steuerveranlagung und keine Steuerberatung.
- **C-005**: Jede Parameterdatei trägt ein Gültigkeitsjahr; ein Wechsel des Rechtstands erfolgt durch neue Dateien, nicht durch Codeänderung.
- **C-006**: Die Zürcher direkte Steuer folgt dem Faktormodell: einfacher Tarif × (Kantonssteuerfuss + Gemeindesteuerfuss).
- **C-007**: Dieses Dokument legt keine Technologie und keinen Stack fest; das folgt in `docs/architecture/stack.md`.
- **C-008**: Es besteht keine Anbindung an Systeme der Steuerverwaltung und keine Echtzeitdatenquelle.
- **C-009**: Die ESTV-Grunddaten werden direkt verwendet; eine Zustimmung wird nicht eingeholt. Rohdatensätze werden nicht unverändert weiterveröffentlicht (Nutzungsbestimmung admin.ch, Abschnitt Copyright); Rechenergebnisse sind eigene Arbeit. Kein Lizenzantrag als Arbeitspaket (Q14).

## 7. Annahmen und Randfälle

### 7.1 Annahmen

- **A-001**: AHV/IV/EO wird auf dem gesamten massgebenden Lohn erhoben, ohne Obergrenze.
- **A-002**: ALV gilt nur für Angestellte und nur bis zur oberen Bemessungsgrenze; ein allfälliger Satz darüber ist ein eigener Parameter.
- **A-003**: Bei der UVG trägt der Arbeitnehmer die Nichtberufsunfallprämie; die Berufsunfallprämie trägt der Arbeitgeber. Die Sätze sind einheitliche Durchschnittswerte in der Datendatei (Q12). Die UVG beginnt erst ab einem Mindestlohn von ca. CHF 22'680 (vereinfachte Annahme).
- **A-004**: KTG-Beitrag und Arbeitnehmeranteil sind einheitliche Durchschnittswerte in der Datendatei (Q12). Ein KTG-Anspruch besteht erst nach einer Wartezeit; vereinfachte Annahme.
- **A-005**: Die MWST wird vollständig auf den Konsumenten überwälzt; die Belastung ist der im Preis enthaltene Anteil (Satz geteilt durch eins plus Satz).
- **A-006**: Die Konsumquoten je Einkommensdezil und MWST-Satzgruppe stammen aus BFS/HBS-Daten und liegen als Datendatei vor (Q5). Die Satzgruppen-Skalierungsfaktoren werden kalibriert.
- **A-007**: Abzüge werden als Standardmodell mit Pauschalen aus Datendateien abgebildet; eine Einzelfalldeklaration wird nicht simuliert.
- **A-008**: Ehegatten werden gemeinsam veranlagt und nach dem Verheiratetentarif besteuert; die Belastung wird pro Kopf zugeordnet (Q1).
- **A-010**: Das BVG ist nicht enthalten (Q3). Die Vermögenssteuer ist enthalten; ihre Verteilung stammt aus der ESTV-Verteilungsstatistik, sie ist die unsicherste Säule (Q9).
- **A-011**: Kapitalerträge sind Teil des Einkommens; ihr Anteil je Einkommensdezil ist ein Parameter.
- **A-012**: Ein Kalenderjahr entspricht einer Steuerperiode; jede Person hat eine Wohngemeinde.
- **A-013**: Die ganze Wohnbevölkerung ist enthalten; Selbstständige und Nichterwerbstätige folgen eigenen Beitragsregeln (Q5).
- **A-014**: Interkantonale Aufteilung und Wegzüge werden nicht modelliert.
- **A-015**: In allen Szenarien gilt dieselbe synthetische Bevölkerung; Verhaltensreaktionen wie Wegzüge oder Änderungen des Arbeitsangebots werden nicht modelliert (Q4).
- **A-016**: Die ZH-Verheirateten-Prüfung ist durch den Datenbefund 2026-11-29 gelöst: Der ESTV-Export liefert einen expliziten ZH-Verheirateten-Tarif (eigene Stufentabelle, kein Splitting). Das Modell rechnet mit diesem Tarif aus der Datendatei; ein Splitting-Faktor existiert nicht. Der Bundestarif wird analog 1:1 aus dem Export übernommen, inklusive der fallenden Grenzsätze oben.
- **A-017**: Der JP-Aggregatblock reagiert proportional auf Änderungen der Steuerfüsse; Gewinn- und Kapitalbasis bleiben konstant. JP-Tarife sind nicht Szenario-Parameter (Q3).
- **A-018**: Haushaltstyp und Einkommensdezil werden unabhängig gezogen; eine Kreuzverteilung existiert im Datenmodell nicht. Ersetzungspfad: BFS-Kreuztabellen könnten das Schema erweitern. (Review 2026-11-29)
- **A-019**: Selbstständige zahlen AHV pauschal 10,6 % statt der BSV-Beitragsskala (max. 10,0 % ab CHF 60'500, Mindestbeitrag CHF 530). Dokumentierte Vereinfachung; Ersetzung durch die BSV-Skala als Folgelast, wenn die Kalibrierungsdaten es verlangen. (Review 2026-11-29)
- **A-020**: Zivilstand nur ledig/verheiratet; steuerlich ausreichend (A-016). (Review 2026-11-29)
- **A-021**: ESTV-Gemeinde-Reineinkommen fehlen für 2025; die Gemeinde-Einkommenskorrelation läuft über einen dokumentierten Platzhalter (Steuerfuss-Rang). Der Platzhalter ist die Zwischenlösung; FR-009(a) bleibt bestehen. Proxy-CSV aus der ESTV-Steuerstatistik 2023 ist der A-Block-konforme Ersetzungsweg (passt zur Proxy-Politik, FR-027). (Review 2026-11-29)
- **A-022**: Die Einkommens-Split-Regel des Bevölkerungs-Adapters ist: 1 Erwachsener: 100 %; genau eine erwerbstätige Person: 100 % auf sie; zwei Erwerbstätige: 60/40. Ersetzung durch BFS-Erwerbseinkommensdaten als Folgelast. (Konsistenz-Review 2026-11-29, Nutzerentscheid)
- **A-023**: Der Einkommenssteuerfuss (Kanton bzw. Gemeinde) ist der gemeinsame JP-Fuss für die Gewinn- und die Kapitalsteuer; eine reine Vermögenssteuerfuss-Änderung ändert das JP-Aufkommen nicht. (Review 2026-11-29, Nutzerentscheid)
- **A-024**: Die Anker kanton_np und gemeinde_np sind strukturell nicht vollständig erreichbar: der konsolidierte Anker enthält Quellensteuern (~0,6 Mrd) und Nach-/Rückträge (1'059 Mio), die eine statische Mikrosimulation ohne Quellensteuer-Verfahren nie erzeugt (fakturierter Ertrag der laufenden Periode: 4'847 Mio). Der Abweichungs-Status "Struktur-Offset (Hebel erschöpft)" gilt als erfüllender Ausweis im Sinne von FR-016(g). (Kalibrierungs-Review 2026-11-29, Nutzerentscheid)

### 7.2 Randfälle

- **E-001**: Einkommen und Vermögen null oder negativ: Belastung null, kein Abbruch, per FR-008.
- **E-002**: Einkommen über einer Bemessungsgrenze: Satz gilt nur bis zur Grenze; die AHV läuft weiter.
- **E-003**: Keine Tarifstufe für ein sehr hohes Einkommen — von der Stufen-Semantik überholt (2026-11-29): Die letzte Stufe `{ab, satz}` läuft bis unendlich, kein Abbruch.
- **E-004**: Gemeinde ohne Steuerfuss im Datenstand: Abbruch mit Meldung, per FR-029.
- **E-006**: Konsumquote führt zu Konsum über dem Einkommen: zulässig (Entsparen), wird im Bericht ausgewiesen.
- **E-007**: Rundungsdifferenz zwischen Summe der Einzelbeträge und Aggregat: wird ausgewiesen, per NFR-007.
- **E-008**: Nur ein Einkommen im Haushalt: Verheiratetentarif auf das gemeinsame Einkommen, nicht zwei Einzeltarife.

## 8. Kern-Use-Cases

Detaillierte Use-Case-Spezifikationen folgen in einem späteren Schritt.

| ID | Use Case | Primärer Akteur | Ziel | FRs |
| --- | --- | --- | --- | --- |
| UC-01 | Belastung je Haushalt im Modell berechnen | System | Belastung je Haushalt für die Simulation berechnen | FR-001 – FR-008 |
| UC-02 | Synthetische Bevölkerung erzeugen | Nutzer | Bevölkerungsmodell mit validierten Verteilungen erhalten | FR-009 – FR-013 |
| UC-03 | Steuereinnahmen berechnen | Nutzer | Aggregiertes Aufkommen je Abgabeart und Empfänger erhalten | FR-014 – FR-018, FR-033, FR-034 |
| UC-04 | Progressionsszenario anlegen | Nutzer | Geänderte Tarifstufen und Steuerfüsse als Szenario festhalten | FR-019, FR-021 |
| UC-05 | Szenario simulieren | Nutzer | Belastung und Aufkommen unter geändertem Tarif berechnen | FR-020, FR-022 |
| UC-06 | Szenarien vergleichen | Nutzer | Baseline und Szenarien gegenüberstellen | FR-023, FR-024 |
| UC-07 | Daten importieren und prüfen | Datenverantwortlicher | Geprüfte Parameter- und Verteilungsdaten bereitstellen | FR-025 – FR-030 |
| UC-08 | Szenario interaktiv bedienen | Nutzer | Tarife und Steuerfüsse in der Oberfläche ändern und drei Metriken live sehen; ohne Einzelfallrechner und ohne geführte Durchläufe | FR-031, FR-032 |

UC-01 ist Modellkern, keine Oberflächenfunktion; die Oberfläche bietet keinen Einzelfall- oder Haushaltsrechner.

## 9. Entscheide

Alle offenen Fragen aus dem ersten Entwurf sind beantwortet. Die Entscheide sind in den Abschnitten 2–7 mit (Qx) verlinkt.

| Offene Frage | Entscheid | Quelle |
| --- | --- | --- |
| OQ-001 Bezugseinheit | Haushalt ist die Veranlagungseinheit; Belastung pro Kopf zugeordnet; Verheiratetentarif, Verheirateten- und Kinderabzüge. | Q1 |
| OQ-002 Umfang | Vermögenssteuer ab Version 1 enthalten; BVG bleibt ausserhalb. In Version 1 nur Kantonstarif und Steuerfüsse als Szenario-Parameter. | Q3, Q9 |
| OQ-003 Bevölkerung | Ganze Wohnbevölkerung des Kantons Zürich. | Q5 |
| OQ-004 Aggregationsraum | Alle Gemeinden des Kantons Zürich; Zuordnung nach Bevölkerungsanteilen und Gemeindeeinkommen korreliert. | Q10 |
| OQ-005 Verrechnungssteuer | Pro Person netto null; Bruttoeinnahme des Bundes mit Rückflussposition. | Q15 |

Weitere Entscheide ohne frühere OQ-Nummer: Q2 (Kalibrierung ±5 % je Anker), Q4 (statische Mikrosimulation), Q5 (MWST-Konsumquoten), Q6 (drei Vergleichsmetriken; Gini im Prototyp-Review gestrichen), Q7 (Eigenbau, eqasim als Option), Q8 (Referenzjahr 2025, Proxy-Politik), Q11 (Arbeitgeberanteil in der Gesamtbelastung), Q12 (UVG/KTG-Durchschnittssätze), Q13 (Weboberfläche), Q14 (ESTV-Grunddaten).

Nachträglicher Entscheid aus dem Prototyp-Review: Gini gestrichen, drei Metriken (FR-023); Transfermodellierung verworfen (Abschnitt 2.5).

Die übrigen Prototyp-Korrekturen sind eingearbeitet in FR-002, FR-005, FR-009, FR-011, FR-016, FR-022, FR-023, FR-026, FR-031, NFR-012 sowie A-003, A-004 und A-016.

Neuere Entscheide: Juristische Personen als Aggregatblock (FR-033, A-017; JP-Mikrosimulation verworfen in 2.5), MWST-Validierung je Satzgruppe (FR-005, NFR-012), Kalibrierung in 1-%-Schritten (FR-016).

NFR-013 gelöscht (Nutzerentscheid 2026-12-02, Variante P — Engine als Pyodide im Browser): Das 5-Sekunden-Budget für die Live-Aktualisierung auf der Referenzhardware ist kein Requirement mehr; die 5 s bleiben internes Ziel laut ADR-002 ohne verbindliche Zusage, und die Nummer NFR-013 wird nicht neu vergeben. NFR-003 (Referenzhardware, fünf Minuten für den vollen Lauf) bleibt unberührt.

Kirchensteuer: aus dem Scope gestrichen (Nutzerentscheid; kein Einnahmeposten der kantonalen Verwaltung). Ersetzt die frühere Kirchensteuer-Einbindung.

Oberflächen-Abgrenzung: Abzüge sind keine Szenario-Parameter (FR-019); kein Einzelfall-/Haushaltsrechner und keine geführten Durchläufe (Nicht-Ziel, Abschnitt 2.5); Einnahmen-Panel granular nach FR-023(a).

Bundesaggregate: Mineralölsteuer inkl. LSVA, Zölle und übrige Bundesabgaben als kalibrierte Einnahmezeilen, nicht pro Person verteilt (FR-034); Verteilung über Konsumquoten verworfen (2.5). Tarifeditor als Stufenkurve mit verschiebbaren Punkten (FR-031); änderbar bleiben nur Tarifstufen und Steuerfüsse.

Monotonieregel gestrichen (Nutzerentscheid 2026-11-29): amtliche Tarife sind nicht monoton; Validierung statutarischer Tarife = Quellen-Abgleich.

A-016 gelöst (Datenbefund 2026-11-29): ZH rechnet mit dem eigenen Verheirateten-Tarif aus dem ESTV-Export; ein Splitting-Faktor existiert nicht. Bundestarif 1:1 inkl. fallender Grenzsätze.

Referenzjahr-Politik: 2025 für ESTV-Grunddaten und ZH-Jahresrechnung; Proxy-Jahre je Quelle (u. a. BFS SILC 2024, BFS-HABE 2023, ESTV-MWST 2024, ESTV-Steuerstatistik-Detail 2023), Quelle und Proxy-Jahr je Datendatei (FR-027), Details in `docs/datenquellen-2025.md`; Ersetzung bei Erscheinen der 2025er-Publikation.

Review 2026-11-29: E-003 durch die Stufen-Semantik überholt; A-018 bis A-021 als dokumentierte Annahmen ergänzt (unabhängige Haushaltstyp-/Dezil-Ziehung, Selbstständigen-AHV 10,6 %, Zivilstand ledig/verheiratet, Gemeinde-Einkommens-Platzhalter).

A-023 aufgenommen (präzisiert A-017; Review 2026-11-29, Nutzerentscheid): gemeinsamer JP-Fuss für Gewinn- und Kapitalsteuer; eine reine Vermögenssteuerfuss-Änderung lässt das JP-Aufkommen unverändert. Grundlage: Ticket-#1.6-Umsetzung und Review.

A-024: Struktur-Offset als Dauerausnahme anerkannt; Hebelmenge (Verteilungsmittel-Skalierung + drei Satzgruppen-Faktoren A-006) als endgültig freigegeben — OD-04 geschlossen; 1-%-Schritte multiplikativ interpretiert. (2026-11-29, Nutzerentscheid)

Keine offenen Fragen.
