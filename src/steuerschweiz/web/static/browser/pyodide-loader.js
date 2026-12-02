/*
 * Haupt-Thread-Loader des Pages-Fork (Ticket #11.4) — Naht für #11.5.
 *
 * Aufgaben: Pyodide + numpy/pydantic/pyyaml aus dem CDN laden, Wheel und
 * Datendateien in das Pyodide-Dateisystem legen, NPZ im Haupt-Thread
 * segmentieren, je Segment einen Worker starten und die ArrayBuffers genau
 * einmal übertragen. Folge-Anfragen enthalten nur Szenario-Parameter.
 * Der Merge läuft in Python (`Haupt.teile_zusammen`), nie in JS.
 */
"use strict";

const STANDARD_ANZAHL = 4;

export class PyodideFork {
  constructor({ basisUrl = new URL(".", import.meta.url), anzahl = STANDARD_ANZAHL } = {}) {
    this.basisUrl = basisUrl;
    this.anzahl = anzahl;
    this.kennung = 0;
    this.offen = new Map();
    this.worker = [];
    this.haupt = null;
    this.pyodide = null;
    this.manifest = null;
    this.gestartet = null;
  }

  async start() {
    if (this.gestartet) return this.gestartet;
    this.gestartet = this._start();
    return this.gestartet;
  }

  async _start() {
    this.manifest = await fetch(new URL("manifest.json", this.basisUrl)).then((a) => a.json());
    if (typeof globalThis.loadPyodide === "undefined") {
      await ladeSkript(this.manifest.pyodide_url + "pyodide.js");
    }
    this.pyodide = await loadPyodide({ indexURL: this.manifest.pyodide_url });
    await this.pyodide.loadPackage(["numpy", "pydantic", "pyyaml"]);
    await this.pyodide.loadPackage(new URL(this.manifest.paket, this.basisUrl).href);
    await this._legeDatenAb();

    this.pyodide.runPython(
      "from steuerschweiz.browser.arbeiter import lade_haupt_js, erstelle_web_szenario",
    );
    const ladeHaupt = this.pyodide.globals.get("lade_haupt_js");
    this.haupt = ladeHaupt("/data/" + this.manifest.bevoelkerung_npz, "/data", this.anzahl);

    await this._starteWorker();
  }

  async _legeDatenAb() {
    const antwort = await fetch(new URL(this.manifest.daten_zip, this.basisUrl));
    if (!antwort.ok) throw new Error(`Daten-Zip: HTTP ${antwort.status}`);
    const bytes = new Uint8Array(await antwort.arrayBuffer());
    this.pyodide.FS.writeFile("/tmp/data.zip", bytes);
    this.pyodide.runPython("import zipfile; zipfile.ZipFile('/tmp/data.zip').extractall('/data')");
  }

  async _starteWorker() {
    const parameter = this.haupt
      .arbeiter_parameter()
      .toJs({ dict_converter: Object.fromEntries });
    const nachrichten = this.haupt
      .transfer_nachrichten()
      .toJs({ dict_converter: Object.fromEntries });

    const bereit = nachrichten.map((nachricht, index) => {
      const worker = new Worker(new URL("pyodide-worker.js", this.basisUrl), {
        type: "module",
      });
      worker.onmessage = (event) => this._empfange(event.data);
      this.worker.push(worker);
      return new Promise((resolve, reject) => {
        this.offen.set(`init-${index}`, { resolve, reject });
        const arrays = {};
        for (const [name, deskriptor] of Object.entries(nachricht.arrays)) {
          const roh = deskriptor.daten;
          const bytes = roh instanceof Uint8Array ? roh : new Uint8Array(roh);
          arrays[name] = {
            dtype: deskriptor.dtype,
            shape: deskriptor.shape,
            daten: new Uint8Array(bytes),
          };
        }
        const segment = { typ: "segment", arrays };
        worker.postMessage(
          {
            typ: "init",
            kennung: `init-${index}`,
            kanton: parameter.kanton,
            jahr: parameter.jahr,
            typ_anzahl: parameter.typ_anzahl,
            schwelle: parameter.schwelle,
            segment,
          },
          Object.values(arrays).map((array) => array.daten.buffer),
        );
      });
    });
    await Promise.all(bereit);
  }

  _empfange(nachricht) {
    const eintrag = this.offen.get(nachricht.kennung);
    if (!eintrag) return;
    this.offen.delete(nachricht.kennung);
    if (nachricht.typ === "fehler") {
      eintrag.reject(new Error(nachricht.nachricht));
    } else {
      eintrag.resolve(nachricht);
    }
  }

  /**
   * Rechnet ein Szenario über alle Worker und merged in Python.
   * `aenderung` ist das Szenario-Dict wie im API-Body (nur drehbare Felder).
   * Rückgabe: kompakte Merge-Struktur (Ticket #11.4).
   */
  async rechne(aenderung) {
    const teile = await this._teile(aenderung);
    const json = this.haupt.teile_zusammen_json(
      JSON.stringify(teile),
      JSON.stringify(aenderung ?? null),
    );
    return JSON.parse(json);
  }

  /**
   * Vollständiger Bericht wie `als_json` (Ticket #11.5): dieselbe Struktur,
   * die der Render-Code der Oberfläche erwartet. `aenderung` = null liefert
   * die Baseline.
   */
  async bericht(aenderung) {
    const teile = await this._teile(aenderung);
    const json = this.haupt.bericht_json(
      JSON.stringify(teile),
      JSON.stringify(aenderung ?? null),
    );
    return JSON.parse(json);
  }

  /**
   * Startdaten des Forks: Tarife, Kantonssteuerfuss und Gemeinden mit Anteil.
   * Ersetzt `GET /api/szenario` und `GET /api/gemeinden`.
   */
  async daten() {
    await this.start();
    return JSON.parse(this.haupt.daten_json());
  }

  async _teile(aenderung) {
    await this.start();
    const kennung = `rechne-${++this.kennung}`;
    return Promise.all(
      this.worker.map((worker, index) => {
        const antwort = new Promise((resolve, reject) => {
          const anfrageKennung = `${kennung}-${index}`;
          this.offen.set(anfrageKennung, { resolve, reject });
          worker.postMessage({ typ: "rechne", kennung: anfrageKennung, szenario: aenderung });
        });
        return antwort.then((nachricht) => JSON.parse(nachricht.teilJson));
      }),
    );
  }
}

function ladeSkript(url) {
  return new Promise((resolve, reject) => {
    const skript = document.createElement("script");
    skript.src = url;
    skript.onload = () => resolve();
    skript.onerror = () => reject(new Error(`Skript konnte nicht geladen werden: ${url}`));
    document.head.appendChild(skript);
  });
}

export default PyodideFork;
