"""Datenzugriff: die EINZIGE Stelle im Projekt, die SQL enthält.

Sammler und API rufen nur die Funktionen hier auf und wissen nichts über Tabellen oder SQL.
Wer die Datenbank wechseln oder Tabellen umbauen will, ändert nur diese Datei und
datenbank/schema.sql. Sammler, API und Oberfläche bleiben unverändert.

PostgreSQL läuft als eigener Server-Dienst, die Adresse kommt aus PV_DATENBANK, z. B.
    postgresql://pv:pv@localhost:5432/pv
"""

import os
import time
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

DATENBANK = os.environ.get("PV_DATENBANK", "postgresql://pv:pv@localhost:5432/pv")
SCHEMA = Path(__file__).resolve().parent.parent / "datenbank" / "schema.sql"
ANLAGE = 1   # eine Anlage pro Installation; die Tabellen könnten mehrere

# Startwerte, die das Startfenster später überschreibt
STANDARD_EINSTELLUNGEN = {
    "strompreis_eur_kwh": "0.30",
    "einspeisetarif_eur_kwh": "0.08",
    "farbschema": "himmel",
    "farben": "",          # leer = Farben des gewählten Schemas
    "einrichtung_fertig": "0",
}


def verbinden() -> psycopg.Connection:
    """Öffnet eine Verbindung; Zeilen kommen als Dictionaries. Mit `with` wird am Ende gespeichert."""
    return psycopg.connect(DATENBANK, row_factory=dict_row)


def _abfrage(sql: str, *params) -> list[dict]:
    with verbinden() as con:
        return [dict(z) for z in con.execute(sql, params).fetchall()]


def _ausfuehren(sql: str, *params) -> None:
    with verbinden() as con:
        con.execute(sql, params)


def anlegen(url: str, versuche: int = 10) -> None:
    """Legt alle Tabellen an (falls nötig) und trägt die Anlage und die Standardeinstellungen ein.

    Sammler und API rufen das beide beim Start auf. Läuft die Datenbank noch nicht oder legt der
    andere Teil gerade dieselben Tabellen an, wird es ein paar Mal erneut versucht.
    """
    for versuch in range(1, versuche + 1):
        try:
            _anlegen(url)
            return
        except psycopg.OperationalError as fehler:
            if versuch == versuche:
                raise SystemExit(
                    f"Datenbank nicht erreichbar ({DATENBANK}).\n"
                    "Läuft der PostgreSQL-Server? Am einfachsten: docker compose up -d db\n"
                    f"Details: {fehler}"
                )
        except psycopg.errors.UniqueViolation:
            pass
        time.sleep(1)


def _anlegen(url: str) -> None:
    with verbinden() as con:
        con.execute(SCHEMA.read_text(encoding="utf-8"))
        con.execute(
            "INSERT INTO anlage (id, name, url) VALUES (%s, 'Meine PV-Anlage', %s) "
            "ON CONFLICT (id) DO UPDATE SET url = excluded.url",
            (ANLAGE, url),
        )
        for schluessel, wert in STANDARD_EINSTELLUNGEN.items():
            con.execute(
                "INSERT INTO einstellung (schluessel, wert) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (schluessel, wert),
            )


# ================================================================== Schreiben (Sammler)

def anlage_beschreiben(modell: str | None, leistung_kwp: float) -> None:
    _ausfuehren("UPDATE anlage SET modell = %s, leistung_kwp = %s WHERE id = %s", modell, leistung_kwp, ANLAGE)


def messwerte_nachtragen(zeilen: list[tuple]) -> None:
    """Zeilen (zeit, p_pv, p_last, p_netz, e_pv, e_bezug, e_einsp); vorhandene Werte bleiben unverändert."""
    with verbinden() as con:
        con.cursor().executemany(
            "INSERT INTO messwert (anlage_id, zeit, p_pv_w, p_last_w, p_netz_w, e_pv_wh, e_bezug_wh, e_einspeisung_wh) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            [(ANLAGE, *z) for z in zeilen],
        )


def rohantwort_speichern(zeit: datetime, endpunkt: str, inhalt: dict) -> None:
    _ausfuehren("INSERT INTO rohantwort (anlage_id, zeit, endpunkt, json) VALUES (%s, %s, %s, %s)",
                ANLAGE, zeit, endpunkt, Jsonb(inhalt))


def rohdaten_aufraeumen(aelter_als: datetime) -> None:
    _ausfuehren("DELETE FROM rohantwort WHERE zeit < %s", aelter_als)


def ereignis_eintragen(zeit: datetime, statuscode: int, meldung: str) -> None:
    _ausfuehren("INSERT INTO ereignis (anlage_id, zeit, statuscode, meldung) VALUES (%s, %s, %s, %s)",
                ANLAGE, zeit, statuscode, meldung)


def letzter_zustand() -> str | None:
    zeilen = _abfrage("SELECT meldung FROM ereignis WHERE anlage_id = %s ORDER BY id DESC LIMIT 1", ANLAGE)
    return zeilen[0]["meldung"] if zeilen else None


def leistung_speichern(intervall: str, pv: float, last: float, netz: float, akku: float, soc: float | None) -> None:
    """Leistungen ins 5-Minuten-Intervall schreiben (letzter Wert gewinnt)."""
    _ausfuehren(
        "INSERT INTO messwert (anlage_id, zeit, p_pv_w, p_last_w, p_netz_w, p_akku_w, soc_prozent) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (anlage_id, zeit) DO UPDATE SET "
        "p_pv_w = excluded.p_pv_w, p_last_w = excluded.p_last_w, p_netz_w = excluded.p_netz_w, "
        "p_akku_w = excluded.p_akku_w, soc_prozent = excluded.soc_prozent",
        ANLAGE, intervall, pv, last, netz, akku, soc,
    )


def energie_speichern(intervall: str, pv_wh: float, bezug_wh: float, einspeisung_wh: float) -> None:
    _ausfuehren(
        "UPDATE messwert SET e_pv_wh = %s, e_bezug_wh = %s, e_einspeisung_wh = %s WHERE anlage_id = %s AND zeit = %s",
        pv_wh, bezug_wh, einspeisung_wh, ANLAGE, intervall,
    )


# ================================================================== Lesen (API)

def anlage() -> dict:
    return _abfrage("SELECT * FROM anlage WHERE id = %s", ANLAGE)[0]


def letzte_rohantwort(endpunkt: str) -> dict | None:
    zeilen = _abfrage(
        "SELECT zeit, json FROM rohantwort WHERE anlage_id = %s AND endpunkt = %s ORDER BY id DESC LIMIT 1",
        ANLAGE, endpunkt,
    )
    return zeilen[0] if zeilen else None


def rohdaten(anzahl: int) -> list[dict]:
    return _abfrage("SELECT zeit, endpunkt, json FROM rohantwort WHERE anlage_id = %s ORDER BY id DESC LIMIT %s",
                    ANLAGE, anzahl)


def ereignisse(anzahl: int) -> list[dict]:
    return _abfrage("SELECT zeit, statuscode, meldung FROM ereignis WHERE anlage_id = %s ORDER BY id DESC LIMIT %s",
                    ANLAGE, anzahl)


def messwerte(von: str, bis_ausschliesslich: str) -> list[dict]:
    return _abfrage(
        "SELECT zeit, p_pv_w, p_last_w, p_netz_w, p_akku_w, soc_prozent, e_pv_wh, e_bezug_wh, e_einspeisung_wh "
        "FROM messwert WHERE anlage_id = %s AND zeit >= %s AND zeit < %s ORDER BY zeit",
        ANLAGE, von, bis_ausschliesslich,
    )


def ertrag(periode: str, anzahl: int) -> list[dict]:
    """kWh je Tag, Monat oder Jahr, älteste zuerst."""
    format_ = {"tag": "YYYY-MM-DD", "monat": "YYYY-MM", "jahr": "YYYY"}[periode]
    zeilen = _abfrage(
        "SELECT to_char(zeit, %s) AS periode, "
        "ROUND((SUM(e_pv_wh) / 1000)::numeric, 2)::float AS erzeugt_kwh, "
        "ROUND((SUM(e_einspeisung_wh) / 1000)::numeric, 2)::float AS eingespeist_kwh, "
        "ROUND((SUM(e_bezug_wh) / 1000)::numeric, 2)::float AS bezogen_kwh "
        "FROM messwert WHERE anlage_id = %s GROUP BY periode ORDER BY periode DESC LIMIT %s",
        format_, ANLAGE, anzahl,
    )
    return list(reversed(zeilen))


def energie_seit(ab: str) -> tuple[float, float]:
    """(selbst verbrauchte Wh, eingespeiste Wh) seit einem Datum."""
    z = _abfrage(
        "SELECT COALESCE(SUM(GREATEST(COALESCE(e_pv_wh, 0) - COALESCE(e_einspeisung_wh, 0), 0)), 0) AS eigen, "
        "COALESCE(SUM(e_einspeisung_wh), 0) AS einsp FROM messwert WHERE anlage_id = %s AND zeit >= %s",
        ANLAGE, ab,
    )[0]
    return z["eigen"], z["einsp"]


# ================================================================== Oberfläche (API)

def einstellungen() -> dict[str, str]:
    return {z["schluessel"]: z["wert"] for z in _abfrage("SELECT * FROM einstellung")}


def einstellungen_speichern(werte: dict[str, str]) -> None:
    with verbinden() as con:
        con.cursor().executemany(
            "INSERT INTO einstellung (schluessel, wert) VALUES (%s, %s) "
            "ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert",
            list(werte.items()),
        )


def widgets_abgleichen(widgets: list[dict]) -> None:
    """Hält die Tabelle `widget` mit dem Widget-Ordner gleich."""
    with verbinden() as con:
        con.cursor().executemany(
            "INSERT INTO widget (id, name, beschreibung, version, mitgeliefert) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET name = excluded.name, beschreibung = excluded.beschreibung, "
            "version = excluded.version, mitgeliefert = excluded.mitgeliefert",
            [(w["id"], w["name"], w["beschreibung"], w["version"], w["mitgeliefert"]) for w in widgets],
        )


def widget_entfernen(widget_id: str) -> None:
    with verbinden() as con:
        con.execute("DELETE FROM dashboard_platz WHERE widget_id = %s", (widget_id,))
        con.execute("DELETE FROM widget WHERE id = %s", (widget_id,))


def dashboard() -> list[dict]:
    return _abfrage("SELECT * FROM dashboard_platz ORDER BY y, x, id")


def dashboard_speichern(plaetze: list[dict]) -> None:
    """Ersetzt die ganze Anordnung. plaetze: widget_id, x, y, breite, hoehe, sichtbar, optionen."""
    with verbinden() as con:
        con.execute("DELETE FROM dashboard_platz")
        con.cursor().executemany(
            "INSERT INTO dashboard_platz (widget_id, x, y, breite, hoehe, sichtbar, optionen) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [(p["widget_id"], p["x"], p["y"], p["breite"], p["hoehe"], p.get("sichtbar", True),
              Jsonb(p["optionen"]) if p.get("optionen") else None) for p in plaetze],
        )
