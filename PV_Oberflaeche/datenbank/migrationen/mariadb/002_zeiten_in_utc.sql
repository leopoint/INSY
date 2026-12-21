-- Migration 002: alle Zeiten von Ortszeit auf Weltzeit (UTC) umrechnen.
-- In Ortszeit gibt es bei der Umstellung auf Winterzeit eine Stunde doppelt, dabei gingen Messwerte verloren.
-- Fehlen dem Server die Zeitzonen-Tabellen, liefert CONVERT_TZ NULL. Dann wird eine Stunde abgezogen:
-- Alle Daten vor dieser Migration stammen aus dem Dezember 2026, also aus der Winterzeit (UTC+1).
-- ORDER BY, damit eine Zeile nie auf einen noch belegten Zeitpunkt rückt (Primärschlüssel).
UPDATE messwert
   SET zeit = COALESCE(CONVERT_TZ(zeit, 'Europe/Vienna', 'UTC'), zeit - INTERVAL 1 HOUR)
 ORDER BY anlage_id, zeit;
UPDATE ereignis
   SET zeit = COALESCE(CONVERT_TZ(zeit, 'Europe/Vienna', 'UTC'), zeit - INTERVAL 1 HOUR);
UPDATE rohantwort
   SET zeit = COALESCE(CONVERT_TZ(zeit, 'Europe/Vienna', 'UTC'), zeit - INTERVAL 1 HOUR);
