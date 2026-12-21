-- Migration 001 für SQLite: dieselben Tabellen wie in MariaDB (Stand mariadb/003).
-- Alle Zeiten sind UTC, gespeichert als Text "YYYY-MM-DD HH:MM:SS".

CREATE TABLE IF NOT EXISTS anlage (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    url           TEXT NOT NULL,
    modell        TEXT,
    leistung_kwp  REAL
);

CREATE TABLE IF NOT EXISTS messwert (
    anlage_id        INTEGER  NOT NULL REFERENCES anlage(id),
    zeit             DATETIME NOT NULL,
    p_pv_w           REAL,
    p_last_w         REAL,
    p_netz_w         REAL,
    p_akku_w         REAL,
    soc_prozent      REAL,
    e_pv_wh          REAL,
    e_bezug_wh       REAL,
    e_einspeisung_wh REAL,
    z_pv_wh          REAL,
    z_bezug_wh       REAL,
    z_einspeisung_wh REAL,
    PRIMARY KEY (anlage_id, zeit)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS live (
    anlage_id    INTEGER  PRIMARY KEY REFERENCES anlage(id),
    zeit         DATETIME NOT NULL,
    p_pv_w       REAL     NOT NULL,
    p_last_w     REAL     NOT NULL,
    p_netz_w     REAL     NOT NULL,
    p_akku_w     REAL     NOT NULL,
    soc_prozent  REAL
);

CREATE TABLE IF NOT EXISTS ereignis (
    id          INTEGER  PRIMARY KEY AUTOINCREMENT,
    anlage_id   INTEGER  NOT NULL REFERENCES anlage(id),
    zeit        DATETIME NOT NULL,
    statuscode  INTEGER,
    meldung     TEXT
);

CREATE TABLE IF NOT EXISTS rohantwort (
    id          INTEGER  PRIMARY KEY AUTOINCREMENT,
    anlage_id   INTEGER  NOT NULL REFERENCES anlage(id),
    zeit        DATETIME NOT NULL,
    endpunkt    TEXT     NOT NULL,
    json        TEXT     NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_roh_zeit ON rohantwort (anlage_id, endpunkt, zeit);

CREATE TABLE IF NOT EXISTS widget (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    beschreibung  TEXT,
    version       TEXT,
    mitgeliefert  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dashboard_platz (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    widget_id  TEXT    NOT NULL REFERENCES widget(id),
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
