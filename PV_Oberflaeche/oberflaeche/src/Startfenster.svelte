<!--
  Startfenster (W0, W8): beim ersten Start Widgets, Farben und Strompreise wählen.
  Später über "Anpassen" wieder erreichbar. Farben werden sofort als Vorschau angewendet.
-->
<script>
  import { onMount, untrack } from "svelte";
  import { SCHEMAS, EINSTELLBAR, farbenAnwenden, farbenAus } from "./lib/farben.js";

  let { widgets, einstellungen, aktiv, ersterStart, onfertig, onabbrechen } = $props();

  let dialog;
  // Startwerte einmal übernehmen, danach ändert nur das Formular sie
  const start = untrack(() => ({ ...einstellungen, widgets, aktiv, ersterStart }));
  let auswahl = $state(start.widgets.filter((w) => (start.ersterStart ? w.mitgeliefert : start.aktiv.includes(w.id))).map((w) => w.id));
  let schema = $state(SCHEMAS[start.farbschema] ? start.farbschema : "himmel");
  let eigene = $state((() => { try { return JSON.parse(start.farben || "{}"); } catch { return {}; } })());
  let strompreis = $state(start.strompreis_eur_kwh);
  let tarif = $state(start.einspeisetarif_eur_kwh);

  const farben = $derived({ ...SCHEMAS[schema], ...eigene });
  $effect(() => farbenAnwenden(farben));          // Live-Vorschau

  onMount(() => dialog.showModal());

  function schemaWaehlen(id) { schema = id; eigene = {}; }

  function abbrechen() {
    farbenAnwenden(farbenAus(einstellungen));
    onabbrechen();
  }

  function fertig(e) {
    e.preventDefault();
    onfertig({
      auswahl: widgets.filter((w) => auswahl.includes(w.id)).map((w) => w.id),
      einstellungen: {
        farbschema: schema,
        farben: Object.keys(eigene).length ? JSON.stringify(eigene) : "",
        strompreis_eur_kwh: String(strompreis || "0.30"),
        einspeisetarif_eur_kwh: String(tarif || "0.08"),
        einrichtung_fertig: "1",
      },
    });
  }
</script>

<dialog class="startfenster" bind:this={dialog} oncancel={(e) => { e.preventDefault(); if (!ersterStart) abbrechen(); }}>
  <form onsubmit={fertig}>
    <header>
      <h1>{ersterStart ? "Willkommen" : "Dashboard anpassen"}</h1>
      <p class="unter">Such dir aus, womit dein Dashboard startet. Alles lässt sich später ändern.</p>
    </header>

    <section>
      <h2><span>1</span> Widgets</h2>
      <div class="karten">
        {#each [...widgets].sort((a, b) => (a.y ?? 99) - (b.y ?? 99) || (a.x ?? 0) - (b.x ?? 0)) as w (w.id)}
          <label class="karte" class:an={auswahl.includes(w.id)}>
            <input type="checkbox" value={w.id} bind:group={auswahl}>
            <div class="vorschau"><iframe src="/widgets/{w.id}/index.html" title={w.name} sandbox="allow-scripts" tabindex="-1"></iframe></div>
            <div class="text"><b>{w.name}</b><small>{w.beschreibung}</small></div>
          </label>
        {/each}
      </div>
    </section>

    <section>
      <h2><span>2</span> Farben</h2>
      <div class="schemas">
        {#each Object.entries(SCHEMAS) as [id, s]}
          <button type="button" class="schema" class:an={id === schema && !Object.keys(eigene).length}
                  style:background="linear-gradient(160deg, {s.himmel}, {s.hintergrund})" style:color={s.text} onclick={() => schemaWaehlen(id)}>
            <span class="muster">
              {#each ["pv", "einspeisung", "netzbezug", "batterie"] as f}<i style:background={s[f]}></i>{/each}
            </span>{s.name}
          </button>
        {/each}
      </div>
      <div class="farbwahl">
        {#each Object.entries(EINSTELLBAR) as [name, text]}
          <label><input type="color" value={farben[name]} oninput={(e) => (eigene = { ...eigene, [name]: e.currentTarget.value })}><span>{text}</span></label>
        {/each}
      </div>
    </section>

    <section>
      <h2><span>3</span> Strompreise <small>für „Gespartes Geld“</small></h2>
      <div class="preise">
        <label>Strompreis <span><input type="number" step="0.01" min="0" bind:value={strompreis}> €/kWh</span></label>
        <label>Einspeisetarif <span><input type="number" step="0.01" min="0" bind:value={tarif}> €/kWh</span></label>
      </div>
    </section>

    <footer>
      {#if !ersterStart}<button type="button" class="leise" onclick={abbrechen}>Abbrechen</button>{/if}
      <button type="submit" class="haupt">{ersterStart ? "Dashboard starten" : "Übernehmen"}</button>
    </footer>
  </form>
</dialog>
