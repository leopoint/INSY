/* app.js – das Dashboard: Raster mit Widgets, Startfenster, Farben, Live-Anzeige oben.
 * Alles, was gespeichert wird, geht über /api/v1 (dashboard, einstellungen).
 */

// Fertige Farbschemas (W8). Die ersten sieben Farben kann man im Startfenster einzeln ändern.
const SCHEMAS = {
  nacht:    { name: "Nacht",    hintergrund: "#0F1115", kachel: "#181B21", pv: "#F5B83D", einspeisung: "#3DD68C", netzbezug: "#F26D6D", batterie: "#5AA9F5", haus: "#9AA3B2", rand: "#262A33", text: "#E8EAED", text2: "#9AA3B2" },
  tag:      { name: "Tag",      hintergrund: "#F3F4F6", kachel: "#FFFFFF", pv: "#D98C00", einspeisung: "#1E9E5A", netzbezug: "#D64545", batterie: "#2F7FD8", haus: "#6B7280", rand: "#E2E5EA", text: "#15181D", text2: "#5F6673" },
  kontrast: { name: "Kontrast", hintergrund: "#000000", kachel: "#121212", pv: "#F0E442", einspeisung: "#56B4E9", netzbezug: "#D55E00", batterie: "#CC79A7", haus: "#BBBBBB", rand: "#333333", text: "#FFFFFF", text2: "#BBBBBB" },
};
const EINSTELLBAR = { hintergrund: "Hintergrund", kachel: "Kachel", pv: "PV / Sonne", einspeisung: "Einspeisung", netzbezug: "Netzbezug", batterie: "Batterie", haus: "Haus" };

const api = async (pfad, daten) => {
  const antwort = await fetch(`/api/v1${pfad}`, daten === undefined ? {} : {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten),
  });
  if (!antwort.ok) throw new Error(`${pfad}: ${antwort.status}`);
  return antwort.json();
};

let alleWidgets = [];          // aus /widgets
let einstellungen = {};        // aus /einstellungen
let farben = { ...SCHEMAS.nacht };
const raster = GridStack.init({
  column: 12, cellHeight: 92, margin: 6, handle: ".kachel-kopf", animate: true, float: false,
  columnOpts: { breakpoints: [{ w: 760, c: 1, layout: "list" }] },
}, "#raster");

// ------------------------------------------------------------------ Farben

function farbenAnwenden(neu) {
  farben = neu;
  for (const [name, wert] of Object.entries(farben)) {
    if (name !== "name") document.documentElement.style.setProperty(`--${name}`, wert);
  }
  document.documentElement.style.colorScheme = helligkeit(farben.hintergrund) > 0.5 ? "light" : "dark";
  document.querySelectorAll("iframe").forEach((f) => f.contentWindow?.postMessage({ typ: "pv-theme", farben }, "*"));
}
const helligkeit = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
// Ein Widget meldet sich, sobald es geladen ist, und bekommt die aktuellen Farben
window.addEventListener("message", (e) => {
  if (e.data?.typ === "pv-bereit") e.source.postMessage({ typ: "pv-theme", farben }, "*");
});

function farbenAusEinstellungen() {
  const basis = SCHEMAS[einstellungen.farbschema] || SCHEMAS.nacht;
  let eigene = {};
  try { eigene = JSON.parse(einstellungen.farben || "{}"); } catch { /* leer lassen */ }
  return { ...basis, ...eigene };
}

// ------------------------------------------------------------------ Raster mit Kacheln

function kachelBauen(widgetId, x, y, w, h) {
  const meta = alleWidgets.find((m) => m.id === widgetId);
  if (!meta) return;
  const element = document.createElement("div");
  element.className = "grid-stack-item";
  element.dataset.widget = widgetId;
  const inhalt = document.createElement("div");
  inhalt.className = "grid-stack-item-content";
  const kopf = document.createElement("div");
  kopf.className = "kachel-kopf";
  kopf.innerHTML = `<span></span><button title="Ausblenden" aria-label="Widget ausblenden">×</button>`;
  kopf.querySelector("span").textContent = meta.name;
  kopf.querySelector("button").onclick = () => raster.removeWidget(element);
  const rahmen = document.createElement("iframe");
  // Abgeschottet: ein Widget kann das Dashboard weder lesen noch zum Absturz bringen (W6)
  rahmen.setAttribute("sandbox", "allow-scripts allow-downloads allow-popups allow-popups-to-escape-sandbox");
  rahmen.src = `/widgets/${widgetId}/index.html`;
  rahmen.title = meta.name;
  inhalt.append(kopf, rahmen);
  element.append(inhalt);
  // Auf dem Handy (1 Spalte) einfach untereinander, in der Reihenfolge der gespeicherten Plätze
  const schmal = raster.getColumn() < 12;
  raster.addWidget(element, schmal ? { w: 1, h: h || meta.hoehe, autoPosition: true }
                                   : { x, y, w: w || meta.breite, h: h || meta.hoehe, autoPosition: x == null });
}

// Neues Widget: beim ersten Start auf seinen Standardplatz aus widget.json, sonst in die erste Lücke
function kachelHinzufuegen(widgetId, ersterStart) {
  const meta = alleWidgets.find((m) => m.id === widgetId);
  if (ersterStart && meta?.x != null) kachelBauen(widgetId, meta.x, meta.y);
  else kachelBauen(widgetId);
}

let speichernTimer;
function anordnungSpeichern() {
  clearTimeout(speichernTimer);
  speichernTimer = setTimeout(async () => {
    const plaetze = raster.getGridItems().map((el) => ({
      widget_id: el.dataset.widget, x: el.gridstackNode.x, y: el.gridstackNode.y,
      breite: el.gridstackNode.w, hoehe: el.gridstackNode.h, sichtbar: true,
    }));
    document.getElementById("leer").hidden = plaetze.length > 0;
    if (raster.getColumn() === 12) await api("/dashboard", plaetze);   // Handy-Ansicht nicht speichern
  }, 400);
}
raster.on("change added removed", anordnungSpeichern);

// ------------------------------------------------------------------ Startfenster (W0, W8)

const dialog = document.getElementById("startfenster");
let entwurfSchema = "nacht", entwurfFarben = {};

function startfensterOeffnen(ersterStart) {
  document.getElementById("start-titel").textContent = ersterStart ? "Willkommen" : "Dashboard anpassen";
  document.getElementById("start-ok").textContent = ersterStart ? "Dashboard starten" : "Übernehmen";
  document.getElementById("start-abbrechen").hidden = ersterStart;

  // 1. Widgets als Karten mit Live-Vorschau
  const aktiv = new Set(raster.getGridItems().map((el) => el.dataset.widget));
  const karten = document.getElementById("widget-karten");
  karten.innerHTML = "";
  for (const w of alleWidgets) {
    const karte = document.createElement("label");
    karte.className = "karte";
    karte.innerHTML = `<input type="checkbox"><div class="vorschau"><iframe sandbox="allow-scripts" tabindex="-1"></iframe></div><div class="text"><b></b><small></small></div>`;
    const haken = karte.querySelector("input");
    haken.value = w.id;
    haken.checked = ersterStart ? w.mitgeliefert : aktiv.has(w.id);
    karte.querySelector("iframe").src = `/widgets/${w.id}/index.html`;
    karte.querySelector("b").textContent = w.name;
    karte.querySelector("small").textContent = w.beschreibung;
    karten.append(karte);
  }

  // 2. Farben
  entwurfSchema = einstellungen.farbschema || "nacht";
  try { entwurfFarben = JSON.parse(einstellungen.farben || "{}"); } catch { entwurfFarben = {}; }
  farbenZeichnen();

  // 3. Preise
  document.getElementById("strompreis").value = einstellungen.strompreis_eur_kwh;
  document.getElementById("tarif").value = einstellungen.einspeisetarif_eur_kwh;
  dialog.showModal();
}

function farbenZeichnen() {
  const schemas = document.getElementById("schemas");
  schemas.innerHTML = "";
  for (const [id, s] of Object.entries(SCHEMAS)) {
    const knopf = document.createElement("button");
    knopf.type = "button";
    knopf.className = "schema" + (id === entwurfSchema && !Object.keys(entwurfFarben).length ? " an" : "");
    knopf.style.background = s.kachel;
    knopf.style.color = s.text;
    knopf.innerHTML = `<span class="muster">${["pv", "einspeisung", "netzbezug", "batterie"].map((f) => `<i style="background:${s[f]}"></i>`).join("")}</span>${s.name}`;
    knopf.onclick = () => { entwurfSchema = id; entwurfFarben = {}; farbenZeichnen(); };
    schemas.append(knopf);
  }
  const aktuell = { ...SCHEMAS[entwurfSchema], ...entwurfFarben };
  const wahl = document.getElementById("farbwahl");
  wahl.innerHTML = "";
  for (const [name, text] of Object.entries(EINSTELLBAR)) {
    const feld = document.createElement("label");
    feld.innerHTML = `<input type="color"><span></span>`;
    feld.querySelector("span").textContent = text;
    const eingabe = feld.querySelector("input");
    eingabe.value = aktuell[name];
    eingabe.oninput = () => {
      entwurfFarben[name] = eingabe.value;
      document.querySelectorAll(".schema").forEach((s) => s.classList.remove("an"));
      farbenAnwenden({ ...SCHEMAS[entwurfSchema], ...entwurfFarben });
    };
    wahl.append(feld);
  }
  farbenAnwenden(aktuell);   // Live-Vorschau
}

document.getElementById("start-abbrechen").onclick = () => {
  farbenAnwenden(farbenAusEinstellungen());
  dialog.close();
};

document.getElementById("start-form").onsubmit = async () => {
  const gewaehlt = [...document.querySelectorAll("#widget-karten input:checked")].map((h) => h.value);
  // Abgewählte entfernen, neue anhängen; bestehende behalten ihre Position
  raster.batchUpdate();
  for (const el of raster.getGridItems()) if (!gewaehlt.includes(el.dataset.widget)) raster.removeWidget(el);
  const vorhanden = new Set(raster.getGridItems().map((el) => el.dataset.widget));
  for (const id of gewaehlt) if (!vorhanden.has(id)) kachelHinzufuegen(id, einstellungen.einrichtung_fertig !== "1");
  raster.batchUpdate(false);

  einstellungen = await api("/einstellungen", {
    farbschema: entwurfSchema,
    farben: Object.keys(entwurfFarben).length ? JSON.stringify(entwurfFarben) : "",
    strompreis_eur_kwh: document.getElementById("strompreis").value || "0.30",
    einspeisetarif_eur_kwh: document.getElementById("tarif").value || "0.08",
    einrichtung_fertig: "1",
  });
  farbenAnwenden(farbenAusEinstellungen());
  anordnungSpeichern();
  document.getElementById("widget-karten").innerHTML = "";   // Vorschauen beenden
};
dialog.addEventListener("close", () => { document.getElementById("widget-karten").innerHTML = ""; });
document.getElementById("anpassen").onclick = () => startfensterOeffnen(false);

// ------------------------------------------------------------------ Kopfzeile: Anlage und Live-Status

async function kopfzeile() {
  try {
    const s = await api("/status");
    const live = document.getElementById("live");
    live.className = "live " + (s.erreichbar ? "ok" : "weg");
    document.getElementById("live-text").textContent = s.erreichbar
      ? `live · letzter Kontakt vor ${s.sekunden_seit_kontakt} s`
      : s.sekunden_seit_kontakt == null ? "noch keine Daten, läuft der Sammler?" : `keine Verbindung seit ${Math.round(s.sekunden_seit_kontakt / 60)} min`;
  } catch {
    document.getElementById("live").className = "live weg";
    document.getElementById("live-text").textContent = "Server nicht erreichbar";
  }
}

// ------------------------------------------------------------------ Start

(async function start() {
  [alleWidgets, einstellungen] = await Promise.all([api("/widgets"), api("/einstellungen")]);
  farbenAnwenden(farbenAusEinstellungen());

  const anlage = await api("/anlage");
  document.getElementById("anlage-name").textContent = anlage.name;
  document.getElementById("anlage-info").textContent =
    [anlage.modell, anlage.leistung_kwp ? `${String(anlage.leistung_kwp).replace(".", ",")} kWp` : ""].filter(Boolean).join(" · ");

  const plaetze = await api("/dashboard");
  raster.batchUpdate();
  for (const p of plaetze) kachelBauen(p.widget_id, p.x, p.y, p.breite, p.hoehe);
  raster.batchUpdate(false);
  document.getElementById("leer").hidden = plaetze.length > 0;

  kopfzeile();
  setInterval(kopfzeile, 5000);
  if (einstellungen.einrichtung_fertig !== "1") startfensterOeffnen(true);
})();
