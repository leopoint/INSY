// Alle Daten gehen über die REST-API unter /api/v1 (dieselbe, die auch Widgets und eigene Skripte nutzen).
export async function api(pfad, methode = "GET", daten) {
  const optionen = { method: methode };
  if (daten !== undefined) {
    optionen.headers = { "Content-Type": "application/json" };
    optionen.body = JSON.stringify(daten);
  }
  const antwort = await fetch(`/api/v1${pfad}`, optionen);
  if (!antwort.ok) {
    let text = `${pfad}: ${antwort.status}`;
    try {
      const inhalt = await antwort.json();
      if (inhalt.detail) text = typeof inhalt.detail === "string" ? inhalt.detail : JSON.stringify(inhalt.detail);
    } catch { /* keine JSON-Antwort */ }
    throw new Error(text);
  }
  return antwort.json();
}
