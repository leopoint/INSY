<!--
  App: Kopfzeile mit Live-Status und den drei Modi.
    Ansehen      – Dashboard ist gesperrt, nichts verrutscht aus Versehen
    Bearbeiten   – Kacheln verschieben, Größe ändern, entfernen, hinzufügen (W1)
    Entwickler   – eigene Widgets im Browser schreiben (W3, W5)
  Alles, was gespeichert wird, geht über /api/v1 (dashboard, einstellungen, widgets).
-->
<script>
  import { onMount } from "svelte";
  import { api } from "./lib/api.js";
  import { farbenAnwenden, farbenAus } from "./lib/farben.js";
  import { standardReihen, ausPlaetzen, zuPlaetzen, anhaengen, ohne, alleIds } from "./lib/anordnung.js";
  import Raster from "./Raster.svelte";
  import Startfenster from "./Startfenster.svelte";
  import Entwickler from "./Entwickler.svelte";

  let widgets = $state([]);
  let einstellungen = $state({});
  let anlage = $state({});
  let reihen = $state([]);           // [{ hoehe, kacheln: [{ widget_id, breite }] }], siehe lib/anordnung.js
  let geladen = $state(false);
  let modus = $state(location.hash === "#entwickler" ? "entwickler" : "ansehen");
  let startfenster = $state(null);   // null | "erst" | "anpassen"
  let status = $state({ klasse: "", text: "verbinde …" });
  let belegung = $state({ zeilen: 0, maxZeilen: 1 });
  let entwicklerAktiv = $state(true);
  let menueOffen = $state(false);
  let vorher = null;

  const aktiv = $derived(alleIds(reihen));
  const fehlend = $derived(widgets.filter((w) => !aktiv.includes(w.id)));
  const zuVoll = $derived(!belegung.schmal && belegung.zeilen > belegung.maxZeilen);

  async function widgetsLaden() {
    widgets = await api("/widgets");
    for (const id of aktiv) if (!widgets.some((w) => w.id === id)) reihen = ohne(reihen, id, widgets);
  }

  async function anordnungSpeichern() {
    await api("/dashboard", "PUT", zuPlaetzen(reihen));
  }

  // ---------------------------------------------------------------- Bearbeitungsmodus

  function bearbeitenStarten() {
    vorher = $state.snapshot(reihen);
    modusSetzen("bearbeiten");
  }
  async function bearbeitenFertig() {
    await anordnungSpeichern();
    modusSetzen("ansehen");
  }
  function bearbeitenAbbrechen() {
    reihen = vorher;
    modusSetzen("ansehen");
  }
  function standardHerstellen() {
    const eigene = aktiv.filter((id) => !widgets.find((w) => w.id === id)?.mitgeliefert);
    reihen = anhaengen(standardReihen(widgets), eigene, widgets);
  }
  function hinzufuegen(id) {
    reihen = anhaengen(reihen, [id], widgets);
    menueOffen = false;
  }

  function modusSetzen(neu) {
    modus = neu;
    history.replaceState(null, "", neu === "entwickler" ? "#entwickler" : location.pathname);
  }

  // ---------------------------------------------------------------- Startfenster

  async function startfensterFertig({ auswahl, einstellungen: neu }) {
    if (startfenster === "erst") {
      reihen = standardReihen(widgets, auswahl);
    } else {
      let neu = reihen;
      for (const id of aktiv) if (!auswahl.includes(id)) neu = ohne(neu, id, widgets);
      reihen = anhaengen(neu, auswahl.filter((id) => !aktiv.includes(id)), widgets);
    }
    einstellungen = await api("/einstellungen", "PUT", neu);
    farbenAnwenden(farbenAus(einstellungen));
    await anordnungSpeichern();
    startfenster = null;
  }

  // ---------------------------------------------------------------- Kopfzeile

  async function kopfzeile() {
    try {
      const s = await api("/status");
      status = s.erreichbar
        ? { klasse: "ok", text: `live · vor ${s.sekunden_seit_kontakt} s` }
        : { klasse: "weg", text: s.sekunden_seit_kontakt == null ? "noch keine Daten" : `keine Verbindung seit ${Math.round(s.sekunden_seit_kontakt / 60)} min` };
    } catch {
      status = { klasse: "weg", text: "Server nicht erreichbar" };
    }
  }

  function tasten(e) {
    if (e.target.closest("input, textarea, .cm-editor, dialog")) return;
    if (e.key === "Escape" && modus === "bearbeiten") bearbeitenAbbrechen();
  }

  onMount(() => {
    (async () => {
      [widgets, einstellungen, anlage] = await Promise.all([api("/widgets"), api("/einstellungen"), api("/anlage")]);
      farbenAnwenden(farbenAus(einstellungen));
      const plaetze = await api("/dashboard");
      reihen = ausPlaetzen(plaetze, widgets);
      geladen = true;
      if (einstellungen.einrichtung_fertig !== "1") startfenster = "erst";
      api("/entwickler").then((e) => (entwicklerAktiv = e.aktiv)).catch(() => {});
    })();
    kopfzeile();
    const uhr = setInterval(kopfzeile, 5000);
    const hash = () => (modus = location.hash === "#entwickler" ? "entwickler" : modus === "entwickler" ? "ansehen" : modus);
    addEventListener("hashchange", hash);
    return () => { clearInterval(uhr); removeEventListener("hashchange", hash); };
  });
</script>

<svelte:window onkeydown={tasten} />

<div class="app" class:modus-bearbeiten={modus === "bearbeiten"}>
  <header class="kopfzeile">
    <div class="marke">
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><circle cx="12" cy="12" r="5" fill="var(--pv)"/><g stroke="var(--pv)" stroke-width="2" stroke-linecap="round"><path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"/></g></svg>
      <div>
        <div class="titel">{anlage.name ?? "PV-Oberfläche"}</div>
        <div class="unter">{[anlage.modell, anlage.leistung_kwp ? `${String(anlage.leistung_kwp).replace(".", ",")} kWp` : ""].filter(Boolean).join(" · ")}&nbsp;</div>
      </div>
    </div>
    <div class="live {status.klasse}"><span class="punkt"></span>{status.text}</div>

    {#if modus === "bearbeiten"}
      <nav class="werkzeug">
        <span class="platz" class:voll={zuVoll} title="Wie viele Zeilen der Bildschirm fasst">
          {belegung.zeilen} / {belegung.maxZeilen} Zeilen{zuVoll ? " · zu voll" : ""}
        </span>
        <div class="menue-huelle">
          <button onclick={() => (menueOffen = !menueOffen)} disabled={!fehlend.length}>+ Widget</button>
          {#if menueOffen}
            <div class="menue">
              {#each fehlend as w (w.id)}
                <button onclick={() => hinzufuegen(w.id)}><b>{w.name}</b><small>{w.beschreibung}</small></button>
              {/each}
            </div>
          {/if}
        </div>
        <button onclick={standardHerstellen}>Standard-Anordnung</button>
        <button class="leise" onclick={bearbeitenAbbrechen}>Abbrechen</button>
        <button class="haupt" onclick={bearbeitenFertig}>Fertig</button>
      </nav>
    {:else}
      <nav>
        <button class:an={modus === "ansehen"} onclick={() => modusSetzen("ansehen")}>Dashboard</button>
        <button onclick={bearbeitenStarten} disabled={!geladen}>Bearbeiten</button>
        <button class:an={modus === "entwickler"} onclick={() => modusSetzen("entwickler")}>Entwickler</button>
        <button onclick={() => (startfenster = "anpassen")} disabled={!geladen}>Farben</button>
        <a class="knopf" href="/docs" target="_blank" rel="noopener">API</a>
      </nav>
    {/if}
  </header>

  <main>
    {#if modus === "entwickler" && geladen}
      <Entwickler {widgets} {aktiv} aktiviert={entwicklerAktiv} onwidgetsneu={widgetsLaden}
                  onhinzufuegen={async (id) => { hinzufuegen(id); await anordnungSpeichern(); }} />
    {:else if geladen}
      {#if reihen.length}
        <Raster bind:reihen bind:belegung {widgets} bearbeiten={modus === "bearbeiten"} />
      {:else}
        <p class="leer">Noch keine Widgets. Über <b>Bearbeiten</b> → <b>+ Widget</b> welche hinzufügen.</p>
      {/if}
    {/if}
  </main>
</div>

{#if startfenster}
  <Startfenster {widgets} {einstellungen} {aktiv} ersterStart={startfenster === "erst"}
                onfertig={startfensterFertig} onabbrechen={() => (startfenster = null)} />
{/if}
