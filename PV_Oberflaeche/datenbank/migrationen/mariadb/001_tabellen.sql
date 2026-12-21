-- Migration 001: die 7 Grundtabellen (siehe ER-Diagramm in der Architektur, Punkt 2.5).
-- Läuft auch unter MySQL 8. Diese Datei wird nie mehr geändert: Neue Spalten oder Tabellen
-- kommen als neue Datei 002_…, 003_… dazu (siehe datenbank/README.md).

CREATE TABLE IF NOT EXISTS anlage (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(100) NOT NULL,
    url           VARCHAR(255) NOT NULL,
    modell        VARCHAR(100),
    leistung_kwp  DOUBLE
);

CREATE TABLE IF NOT EXISTS messwert (
    anlage_id        INT      NOT NULL,
    zeit             DATETIME NOT NULL,          -- Beginn des 5-Minuten-Intervalls
    p_pv_w           DOUBLE,                     -- PV-Leistung
    p_last_w         DOUBLE,                     -- Hausverbrauch
    p_netz_w         DOUBLE,                     -- + Bezug / - Einspeisung
    p_akku_w         DOUBLE,                     -- + Entladen / - Laden
    soc_prozent      DOUBLE,                     -- Ladestand der Batterie
    e_pv_wh          DOUBLE,                     -- erzeugte Energie in diesem Intervall
    e_bezug_wh       DOUBLE,                     -- Netzbezug in diesem Intervall
    e_einspeisung_wh DOUBLE,                     -- Einspeisung in diesem Intervall
    PRIMARY KEY (anlage_id, zeit),
    FOREIGN KEY (anlage_id) REFERENCES anlage(id)
);

CREATE TABLE IF NOT EXISTS ereignis (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    anlage_id   INT      NOT NULL,
    zeit        DATETIME NOT NULL,
    statuscode  INT,
    meldung     VARCHAR(255),
    FOREIGN KEY (anlage_id) REFERENCES anlage(id)
);

CREATE TABLE IF NOT EXISTS rohantwort (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    anlage_id   INT          NOT NULL,
    zeit        DATETIME     NOT NULL,
    endpunkt    VARCHAR(100) NOT NULL,
    json        JSON         NOT NULL,           -- Originalantwort des Wechselrichters
    INDEX idx_roh_zeit (anlage_id, endpunkt, zeit),
    FOREIGN KEY (anlage_id) REFERENCES anlage(id)
);

CREATE TABLE IF NOT EXISTS widget (
    id            VARCHAR(100) PRIMARY KEY,      -- = Ordnername in widgets/
    name          VARCHAR(100) NOT NULL,
    beschreibung  TEXT,
    version       VARCHAR(20),
    mitgeliefert  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS dashboard_platz (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    widget_id  VARCHAR(100) NOT NULL,
    x          INT NOT NULL,
    y          INT NOT NULL,
    breite     INT NOT NULL,
    hoehe      INT NOT NULL,
    sichtbar   BOOLEAN NOT NULL DEFAULT TRUE,
    optionen   JSON,
    FOREIGN KEY (widget_id) REFERENCES widget(id)
);

CREATE TABLE IF NOT EXISTS einstellung (
    schluessel  VARCHAR(100) PRIMARY KEY,
    wert        TEXT
);
