/* pv-widget.js – kleine Hilfsbibliothek für alle Widgets (mitgelieferte und eigene).
 *
 * Ein Widget ist eine HTML-Seite, die in einem abgeschotteten iframe läuft. Diese Datei
 * bringt ihm drei Dinge bei:
 *   1. PV.api('/live')            Daten über unsere REST-API holen (der einzige erlaubte Weg, W4)
 *   2. PV.alle(10, funktion)      eine Funktion sofort und dann alle 10 s ausführen
 *   3. PV.beiFarben(funktion)     reagieren, wenn der Nutzer die Farben ändert (W8)
 * Die Farben stehen als CSS-Variablen bereit: var(--pv), var(--einspeisung), var(--netzbezug),
 * var(--batterie), var(--haus), var(--text), var(--text2), var(--kachel), var(--rand).
 * Fehler im Widget werden im Widget angezeigt und stören das restliche Dashboard nicht (W6).
 * Widgets scrollen nie: Ist der Inhalt größer als die Kachel, wird er automatisch verkleinert.
 * Tippt man auf eine freie Stelle im Widget, vergrößert das Dashboard die Kachel. Knöpfe, Links
 * und Eingabefelder lösen das nicht aus (eigene Elemente ausnehmen mit dem Attribut data-pv-klick).
 */
(function () {
  const PV = (window.PV = { farben: {} });
  const farbFunktionen = [];

  // Grundaussehen jedes Widgets (Gestaltung "Himmel"). Der Hintergrund bleibt durchsichtig,
  // die Glas-Kachel kommt vom Dashboard.
  PV.schrift = '"Bricolage Grotesque", system-ui, sans-serif';
  const fonts = document.createElement("link");
  fonts.rel = "stylesheet";
  fonts.href = "https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,500;12..96,600;12..96,700;12..96,800&display=swap";
  document.head.append(fonts);
  const stil = document.createElement("style");
  stil.textContent = `
    :root { --kachel:#FFFFFF; --text:#14213D; --text2:#5B6B82; --rand:#DDE5EE; --himmel:#8EC5F2; --hintergrund:#F4F1EC;
            --pv:#F29A0E; --einspeisung:#1FA971; --netzbezug:#E5484D; --batterie:#3B82F6; --haus:#5B6675;
            --schrift:${PV.schrift}; }
    html, body { margin:0; height:100%; background:transparent; color:var(--text);
                 font-family:var(--schrift); font-size:13.5px; overflow:hidden; }
    body { box-sizing:border-box; padding:6px 18px 16px; }
    html:not(.pv-gross) body { cursor:zoom-in; }
    .zahl { font-weight:800; letter-spacing:-0.035em; font-variant-numeric:tabular-nums; }
    .gross { font-size:clamp(30px, min(16vw, 30vh), 52px); line-height:1; }
    .einheit { font-size:.42em; font-weight:600; color:var(--text2); letter-spacing:0; margin-left:.15em; }
    .klein { color:var(--text2); font-size:12.5px; }
    b, strong { font-weight:700; }
    button, input, select { font:600 12.5px var(--schrift); color:var(--text);
            background:color-mix(in srgb, var(--kachel) 70%, transparent); border:1px solid var(--rand);
            border-radius:999px; padding:5px 12px; }
    button:hover { border-color:var(--text2); cursor:pointer; }
    button.an { background:var(--text); border-color:var(--text); color:var(--kachel); }
    .pv-fehler { position:fixed; inset:auto 8px 8px 8px; padding:6px 10px; border-radius:10px;
            background:color-mix(in srgb, var(--netzbezug) 18%, transparent); color:var(--text); font-size:11px; }
  `;
  document.head.append(stil);

  // Farben vom Dashboard übernehmen
  window.addEventListener("message", (e) => {
    if (e.data && e.data.typ === "pv-gross") {
      gross = e.data.faktor || 1;
      document.documentElement.classList.toggle("pv-gross", gross > 1);
      PV.einpassen();
      return;
    }
    if (!e.data || e.data.typ !== "pv-theme") return;
    PV.farben = e.data.farben;
    for (const [name, wert] of Object.entries(PV.farben)) {
      document.documentElement.style.setProperty(`--${name}`, wert);
    }
    // Gleiches Farbschema wie das Dashboard, sonst malt der Browser das iframe undurchsichtig
    const hex = PV.farben.kachel || "#ffffff";
    const hell = [1, 3, 5].reduce((s, i, j) => s + [0.2126, 0.7152, 0.0722][j] * parseInt(hex.slice(i, i + 2), 16) / 255, 0);
    document.documentElement.style.colorScheme = hell > 0.5 ? "light" : "dark";
    farbFunktionen.forEach((f) => f(PV.farben));
  });
  parent.postMessage({ typ: "pv-bereit" }, "*");

  // Tippen auf eine freie Stelle: Dashboard soll die Kachel vergrößern
  document.addEventListener("click", (e) => {
    if (gross > 1 || e.defaultPrevented) return;
    if (e.target.closest("a, button, input, select, textarea, label, summary, [data-pv-klick]")) return;
    if (String(window.getSelection() || "").length) return;   // Text markiert, nicht vergrößern
    parent.postMessage({ typ: "pv-gross" }, "*");
  });
  // Esc schließt die große Ansicht, auch wenn der Fokus gerade im Widget liegt
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && gross > 1) parent.postMessage({ typ: "pv-esc" }, "*");
  });

  PV.beiFarben = (funktion) => {
    farbFunktionen.push(funktion);
    if (Object.keys(PV.farben).length) funktion(PV.farben);
  };

  PV.farbe = (name) =>
    PV.farben[name] || getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();

  PV.api = async (pfad) => {
    const antwort = await fetch(`/api/v1${pfad}`);
    if (!antwort.ok) throw new Error(`API ${pfad}: ${antwort.status}`);
    return antwort.json();
  };

  PV.alle = (sekunden, funktion) => {
    const lauf = async () => {
      try {
        await funktion();
        PV.fehler(null);
      } catch (fehler) {
        PV.fehler(fehler);
      }
    };
    lauf();
    return setInterval(lauf, sekunden * 1000);
  };

  // Anzeige von Fehlern im Widget selbst
  PV.fehler = (fehler) => {
    let box = document.querySelector(".pv-fehler");
    if (!fehler) return box && box.remove();
    if (!box) {
      box = document.createElement("div");
      box.className = "pv-fehler";
      document.body.append(box);
    }
    box.textContent = `Fehler: ${fehler.message || fehler}`;
  };
  window.addEventListener("error", (e) => PV.fehler(e.error || e.message));
  window.addEventListener("unhandledrejection", (e) => PV.fehler(e.reason));

  // Inhalt an die Kachel anpassen statt zu scrollen: messen, und wenn er übersteht, verkleinern
  // In der vergrößerten Ansicht wird zusätzlich um `gross` hochskaliert, damit alles gleich aussieht, nur größer.
  let einpassenGeplant = false;
  let gross = 1;
  const einpassen = () => {
    einpassenGeplant = false;
    const b = document.body;
    if (!b) return;
    b.style.zoom = gross === 1 ? "" : String(gross);
    // Zentrierter Inhalt, der zu hoch ist, ragt oben hinaus und fehlt dann in scrollHeight. "safe" verhindert das.
    if (getComputedStyle(b).justifyContent === "center") b.style.justifyContent = "safe center";
    const hoehe = document.documentElement.clientHeight, breite = document.documentElement.clientWidth;
    const faktor = Math.min(1, hoehe / (b.scrollHeight * gross), breite / (b.scrollWidth * gross));
    if (faktor < 0.99) b.style.zoom = (gross * Math.max(0.45, faktor - 0.01)).toFixed(3);
    // Diagramme (Chart.js) in voller Auflösung zeichnen, sonst werden sie beim Hochskalieren unscharf
    const zoom = parseFloat(b.style.zoom) || 1;
    if (window.Chart) {
      for (const c of Object.values(window.Chart.instances)) {
        const dpr = (window.devicePixelRatio || 1) * zoom;
        if (c.options.devicePixelRatio !== dpr) { c.options.devicePixelRatio = dpr; c.resize(); }
      }
    }
  };
  PV.einpassen = () => {
    if (einpassenGeplant) return;
    einpassenGeplant = true;
    requestAnimationFrame(einpassen);
  };
  window.addEventListener("resize", PV.einpassen);
  window.addEventListener("load", PV.einpassen);
  document.addEventListener("DOMContentLoaded", () => {
    new MutationObserver(PV.einpassen).observe(document.body, { childList: true, subtree: true, characterData: true });
    PV.einpassen();
  });
  if (document.fonts) document.fonts.ready.then(PV.einpassen);

  // Zahlen im österreichischen Format
  PV.zahl = (wert, stellen = 1) =>
    Number(wert ?? 0).toLocaleString("de-AT", { minimumFractionDigits: stellen, maximumFractionDigits: stellen });
  PV.kw = (watt, stellen = 1) => `${PV.zahl(Math.abs(watt) / 1000, stellen)} kW`;
  PV.euro = (wert) => `${PV.zahl(wert, 2)} €`;
  PV.uhrzeit = (d = new Date()) => d.toLocaleTimeString("de-AT", { hour: "2-digit", minute: "2-digit" });
  /** Hex-Farbe mit Deckkraft 0–1, z. B. PV.alpha(PV.farbe("pv"), 0.3) */
  PV.alpha = (hex, a) => hex + Math.round(a * 255).toString(16).padStart(2, "0");
  PV.heute = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
})();
