# Datenbank

Die Tabellen entstehen aus den nummerierten Dateien in `migrationen/mariadb/` und
`migrationen/sqlite/`, für jede Datenbank ein eigener Ordner, weil sich ihr SQL etwas unterscheidet. Beim Start von Sammler oder API
spielt `backend/speicher/` alle Dateien ein, die in dieser Datenbank noch fehlen, und merkt sich jede in der
Tabelle `schema_version`. So kommt eine Änderung auch in einer Datenbank an, die schon Daten hat.

Regeln:

- Eine eingespielte Datei wird nie mehr geändert. Jede Änderung ist eine neue Datei mit der nächsten Nummer,
  z. B. `004_preise_mit_gueltigkeit.sql`.
- Eine Änderung kommt in beide Ordner. Die Tests in `tests/test_speicher.py` prüfen, dass sich beide gleich verhalten.
- Befehle werden mit `;` getrennt. Kommentare mit `--` sind erlaubt.
- Starten Sammler und API gleichzeitig, spielt nur einer die Dateien ein (Sperre `GET_LOCK` in MariaDB).

Nachsehen, welche Migrationen eingespielt sind:

```sql
SELECT * FROM schema_version;
```
