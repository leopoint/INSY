<!-- Code-Editor (CodeMirror 6) für den Entwicklermodus. Farben kommen aus den CSS-Variablen des Dashboards. -->
<script>
  import { onMount } from "svelte";
  import { EditorView, basicSetup } from "codemirror";
  import { EditorState, Compartment } from "@codemirror/state";
  import { keymap } from "@codemirror/view";
  import { html } from "@codemirror/lang-html";
  import { json } from "@codemirror/lang-json";
  import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
  import { tags as t } from "@lezer/highlight";

  let { wert = $bindable(""), sprache = "html", nurLesen = false, onspeichern } = $props();

  let huelle;
  let ansicht;
  const sprachTeil = new Compartment();
  const leseTeil = new Compartment();

  const thema = EditorView.theme({
    "&": { height: "100%", fontSize: "13px", backgroundColor: "var(--kachel)", color: "var(--text)" },
    ".cm-scroller": { fontFamily: "var(--mono)", lineHeight: "1.55" },
    ".cm-content": { caretColor: "var(--pv)" },
    ".cm-cursor": { borderLeftColor: "var(--pv)" },
    ".cm-gutters": { backgroundColor: "var(--kachel)", color: "var(--text2)", border: "none" },
    ".cm-activeLine, .cm-activeLineGutter": { backgroundColor: "color-mix(in srgb, var(--text) 5%, transparent)" },
    "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection":
      { backgroundColor: "color-mix(in srgb, var(--pv) 28%, transparent) !important" },
    "&.cm-focused": { outline: "none" },
  });

  // Syntaxfarben aus den Energiefarben, damit alles in jedem Farbschema lesbar bleibt
  const farben = HighlightStyle.define([
    { tag: [t.tagName, t.keyword, t.controlKeyword, t.definitionKeyword, t.modifier], color: "var(--pv)" },
    { tag: [t.attributeName, t.propertyName], color: "var(--batterie)" },
    { tag: [t.string, t.attributeValue, t.special(t.string)], color: "var(--einspeisung)" },
    { tag: [t.number, t.bool, t.null, t.atom], color: "var(--netzbezug)" },
    { tag: [t.comment, t.lineComment, t.blockComment], color: "var(--text2)", fontStyle: "italic" },
    { tag: [t.variableName, t.function(t.variableName), t.className], color: "var(--text)" },
    { tag: [t.punctuation, t.bracket, t.angleBracket, t.operator], color: "var(--text2)" },
  ]);

  onMount(() => {
    ansicht = new EditorView({
      parent: huelle,
      state: EditorState.create({
        doc: wert,
        extensions: [
          keymap.of([{ key: "Mod-s", preventDefault: true, run: () => { onspeichern?.(); return true; } }]),
          basicSetup,
          thema,
          syntaxHighlighting(farben),
          sprachTeil.of(sprache === "json" ? json() : html()),
          leseTeil.of(EditorState.readOnly.of(nurLesen)),
          EditorView.updateListener.of((u) => { if (u.docChanged) wert = u.state.doc.toString(); }),
        ],
      }),
    });
    return () => ansicht.destroy();
  });

  // Von außen geänderter Text (anderes Widget geladen) → in den Editor übernehmen
  $effect(() => {
    if (ansicht && wert !== ansicht.state.doc.toString()) {
      ansicht.dispatch({ changes: { from: 0, to: ansicht.state.doc.length, insert: wert } });
    }
  });
  $effect(() => { ansicht?.dispatch({ effects: sprachTeil.reconfigure(sprache === "json" ? json() : html()) }); });
  $effect(() => { ansicht?.dispatch({ effects: leseTeil.reconfigure(EditorState.readOnly.of(nurLesen)) }); });

  /** Fügt Text an der Cursor-Stelle ein (für die Daten- und Farbliste). */
  export function einfuegen(text) {
    if (!ansicht || nurLesen) return;
    const { from, to } = ansicht.state.selection.main;
    ansicht.dispatch({ changes: { from, to, insert: text }, selection: { anchor: from + text.length } });
    ansicht.focus();
  }
</script>

<div class="editor" bind:this={huelle}></div>
