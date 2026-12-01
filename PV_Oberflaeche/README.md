# PV-Oberfläche

Ein selbst gehostetes Dashboard für PV-Anlagen aus frei bearbeitbaren Widgets. Es liest den Wechselrichter über die **Fronius Solar API V1** aus, speichert alle Messwerte in einer **PostgreSQL**-Datenbank und gibt sie über eine offene REST-API wieder heraus.

Zielgruppe: junge Entwickler und Technikinteressierte, die ihre PV-Daten verstehen und frei weiterverwenden wollen.

![Dashboard im Farbschema Nacht](bilder/dashboard_nacht.png)

## Starten

Am einfachsten mit Docker, ein Befehl startet Datenbank und App:

```bash
docker compose up
```

Ohne Docker für die App (Datenbank trotzdem als Server): Python 3.12, ein laufender PostgreSQL-Server und ein erreichbarer Wechselrichter oder der PV-Emulator (Standard: `http://localhost:8080`).

```bash
docker compose up -d db          # nur die Datenbank starten (oder eine eigene PostgreSQL-Installation)
pip install -r requirements.txt
python start.py
```

Dann im Browser **http://localhost:8000** öffnen. Beim ersten Start erscheint das Startfenster, in dem man Widgets, Farben und Strompreise wählt. Die API-Dokumentation zum Ausprobieren liegt unter **http://localhost:8000/docs**.

Andere Adressen über Umgebungsvariablen (Windows: `set`, sonst `export`):

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `PV_URL` | `http://localhost:8080` | Wechselrichter bzw. PV-Emulator |
| `PV_DATENBANK` | `postgresql://pv:pv@localhost:5432/pv` | PostgreSQL-Server, kann auch auf einem anderen Rechner laufen |

## Aufbau

```
Wechselrichter / PV-Emulator  ──GET alle 10 s──▶  Sammler (Python)  ──▶  PostgreSQL-Server
                                                                              │
Browser: Dashboard + Widgets (je ein iframe)  ◀──JSON──  API-Server (FastAPI) ◀┘
Eigene Skripte (Python, Excel, …)             ◀──JSON/CSV──┘
```

| Ordner / Datei | Inhalt |
| --- | --- |
| `backend/sammler.py` | Fragt die Solar API ab, speichert 5-Minuten-Werte, lädt beim Start die letzten 14 Tage aus dem Archiv nach |
| `backend/db.py` | Verbindung zu PostgreSQL, legt die 7 Tabellen an (siehe ER-Diagramm) |
| `backend/api.py` | REST-API unter `/api/v1/…`, liefert Oberfläche und Widgets aus |
| `frontend/` | Dashboard (Raster mit gridstack.js), Startfenster, Farbschemas |
| `widgets/` | Die 8 mitgelieferten Widgets, `pv-widget.js` als Hilfsbibliothek und `_vorlage/` für eigene Widgets |
| `start.py` | Startet Sammler und API-Server zusammen |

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

## Eigenes Widget bauen

1. Ordner `widgets/_vorlage` kopieren und umbenennen, z. B. `widgets/autarkie` (ohne `_` am Anfang).
2. In `widget.json` Name, Beschreibung und Größe eintragen.
3. In `index.html` den Inhalt bauen. Daten kommen über `PV.api("/live")`, Farben über `var(--pv)`, `var(--einspeisung)` usw.
4. Seite neu laden, auf **Anpassen** klicken und das Widget anhaken.

Jedes Widget läuft abgeschottet in einem eigenen iframe: Ein Fehler darin zeigt eine Meldung im Widget, das restliche Dashboard läuft weiter.

## Farben

Im Startfenster gibt es drei fertige Farbschemas (Nacht, Tag, Kontrast für Farbschwäche). Zusätzlich lässt sich jede der sieben Farben einzeln wählen. Jede Energieart hat dabei überall dieselbe Farbe, auch in eigenen Widgets.

![Farbschema Tag](bilder/dashboard_tag.png)
![Startfenster](bilder/startfenster.png)

## Verwendete Bibliotheken

FastAPI, Uvicorn, Requests, psycopg (Python), PostgreSQL 16 sowie [gridstack.js](https://gridstackjs.com/) 10.3.1 und [Chart.js](https://www.chartjs.org/) 4.4.1 (beide MIT-Lizenz, liegen in `frontend/vendor/`, damit alles auch ohne Internet läuft).
