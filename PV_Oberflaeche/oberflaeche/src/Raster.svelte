<!--
  Raster: zeigt die Reihen mit ihren Kacheln, jede Kachel mit ihrem Widget in einem abgeschotteten iframe (W6).
  Die Zeilenhöhe richtet sich nach dem Fenster, damit das ganze Dashboard auf einen Bildschirm passt.

  Bearbeitungsmodus: Über jeder Kachel liegt ein Deckel. Er fängt die Maus ab (sonst schluckt das iframe
  die Bewegung und die Kachel "verhakt" sich), und man kann die Kachel überall anfassen.
    - Ziehen in eine Reihe       → Kachel kommt dazu, die Reihe teilt sich die Breite
    - Ziehen an den oberen/unteren Rand einer Reihe oder ganz nach unten → eigene neue Reihe
    - Griff rechts               → Grenze zur Nachbarkachel verschieben
    - Griff unten                → Höhe der ganzen Reihe ändern

  Ansehen: Tippt man auf ein Widget (pv-widget.js meldet das), wächst die Kachel weich auf fast
  Fenstergröße, der Inhalt wird mitskaliert. Zurück mit Esc, × oder einem Klick daneben.
-->
<script>
  import { untrack } from "svelte";
  import { SPALTEN, MAX_HOEHE, metaVon, mindestBreite, mindestHoehe, ohne, einsetzen, gesamtHoehe } from "./lib/anordnung.js";

  let { reihen = $bindable(), widgets, bearbeiten = false, belegung = $bindable() } = $props();

  const LUECKE = 14;
  const MIN_ZEILE = 48;    // kleiner wird eine Zeile nie, sonst wird es unlesbar
  const MAX_ZEILE = 150;   // bei wenigen Kacheln nicht riesig aufblasen
  const HANDY_ZEILE = 92;

  let flaeche = $state();
  let breite = $state(0);
  let hoehe = $state(0);
  let zug = $state(null);
  let huelle = $state();
  let gross = $state(null);   // { id, links, oben, b, h, faktor } der vergrößerten Kachel
  const rahmen = {};          // iframe je Widget, um Nachrichten zuzuordnen

  const schmal = $derived(breite > 0 && breite < 760);
  const zeilen = $derived(Math.max(1, gesamtHoehe(reihen)));
  const spaltenBreite = $derived((breite - LUECKE * (SPALTEN - 1)) / SPALTEN);
  const passendeZeile = $derived(Math.min(MAX_ZEILE, Math.max(MIN_ZEILE, (hoehe - LUECKE * (zeilen - 1)) / zeilen)));
  // Während des Ziehens bleibt die Zeilenhöhe fest, sonst springt alles unter der Maus weg
  const zeilenHoehe = $derived(schmal ? HANDY_ZEILE : zug?.zh ?? passendeZeile);
  const maxZeilen = $derived(Math.max(1, Math.floor((hoehe + LUECKE) / (MIN_ZEILE + LUECKE))));

  $effect(() => { belegung = { zeilen: gesamtHoehe(reihen), maxZeilen, schmal }; });

  const hoeheVon = (n) => n * zeilenHoehe + (n - 1) * LUECKE;

  /** Alle Kacheln mit Pixel-Platz. Auf dem Handy einfach untereinander in voller Breite. */
  const plaetze = $derived.by(() => {
    const liste = [];
    let oben = 0;
    reihen.forEach((r, ri) => {
      let x = 0;
      r.kacheln.forEach((k, ki) => {
        const h = hoeheVon(r.hoehe);
        if (schmal) {
          liste.push({ id: k.widget_id, ri, ki, links: 0, oben, b: breite, h, letzte: true, breite: k.breite, reihenHoehe: r.hoehe });
          oben += h + LUECKE;
        } else {
          liste.push({ id: k.widget_id, ri, ki, links: x * (spaltenBreite + LUECKE), oben, b: k.breite * spaltenBreite + (k.breite - 1) * LUECKE,
                       h, letzte: ki === r.kacheln.length - 1, breite: k.breite, reihenHoehe: r.hoehe });
        }
        x += k.breite;
      });
      if (!schmal) oben += hoeheVon(r.hoehe) + LUECKE;
    });
    return { liste, hoehe: Math.max(0, oben - LUECKE), nachId: new Map(liste.map((p) => [p.id, p])) };
  });

  // Reihen-Geometrie für die Zielsuche beim Ziehen
  const reihenPlatz = $derived(reihen.map((r, ri) => {
    const erste = plaetze.liste.find((p) => p.ri === ri);
    return { ri, oben: erste?.oben ?? 0, h: erste?.h ?? 0 };
  }));

  // DOM-Reihenfolge bleibt fest (nach Name), sonst würde der Browser beim Umsortieren jedes iframe neu laden
  const stabil = $derived(plaetze.liste.map((p) => p.id).sort());
  const meta = (id) => metaVon(widgets, id);

  // ---------------------------------------------------------------- Ziehen

  function ziehenStart(e, id) {
    if (!bearbeiten || schmal || e.button !== 0 || e.target.closest("button")) return;
    const p = plaetze.nachId.get(id);
    zug = { art: "schieben", id, x0: e.clientX, y0: e.clientY, dx: 0, dy: 0, links: p.links, oben: p.oben,
            start: $state.snapshot(reihen), hoehe: p.reihenHoehe, zielSchluessel: null, zh: zeilenHoehe };
    e.currentTarget.setPointerCapture(e.pointerId);
    e.preventDefault();
  }

  function breiteStart(e, id) {
    e.stopPropagation();
    const p = plaetze.nachId.get(id);
    const nachbar = reihen[p.ri].kacheln[p.ki + 1];
    zug = { art: "breite", id, nachbar: nachbar.widget_id, ri: p.ri, x0: e.clientX, y0: e.clientY, dx: 0, dy: 0,
            b0: p.breite, n0: nachbar.breite, zh: zeilenHoehe };
    e.currentTarget.setPointerCapture(e.pointerId);
    e.preventDefault();
  }

  function hoeheStart(e, id) {
    e.stopPropagation();
    const p = plaetze.nachId.get(id);
    zug = { art: "hoehe", id, ri: p.ri, x0: e.clientX, y0: e.clientY, dx: 0, dy: 0, h0: p.reihenHoehe, zh: zeilenHoehe };
    e.currentTarget.setPointerCapture(e.pointerId);
    e.preventDefault();
  }

  function ziehen(e) {
    if (!zug) return;
    zug.dx = e.clientX - zug.x0;
    zug.dy = e.clientY - zug.y0;
    if (zug.art === "schieben") zielSuchen(e);
    else if (zug.art === "breite") breiteAendern();
    else hoeheAendern();
  }

  function ziehenEnde() { zug = null; }

  /** Wohin würde die Kachel fallen, wenn man jetzt loslässt? */
  function zielSuchen(e) {
    const r = flaeche.getBoundingClientRect();
    const mx = e.clientX - r.left, my = e.clientY - r.top;
    const reihe = reihenPlatz.find((rp) => my >= rp.oben - LUECKE / 2 && my <= rp.oben + rp.h + LUECKE / 2);
    let ziel;
    if (!reihe) {
      ziel = my > plaetze.hoehe ? { art: "ende" } : null;
    } else {
      const andere = plaetze.liste.filter((p) => p.ri === reihe.ri && p.id !== zug.id);
      if (!andere.length) return;                      // Maus über der eigenen Reihe: nichts ändern
      const rand = Math.min(30, reihe.h * 0.22);
      if (my < reihe.oben + rand) ziel = { art: "vor", anker: andere[0].id };
      else if (my > reihe.oben + reihe.h - rand) ziel = { art: "nach", anker: andere[0].id };
      else if (mindestBreite([...andere.map((p) => p.id), zug.id], widgets) <= SPALTEN) {
        ziel = { art: "in", anker: andere[0].id, pos: andere.filter((p) => p.links + p.b / 2 < mx).length };
      } else return;                                   // passt nicht mehr in diese Reihe
    }
    if (!ziel) return;
    const schluessel = JSON.stringify(ziel);
    if (schluessel === zug.zielSchluessel) return;
    zug.zielSchluessel = schluessel;
    const basis = ohne(zug.start, zug.id, widgets);
    const breiteAlt = zug.start.flatMap((r) => r.kacheln).find((k) => k.widget_id === zug.id).breite;
    reihen = einsetzen(basis, { widget_id: zug.id, breite: breiteAlt }, zug.hoehe, ziel, widgets);
  }

  function breiteAendern() {
    const s = spaltenBreite + LUECKE;
    const summe = zug.b0 + zug.n0;
    const b = Math.max(meta(zug.id).min_breite ?? 1, Math.min(summe - (meta(zug.nachbar).min_breite ?? 1), zug.b0 + Math.round(zug.dx / s)));
    const reihe = reihen[zug.ri];
    if (reihe.kacheln.find((k) => k.widget_id === zug.id).breite === b) return;
    reihen = reihen.map((r, i) => i !== zug.ri ? r : {
      ...r,
      kacheln: r.kacheln.map((k) => k.widget_id === zug.id ? { ...k, breite: b } : k.widget_id === zug.nachbar ? { ...k, breite: summe - b } : k),
    });
  }

  function hoeheAendern() {
    const h = Math.max(mindestHoehe(reihen[zug.ri], widgets), Math.min(MAX_HOEHE, zug.h0 + Math.round(zug.dy / (zug.zh + LUECKE))));
    if (reihen[zug.ri].hoehe !== h) reihen = reihen.map((r, i) => (i === zug.ri ? { ...r, hoehe: h } : r));
  }

  function entfernen(id) { reihen = ohne(reihen, id, widgets); }

  // ---------------------------------------------------------------- Vergrößern
  const RAND = 0.92;   // so viel vom sichtbaren Platz darf die große Kachel nutzen
  const MAX_FAKTOR = 2.6;

  function vergroessern(id) {
    const p = plaetze.nachId.get(id);
    if (!p || bearbeiten || zug) return;
    const faktor = Math.min(MAX_FAKTOR, (breite * RAND) / p.b, (hoehe * RAND) / p.h);
    if (faktor < 1.1) return;   // schon fast so groß wie das Fenster (z. B. der Sonnenbogen)
    const b = p.b * faktor, h = p.h * faktor;
    gross = { id, faktor, b, h, links: (breite - b) / 2, oben: huelle.scrollTop + (hoehe - h) / 2 };
    // Inhalt erst hochskalieren, wenn die Kachel fast fertig gewachsen ist, sonst springt er kurz
    setTimeout(() => gross?.id === id && rahmen[id]?.contentWindow?.postMessage({ typ: "pv-gross", faktor }, "*"), 120);
  }

  function verkleinern() {
    if (!gross) return;
    rahmen[gross.id]?.contentWindow?.postMessage({ typ: "pv-gross", faktor: 1 }, "*");
    gross = null;
  }

  $effect(() => {
    const nachricht = (e) => {
      if (e.data?.typ === "pv-esc") return verkleinern();
      if (e.data?.typ !== "pv-gross") return;
      const id = Object.keys(rahmen).find((k) => rahmen[k]?.contentWindow === e.source);
      if (id) vergroessern(id);
    };
    addEventListener("message", nachricht);
    return () => removeEventListener("message", nachricht);
  });
  $effect(() => { if (bearbeiten) untrack(verkleinern); });
  $effect(() => { breite; hoehe; untrack(verkleinern); });   // Fenstergröße geändert: Platz stimmt nicht mehr
</script>

<svelte:window onkeydown={(e) => e.key === "Escape" && verkleinern()} />

<div class="raster-huelle" class:schmal bind:this={huelle} bind:clientWidth={breite} bind:clientHeight={hoehe}>
  <div class="raster" class:bearbeiten class:zieht={zug} bind:this={flaeche} style:height="{plaetze.hoehe}px">
    {#if gross}
      <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
      <div class="schleier" onclick={verkleinern}></div>
    {/if}
    {#if zug?.art === "schieben" && plaetze.nachId.get(zug.id)}
      {@const p = plaetze.nachId.get(zug.id)}
      <div class="platzhalter" style:transform="translate({p.links}px, {p.oben}px)" style:width="{p.b}px" style:height="{p.h}px"></div>
    {/if}

    {#each stabil as id (id)}
      {@const p = plaetze.nachId.get(id)}
      {@const m = meta(id)}
      {@const gezogen = zug?.art === "schieben" && zug.id === id}
      {@const g = gross?.id === id ? gross : null}
      <div class="kachel" class:gezogen class:rahmenlos={m.rahmenlos && !g} class:aktiv={zug && zug.id === id} class:gross={g}
           style:width="{g ? g.b : p.b}px" style:height="{g ? g.h : p.h}px"
           style:transform="translate({g ? g.links : gezogen ? zug.links + zug.dx : p.links}px, {g ? g.oben : gezogen ? zug.oben + zug.dy : p.oben}px)">
        {#if !m.rahmenlos || g}
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
          <div class="kachel-kopf" onclick={() => (g ? verkleinern() : vergroessern(id))}>
            <span>{m.name}</span>
            {#if g}<button class="zu" title="Verkleinern (Esc)" aria-label="Verkleinern">×</button>{/if}
          </div>
        {/if}
        <iframe bind:this={rahmen[id]} src="/widgets/{id}/index.html" title={m.name}
                sandbox="allow-scripts allow-downloads allow-popups allow-popups-to-escape-sandbox"></iframe>
        {#if bearbeiten}
          <!-- svelte-ignore a11y_no_static_element_interactions -->
          <div class="deckel" onpointerdown={(e) => ziehenStart(e, id)} onpointermove={ziehen}
               onpointerup={ziehenEnde} onpointercancel={ziehenEnde}>
            <div class="deckel-kopf">
              <span class="griff" aria-hidden="true">⠿</span>
              <span class="name">{m.name}</span>
              <button class="weg" title="Entfernen" aria-label="{m.name} entfernen" onclick={() => entfernen(id)}>×</button>
            </div>
            <div class="masse">{p.breite} × {p.reihenHoehe}</div>
            {#if !schmal}
              {#if !p.letzte}
                <div class="griff-rechts" title="Breite ändern" onpointerdown={(e) => breiteStart(e, id)}></div>
              {/if}
              <div class="griff-unten" title="Höhe der Reihe ändern" onpointerdown={(e) => hoeheStart(e, id)}></div>
            {/if}
          </div>
        {/if}
      </div>
    {/each}
  </div>
</div>
