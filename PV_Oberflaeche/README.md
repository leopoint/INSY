# sonnenstand – PV-Oberfläche

Ein selbst gehostetes Dashboard für PV-Anlagen aus frei bearbeitbaren Widgets. Es liest den Wechselrichter über die **Fronius Solar API V1** aus, speichert alle Messwerte in einer **MariaDB**-Datenbank und gibt sie über eine offene REST-API wieder heraus.

Zielgruppe: junge Entwickler und Technikinteressierte, die ihre PV-Daten verstehen und frei weiterverwenden wollen.

**Kurz erklärt:** [UEBERSICHT.md](UEBERSICHT.md) beschreibt das ganze Projekt auf wenigen Seiten.

![Dashboard im Design Himmel](bilder/dashboard_himmel.png)

## Sofort ausprobieren

Ohne Docker, ohne Wechselrichter und ohne Datenbank-Server, nur mit Python 3.12. Eine erfundene Anlage liefert die Werte, gespeichert wird in einer SQLite-Datei:

```bash
pip install -r requirements.txt
python start.py --demo
```

Danach **http://localhost:8000** öffnen.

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
| `PV_QUELLE` | `fronius` | `fronius` (Wechselrichter oder PV-Emulator) oder `demo` (erfundene Anlage) |
| `PV_URL` | `http://localhost:8080` | Adresse des Wechselrichters bzw. PV-Emulators |
| `PV_DATENBANK` | `mysql://pv:pv@localhost:3306/pv` | MariaDB-Server, kann auf einem anderen Rechner laufen. Oder eine Datei: `sqlite:///daten/pv.db` |
| `PV_ZEITZONE` | `Europe/Vienna` | Ortszeit der Anlage |
| `PV_PORT` | `8000` | Port von `start.py` |
| `PV_HOST` | `127.0.0.1` | Wer `start.py` erreicht: nur dieser Rechner. `0.0.0.0` öffnet es fürs ganze Netzwerk |
| `PV_FREIGABE` | `127.0.0.1` | Dasselbe für die Oberfläche in Docker. Datenbank und API bleiben immer nur lokal |
| `PV_OBERFLAECHE` | `frontend/` | `0` heißt: die API liefert keine Oberfläche aus (die kommt dann von einem eigenen Webserver) |
| `PV_ENTWICKLER` | `1` | `0` schaltet das Speichern im Entwicklermodus ab (wenn das Dashboard aus dem Internet erreichbar ist) |

## Aufbau: vier unabhängige Teile

Das Projekt besteht aus vier Teilen, die nur über feste Schnittstellen miteinander reden. Jeder Teil lässt sich deshalb einzeln ändern, neu starten oder austauschen, ohne die anderen anzufassen.

```
Wechselrichter, PV-Emulator oder Demo-Anlage
        │  Vertrag „Datenquelle“ (backend/datenquellen/)
        ▼
   ① Sammler ─── Vertrag „Speicher“ ───▶ ② Datenbank ◀─── Vertrag „Speicher“ ─── ③ API (FastAPI)
                 (backend/speicher/)      MariaDB oder SQLite                         │  HTTP /api/v1 (JSON, CSV)
                                                                                      ▼
                                               ④ Oberfläche (Svelte, Widgets)   Eigene Skripte, Excel, …
```

| Teil | Ordner | Schnittstelle nach außen | Container |
| --- | --- | --- | --- |
| ① Sammler | `backend/sammler.py`, `backend/datenquellen/` | liest über den Vertrag Datenquelle, schreibt über den Vertrag Speicher | `sammler` |
| ② Datenbank | `backend/speicher/`, `datenbank/migrationen/` | 8 Tabellen als nummerierte Migrationen, nur `backend/speicher/` enthält SQL | `db` |
| ③ API | `backend/api/`, `backend/dienste/` (Rechnungen) | REST unter `/api/v1/…`, Doku unter `/docs`, liefert auch die Widget-Dateien | `api` (Port 8001) |
| ④ Oberfläche | `oberflaeche/` (Quelle), `frontend/` (fertig gebaut), `widgets/` | ruft nur die API über HTTP auf, kennt die Datenbank nicht | `oberflaeche` (Port 8000) |

### Was man austauschen kann

| Was | Was man dafür tut | Was gleich bleibt |
| --- | --- | --- |
| **Datenbank wechseln** | `PV_DATENBANK=sqlite:///daten/pv.db` statt `mysql://…` | Sammler, API, Oberfläche, Widgets |
| **Weitere Datenbank anschließen** | Eine Klasse nach `backend/speicher/vertrag.py` schreiben und in `speicher/__init__.py` eintragen | alles andere |
| **Gerät wechseln** | `PV_QUELLE=demo` statt `fronius` | alles andere |
| **Weitere Marke anschließen** | Eine Klasse mit drei Methoden nach `backend/datenquellen/vertrag.py` schreiben und in `datenquellen/__init__.py` eintragen | alles andere |
| **Oberfläche ersetzen** | Eine beliebige andere Oberfläche bauen (z. B. Handy-App), die `/api/v1` benutzt, `PV_OBERFLAECHE` zeigt auf ihren Ordner | Sammler, Datenbank, API |

Beim Wechsel der Datenbank ziehen die alten Messwerte nicht mit um. Der Sammler lädt aber die letzten 14 Tage aus dem Archiv des Wechselrichters nach.

Alle Zeiten werden in UTC gespeichert und erst bei der Ausgabe in Ortszeit umgerechnet (`backend/zeit.py`). So geht bei der Umstellung auf Winterzeit keine Stunde verloren.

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

## Datenbank ändern

Die Tabellen entstehen aus nummerierten Dateien in `datenbank/migrationen/mariadb/` (für SQLite in `datenbank/migrationen/sqlite/`). Beim Start spielen Sammler oder API fehlende Dateien automatisch ein und merken sich das in der Tabelle `schema_version`. Eine neue Spalte ist deshalb eine neue Datei mit der nächsten Nummer, eine eingespielte Datei wird nie mehr geändert. Details in `datenbank/README.md`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest                                                   # nur SQLite
PV_TEST_MARIADB=mysql://root:test@localhost:3307/test pytest   # beide Datenbanken
```

Achtung: Die Datenbank in `PV_TEST_MARIADB` wird vor jedem Test geleert, also nie die echte angeben. Eine leere zum Testen startet `docker run -d -p 3307:3306 -e MARIADB_ROOT_PASSWORD=test -e MARIADB_DATABASE=test mariadb:11.8` (läuft dort schon eine Datenbank auf 3307, einen anderen Port nehmen).

| Datei | Prüft |
| --- | --- |
| `tests/test_speicher.py` | Vertrag Speicher: Jeder Test läuft mit SQLite und mit MariaDB und muss dasselbe Ergebnis liefern |
| `tests/test_datenquellen.py` | Vertrag Datenquelle: Fronius und Demo |
| `tests/test_sammler.py` | Zählerstände, Lücken, Ausfälle, Zeitumstellung |
| `tests/test_api.py` | Alle Endpunkte |
| `tests/test_trennung.py` | Schlägt an, sobald ein Teil eine Abkürzung an den Schnittstellen vorbei nimmt |

## API (Auszug)

| Endpunkt | Liefert |
| --- | --- |
| `GET /api/v1/live` | Aktuelle Leistungen: PV, Haus, Netz, Batterie, Ladestand |
| `GET /api/v1/status` | Zustand des Wechselrichters, letzter Kontakt, letzte Ereignisse |
| `GET /api/v1/messwerte?von=2026-11-30&bis=2026-12-01` | 5-Minuten-Werte eines Zeitraums |
| `GET /api/v1/ertrag?periode=tag\|monat\|jahr` | Erzeugte kWh je Periode |
| `GET /api/v1/kennzahlen?von=…&bis=…` | Autarkie, Eigenverbrauch und Ersparnis eines Zeitraums |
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

FastAPI, Uvicorn, Requests, PyMySQL, tzdata (Python), zum Testen pytest, httpx und ruff, MariaDB 11. Auf dem Server: nginx und Caddy (HTTPS). Oberfläche: Svelte 5 mit Vite 6, Code-Editor [CodeMirror 6](https://codemirror.net/). In Widgets: [Chart.js](https://www.chartjs.org/) 4.4.1 (liegt in `widgets/_bibliothek/`, damit alles auch ohne Internet läuft). Alles steht unter freien Lizenzen (meist MIT, BSD oder Apache, MariaDB unter GPL).
