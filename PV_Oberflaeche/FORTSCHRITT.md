# Arbeitsfortschritt – PV-Oberfläche (INSY, 5. Klasse)

Diese Datei wird laufend aktualisiert und zeigt den Stand des Projekts.

- **Projekt (Code):** https://github.com/leopoint/INSY/tree/main/PV_Oberflaeche

## Stand

| Teil | Inhalt | Status |
|------|--------|--------|
| 0 | Zielgruppe: junge Entwickler und Technikinteressierte | ✅ fertig |
| 1 | Anforderungen (Muss/Soll/Kann mit Prüfkriterien), Marktvergleich, User Stories | ✅ fertig |
| 2 | Architektur, Technologien, Datenbanklayout, ER-Diagramm, Gestaltung | ✅ fertig |
| 3 | Implementierung: Sammler, API, MariaDB, Oberfläche in Svelte mit Startfenster, Bearbeitungs- und Entwicklermodus, 8 Widgets, Farbschemas | ✅ fertig |
| 4 | Testen | offen |
| 5 | Marketing | offen |

## Verlauf

- **01.12.2026** – Zielgruppe festgelegt: junge Entwickler und Technikinteressierte, die ihre PV-Daten frei verwenden wollen. Marktvergleich mit Fronius Solar.web, SMA Sunny Portal, Huawei FusionSolar und Open-Source-Lösungen. Ergebnis: Herstellerportale sind fertig, aber geschlossen, Open-Source-Lösungen offen, aber aufwendig. Unser Produkt soll beides verbinden.
- **01.12.2026** – Anforderungen definiert: 8 Basis-Anforderungen (M1–M8) und ein Widget-System (W0–W8) mit Startfenster, in dem man Widgets und Farben wählt. Jede Anforderung hat ein Prüfkriterium für den späteren Test.
- **01.12.2026** – Datenquelle geklärt: Der PV-Emulator spricht die Fronius Solar API V1 und spielt Daten einer Fronius Symo GEN24 8.0 Plus mit Smart Meter und Batterie ab.
- **01.12.2026** – Architektur festgelegt: Python mit FastAPI, eine Datenbank mit 7 Tabellen, Oberfläche in HTML/JavaScript, jedes Widget in einem eigenen iframe.
- **01.12.2026** – Erste Version implementiert und gegen den Emulator geprüft. Der Sammler speichert 5-Minuten-Werte und lädt beim Start die letzten 14 Tage nach. Die API bietet Live-Werte, Status, Messwerte, Ertrag, Ersparnis und Export. Das Dashboard hat ein Startfenster, 8 Widgets, drei Farbschemas mit frei wählbaren Farben und eine Handy-Ansicht. Geprüft: Der Tagesertrag stimmt mit dem Zähler des Wechselrichters überein (3,19 kWh), ein fehlerhaftes Widget zeigt seine Fehlermeldung, ohne die anderen zu stören.
- **01.12.2026** – Datenbank von SQLite (eine Datei) auf PostgreSQL umgestellt. PostgreSQL läuft als eigener Server, Sammler und API greifen gleichzeitig darauf zu, und die Datenbank kann auf einem anderen Rechner liegen. Mit `docker compose up` starten Datenbank und App zusammen. Die 7 Tabellen sind gleich geblieben, Zeitpunkte sind jetzt echte Zeitstempel und die Rohdaten werden als JSON gespeichert.
- **01.12.2026** – Oberfläche mit Svelte neu gebaut. Das Dashboard ist jetzt normal gesperrt und hat einen Bearbeitungsmodus. Die Kacheln liegen in Reihen, die immer die ganze Breite füllen, deshalb entstehen beim Verschieben keine Lücken mehr. Das Ziehen hakt nicht mehr, weil im Bearbeitungsmodus eine Fläche über jedem Widget liegt. Alles passt ohne Scrollen auf einen Bildschirm, und Widgets verkleinern ihren Inhalt selbst, statt Scrollbalken zu zeigen. Neu ist der Entwicklermodus: Man schreibt eigene Widgets direkt im Browser, sieht sofort eine Vorschau und speichert sie über die API. Mitgelieferte Widgets bleiben geschützt und können nur als Kopie geändert werden. Dazu gibt es vier Design-Entwürfe (Leitstand, Himmel, Zeitung, Terminal), aus denen das endgültige Aussehen gewählt wird.
- **15.12.2026** – Design „Himmel“ gewählt und umgesetzt. Das Dashboard heißt jetzt „sonnenstand“ und liegt auf einem Himmelsverlauf mit halb durchsichtigen Kacheln. Neu ist das Widget „Sonnenbogen“: Es zeigt die Sonne auf ihrem echten Tagesbogen, der aus Datum und Standort berechnet wird, darunter die Erzeugung des Tages und einen Satz in Klartext, was gerade passiert. Alle anderen Widgets wurden an das Design angepasst, und das Farbschema Nacht funktioniert mit demselben Aufbau.
- **15.12.2026** – Projekt in vier unabhängige Teile getrennt: Sammler, Datenbank, API und Oberfläche. Damit lässt sich bei einem größeren Projekt jeder Teil einzeln ändern, ohne die anderen anzufassen. Alle Datenbankabfragen stehen jetzt an einer einzigen Stelle, und die Tabellen sind in einer eigenen Datei beschrieben. Die Oberfläche kennt die Datenbank nicht mehr, sie holt alle Daten nur über die REST-API. Mit Docker läuft jeder Teil in einem eigenen Container und kann allein neu gestartet werden. Geprüft: Alle vier Container laufen zusammen, die API funktioniert auch ohne Oberfläche, der Sammler auch ohne API, und ein Neustart des Sammlers lässt die anderen Teile weiterlaufen.
- **15.12.2026** – Datenbank von PostgreSQL auf MariaDB umgestellt. Weil seit der Trennung alle Abfragen an einer Stelle stehen, mussten nur diese Datei und die Tabellenbeschreibung angepasst werden. Sammler, API und Oberfläche blieben unverändert. Die 7 Tabellen und das ER-Diagramm sind gleich geblieben. Geprüft: Alle Schnittstellen liefern dieselben Werte wie vorher.
- **15.12.2026** – Betrieb auf einem Server vorbereitet, damit das Dashboard nicht mehr auf dem eigenen PC laufen muss. Von außen ist nur ein Webserver mit HTTPS erreichbar. Ansehen darf jeder, Ändern geht nur mit Passwort. Der PV-Emulator läuft als eigener Container mit. Geprüft: Ohne Passwort wird jede Änderung abgelehnt, mit Passwort gespeichert.
- **15.12.2026** – Widgets lassen sich durch Antippen vergrößern. Die Kachel wächst auf fast Fenstergröße, der Inhalt wird mitskaliert und Knöpfe im Widget funktionieren weiter. Ist das Fenster zu klein für alle Kacheln, kann man jetzt scrollen, statt dass unten etwas abgeschnitten wird.
- **15.12.2026** – Recherche, wie das Projekt zukunftssicher bleibt. Ergebnis: Der Aufbau passt, aber einige Grundlagen sollten vor neuen Funktionen stimmen. Die ersten drei davon sind umgesetzt. Erstens werden Änderungen an der Datenbank jetzt als nummerierte Dateien eingespielt, damit eine neue Spalte auch in einer bestehenden Datenbank ankommt. Zweitens sichert ein eigener Container die Datenbank jede Nacht, und das Zurückspielen wurde einmal ausprobiert. Drittens bleiben Widgets auch dann abgeschottet, wenn man sie direkt im Browser öffnet. Geprüft: Eine Migration wird genau einmal eingespielt, auch wenn Sammler und API gleichzeitig starten. Gelöschte Messwerte waren nach dem Zurückspielen vollständig wieder da. Ein direkt geöffnetes Widget konnte trotz Anmeldung nichts ändern.
