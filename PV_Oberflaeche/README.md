# sonnenstand – PV-Oberfläche

Ein selbst gehostetes Dashboard für PV-Anlagen aus frei bearbeitbaren Widgets. Es liest den Wechselrichter über die **Fronius Solar API V1** aus, speichert alle Messwerte in einer **MariaDB**-Datenbank und gibt sie über eine offene REST-API wieder heraus.

Zielgruppe: junge Entwickler und Technikinteressierte, die ihre PV-Daten verstehen und frei weiterverwenden wollen.

![Dashboard im Design Himmel](bilder/dashboard_himmel.png)

## Starten

Am einfachsten mit Docker. Ein Befehl startet alle vier Teile (Datenbank, Sammler, API, Oberfläche), jeden in seinem eigenen Container:

```bash
docker compose up -d
```

Ohne Docker für die App (Datenbank trotzdem als Server): Python 3.12, ein laufender MariaDB-Server und ein erreichbarer Wechselrichter oder der PV-Emulator (Standard: `http://localhost:8080`). `start.py` startet Sammler, API und Oberfläche zusammen in einem Prozess, praktisch zum Entwickeln:

```bash
docker compose up -d db          # nur die Datenbank starten (oder eine eigene MariaDB, z. B. aus XAMPP)
pip install -r requirements.txt
python start.py
```

Dann im Browser **http://localhost:8000** öffnen. Beim ersten Start erscheint das Startfenster, in dem man Widgets, Farben und Strompreise wählt (später über **Farben** wieder erreichbar). Die API-Dokumentation zum Ausprobieren liegt unter **http://localhost:8000/docs**.

Andere Adressen über Umgebungsvariablen (Windows: `set`, sonst `export`):

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `PV_URL` | `http://localhost:8080` | Wechselrichter bzw. PV-Emulator |
| `PV_DATENBANK` | `mysql://pv:pv@localhost:3306/pv` | MariaDB-Server (MySQL geht auch), kann auf einem anderen Rechner laufen |
| `PV_OBERFLAECHE` | `frontend/` | `0` heißt: die API liefert keine Oberfläche aus (die kommt dann von einem eigenen Webserver) |
| `PV_ENTWICKLER` | `1` | `0` schaltet das Speichern im Entwicklermodus ab (wenn das Dashboard aus dem Internet erreichbar ist) |

## Aufbau: vier unabhängige Teile

Das Projekt besteht aus vier Teilen, die nur über feste Schnittstellen miteinander reden. Jeder Teil lässt sich deshalb einzeln ändern, neu starten oder austauschen, ohne die anderen anzufassen.

```
Wechselrichter / PV-Emulator
        │  Solar API V1, alle 10 s
        ▼
   ① Sammler ──── db.py ────▶ ② Datenbank (MariaDB)    ◀──── db.py ──── ③ API (FastAPI)
                               Tabellen: datenbank/migrationen/            │  HTTP /api/v1 (JSON, CSV)
                                                                           ▼
                                    ④ Oberfläche (Svelte, Widgets)   Eigene Skripte, Excel, …
```

| Teil | Ordner | Schnittstelle nach außen | Container |
| --- | --- | --- | --- |
| ① Sammler | `backend/sammler.py` | schreibt nur über die Funktionen in `backend/db.py` | `sammler` |
| ② Datenbank | `datenbank/migrationen/` | 7 Tabellen (siehe ER-Diagramm) als nummerierte Migrationen, nur `db.py` enthält SQL | `db` |
| ③ API | `backend/api.py` | REST unter `/api/v1/…`, Doku unter `/docs`, liefert auch die Widget-Dateien | `api` (Port 8001) |
| ④ Oberfläche | `oberflaeche/` (Quelle), `frontend/` (fertig gebaut), `widgets/` | ruft nur die API über HTTP auf, kennt die Datenbank nicht | `oberflaeche` (Port 8000) |

Was das in der Praxis heißt:

- **Oberfläche ändern:** Nur `oberflaeche/` bearbeiten und neu bauen. Datenbank, Sammler und API laufen weiter. Man könnte die Oberfläche auch komplett durch eine andere ersetzen (z. B. eine Handy-App), solange sie `/api/v1` benutzt.
- **Datenbank ändern oder umziehen:** Tabellen entstehen aus den nummerierten Dateien in `datenbank/migrationen/` (neue Spalte = neue Datei, siehe `datenbank/README.md`), alle Abfragen in `backend/db.py`. Sammler und API merken davon nichts, solange die Funktionen in `db.py` gleich heißen. Die Adresse kommt aus `PV_DATENBANK`, die Datenbank kann also auf einem eigenen Server liegen.
- **Anderen Wechselrichter anbinden:** Nur `sammler.py` ändern. API und Oberfläche bleiben gleich.
- **Einen Teil neu starten:** `docker compose up -d --build api` (oder `sammler`, `oberflaeche`). Die anderen Container laufen weiter.

| Weitere Dateien | Inhalt |
| --- | --- |
| `oberflaeche/nginx.conf` | Webserver der Oberfläche, leitet `/api/` und `/widgets/` an die API weiter |
| `widgets/` | Die mitgelieferten Widgets, `pv-widget.js` als Hilfsbibliothek, `_vorlage/` für eigene Widgets, `_bibliothek/` für Chart.js |
| `start.py` | Startet Sammler, API und Oberfläche in einem Prozess (ohne Docker, zum Entwickeln) |

## Auf einem Server betreiben

Damit das Dashboard nicht auf dem eigenen PC laufen muss, kommt alles auf einen Linux-Server mit Docker (Schulserver, gemieteter Server oder Raspberry Pi). Die Datei `server/docker-compose.server.yml` ergänzt dafür:

- **Caddy** als einziger Zugang von außen, mit HTTPS-Zertifikat von Let's Encrypt (automatisch).
- **Ansehen darf jeder, Ändern nur mit Passwort:** Bearbeiten, Farben und Entwicklermodus fragen nach Benutzer und Passwort.
- Datenbank, API und Oberfläche sind von außen nicht erreichbar, die Datenbank bekommt ein eigenes Passwort.
- Der **PV-Emulator** läuft als eigener Container mit (für Schule und Vorführung).

Einrichten auf dem Server:

```bash
git clone https://github.com/leopoint/INSY.git && cd INSY/PV_Oberflaeche
# PV-Emulator-Ordner nach PV_Oberflaeche/pv-emulator kopieren (wird nicht ins Git hochgeladen)
cp .env.beispiel .env          # Adresse, Datenbank-Passwort und Bearbeiten-Passwort eintragen
docker compose up -d
```

Die Datei `.env` erklärt jeden Eintrag. Wichtig: Das Datenbank-Passwort gilt ab dem ersten Start. Wer es später ändert, muss die Datenbank neu anlegen (`docker compose down -v`, löscht alle Daten).

Mit einem echten Wechselrichter: Der ist meist nur im Heimnetz erreichbar. Dann läuft nur der Sammler zu Hause (z. B. auf einem Raspberry Pi mit `python backend/sammler.py` und `PV_DATENBANK` auf den Server), alles andere bleibt auf dem Server. Dafür muss in `server/docker-compose.server.yml` der Datenbank-Port 3306 wieder freigegeben werden, am besten nur für die eigene IP-Adresse.

## Backup

Der Container `backup` sichert die Datenbank jede Nacht um 3 Uhr in den Ordner `backups/` und behält die letzten 14 Sicherungen (`PV_BACKUP_ANZAHL`). Für echte Sicherheit die Dateien zusätzlich auf einen anderen Rechner kopieren.

```bash
docker compose run --rm backup jetzt                                        # sofort sichern
docker compose run --rm backup zurueck sonnenstand_2026-12-15_0300.sql.gz   # zurückspielen
docker compose restart sammler api
```

## Datenbank ändern

Die Tabellen entstehen aus nummerierten Dateien in `datenbank/migrationen/`. Beim Start spielen Sammler oder API fehlende Dateien automatisch ein und merken sich das in der Tabelle `schema_version`. Eine neue Spalte ist deshalb eine neue Datei (`002_….sql`), eine eingespielte Datei wird nie mehr geändert. Details in `datenbank/README.md`.

## API (Auszug)

| Endpunkt | Liefert |
| --- | --- |
| `GET /api/v1/live` | Aktuelle Leistungen: PV, Haus, Netz, Batterie, Ladestand |
| `GET /api/v1/status` | Zustand des Wechselrichters, letzter Kontakt, letzte Ereignisse |
| `GET /api/v1/messwerte?von=2026-11-30&bis=2026-12-01` | 5-Minuten-Werte eines Zeitraums |
| `GET /api/v1/ertrag?periode=tag\|monat\|jahr` | Erzeugte kWh je Periode |
| `GET /api/v1/ersparnis` | Gespartes Geld heute, im Monat, im Jahr |
| `GET /api/v1/export?von=…&bis=…&format=csv\|json` | Download |

Beispiel in Python:

```python
import requests
print(requests.get("http://localhost:8000/api/v1/live").json()["pv_w"])
```

## Widget vergrößern

Ein Tipp auf eine freie Stelle in einem Widget (oder auf seinen Namen) lässt die Kachel weich auf fast Fenstergröße wachsen. Der Inhalt wird mitskaliert und bleibt scharf, Diagramme werden neu gezeichnet. Knöpfe und Eingabefelder im Widget funktionieren weiter normal und vergrößern nichts. Zurück geht es mit **Esc**, mit **×** oder mit einem Klick daneben. Eigene Widgets können das automatisch, sobald sie `pv-widget.js` einbinden.

Sicherheit: Widgets laufen in einem abgeschotteten iframe ohne Zugriff auf das Dashboard. Zusätzlich schickt die API für alle Widget-Dateien den Header `Content-Security-Policy: sandbox`. Damit bleibt ein Widget auch dann abgeschottet, wenn man es direkt im Browser oder als Popup öffnet, und kann nie mit der Anmeldung des Dashboards etwas ändern.

Ist das Fenster zu klein für alle Kacheln, lässt sich das Dashboard scrollen, statt etwas abzuschneiden.

## Bearbeiten

Normal ist das Dashboard gesperrt, damit nichts aus Versehen verrutscht. **Bearbeiten** schaltet um:

- Kachel überall anfassen und ziehen: in eine Reihe hinein (die Reihe teilt sich die Breite) oder an den oberen/unteren Rand einer Reihe (eigene neue Reihe).
- Griff rechts verschiebt die Grenze zur Nachbarkachel, Griff unten ändert die Höhe der ganzen Reihe.
- `×` entfernt eine Kachel, **+ Widget** fügt eine hinzu, **Standard-Anordnung** stellt den Ausgangszustand her.
- **Fertig** speichert, **Abbrechen** (oder Esc) verwirft alles seit dem Klick auf Bearbeiten.

Jede Reihe ist immer genau 12 Spalten breit, es entstehen also keine Lücken. Die Zeilenhöhe passt sich dem Fenster an, sodass alles auf einen Bildschirm passt. Widgets scrollen nie: Ist der Inhalt zu groß, verkleinert er sich selbst.

## Eigenes Widget bauen (Entwicklermodus)

1. Oben auf **Entwickler** klicken, einen Namen eingeben (z. B. `autarkie`) und **+ Neu**.
2. Links im Editor `index.html` bauen, rechts erscheint sofort die Vorschau. Ein Klick auf ein Datenfeld (z. B. `pv_w`) oder eine Farbe (`--pv`) fügt es in den Code ein.
3. In `widget.json` Name, Größe (`breite` 1–12, `hoehe` in Zeilen) und Mindestgröße (`min_breite`, `min_hoehe`) eintragen.
4. **Speichern** (Strg+S) und **Ins Dashboard**.

Mitgelieferte Widgets bleiben unverändert, lassen sich aber mit **Als Kopie bearbeiten** weiterbauen. Ohne Browser geht es auch: `widgets/_vorlage` kopieren, umbenennen (ohne `_` am Anfang) und die Dateien bearbeiten.

Jedes Widget läuft abgeschottet in einem eigenen iframe: Ein Fehler darin zeigt eine Meldung im Widget, das restliche Dashboard läuft weiter.

## Oberfläche weiterentwickeln

Die Oberfläche ist in [Svelte](https://svelte.dev/) geschrieben. Nur wer sie ändern will, braucht Node.js:

```bash
cd oberflaeche
npm install
npm run dev      # http://localhost:5173 mit Sofort-Neuladen, Daten vom laufenden python start.py
npm run build    # baut nach ../frontend, das danach committet wird
```

## Aussehen und Farben

Das Design heißt **Himmel**: Das Dashboard liegt auf einem Himmelsverlauf, die Kacheln sind halb durchsichtig wie Glas. Ganz oben zeigt das Widget **Sonnenbogen** die Sonne auf ihrem echten Tagesbogen (aus Datum und Standort berechnet, im Winter flacher als im Sommer), darunter die Erzeugung von heute und einen Satz in Klartext, z. B. „Die Sonne deckt gerade 20 % deines Verbrauchs“.

Im Startfenster (später über **Farben**) gibt es drei fertige Farbschemas: Himmel, Nacht und Kontrast (für Farbschwäche). Zusätzlich lässt sich jede der acht Farben einzeln wählen. Jede Energieart hat dabei überall dieselbe Farbe, auch in eigenen Widgets.

![Farbschema Nacht](bilder/dashboard_nacht.png)
![Startfenster](bilder/startfenster.png)
![Bearbeitungsmodus](bilder/bearbeiten.png)
![Entwicklermodus](bilder/entwickler.png)

## Verwendete Bibliotheken

FastAPI, Uvicorn, Requests, PyMySQL (Python), MariaDB 11. Auf dem Server: nginx und Caddy (HTTPS). Oberfläche: Svelte 5 mit Vite 6, Code-Editor [CodeMirror 6](https://codemirror.net/). In Widgets: [Chart.js](https://www.chartjs.org/) 4.4.1 (liegt in `widgets/_bibliothek/`, damit alles auch ohne Internet läuft). Alle MIT-Lizenz.
