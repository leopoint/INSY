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
 */
(function () {
  const PV = (window.PV = { farben: {} });
  const farbFunktionen = [];

  // Grundaussehen jedes Widgets
  const fonts = document.createElement("link");
  fonts.rel = "stylesheet";
  fonts.href = "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500;600&display=swap";
  document.head.append(fonts);
  const stil = document.createElement("style");
  stil.textContent = `
    :root { --kachel:#181B21; --text:#E8EAED; --text2:#9AA3B2; --rand:#262A33;
            --pv:#F5B83D; --einspeisung:#3DD68C; --netzbezug:#F26D6D; --batterie:#5AA9F5; --haus:#9AA3B2; }
    html, body { margin:0; height:100%; background:var(--kachel); color:var(--text);
                 font-family:Inter, system-ui, sans-serif; font-size:13px; overflow:hidden; }
    body { box-sizing:border-box; padding:4px 16px 14px; }
    .zahl { font-family:"JetBrains Mono", ui-monospace, monospace; font-weight:600; letter-spacing:-0.02em;
            font-variant-numeric:tabular-nums; }
    .gross { font-size:clamp(28px, 18vw, 44px); line-height:1.05; }
    .klein { color:var(--text2); font-size:12px; }
    button, input, select { font:inherit; color:var(--text); background:transparent;
            border:1px solid var(--rand); border-radius:999px; padding:4px 12px; }
    button:hover { border-color:var(--text2); cursor:pointer; }
    .pv-fehler { position:fixed; inset:auto 8px 8px 8px; padding:6px 10px; border-radius:8px;
            background:color-mix(in srgb, var(--netzbezug) 18%, transparent); color:var(--text); font-size:11px; }
  `;
  document.head.append(stil);

  // Farben vom Dashboard übernehmen
  window.addEventListener("message", (e) => {
    if (!e.data || e.data.typ !== "pv-theme") return;
    PV.farben = e.data.farben;
    for (const [name, wert] of Object.entries(PV.farben)) {
      document.documentElement.style.setProperty(`--${name}`, wert);
    }
    farbFunktionen.forEach((f) => f(PV.farben));
  });
  parent.postMessage({ typ: "pv-bereit" }, "*");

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
  let einpassenGeplant = false;
  const einpassen = () => {
    einpassenGeplant = false;
    const b = document.body;
    if (!b) return;
    b.style.zoom = "";
    const hoehe = document.documentElement.clientHeight, breite = document.documentElement.clientWidth;
    const faktor = Math.min(1, hoehe / b.scrollHeight, breite / b.scrollWidth);
    if (faktor < 0.99) b.style.zoom = Math.max(0.45, faktor - 0.01).toFixed(3);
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
  PV.heute = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
})();
