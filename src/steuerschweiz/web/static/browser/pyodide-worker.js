/*
 * Pyodide-Worker des Pages-Fork (Ticket #11.4).
 *
 * Protokoll (Naht für #11.5):
 *   main -> worker  {typ: "init", segment, kanton, jahr, typ_anzahl, schwelle}
 *                   segment.arrays = TypedArrays; main übergibt deren Buffer als
 *                   transferable und benutzt sie danach nicht mehr.
 *   main -> worker  {typ: "rechne", kennung, szenario}   (keine Arrays)
 *   worker -> main  {typ: "teil", kennung, teil}          (nur Rohsummen)
 *
 * Versionen stehen ausschliesslich in manifest.json; dieser Worker liest die
 * Datei selbst. Kein SharedArrayBuffer, kein COOP/COEP: das dokumentierte
 * Web-Worker-Muster von Pyodide, ein Segment je Worker.
 */
"use strict";

let pyodide = null;
let arbeiter = null;
let manifest = null;
let baueArbeiter = null;

self.onmessage = (event) => {
  handle(event.data).catch((fehler) => {
    self.postMessage({
      typ: "fehler",
      kennung: event.data && event.data.kennung,
      nachricht: String((fehler && fehler.stack) || fehler),
    });
  });
};

async function ladeManifest() {
  if (manifest) return manifest;
  const antwort = await fetch(new URL("./manifest.json", self.location.href));
  if (!antwort.ok) throw new Error(`Manifest: HTTP ${antwort.status}`);
  manifest = await antwort.json();
  return manifest;
}

async function handle(nachricht) {
  if (nachricht.typ === "init") {
    await starte(nachricht);
    return;
  }
  if (nachricht.typ === "rechne") {
    if (!arbeiter) throw new Error("Worker ist nicht initialisiert");
    const teilJson = arbeiter.rechne_json(JSON.stringify(nachricht.szenario ?? null));
    self.postMessage({ typ: "teil", kennung: nachricht.kennung, teilJson });
    return;
  }
  throw new Error(`Unbekannter Nachrichtentyp: ${nachricht.typ}`);
}

async function starte(nachricht) {
  const konfiguration = await ladeManifest();
  // Pyodide 314 liefert nur noch den ES-Modul-Einstieg; der Worker läuft
  // deshalb als Modul-Worker (loader: type: "module").
  const modul = await import(new URL("pyodide.mjs", konfiguration.pyodide_url).href);
  pyodide = await modul.loadPyodide({ indexURL: konfiguration.pyodide_url });
  await pyodide.loadPackage(["numpy", "pydantic", "pyyaml"]);
  await pyodide.loadPackage(new URL(konfiguration.paket, self.location.href).href);

  await legeDatenAb(konfiguration);
  pyodide.runPython(
    "from steuerschweiz.browser.arbeiter import baue_arbeiter_js",
  );
  baueArbeiter = pyodide.globals.get("baue_arbeiter_js");
  arbeiter = baueArbeiter(
    pyodide.toPy(nachricht.segment),
    nachricht.kanton,
    nachricht.jahr,
    nachricht.typ_anzahl,
    nachricht.schwelle,
    "/data",
  );
  self.postMessage({ typ: "bereit", kennung: nachricht.kennung });
}

async function legeDatenAb(konfiguration) {
  const antwort = await fetch(new URL(konfiguration.daten_zip, self.location.href));
  if (!antwort.ok) throw new Error(`Daten-Zip: HTTP ${antwort.status}`);
  const bytes = new Uint8Array(await antwort.arrayBuffer());
  pyodide.FS.writeFile("/tmp/data.zip", bytes);
  pyodide.runPython(
    "import zipfile; zipfile.ZipFile('/tmp/data.zip').extractall('/data')",
  );
}
