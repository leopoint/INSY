"""Datenbank: legt die SQLite-Datei mit allen 7 Tabellen an und liefert Verbindungen.

Das Layout entspricht 1:1 dem ER-Diagramm in der Architektur (Punkt 2.5).
"""

import os
import sqlite3
from pathlib import Path

DB_PFAD = Path(os.environ.get("PV_DB", Path(__file__).resolve().parent.parent / "daten" / "pv.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS anlage (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    url           TEXT NOT NULL,
    modell        TEXT,
    leistung_kwp  REAL
);

CREATE TABLE IF NOT EXISTS messwert (
    anlage_id        INTEGER NOT NULL REFERENCES anlage(id),
    zeit             TEXT    NOT NULL,          -- Beginn des 5-Minuten-Intervalls, 'YYYY-MM-DD HH:MM'
    p_pv_w           REAL,                      -- PV-Leistung
    p_last_w         REAL,                      -- Hausverbrauch
    p_netz_w         REAL,                      -- + Bezug / - Einspeisung
    p_akku_w         REAL,                      -- + Entladen / - Laden
    soc_prozent      REAL,                      -- Ladestand der Batterie
    e_pv_wh          REAL,                      -- erzeugte Energie in diesem Intervall
    e_bezug_wh       REAL,                      -- Netzbezug in diesem Intervall
    e_einspeisung_wh REAL,                      -- Einspeisung in diesem Intervall
    PRIMARY KEY (anlage_id, zeit)
);

CREATE TABLE IF NOT EXISTS ereignis (
    id          INTEGER PRIMARY KEY,
    anlage_id   INTEGER NOT NULL REFERENCES anlage(id),
    zeit        TEXT NOT NULL,
    statuscode  INTEGER,
    meldung     TEXT
);

CREATE TABLE IF NOT EXISTS rohantwort (
    id          INTEGER PRIMARY KEY,
    anlage_id   INTEGER NOT NULL REFERENCES anlage(id),
    zeit        TEXT NOT NULL,
    endpunkt    TEXT NOT NULL,
    json        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_roh_zeit ON rohantwort(anlage_id, endpunkt, zeit);

CREATE TABLE IF NOT EXISTS widget (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    beschreibung  TEXT,
    version       TEXT,
    mitgeliefert  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dashboard_platz (
    id         INTEGER PRIMARY KEY,
    widget_id  TEXT NOT NULL REFERENCES widget(id),
    x          INTEGER NOT NULL,
    y          INTEGER NOT NULL,
    breite     INTEGER NOT NULL,
    hoehe      INTEGER NOT NULL,
    sichtbar   INTEGER NOT NULL DEFAULT 1,
    optionen   TEXT
);

CREATE TABLE IF NOT EXISTS einstellung (
    schluessel  TEXT PRIMARY KEY,
    wert        TEXT
);
"""

# Startwerte, die das Startfenster später überschreibt
STANDARD_EINSTELLUNGEN = {
    "strompreis_eur_kwh": "0.30",
    "einspeisetarif_eur_kwh": "0.08",
    "farbschema": "nacht",
    "farben": "",          # leer = Farben des gewählten Schemas
    "einrichtung_fertig": "0",
}


def verbinden() -> sqlite3.Connection:
    """Öffnet die Datenbank; Zeilen lassen sich wie Dictionaries lesen."""
    DB_PFAD.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PFAD, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")   # Sammler schreibt, API liest gleichzeitig
    con.execute("PRAGMA foreign_keys=ON")
    return con


def anlegen(url: str) -> None:
    """Legt alle Tabellen an und trägt die Anlage und die Standardeinstellungen ein."""
    with verbinden() as con:
        con.executescript(SCHEMA)
        con.execute(
            "INSERT INTO anlage (id, name, url) VALUES (1, 'Meine PV-Anlage', ?) "
            "ON CONFLICT(id) DO UPDATE SET url = excluded.url",
            (url,),
        )
        for schluessel, wert in STANDARD_EINSTELLUNGEN.items():
            con.execute(
                "INSERT OR IGNORE INTO einstellung (schluessel, wert) VALUES (?, ?)",
                (schluessel, wert),
            )
