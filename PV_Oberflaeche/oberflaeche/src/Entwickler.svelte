<!--
  Entwicklermodus (W3, W5): eigene Widgets direkt im Browser schreiben.
  Links die Widgets, in der Mitte der Code, rechts die Live-Vorschau und die Daten der API zum Anklicken.
  Gespeichert wird über die API in den Ordner widgets/<name>/. Mitgelieferte Widgets bleiben
  unverändert, man kann sie aber als Kopie weiterbauen.
-->
<script>
  import { onMount } from "svelte";
  import { api } from "./lib/api.js";
  import Editor from "./Editor.svelte";

  let { widgets, aktiv, aktiviert = true, onwidgetsneu, onhinzufuegen } = $props();

  const eigene = $derived(widgets.filter((w) => !w.mitgeliefert));
  const mitgelieferte = $derived(widgets.filter((w) => w.mitgeliefert));

  let gewaehlt = $state(null);
  let quelle = $state({ widget_json: "", index_html: "", mitgeliefert: false });
  let gespeichert = $state({ widget_json: "", index_html: "" });
  let tab = $state("html");
  let meldung = $state(null);       // { text, art: "ok" | "fehler" }
  let neuerName = $state("");
  let editor = $state();

  const geaendert = $derived(quelle.widget_json !== gespeichert.widget_json || quelle.index_html !== gespeichert.index_html);

  // Vorschau: 400 ms nach dem letzten Tastendruck neu laden
  let vorschauHtml = $state("");
  $effect(() => {
    const text = quelle.index_html;
    const t = setTimeout(() => (vorschauHtml = text), 400);
    return () => clearTimeout(t);
  });

  const groesse = $derived.by(() => {
    try {
      const m = JSON.parse(quelle.widget_json);
      return { b: Math.min(12, Math.max(1, m.breite || 3)), h: Math.min(8, Math.max(1, m.hoehe || 2)), name: m.name || gewaehlt };
    } catch { return { b: 3, h: 2, name: gewaehlt, fehler: true }; }
  });
  let vorschauBreite = $state(300);
  const echt = $derived({ b: groesse.b * 104 - 12, h: groesse.h * 104 - 12 });
  const massstab = $derived(Math.min(1, vorschauBreite / echt.b));

  async function laden(id) {
    if (geaendert && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
    meldung = null;
    quelle = await api(`/widgets/${id}/quelltext`);
    gespeichert = { widget_json: quelle.widget_json, index_html: quelle.index_html };
    vorschauHtml = quelle.index_html;
    gewaehlt = id;
  }

  async function speichern() {
    if (!gewaehlt || quelle.mitgeliefert || !geaendert) return;
    try {
      quelle = await api(`/widgets/${gewaehlt}/quelltext`, "PUT", { widget_json: quelle.widget_json, index_html: quelle.index_html });
      gespeichert = { widget_json: quelle.widget_json, index_html: quelle.index_html };
      meldung = { text: "Gespeichert", art: "ok" };
      await onwidgetsneu();
    } catch (fehler) { meldung = { text: fehler.message, art: "fehler" }; }
  }

  async function anlegen(kopieVon = null) {
    const id = kopieVon ? `${kopieVon}-kopie` : neuerName.trim().toLowerCase().replace(/[^a-z0-9-]+/g, "-");
    if (!id) return;
    try {
      await api("/widgets", "POST", { id, kopie_von: kopieVon });
      neuerName = "";
      await onwidgetsneu();
      gespeichert = quelle;    // nichts zu verwerfen
      await laden(id);
      meldung = { text: kopieVon ? "Kopie angelegt, jetzt frei bearbeitbar" : "Neues Widget angelegt", art: "ok" };
    } catch (fehler) { meldung = { text: fehler.message, art: "fehler" }; }
  }

  async function loeschen() {
    if (!confirm(`Widget „${groesse.name}“ wirklich löschen?`)) return;
    try {
      await api(`/widgets/${gewaehlt}`, "DELETE");
      gewaehlt = null;
      quelle = gespeichert = { widget_json: "", index_html: "", mitgeliefert: false };
      await onwidgetsneu();
    } catch (fehler) { meldung = { text: fehler.message, art: "fehler" }; }
  }

  // ---------------------------------------------------------------- Daten der API zum Anklicken
  const ENDPUNKTE = ["/live", "/status", "/kennzahlen", "/ersparnis", "/anlage", "/ertrag?periode=tag&anzahl=7", "/messwerte"];
  let endpunkt = $state("/live");
  let beispiel = $state(null);

  async function beispielLaden(pfad) {
    endpunkt = pfad;
    try {
      const d = await api(pfad);
      beispiel = Array.isArray(d) ? { liste: true, felder: d[d.length - 1] ?? {} } : { liste: false, felder: d };
    } catch (fehler) { beispiel = { fehler: fehler.message }; }
  }

  const kurz = (v) => {
    const t = typeof v === "object" ? JSON.stringify(v) : String(v);
    return t.length > 22 ? t.slice(0, 21) + "…" : t;
  };

  onMount(() => {
    beispielLaden("/live");
    const erstes = eigene[0] ?? mitgelieferte[0];
    if (erstes) laden(erstes.id);
  });
</script>

<div class="entwickler">
  <aside class="liste">
    <h3>Eigene Widgets</h3>
    {#each eigene as w (w.id)}
      <button class="eintrag" class:an={gewaehlt === w.id} onclick={() => laden(w.id)}>
        <span>{w.name}</span>{#if aktiv.includes(w.id)}<i title="im Dashboard">●</i>{/if}
      </button>
    {:else}
      <p class="unter">Noch keine. Leg unten eins an oder bearbeite eine Kopie.</p>
    {/each}
    {#if aktiviert}
      <form class="neu" onsubmit={(e) => { e.preventDefault(); anlegen(); }}>
        <input placeholder="name-des-widgets" bind:value={neuerName} aria-label="Name des neuen Widgets">
        <button class="haupt" disabled={!neuerName.trim()}>+ Neu</button>
      </form>
    {/if}

    <h3>Mitgeliefert <small>nur lesen</small></h3>
    {#each mitgelieferte as w (w.id)}
      <button class="eintrag" class:an={gewaehlt === w.id} onclick={() => laden(w.id)}><span>{w.name}</span></button>
    {/each}
  </aside>

  <section class="code">
    {#if gewaehlt}
      <div class="leiste">
        <div class="tabs">
          <button class:an={tab === "html"} onclick={() => (tab = "html")}>index.html</button>
          <button class:an={tab === "json"} onclick={() => (tab = "json")}>widget.json</button>
        </div>
        <span class="pfad">widgets/{gewaehlt}/</span>
        {#if meldung}<span class="meldung {meldung.art}">{meldung.text}</span>{/if}
        <div class="aktionen">
          {#if quelle.mitgeliefert}
            <button class="haupt" disabled={!aktiviert} onclick={() => anlegen(gewaehlt)}>Als Kopie bearbeiten</button>
          {:else}
            {#if !aktiv.includes(gewaehlt)}<button onclick={() => onhinzufuegen(gewaehlt)}>Ins Dashboard</button>{/if}
            <button class="leise" disabled={!aktiviert} onclick={loeschen}>Löschen</button>
            <button class="haupt" disabled={!geaendert || !aktiviert} onclick={speichern}>{geaendert ? "Speichern" : "Gespeichert"} <kbd>Strg S</kbd></button>
          {/if}
        </div>
      </div>
      {#if quelle.mitgeliefert}
        <p class="hinweis">Mitgelieferte Widgets bleiben unverändert, damit ein Update sie ersetzen kann. Zum Ändern eine Kopie anlegen.</p>
      {/if}
      {#if !aktiviert}
        <p class="hinweis">Der Entwicklermodus ist am Server abgeschaltet (PV_ENTWICKLER=0). Ansehen geht, speichern nicht.</p>
      {/if}
      <div class="editor-flaeche">
        {#if tab === "html"}
          <Editor bind:this={editor} bind:wert={quelle.index_html} sprache="html" nurLesen={quelle.mitgeliefert || !aktiviert} onspeichern={speichern} />
        {:else}
          <Editor bind:this={editor} bind:wert={quelle.widget_json} sprache="json" nurLesen={quelle.mitgeliefert || !aktiviert} onspeichern={speichern} />
        {/if}
      </div>
    {:else}
      <p class="unter leer">Links ein Widget wählen oder ein neues anlegen.</p>
    {/if}
  </section>

  <aside class="seite">
    <h3>Vorschau <small>{groesse.b} × {groesse.h} Felder{groesse.fehler ? " · widget.json fehlerhaft" : ""}</small></h3>
    <div class="vorschau-flaeche" bind:clientWidth={vorschauBreite} style:height="{echt.h * massstab}px">
      {#if gewaehlt}
        <div class="kachel vorschau-kachel" style:width="{echt.b}px" style:height="{echt.h}px" style:transform="scale({massstab})">
          <div class="kachel-kopf"><span>{groesse.name}</span></div>
          {#key vorschauHtml}
            <iframe srcdoc={vorschauHtml} title="Vorschau" sandbox="allow-scripts allow-downloads"></iframe>
          {/key}
        </div>
      {/if}
    </div>

    <h3>Daten <small>klicken fügt in den Code ein</small></h3>
    <div class="endpunkte">
      {#each ENDPUNKTE as e}
        <button class:an={endpunkt === e} onclick={() => beispielLaden(e)}>{e.split("?")[0]}</button>
      {/each}
    </div>
    <button class="schnipsel" onclick={() => editor?.einfuegen(`const daten = await PV.api("${endpunkt}");`)}>
      <code>const daten = await PV.api("{endpunkt}");</code>
    </button>
    {#if beispiel?.fehler}
      <p class="meldung fehler">{beispiel.fehler}</p>
    {:else if beispiel}
      <div class="felder">
        {#each Object.entries(beispiel.felder) as [feld, wert]}
          <button onclick={() => editor?.einfuegen(beispiel.liste ? `daten.at(-1).${feld}` : `daten.${feld}`)}>
            <code>{feld}</code><span>{kurz(wert)}</span>
          </button>
        {/each}
      </div>
    {/if}

    <h3>Farben</h3>
    <div class="farbchips">
      {#each ["pv", "einspeisung", "netzbezug", "batterie", "haus", "text", "text2"] as f}
        <button onclick={() => editor?.einfuegen(`var(--${f})`)}><i style:background="var(--{f})"></i>--{f}</button>
      {/each}
    </div>
  </aside>
</div>
