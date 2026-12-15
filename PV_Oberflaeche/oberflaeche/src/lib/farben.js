// Farbschemas (W8). Jede Energieart hat überall dieselbe Farbe, auch in eigenen Widgets.
// "himmel" ist die Farbe oben am Himmel, "hintergrund" die unten am Horizont.
export const SCHEMAS = {
  himmel:   { name: "Himmel",   himmel: "#8EC5F2", hintergrund: "#F4F1EC", kachel: "#FFFFFF", pv: "#F29A0E", einspeisung: "#1FA971", netzbezug: "#E5484D", batterie: "#3B82F6", haus: "#5B6675", rand: "#DDE5EE", text: "#14213D", text2: "#5B6B82" },
  nacht:    { name: "Nacht",    himmel: "#1D2C52", hintergrund: "#090D18", kachel: "#141A2B", pv: "#FFB547", einspeisung: "#3DD68C", netzbezug: "#F26D6D", batterie: "#5AA9F5", haus: "#A3AEC2", rand: "#263049", text: "#E8ECF4", text2: "#8E9AB3" },
  kontrast: { name: "Kontrast", himmel: "#000000", hintergrund: "#000000", kachel: "#121212", pv: "#F0E442", einspeisung: "#56B4E9", netzbezug: "#D55E00", batterie: "#CC79A7", haus: "#BBBBBB", rand: "#3A3A3A", text: "#FFFFFF", text2: "#BBBBBB" },
};
export const EINSTELLBAR = { himmel: "Himmel", hintergrund: "Horizont", kachel: "Kachel", pv: "PV / Sonne", einspeisung: "Einspeisung", netzbezug: "Netzbezug", batterie: "Batterie", haus: "Haus" };
const ALTE_NAMEN = { tag: "himmel" };   // frühere Schemas

let aktuell = { ...SCHEMAS.himmel };

const helligkeit = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

/** Setzt die CSS-Variablen im Dashboard und schickt die Farben an alle Widgets. */
export function farbenAnwenden(farben) {
  aktuell = farben;
  for (const [name, wert] of Object.entries(farben)) {
    if (name !== "name") document.documentElement.style.setProperty(`--${name}`, wert);
  }
  document.documentElement.style.colorScheme = helligkeit(farben.hintergrund) > 0.5 ? "light" : "dark";
  document.querySelectorAll("iframe").forEach((f) => f.contentWindow?.postMessage({ typ: "pv-theme", farben }, "*"));
}

export function farbenAus(einstellungen) {
  const basis = SCHEMAS[ALTE_NAMEN[einstellungen.farbschema] ?? einstellungen.farbschema] || SCHEMAS.himmel;
  let eigene = {};
  try { eigene = JSON.parse(einstellungen.farben || "{}"); } catch { /* leer lassen */ }
  return { ...basis, ...eigene };
}

// Ein Widget meldet sich, sobald es geladen ist, und bekommt die aktuellen Farben
window.addEventListener("message", (e) => {
  if (e.data?.typ === "pv-bereit") e.source?.postMessage({ typ: "pv-theme", farben: aktuell }, "*");
});
