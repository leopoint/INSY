// Anordnung der Kacheln (W1) in Reihen.
//
// Das Dashboard besteht aus Reihen. Jede Reihe ist genau 12 Spalten breit und hat eine Höhe,
// die für alle Kacheln der Reihe gilt. Dadurch gibt es nie Lücken oder schiefe Kanten:
// Kommt eine Kachel in eine Reihe dazu oder fällt eine weg, teilen sich die anderen den Platz.
//
//   reihen = [ { hoehe: 2, kacheln: [ { widget_id: "leistung", breite: 3 }, … ] }, … ]
//
// In der Datenbank (dashboard_platz) stehen trotzdem echte Plätze x, y, breite, hoehe,
// damit auch andere Programme die Anordnung lesen können.

export const SPALTEN = 12;
export const MAX_HOEHE = 8;

export const metaVon = (widgets, id) =>
  widgets.find((w) => w.id === id) ?? { id, name: id, breite: 3, hoehe: 2, min_breite: 1, min_hoehe: 1 };

/** Passt die Breiten einer Reihe so an, dass sie zusammen genau 12 ergeben (im Verhältnis, Mindestbreiten beachten). */
export function verteilen(kacheln, widgets) {
  if (!kacheln.length) return kacheln;
  const summe = kacheln.reduce((s, k) => s + k.breite, 0);
  const min = kacheln.map((k) => metaVon(widgets, k.widget_id).min_breite ?? 1);
  const roh = kacheln.map((k) => (k.breite * SPALTEN) / summe);
  const b = roh.map((r, i) => Math.max(min[i], Math.floor(r)));
  let rest = SPALTEN - b.reduce((s, x) => s + x, 0);
  while (rest > 0) {                       // fehlende Spalten an die mit dem größten Rest
    const i = roh.reduce((best, r, j) => (r - b[j] > roh[best] - b[best] ? j : best), 0);
    b[i]++; rest--;
  }
  while (rest < 0) {                       // zu viele: dort wegnehmen, wo am meisten über dem Anteil liegt
    let i = -1;
    b.forEach((x, j) => { if (x > min[j] && (i < 0 || x - roh[j] > b[i] - roh[i])) i = j; });
    if (i < 0) break;
    b[i]--; rest++;
  }
  return kacheln.map((k, i) => ({ ...k, breite: b[i] }));
}

export const mindestBreite = (ids, widgets) => ids.reduce((s, id) => s + (metaVon(widgets, id).min_breite ?? 1), 0);
export const mindestHoehe = (reihe, widgets) => Math.max(1, ...reihe.kacheln.map((k) => metaVon(widgets, k.widget_id).min_hoehe ?? 1));

/** Räumt auf: leere Reihen weg, Breiten auf 12, Höhe nicht unter dem Minimum. */
export function ordnen(reihen, widgets) {
  return reihen
    .filter((r) => r.kacheln.length)
    .map((r) => ({ hoehe: Math.min(MAX_HOEHE, Math.max(r.hoehe, mindestHoehe(r, widgets))), kacheln: verteilen(r.kacheln, widgets) }));
}

/** Neue Widgets hinten anhängen: so viele pro Reihe, wie in 12 Spalten passen. */
export function anhaengen(reihen, ids, widgets) {
  const neu = [...reihen];
  let reihe = null;
  for (const id of ids) {
    const w = metaVon(widgets, id);
    const belegt = reihe ? reihe.kacheln.reduce((s, k) => s + k.breite, 0) : SPALTEN;
    if (!reihe || belegt + w.breite > SPALTEN) {
      reihe = { hoehe: w.hoehe, kacheln: [] };
      neu.push(reihe);
    }
    reihe.kacheln.push({ widget_id: id, breite: w.breite });
    reihe.hoehe = Math.max(reihe.hoehe, w.hoehe);
  }
  return ordnen(neu, widgets);
}

/** Die Ausgangs-Anordnung aus den widget.json (Felder x und y), weitere Widgets hinten dran. */
export function standardReihen(widgets, auswahl = null) {
  const liste = widgets.filter((w) => (auswahl ? auswahl.includes(w.id) : w.mitgeliefert));
  const mitPlatz = liste.filter((w) => w.y != null);
  const ys = [...new Set(mitPlatz.map((w) => w.y))].sort((a, b) => a - b);
  const reihen = ys.map((y) => {
    const drin = mitPlatz.filter((w) => w.y === y).sort((a, b) => (a.x ?? 0) - (b.x ?? 0));
    return { hoehe: Math.max(...drin.map((w) => w.hoehe)), kacheln: drin.map((w) => ({ widget_id: w.id, breite: w.breite })) };
  });
  return anhaengen(ordnen(reihen, widgets), liste.filter((w) => w.y == null).map((w) => w.id), widgets);
}

/** Aus der Datenbank: Plätze mit gleichem y bilden eine Reihe. */
export function ausPlaetzen(plaetze, widgets) {
  const bekannt = plaetze.filter((p) => widgets.some((w) => w.id === p.widget_id));
  const ys = [...new Set(bekannt.map((p) => p.y))].sort((a, b) => a - b);
  return ordnen(ys.map((y) => {
    const drin = bekannt.filter((p) => p.y === y).sort((a, b) => a.x - b.x);
    return { hoehe: Math.max(...drin.map((p) => p.hoehe)), kacheln: drin.map((p) => ({ widget_id: p.widget_id, breite: p.breite })) };
  }), widgets);
}

/** Für die Datenbank: echte Plätze ausrechnen. */
export function zuPlaetzen(reihen) {
  const plaetze = [];
  let y = 0;
  for (const r of reihen) {
    let x = 0;
    for (const k of r.kacheln) {
      plaetze.push({ widget_id: k.widget_id, x, y, breite: k.breite, hoehe: r.hoehe });
      x += k.breite;
    }
    y += r.hoehe;
  }
  return plaetze;
}

export const ohne = (reihen, id, widgets) =>
  ordnen(reihen.map((r) => ({ ...r, kacheln: r.kacheln.filter((k) => k.widget_id !== id) })), widgets);

/**
 * Setzt eine Kachel an ein Ziel. Das Ziel ist über eine andere Kachel (anker) beschrieben,
 * damit es auch nach dem Umbauen der Reihen eindeutig bleibt:
 *   { art: "in", anker, pos }    in die Reihe des Ankers an Stelle pos
 *   { art: "vor" | "nach", anker } als neue Reihe vor/nach der Reihe des Ankers
 *   { art: "ende" }              als neue Reihe ganz unten
 */
export function einsetzen(reihen, kachel, hoehe, ziel, widgets) {
  const neu = reihen.map((r) => ({ ...r, kacheln: [...r.kacheln] }));
  const i = ziel.anker ? neu.findIndex((r) => r.kacheln.some((k) => k.widget_id === ziel.anker)) : -1;
  if (ziel.art === "in" && i >= 0) {
    neu[i].kacheln.splice(ziel.pos, 0, kachel);
    neu[i].hoehe = Math.max(neu[i].hoehe, metaVon(widgets, kachel.widget_id).min_hoehe ?? 1);
  } else {
    const stelle = ziel.art === "vor" && i >= 0 ? i : ziel.art === "nach" && i >= 0 ? i + 1 : neu.length;
    neu.splice(stelle, 0, { hoehe, kacheln: [{ ...kachel, breite: SPALTEN }] });
  }
  return ordnen(neu, widgets);
}

export const gesamtHoehe = (reihen) => reihen.reduce((s, r) => s + r.hoehe, 0);
export const alleIds = (reihen) => reihen.flatMap((r) => r.kacheln.map((k) => k.widget_id));
