#!/bin/bash
# Backup der Datenbank, läuft im Container "backup" (siehe docker-compose.yml).
#
#   ohne Angabe      jede Nacht um 3 Uhr sichern, die letzten BACKUP_ANZAHL Dateien behalten
#   jetzt            sofort einmal sichern:     docker compose run --rm backup jetzt
#   zurueck DATEI    Backup zurückspielen:      docker compose run --rm backup zurueck sonnenstand_2026-12-15_0300.sql.gz
#
# Die Dateien liegen im Ordner backups/ neben docker-compose.yml. Für echte Sicherheit
# zusätzlich regelmäßig auf einen anderen Rechner kopieren.
set -euo pipefail
export MYSQL_PWD="${PV_DB_PASSWORT:-pv}"
ANZAHL="${BACKUP_ANZAHL:-14}"

sichern() {
  local datei="/backups/sonnenstand_$(date +%Y-%m-%d_%H%M).sql.gz"
  mariadb-dump -h db -u pv --single-transaction --routines --events pv | gzip > "$datei.tmp"
  mv "$datei.tmp" "$datei"
  echo "Backup gespeichert: backups/$(basename "$datei") ($(du -h "$datei" | cut -f1))"
  ls -1t /backups/sonnenstand_*.sql.gz | tail -n +"$((ANZAHL + 1))" | xargs -r rm --
}

case "${1:-}" in
  jetzt)
    sichern ;;
  zurueck)
    datei="/backups/$(basename "${2:?Dateiname aus dem Ordner backups/ angeben}")"
    [ -f "$datei" ] || { echo "Datei $datei gibt es nicht"; exit 1; }
    echo "Spiele $datei zurück, die jetzigen Daten werden ersetzt ..."
    gunzip -c "$datei" | mariadb -h db -u pv pv
    echo "Fertig. Sammler und API am besten neu starten: docker compose restart sammler api" ;;
  *)
    echo "Backup läuft jede Nacht um 3 Uhr, behalten werden die letzten $ANZAHL"
    while true; do
      sleep "$(( $(date -d 'tomorrow 03:00' +%s) - $(date +%s) ))"
      sichern || echo "Backup fehlgeschlagen, nächster Versuch morgen"
    done ;;
esac
