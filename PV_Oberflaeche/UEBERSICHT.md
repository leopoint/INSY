# sonnenstand – das Projekt auf einen Blick

INSY, 5. Klasse · Stand: 21.12.2026 · Lesezeit: etwa 5 Minuten

**sonnenstand ist ein Dashboard für PV-Anlagen, das auf dem eigenen Rechner oder Server läuft.** Es liest den Wechselrichter aus, speichert alle Messwerte und zeigt sie in frei wählbaren Bausteinen, den Widgets. Wer ein bisschen programmieren kann, baut eigene Widgets direkt im Browser dazu.

![Das Dashboard](bilder/dashboard_himmel.png)

## 0. Für wen?

Für junge Entwickler und Technikinteressierte, die eine PV-Anlage haben (oder ihre Eltern) und mit den Daten mehr machen wollen, als die App des Herstellers erlaubt.

## 1. Was ist anders als bei anderen?

Die Portale von Fronius, SMA oder Huawei sind fertig, aber geschlossen: Die Daten liegen in der Cloud des Herstellers. Offene Lösungen wie Grafana können alles, brauchen aber Stunden zum Einrichten. **sonnenstand ist fertig und offen zugleich.**

| Das kann es | So funktioniert es |
| --- | --- |
| Startfenster | Beim ersten Start wählt man Widgets, Farben und den eigenen Strompreis. |
| 10 fertige Widgets | Sonnenbogen, Energiefluss, Batterie, Gespartes Geld, Autarkie, Tagesverlauf, Ertrag, Heute erzeugt, Status und Datenexport |
| Bearbeitungsmodus | Widgets verschieben, vergrößern, entfernen und hinzufügen. Sonst ist das Dashboard gesperrt. |
| Entwicklermodus | Eigene Widgets im Browser schreiben, die Vorschau erscheint sofort. |
| Offene Daten | Jeder Messwert lässt sich als CSV oder JSON herunterladen oder über die API abfragen. |

## 2. Wie ist es aufgebaut?

Das System besteht aus vier Teilen. Jeder hat genau eine Aufgabe.

```mermaid
flowchart LR
    W["<b>Wechselrichter</b><br/>Fronius, Emulator<br/>oder Demo-Anlage"]
    S["<b>1 Sammler</b><br/>fragt alle 10 s ab"]
    D[("<b>2 Datenbank</b><br/>MariaDB oder SQLite")]
    A["<b>3 API</b><br/>gibt die Daten heraus"]
    O["<b>4 Oberfläche</b><br/>Dashboard im Browser"]
    E["Eigene Programme,<br/>Excel, …"]
    W --> S --> D --> A --> O
    A --> E
```

1. Der **Sammler** (Python) fragt den Wechselrichter alle 10 Sekunden ab und speichert die Werte in 5-Minuten-Schritten.
2. Die **Datenbank** hebt alles auf.
3. Die **API** (Python mit FastAPI) ist der einzige Weg zu den Daten. Sie rechnet auch Ertrag, Ersparnis und Autarkie aus.
4. Die **Oberfläche** (Svelte) zeigt das Dashboard. Jedes Widget läuft abgeschottet für sich. Ist eines kaputt, laufen die anderen weiter.

### Jeder Teil ist austauschbar

Zwischen den Teilen gibt es feste Schnittstellen. Sie legen fest, *was* ein Teil können muss, aber nicht *wie*. Deshalb kann man einen Teil ersetzen, ohne den Rest zu ändern:

| Was sich ändert | Was man tut |
| --- | --- |
| Andere Datenbank | Eine Einstellung ändern (MariaDB und SQLite sind fertig) oder eine neue Klasse schreiben |
| Anderer Wechselrichter | Eine Einstellung ändern (Fronius und Demo sind fertig) oder eine neue Klasse schreiben |
| Andere Oberfläche | Zum Beispiel eine Handy-App bauen, die dieselbe API benutzt |

### Was in der Datenbank steht

```mermaid
erDiagram
    anlage ||--o{ messwert : "liefert"
    anlage ||--o| live : "letzte Messung"
    anlage ||--o{ ereignis : "meldet"
    anlage ||--o{ rohantwort : "Originaldaten"
    widget ||--o{ dashboard_platz : "liegt auf"
    einstellung
```

Die wichtigste Tabelle ist `messwert` mit einer Zeile alle 5 Minuten: Leistung, Verbrauch, Netz, Batterie und Energie. Ertrag und Ersparnis werden daraus berechnet und nicht extra gespeichert, damit sich Daten nie widersprechen. `einstellung` enthält Strompreis und Farben und hängt mit keiner anderen Tabelle zusammen.

### Wie gerechnet wird

- **Gespartes Geld** = selbst genutzter Solarstrom × Strompreis + eingespeister Strom × Einspeisetarif
- **Autarkie** = Anteil des Verbrauchs, der nicht aus dem Netz kam

### Drei Entscheidungen, die man erklären können sollte

- **Zeiten in UTC (Weltzeit):** Bei der Umstellung auf Winterzeit gibt es 02:00 bis 03:00 Uhr zweimal. In Ortszeit würde die zweite Stunde die erste überschreiben. Deshalb wird in UTC gespeichert und erst bei der Anzeige in Wiener Zeit umgerechnet.
- **Nummerierte Datenbank-Änderungen (Migrationen):** Jede Änderung an den Tabellen ist eine eigene Datei (`001_…`, `002_…`). Beim Start werden fehlende automatisch eingespielt. So kommt eine Änderung auch in einer Datenbank an, die schon Daten hat.
- **Nur lokal erreichbar:** Startet man es am eigenen PC, sind Datenbank und API nur von diesem Rechner aus erreichbar. Auf einem Server ist nur ein Webserver mit HTTPS offen, und Ändern geht nur mit Passwort. Verbrauchsdaten verraten nämlich, wann jemand zu Hause ist.

## 3. Ausprobieren

Man braucht nur Python 3.12, aber keinen Wechselrichter, kein Docker und keinen Datenbank-Server. Eine eingebaute Demo-Anlage liefert erfundene Werte.

```bash
git clone https://github.com/leopoint/INSY.git
cd INSY/PV_Oberflaeche
pip install -r requirements.txt
python start.py --demo
```

Danach im Browser http://localhost:8000 öffnen. Der Betrieb mit echtem Wechselrichter, Docker oder auf einem Server steht in der [README](README.md).

**Wo liegt was im Code?**

| Ordner | Inhalt |
| --- | --- |
| `backend/sammler.py`, `backend/datenquellen/` | Sammler und Anbindung der Wechselrichter |
| `backend/speicher/`, `datenbank/` | Alles zur Datenbank |
| `backend/api/`, `backend/dienste/` | API und Berechnungen |
| `oberflaeche/` | Dashboard (Quellcode), fertig gebaut in `frontend/` |
| `widgets/` | Ein Ordner je Widget, `_vorlage/` als Start für eigene |
| `tests/` | Automatische Tests |

## 4. Wie wird getestet?

119 automatische Tests prüfen Datenbank, Wechselrichter-Anbindung, Sammler und API. Jeder Datenbank-Test läuft mit MariaDB und mit SQLite und muss dasselbe Ergebnis liefern. Einige Tests achten nur darauf, dass die Teile getrennt bleiben. Bei jedem Hochladen laufen alle Tests automatisch auf GitHub. Gegen den PV-Emulator geprüft: Der Tagesertrag stimmt mit dem Zähler des Wechselrichters überein (7,65 kWh).

## 5. Was ist noch offen?

- Test der Anforderungen mit fremden Personen (zum Beispiel: Läuft es nach Anleitung in unter 10 Minuten?)
- Marketing
- Ein Server, auf dem das Dashboard dauerhaft läuft. Vorbereitet ist alles, nur der Server ist noch nicht ausgesucht.

Der Verlauf des Projekts steht in [FORTSCHRITT.md](FORTSCHRITT.md).
