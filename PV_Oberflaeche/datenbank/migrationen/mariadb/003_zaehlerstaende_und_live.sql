-- Migration 003: Zählerstände mitspeichern und Live-Werte unabhängig vom Hersteller ablegen.

-- Zählerstand am Ende des Intervalls. Fällt der Sammler aus, lässt sich die Energie der Lücke
-- aus zwei Zählerständen nachrechnen.
ALTER TABLE messwert
    ADD COLUMN IF NOT EXISTS z_pv_wh          DOUBLE,
    ADD COLUMN IF NOT EXISTS z_bezug_wh       DOUBLE,
    ADD COLUMN IF NOT EXISTS z_einspeisung_wh DOUBLE;

-- Letzte Messung, eine Zeile je Anlage. Vorher las die API dafür das Fronius-JSON aus rohantwort.
CREATE TABLE IF NOT EXISTS live (
    anlage_id    INT      PRIMARY KEY,
    zeit         DATETIME NOT NULL,
    p_pv_w       DOUBLE   NOT NULL,
    p_last_w     DOUBLE   NOT NULL,
    p_netz_w     DOUBLE   NOT NULL,              -- + Bezug / - Einspeisung
    p_akku_w     DOUBLE   NOT NULL,              -- + Entladen / - Laden
    soc_prozent  DOUBLE,
    FOREIGN KEY (anlage_id) REFERENCES anlage(id)
);
