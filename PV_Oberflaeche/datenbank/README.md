# Datenbank

Die Tabellen entstehen aus den nummerierten Dateien in `migrationen/`. Beim Start von Sammler oder API
spielt `backend/db.py` alle Dateien ein, die in dieser Datenbank noch fehlen, und merkt sich jede in der
Tabelle `schema_version`. So kommt eine Änderung auch in einer Datenbank an, die schon Daten hat.

Regeln:

- Eine eingespielte Datei wird nie mehr geändert. Jede Änderung ist eine neue Datei mit der nächsten Nummer,
  z. B. `002_preise_mit_gueltigkeit.sql`.
- Befehle werden mit `;` getrennt. Kommentare mit `--` sind erlaubt.
- Vor einer Migration auf dem Server ein Backup machen (siehe README, Abschnitt Backup).
- Starten Sammler und API gleichzeitig, spielt nur einer die Dateien ein (Sperre `GET_LOCK` in MariaDB).

Nachsehen, welche Migrationen eingespielt sind:

```sql
SELECT * FROM schema_version;
```
