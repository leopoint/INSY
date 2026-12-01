// Farbschemas (W8). Jede Energieart hat überall dieselbe Farbe, auch in eigenen Widgets.
export const SCHEMAS = {
  nacht:    { name: "Nacht",    hintergrund: "#0F1115", kachel: "#181B21", pv: "#F5B83D", einspeisung: "#3DD68C", netzbezug: "#F26D6D", batterie: "#5AA9F5", haus: "#9AA3B2", rand: "#262A33", text: "#E8EAED", text2: "#9AA3B2" },
  tag:      { name: "Tag",      hintergrund: "#F3F4F6", kachel: "#FFFFFF", pv: "#D98C00", einspeisung: "#1E9E5A", netzbezug: "#D64545", batterie: "#2F7FD8", haus: "#6B7280", rand: "#E2E5EA", text: "#15181D", text2: "#5F6673" },
  kontrast: { name: "Kontrast", hintergrund: "#000000", kachel: "#121212", pv: "#F0E442", einspeisung: "#56B4E9", netzbezug: "#D55E00", batterie: "#CC79A7", haus: "#BBBBBB", rand: "#333333", text: "#FFFFFF", text2: "#BBBBBB" },
};
export const EINSTELLBAR = { hintergrund: "Hintergrund", kachel: "Kachel", pv: "PV / Sonne", einspeisung: "Einspeisung", netzbezug: "Netzbezug", batterie: "Batterie", haus: "Haus" };

let aktuell = { ...SCHEMAS.nacht };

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
  const basis = SCHEMAS[einstellungen.farbschema] || SCHEMAS.nacht;
  let eigene = {};
  try { eigene = JSON.parse(einstellungen.farben || "{}"); } catch { /* leer lassen */ }
  return { ...basis, ...eigene };
}

// Ein Widget meldet sich, sobald es geladen ist, und bekommt die aktuellen Farben
window.addEventListener("message", (e) => {
  if (e.data?.typ === "pv-bereit") e.source?.postMessage({ typ: "pv-theme", farben: aktuell }, "*");
});
