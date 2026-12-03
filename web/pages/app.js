/* Browser-Fork der Weboberfläche (Ticket #11.5, Variante P): dieselben
   Render-Funktionen wie die lokale App, aber die Engine läuft als Pyodide im
   Browser-Worker statt über POST /api/rechne. Keine Fachlogik: alle Zahlen
   kommen aus dem Python-Merge (als_json-Struktur) und werden nur gesetzt. */
"use strict";

import { PyodideFork } from "./browser/pyodide-loader.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const VB = { w: 760, h: 320 };
const RAND = { l: 56, r: 16, t: 16, b: 36 };

const state = {
  stand: null,
  tarife: [],
  basisTarife: [],
  aktiv: 0,
  kantonssteuerfuss: null,
  basisKanton: null,
  gemeinden: [],
  gemeldeteGemeinden: {},
  aktiveGemeinde: null,
};

let zug = null;
let laufNr = 0;
let timer = null;
let anfrageNr = 0;
let fork = null;
let metaText = "Live im Browser";

const FORTSCHRITT_TEXT = {
  pyodide: "Pyodide wird geladen…",
  pakete: "Pakete werden geladen…",
  bevoelkerung: "Bevölkerung wird geladen (13,5 MB)…",
  kalibrierung: "Kalibrierung wird geladen…",
};

const $ = (id) => document.getElementById(id);
const esc = (text) =>
  String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

function klasse(wert) {
  return wert > 0 ? "pos" : wert < 0 ? "neg" : "still";
}

function chf(wert) {
  return "CHF " + esc(wert.anzeige);
}

function xmax() {
  const werte = [];
  for (const tarif of [...state.tarife, ...state.basisTarife]) {
    for (const stufe of tarif.stufen) werte.push(stufe.ab);
  }
  return Math.max(300000, Math.ceil(Math.max(...werte) / 50000) * 50000);
}

function ymax() {
  const werte = [10];
  for (const tarif of [...state.tarife, ...state.basisTarife]) {
    for (const stufe of tarif.stufen) werte.push(stufe.satz);
  }
  return Math.ceil((Math.max(...werte) + 2) / 5) * 5;
}

function sx(wert) {
  return RAND.l + (Math.min(wert, xmax()) / xmax()) * (VB.w - RAND.l - RAND.r);
}
function sy(wert) {
  return VB.h - RAND.b - (Math.min(wert, ymax()) / ymax()) * (VB.h - RAND.t - RAND.b);
}
function ux(px) {
  return ((px - RAND.l) / (VB.w - RAND.l - RAND.r)) * xmax();
}
function uy(py) {
  return ((VB.h - RAND.b - py) / (VB.h - RAND.t - RAND.b)) * ymax();
}

function klemmeGrenze(stufen, index, wert) {
  if (index === 0) return 0;
  const min = stufen[index - 1].ab + 500;
  const max = index < stufen.length - 1 ? stufen[index + 1].ab - 500 : xmax();
  const obergrenze = Math.max(min, max);
  return Math.min(obergrenze, Math.max(min, Math.round(wert / 100) * 100));
}

function klemmeSatz(wert) {
  return Math.round(Math.max(0, Math.min(100, wert)) * 10) / 10;
}

function aktiverTarif() {
  return state.tarife[state.aktiv];
}

function stufenPfad(stufen) {
  let d = "";
  const xEnde = xmax();
  for (let i = 0; i < stufen.length; i += 1) {
    const von = Math.min(stufen[i].ab, xEnde);
    const y = sy(stufen[i].satz);
    d += (i === 0 ? "M " : " L ") + sx(von) + " " + y;
    const bis = i + 1 < stufen.length ? Math.min(stufen[i + 1].ab, xEnde) : xEnde;
    d += " L " + sx(bis) + " " + y;
    if (bis >= xEnde) break;
  }
  return d;
}

function baueGraphGeruest() {
  const svg = $("tarifgraph");
  const teile = [`<rect x="0" y="0" width="${VB.w}" height="${VB.h}" fill="#ffffff"/>`];
  for (let y = 0; y <= ymax(); y += 5) {
    teile.push(
      `<line x1="${RAND.l}" y1="${sy(y)}" x2="${VB.w - RAND.r}" y2="${sy(y)}" stroke="#ece8e1"/>`,
    );
    teile.push(
      `<text x="${RAND.l - 8}" y="${sy(y) + 3.5}" text-anchor="end" font-size="10" fill="#8a8478">${y} %</text>`,
    );
  }
  const schritt = 50000;
  for (let x = 0; x <= xmax(); x += schritt) {
    teile.push(
      `<line x1="${sx(x)}" y1="${RAND.t}" x2="${sx(x)}" y2="${VB.h - RAND.b}" stroke="${x === 0 ? "#d8d2c8" : "#f2eee8"}"/>`,
    );
    teile.push(
      `<text x="${sx(x)}" y="${VB.h - RAND.b + 15}" text-anchor="middle" font-size="10" fill="#8a8478">${
        x === 0 ? "0" : x / 1000 + "k"
      }</text>`,
    );
  }
  teile.push(
    `<text x="${VB.w / 2}" y="${VB.h - 2}" text-anchor="middle" font-size="10" fill="#8a8478">steuerbares Einkommen (CHF)</text>`,
  );
  teile.push('<path id="basislinie" fill="none" stroke="#b9b0a2" stroke-width="1.5" stroke-dasharray="5 4"/>');
  teile.push('<path id="tariflinie" fill="none" stroke="#9a2f2f" stroke-width="2.4" stroke-linejoin="round"/>');
  teile.push('<g id="punkte"></g>');
  svg.innerHTML = teile.join("");
}

function zeichneGraph() {
  const svg = $("tarifgraph");
  const tarif = aktiverTarif();
  const basis = state.basisTarife[state.aktiv];
  if (!tarif || !basis) return;
  if (!svg.querySelector("#basislinie")) baueGraphGeruest();
  svg.querySelector("#basislinie").setAttribute("d", stufenPfad(basis.stufen));
  svg.querySelector("#tariflinie").setAttribute("d", stufenPfad(tarif.stufen));

  const gruppe = svg.querySelector("#punkte");
  gruppe.innerHTML = "";
  tarif.stufen.forEach((stufe, i) => {
    const punkt = document.createElementNS(SVG_NS, "circle");
    punkt.setAttribute("cx", sx(stufe.ab));
    punkt.setAttribute("cy", sy(stufe.satz));
    punkt.setAttribute("r", "6");
    punkt.setAttribute("fill", "#ffffff");
    punkt.setAttribute("stroke", "#9a2f2f");
    punkt.setAttribute("stroke-width", "2");
    punkt.setAttribute("role", "slider");
    punkt.setAttribute("tabindex", "0");
    punkt.setAttribute("aria-label", `Stufe ${i + 1} Grenze ${stufe.ab} CHF, Satz ${stufe.satz} %`);
    punkt.setAttribute("data-punkt", String(i));
    gruppe.appendChild(punkt);
  });

  const i = Math.min(4, tarif.stufen.length - 1);
  const s = tarif.stufen[i];
  const b = basis.stufen[i];
  $("tarifinfo").textContent = `Stufe ${i + 1}: ab ${s.ab.toLocaleString("de-CH")} CHF / ${s.satz} % (Baseline: ${b.ab.toLocaleString("de-CH")} CHF / ${b.satz} %)`;
}

function svgPunkt(ev) {
  const svg = $("tarifgraph");
  const matrix = svg.getScreenCTM();
  if (!matrix) return { x: 0, y: 0 };
  const punkt = svg.createSVGPoint();
  punkt.x = ev.clientX;
  punkt.y = ev.clientY;
  return punkt.matrixTransform(matrix.inverse());
}

function beginneZug(ev) {
  const ziel = ev.target.closest ? ev.target.closest("[data-punkt]") : null;
  if (!ziel) return;
  ev.preventDefault();
  zug = { index: Number(ziel.dataset.punkt), geaendert: false };
  try {
    $("tarifgraph").setPointerCapture(ev.pointerId);
  } catch (_fehler) {
    /* Kopfstütze für synthetische Events */
  }
}

function bewegeZug(ev) {
  if (!zug) return;
  const tarif = aktiverTarif();
  const stufen = tarif.stufen;
  const i = zug.index;
  const p = svgPunkt(ev);
  if (i > 0) {
    stufen[i].ab = klemmeGrenze(stufen, i, ux(p.x));
  }
  stufen[i].satz = klemmeSatz(uy(p.y));
  zug.geaendert = true;
  zeichneGraph();
  renderStufen();
}

function endeZug() {
  if (!zug) return;
  const geaendert = zug.geaendert;
  zug = null;
  if (geaendert) planen(0);
}

function renderTarifart() {
  const select = $("tarifart");
  const index = state.tarife.findIndex((tarif) => tarif.tarifart === select.value);
  state.aktiv = index >= 0 ? index : 0;
  zeichneGraph();
  renderStufen();
}

function renderStufen() {
  const tarif = aktiverTarif();
  const basis = state.basisTarife[state.aktiv];
  const zeilen = tarif.stufen.map((stufe, i) => {
    const bis = i + 1 < tarif.stufen.length ? tarif.stufen[i + 1].ab.toLocaleString("de-CH") : "offen";
    const delta = stufe.satz - basis.stufen[i].satz;
    const deltaText = Math.abs(delta) < 0.05 ? "–" : `${delta > 0 ? "+" : ""}${delta.toFixed(1)} pp`;
    const grenze = i === 0
      ? `<input type="number" id="stufe-${i}-grenze" value="0" disabled aria-label="Stufe ${i + 1} Grenze (CHF)">`
      : `<input type="number" id="stufe-${i}-grenze" value="${stufe.ab}" min="1" step="100" data-stufe="${i}" data-feld="ab" aria-label="Stufe ${i + 1} Grenze (CHF)">`;
    return `<tr>
      <td>${i + 1}</td>
      <td>${grenze}</td>
      <td class="zahl">${bis}</td>
      <td><input type="number" id="stufe-${i}-satz" value="${stufe.satz}" min="0" max="100" step="0.1" data-stufe="${i}" data-feld="satz" aria-label="Stufe ${i + 1} Satz (%)"></td>
      <td class="zahl ${klasse(delta)}">${deltaText}</td>
    </tr>`;
  });
  $("tarifstufen").innerHTML = zeilen.join("");
}

function setzeStufe(index, feld, wert) {
  const tarif = aktiverTarif();
  const stufen = tarif.stufen;
  if (!Number.isFinite(wert)) return;
  if (feld === "ab") {
    stufen[index].ab = klemmeGrenze(stufen, index, wert);
  } else {
    stufen[index].satz = klemmeSatz(wert);
  }
  zeichneGraph();
  renderStufen();
  planen(300);
}

function renderSteuerfuesse() {
  if (!state.kantonssteuerfuss) return;
  $("kanton-einkommen").disabled = false;
  $("kanton-vermoegen").disabled = false;
  $("kanton-einkommen").value = String(state.kantonssteuerfuss.einkommen);
  $("kanton-vermoegen").value = String(state.kantonssteuerfuss.vermoegen);
  $("kanton-einkommen-out").textContent = `${state.kantonssteuerfuss.einkommen} %`;
  $("kanton-vermoegen-out").textContent = `${state.kantonssteuerfuss.vermoegen} %`;
  renderGemeinde();
}

function basisGemeinde() {
  return state.gemeinden.find((gemeinde) => gemeinde.bfs_id === Number($("gemeinde").value));
}

function aktuellerGemeindefuss() {
  const gemeinde = basisGemeinde();
  if (!gemeinde) return null;
  const gemeldet = state.gemeldeteGemeinden[gemeinde.bfs_id];
  return {
    gemeinde,
    einkommen: gemeldet ? gemeldet.einkommen : gemeinde.einkommen,
    vermoegen: gemeldet ? gemeldet.vermoegen : gemeinde.vermoegen,
  };
}

function renderGemeinde() {
  const select = $("gemeinde");
  if (!select.options.length) {
    select.innerHTML = state.gemeinden
      .map((gemeinde) => `<option value="${gemeinde.bfs_id}">${esc(gemeinde.name)}</option>`)
      .join("");
  }
  const fuss = aktuellerGemeindefuss();
  if (!fuss) return;
  state.aktiveGemeinde = fuss.gemeinde.bfs_id;
  $("gemeinde-anteil").textContent = fuss.gemeinde.anteil_anzeige;
  $("gemeinde-einkommen").disabled = false;
  $("gemeinde-vermoegen").disabled = false;
  $("gemeinde-einkommen").value = String(fuss.einkommen);
  $("gemeinde-vermoegen").value = String(fuss.vermoegen);
  $("gemeinde-einkommen-out").textContent = `${fuss.einkommen} %`;
  $("gemeinde-vermoegen-out").textContent = `${fuss.vermoegen} %`;
}

function setzeGemeindefuss(feld) {
  const gemeinde = basisGemeinde();
  if (!gemeinde) return;
  const einkommen = Number($("gemeinde-einkommen").value);
  const vermoegen = Number($("gemeinde-vermoegen").value);
  state.gemeldeteGemeinden[gemeinde.bfs_id] = { bfs_id: gemeinde.bfs_id, einkommen, vermoegen };
  $("gemeinde-einkommen-out").textContent = `${einkommen} %`;
  $("gemeinde-vermoegen-out").textContent = `${vermoegen} %`;
  planen(300);
}

function payload() {
  return {
    tarife: state.tarife,
    kantonssteuerfuss: state.kantonssteuerfuss,
    gemeindesteuerfuesse: Object.values(state.gemeldeteGemeinden),
  };
}

function planen(verzoegerung) {
  clearTimeout(timer);
  timer = setTimeout(rechne, verzoegerung);
}

function statusMeta() {
  return `${metaText}, Server-Messung n/a`;
}

async function rechne() {
  const status = $("rechenstatus");
  const meine = ++anfrageNr;
  status.dataset.status = "rechnet";
  status.textContent = "Berechnung läuft …";
  try {
    // Worker-Protokoll aus #11.4: gleiche Engine, kein Netzwerk.
    const bericht = await hole("bericht", payload());
    if (meine !== anfrageNr) return;
    rendere(bericht);
    laufNr += 1;
    status.dataset.status = "fertig";
    status.dataset.lauf = String(laufNr);
    status.dataset.serverMs = "";
    status.dataset.gesamtMs = "";
    status.textContent = statusMeta();
  } catch (fehler) {
    if (meine !== anfrageNr) return;
    status.dataset.status = "fehler";
    status.textContent = `Fehler: ${fehler}`;
  }
}

function rendereStand(stand) {
  state.stand = stand;
  $("kicker").textContent = `Kanton ${stand.kanton} · Referenzjahr ${stand.referenzjahr}`;
  $("stand").textContent = `Kanton ${stand.kanton}, Referenzjahr ${stand.referenzjahr}, Seed ${stand.seed}, ${stand.haushalte.toLocaleString("de-CH")} Haushalte (Modell) auf ${stand.hochrechnung_personen.toLocaleString("de-CH")} Personen hochgerechnet. Datenstand-Hash ${stand.datenstand_hash.slice(0, 16)}…, Kalibrierung: ${stand.kalibrierungsstand}.`;
  $("anker-hinweis").textContent = `${stand.anker.belegt} belegte Anker, ${stand.anker.ausserhalb} ausserhalb der Toleranz, ${stand.anker.luecken} Lücken, ${stand.anker.kommend} kommend; Toleranz ${stand.anker.toleranz_anzeige}.`;
}

function rendereEinnahmen(bericht) {
  const bloecke = bericht.einnahmen.bloecke;
  $("einnahmen-bloecke").innerHTML = bloecke
    .map(
      (block) => `
    <h3>${esc(block.titel)}</h3>
    <div class="tabelle-scroll"><table>
      <thead><tr><th>Ebene</th><th>Abgabeart</th><th>Baseline CHF</th><th>Szenario CHF</th><th>Δ CHF</th><th>Δ %</th></tr></thead>
      <tbody>
        ${block.zeilen
          .map(
            (zeile) => `<tr>
              <td>${esc(zeile.ebene)}</td><td>${esc(zeile.bezeichnung)}</td>
              <td class="zahl">${esc(zeile.baseline.anzeige)}</td>
              <td class="zahl">${esc(zeile.szenario.anzeige)}</td>
              <td class="zahl ${klasse(zeile.delta.wert)}">${esc(zeile.delta.anzeige)}</td>
              <td class="zahl ${klasse(zeile.delta.wert)}">${esc(zeile.delta_prozent.anzeige)}</td>
            </tr>`,
          )
          .join("")}
        <tr class="zwischen"><td colspan="2">Summe Block</td>
          <td class="zahl">${esc(block.summe.baseline.anzeige)}</td>
          <td class="zahl">${esc(block.summe.szenario.anzeige)}</td>
          <td class="zahl ${klasse(block.summe.delta.wert)}">${esc(block.summe.delta.anzeige)}</td>
          <td class="zahl ${klasse(block.summe.delta.wert)}">${esc(block.summe.delta_prozent.anzeige)}</td>
        </tr>
      </tbody>
    </table></div>
    <p class="rundung">${block.rundung.map((r) => esc(r.anzeige)).join("<br>")}</p>`,
    )
    .join("");

  const summe = bericht.einnahmen.summe_pro_person;
  $("summe-pro-person-wert").textContent = `CHF ${summe.anzeige}`;
  $("summe-pro-person-je").textContent = `CHF ${summe.je_person_anzeige} je Person; Bezugsbasis: NP-Mikrosimulation plus Beitragsaufkommen inkl. MWST, ohne JP-Block und ohne Bundesaggregate.`;

  const total = bericht.einnahmen.total;
  const zeilen = bloecke
    .map(
      (block) => `<tr><td>${esc(block.kurz)}</td><td class="zahl">${esc(block.summe.baseline.anzeige)}</td>
        <td class="zahl">${esc(block.summe.szenario.anzeige)}</td>
        <td class="zahl ${klasse(block.summe.delta.wert)}">${esc(block.summe.delta.anzeige)}</td>
        <td class="zahl ${klasse(block.summe.delta.wert)}">${esc(block.summe.delta_prozent.anzeige)}</td></tr>`,
    )
    .join("");
  $("einnahmen-total").innerHTML = `
    <tr><th>Block</th><th>Baseline CHF</th><th>Szenario CHF</th><th>Δ CHF</th><th>Δ %</th></tr>
    ${zeilen}
    <tr class="total"><td>Total Aufkommen</td>
      <td class="zahl">${esc(total.baseline.anzeige)}</td>
      <td class="zahl">${esc(total.szenario.anzeige)}</td>
      <td class="zahl ${klasse(total.delta.wert)}">${esc(total.delta.anzeige)}</td>
      <td class="zahl ${klasse(total.delta.wert)}">${esc(total.delta_prozent.anzeige)}</td>
    </tr>`;
  $("einnahmen-rundung").innerHTML = bericht.einnahmen.rundung.map((r) => esc(r.anzeige)).join("<br>");
}

function rendereDezile(bericht) {
  $("dezile").innerHTML = bericht.dezilbelastung.zeilen
    .map(
      (z) => `<tr>
        <td>${z.dezil}</td><td class="zahl">${esc(z.haushalte_anzeige)}</td>
        <td class="zahl">${esc(z.personen_anzeige)}</td>
        <td class="zahl">${esc(z.brutto_pro_person.anzeige)}</td>
        <td class="zahl">${esc(z.belastung_pro_person_baseline.anzeige)}</td>
        <td class="zahl">${esc(z.belastung_pro_person_szenario.anzeige)}</td>
        <td class="zahl">${esc(z.satz_baseline.anzeige)}</td>
        <td class="zahl">${esc(z.satz_szenario.anzeige)}</td>
        <td class="zahl">${esc(z.grenz_satz_baseline.anzeige)}</td>
        <td class="zahl">${esc(z.grenz_satz_szenario.anzeige)}</td>
        <td class="zahl">${esc(z.direkt_satz_baseline.anzeige)}</td>
        <td class="zahl">${esc(z.direkt_satz_szenario.anzeige)}</td>
      </tr>`,
    )
    .join("");
}

function rendereAufkommen(bericht) {
  const aufkommen = bericht.aufkommen_dezile;
  $("aufkommen-hinweis").textContent = aufkommen.hinweis;
  $("aufkommen").innerHTML =
    aufkommen.zeilen
      .map(
        (z) => `<tr>
          <td>${z.dezil}</td><td class="zahl">${esc(z.aufkommen_mrd)}</td>
          <td class="zahl">${esc(z.anteil_anzeige)}</td>
          <td><div class="balken-spur"><div class="balken" style="width:${z.balken_breite}%"></div></div></td>
        </tr>`,
      )
      .join("") +
    `<tr class="total"><td>Total</td><td class="zahl">${esc(aufkommen.total.aufkommen_mrd)}</td>
      <td class="zahl">${esc(aufkommen.total.anteil_anzeige)}</td><td></td></tr>`;
  $("aufkommen-rundung").textContent = aufkommen.rundungshinweis;
}

function gruppenTabelle(gruppen, ersteSpalte) {
  return `<div class="tabelle-scroll"><table>
    <thead><tr><th>${esc(ersteSpalte)}</th><th>Haushalte</th><th>Ø Δ CHF</th><th>Δ % des verfügbaren Baseline-Einkommens</th><th>Gewinner</th><th>Verlierer</th><th>Neutral</th></tr></thead>
    <tbody>${gruppen
      .map(
        (g) => `<tr>
          <td>${esc(g.bezeichnung)}</td><td class="zahl">${esc(g.anzahl_anzeige)}</td>
          <td class="zahl ${klasse(g.delta_mittel.wert)}">${esc(g.delta_mittel_vorzeichen)}</td>
          <td class="zahl ${klasse(g.delta_prozent.wert ?? 0)}">${esc(g.delta_prozent.anzeige)}</td>
          <td class="zahl">${esc(g.gewinner_anzeige)}</td>
          <td class="zahl">${esc(g.verlierer_anzeige)}</td>
          <td class="zahl">${esc(g.neutral_anzeige)}</td>
        </tr>`,
      )
      .join("")}</tbody></table></div>`;
}

function rendereGewinn(bericht) {
  const werte = bericht.gewinn_verlierer;
  if (!werte) {
    $("gewinn-hinweis").textContent =
      "Kein Szenario: Die Gewinner-/Verliereranalyse erscheint, sobald eine Tarifstufe oder ein Steuerfuss von der Baseline abweicht.";
    $("gewinn-inhalt").innerHTML = "";
    return;
  }
  $("gewinn-hinweis").textContent = `${werte.hinweis} Gewinn oder Verlust ab CHF ${werte.schwelle.anzeige} je Haushalt; kleinere Änderungen sind neutral.`;
  const gesamt = werte.gesamt;
  $("gewinn-inhalt").innerHTML = `
    <p><strong>Gesamt:</strong> ${esc(gesamt.anzahl_anzeige)} Haushalte (Modellstichprobe),
      Ø Δ CHF ${esc(gesamt.delta_mittel_vorzeichen)}, Δ ${esc(gesamt.delta_prozent.anzeige)}
      des verfügbaren Baseline-Einkommens; ${esc(gesamt.gewinner_anzeige)} Gewinner,
      ${esc(gesamt.verlierer_anzeige)} Verlierer, ${esc(gesamt.neutral_anzeige)} neutral.</p>
    <h3>Je Dezil</h3>${gruppenTabelle(werte.nach_dezil, "Dezil")}
    <h3>Je Haushaltstyp</h3>${gruppenTabelle(werte.nach_typ, "Haushaltstyp")}`;
}

function rendereAnker(bericht) {
  $("anker").innerHTML = bericht.anker.zeilen
    .map((a) => {
      const quelle = a.quelle.length > 64 ? `${a.quelle.slice(0, 64)}…` : a.quelle;
      return `<tr class="${a.ausserhalb ? "ausserhalb" : ""}">
        <td>${esc(a.id)}</td><td>${esc(a.kategorie)}</td><td>${esc(a.ebene_abgabeart)}</td>
        <td class="zahl">${esc(a.modell.anzeige)}</td><td class="zahl">${esc(a.anker.anzeige)}</td>
        <td class="zahl ${a.ausserhalb ? "neg" : ""}">${esc(a.abweichung.anzeige)}</td>
        <td>${esc(a.status)}</td>
        <td class="quelle" title="${esc(a.quelle)}">${esc(quelle)} (${a.jahr}${
          a.proxy_jahr ? `, Proxy ${a.proxy_jahr}` : ""
        })</td>
      </tr>`;
    })
    .join("");
  const zusammenfassung = bericht.anker.zusammenfassung;
  $("anker-hinweis").textContent = `${zusammenfassung.belegt} belegte Anker, ${zusammenfassung.ausserhalb} ausserhalb der Toleranz (NFR-012), ${zusammenfassung.luecken} Lücken, ${zusammenfassung.kommend} kommend. ${bericht.anker.hinweis}`;
}

function rendereHinweise(bericht) {
  const aenderungen = bericht.aenderungen;
  if (aenderungen.zeilen.length) {
    $("aenderungen").innerHTML = `<div class="tabelle-scroll"><table>
      <thead><tr><th>Bereich</th><th>Schlüssel</th><th>Baseline</th><th>Szenario</th></tr></thead>
      <tbody>${aenderungen.zeilen
        .map(
          (a) => `<tr><td>${esc(a.bereich)}</td><td>${esc(a.schluessel)}</td>
            <td>${esc(a.basis)}</td><td>${esc(a.szenario)}</td></tr>`,
        )
        .join("")}</tbody></table></div>`;
  } else {
    $("aenderungen").textContent = aenderungen.beschreibung || "Baseline — keine Änderung (Referenzfall).";
  }
  $("bezugsbasis-hinweis").textContent = bericht.bezugsbasis.hinweis;
  $("bezugsbasis").innerHTML = bericht.bezugsbasis.zeilen
    .map((z) => `<tr><td>${esc(z.name)}</td><td>${esc(z.definition)}</td></tr>`)
    .join("");
  $("inzidenz").innerHTML = bericht.inzidenz.hinweise
    .map((h) => `<li><strong>${esc(h.name)}:</strong> ${esc(h.text)}</li>`)
    .join("");
  $("rundung").innerHTML = bericht.rundung.hinweise.map((h) => `<li>${esc(h)}</li>`).join("");
  $("markierungen").innerHTML = bericht.markierungen.length
    ? `<h3>Markierungen</h3><ul>${bericht.markierungen.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>`
    : "";
  $("einschraenkung").textContent = bericht.einschraenkung;
}

function rendere(bericht) {
  rendereEinnahmen(bericht);
  rendereDezile(bericht);
  rendereAufkommen(bericht);
  rendereGewinn(bericht);
  rendereAnker(bericht);
  rendereHinweise(bericht);
}

function setzeSzenarioAufBaseline() {
  state.tarife = structuredClone(state.basisTarife);
  state.kantonssteuerfuss = { ...state.basisKanton };
  state.gemeldeteGemeinden = {};
  state.aktiv = 0;
  $("tarifart").value = state.tarife[state.aktiv].tarifart;
  renderTarifart();
  renderSteuerfuesse();
}

async function hole(art, ...argumente) {
  if (art === "daten") return fork.daten();
  if (art === "bericht") return fork.bericht(argumente[0] ?? null);
  throw new Error(`Unbekannte Quelle: ${art}`);
}

function istSchwachesGeraet() {
  // Massgeblich ist der Primärzeiger, nicht Touch allein: Ein Touchscreen-Laptop
  // mit Maus (pointer: fine) bootet; Handy/Tablet ohne feinen Zeiger sowie schmale
  // Viewports bleiben gesperrt.
  if (typeof matchMedia !== "function") return false;
  return matchMedia("(pointer: coarse)").matches || matchMedia("(max-width: 900px)").matches;
}

function zeigeFortschritt({ phase, prozent }) {
  const leiste = $("ladebalken");
  if (!leiste) return;
  const text = FORTSCHRITT_TEXT[phase] ?? "Wird geladen…";
  const wert =
    typeof prozent === "number" && Number.isFinite(prozent)
      ? Math.round(Math.max(0, Math.min(100, prozent)))
      : null;
  $("ladebalken-text").textContent = wert === null ? text : `${text} ${wert} %`;
  const spur = $("ladebalken-spur");
  if (wert === null) {
    spur.removeAttribute("aria-valuenow");
    spur.classList.add("unbestimmt");
    $("ladebalken-fuellung").style.width = "";
  } else {
    spur.setAttribute("aria-valuenow", String(wert));
    spur.classList.remove("unbestimmt");
    $("ladebalken-fuellung").style.width = `${wert} %`;
  }
}

function versteckeLadebalken() {
  const leiste = $("ladebalken");
  if (leiste) leiste.hidden = true;
}

function zeigeLadebalkenFehler(fehler) {
  const leiste = $("ladebalken");
  if (!leiste) return;
  leiste.hidden = false;
  leiste.dataset.status = "fehler";
  $("ladebalken-text").textContent = `Laden fehlgeschlagen: ${fehler}`;
  $("ladebalken-spur").classList.add("fehler");
}

function anzahlWorker() {
  // RAM-Rückfall aus #11.4/#11.5: unter 8 GB drei Worker statt vier.
  const ram = Number(navigator.deviceMemory);
  return Number.isFinite(ram) && ram > 0 && ram < 8 ? 3 : 4;
}

function zeigeGeraeteHinweis() {
  const status = $("rechenstatus");
  status.hidden = true;
  status.dataset.status = "geraet";
  versteckeLadebalken();
  const hinweis = $("geraete-hinweis");
  hinweis.hidden = false;
  hinweis.dataset.grund = "geraet";
}

function standAusBericht(bericht) {
  const kopf = bericht.kopf;
  const anker = bericht.anker.zusammenfassung;
  return {
    kanton: kopf.kanton,
    referenzjahr: kopf.referenzjahr,
    seed: kopf.seed,
    haushalte: kopf.hochrechnung.haushalte,
    hochrechnung_personen: kopf.hochrechnung.hochrechnung_personen,
    datenstand_hash: kopf.datenstand_hash,
    kalibrierungsstand: kopf.kalibrierungsstand,
    anker: {
      belegt: anker.belegt,
      ausserhalb: anker.ausserhalb,
      luecken: anker.luecken,
      kommend: anker.kommend,
      toleranz_anzeige: bericht.anker.toleranz_anzeige,
    },
  };
}

async function init() {
  if (istSchwachesGeraet()) {
    zeigeGeraeteHinweis();
    return;
  }
  fork = new PyodideFork({ anzahl: anzahlWorker(), onFortschritt: zeigeFortschritt });
  const daten = await hole("daten");
  metaText = fork.manifest?.meta ?? "Live im Browser";

  state.tarife = structuredClone(daten.tarife);
  state.basisTarife = structuredClone(daten.tarife);
  state.kantonssteuerfuss = { ...daten.kantonssteuerfuss };
  state.basisKanton = { ...daten.kantonssteuerfuss };
  state.gemeinden = daten.gemeinden;
  $("tarifart").value = state.tarife[state.aktiv].tarifart;
  renderTarifart();
  renderSteuerfuesse();

  const basis = await hole("bericht", null);
  rendereStand(standAusBericht(basis));
  rendere(basis);
  laufNr = 0;
  const status = $("rechenstatus");
  status.dataset.status = "fertig";
  status.dataset.lauf = "0";
  status.dataset.serverMs = "";
  status.dataset.gesamtMs = "";
  status.textContent = statusMeta();
  versteckeLadebalken();

  $("tarifart").addEventListener("change", renderTarifart);
  $("reset").addEventListener("click", () => {
    setzeSzenarioAufBaseline();
    planen(0);
  });
  $("tarifstufen").addEventListener("input", (ev) => {
    const feld = ev.target.closest("[data-stufe]");
    if (!feld) return;
    setzeStufe(Number(feld.dataset.stufe), feld.dataset.feld, Number(feld.value));
  });
  $("kanton-einkommen").addEventListener("input", () => {
    state.kantonssteuerfuss.einkommen = Number($("kanton-einkommen").value);
    $("kanton-einkommen-out").textContent = `${state.kantonssteuerfuss.einkommen} %`;
    planen(300);
  });
  $("kanton-vermoegen").addEventListener("input", () => {
    state.kantonssteuerfuss.vermoegen = Number($("kanton-vermoegen").value);
    $("kanton-vermoegen-out").textContent = `${state.kantonssteuerfuss.vermoegen} %`;
    planen(300);
  });
  $("gemeinde").addEventListener("change", renderGemeinde);
  $("gemeinde-einkommen").addEventListener("input", () => setzeGemeindefuss("einkommen"));
  $("gemeinde-vermoegen").addEventListener("input", () => setzeGemeindefuss("vermoegen"));

  const svg = $("tarifgraph");
  svg.addEventListener("pointerdown", beginneZug);
  svg.addEventListener("pointermove", bewegeZug);
  svg.addEventListener("pointerup", endeZug);
  svg.addEventListener("pointercancel", endeZug);
  window.addEventListener("pointerup", endeZug);
}

init().catch((fehler) => {
  // Worker-Boot-Fehler (RAM, WASM) heissen «Gerät zu langsam», nicht Rechenfehler.
  zeigeGeraeteHinweis();
  zeigeLadebalkenFehler(fehler);
  console.error(fehler);
});
