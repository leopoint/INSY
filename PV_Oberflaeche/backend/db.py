"""Datenzugriff: die EINZIGE Stelle im Projekt, die SQL enthält.

Sammler und API rufen nur die Funktionen hier auf und wissen nichts über Tabellen oder SQL.
Wer die Datenbank wechseln oder Tabellen umbauen will, ändert nur diese Datei und legt eine
neue Migration in datenbank/migrationen/ an. Sammler, API und Oberfläche bleiben unverändert.

MariaDB läuft als eigener Server-Dienst (auch auf einem anderen Rechner), die Adresse kommt
aus PV_DATENBANK, z. B.
    mysql://pv:pv@localhost:3306/pv
"""

import json
import os
import re
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import pymysql
from pymysql.cursors import DictCursor

DATENBANK = os.environ.get("PV_DATENBANK", "mysql://pv:pv@localhost:3306/pv")
MIGRATIONEN = Path(__file__).resolve().parent.parent / "datenbank" / "migrationen"
ANLAGE = 1   # eine Anlage pro Installation; die Tabellen könnten mehrere

# Startwerte, die das Startfenster später überschreibt
STANDARD_EINSTELLUNGEN = {
    "strompreis_eur_kwh": "0.30",
    "einspeisetarif_eur_kwh": "0.08",
    "farbschema": "himmel",
    "farben": "",          # leer = Farben des gewählten Schemas
    "einrichtung_fertig": "0",
}


@contextmanager
def verbinden():
    """Öffnet eine Verbindung und gibt einen Cursor zurück; Zeilen kommen als Dictionaries.

    Am Ende des `with`-Blocks wird gespeichert (commit), bei einem Fehler alles zurückgenommen.
    """
    adresse = urlparse(DATENBANK)
    con = pymysql.connect(
        host=adresse.hostname or "localhost", port=adresse.port or 3306,
        user=unquote(adresse.username or ""), password=unquote(adresse.password or ""),
        database=adresse.path.lstrip("/"), charset="utf8mb4", cursorclass=DictCursor,
    )
    try:
        with con.cursor() as cur:
            yield cur
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _abfrage(sql: str, *params) -> list[dict]:
    with verbinden() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def _ausfuehren(sql: str, *params) -> None:
    with verbinden() as cur:
        cur.execute(sql, params)


def _json(wert):
    """JSON-Spalten kommen bei MariaDB als Text zurück."""
    return json.loads(wert) if isinstance(wert, (str, bytes)) else wert


def anlegen(url: str, versuche: int = 15) -> None:
    """Legt alle Tabellen an (falls nötig) und trägt die Anlage und die Standardeinstellungen ein.

    Sammler und API rufen das beide beim Start auf. Läuft die Datenbank noch nicht oder legt der
    andere Teil gerade dieselben Tabellen an, wird es ein paar Mal erneut versucht.
    """
    for versuch in range(1, versuche + 1):
        try:
            _anlegen(url)
            return
        except (pymysql.err.OperationalError, pymysql.err.IntegrityError) as fehler:
            if versuch == versuche:
                raise SystemExit(
                    f"Datenbank nicht erreichbar ({re.sub(r':[^:@/]*@', ':***@', DATENBANK)}).\n"
                    "Läuft der MariaDB-Server? Am einfachsten: docker compose up -d db\n"
                    f"Details: {fehler}"
                )
        time.sleep(2)


def _befehle(datei: Path) -> list[str]:
    """Zerlegt eine SQL-Datei in einzelne Befehle (Kommentare mit -- werden entfernt)."""
    text = re.sub(r"--[^\n]*", "", datei.read_text(encoding="utf-8"))
    return [b.strip() for b in text.split(";") if b.strip()]


def migrieren(cur) -> list[str]:
    """Spielt alle Dateien aus datenbank/migrationen/ ein, die hier noch fehlen. Gibt ihre Namen zurück."""
    cur.execute("CREATE TABLE IF NOT EXISTS schema_version ("
                "version INT PRIMARY KEY, name VARCHAR(200) NOT NULL, "
                "eingespielt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    cur.execute("SELECT version FROM schema_version")
    vorhanden = {z["version"] for z in cur.fetchall()}
    dateien = sorted(MIGRATIONEN.glob("[0-9][0-9][0-9]_*.sql"))
    bekannt = {int(d.name[:3]) for d in dateien}
    if vorhanden - bekannt:
        print(f"Achtung: Die Datenbank hat Migrationen {sorted(vorhanden - bekannt)}, die dieser Code nicht kennt. "
              "Ist der Code älter als die Datenbank?")
    neu = []
    for datei in dateien:
        version = int(datei.name[:3])
        if version in vorhanden:
            continue
        for befehl in _befehle(datei):
            cur.execute(befehl)
        cur.execute("INSERT INTO schema_version (version, name) VALUES (%s, %s)", (version, datei.name))
        neu.append(datei.name)
    return neu


def _anlegen(url: str) -> None:
    with verbinden() as cur:
        # Starten Sammler und API gleichzeitig, migriert nur einer, der andere wartet
        cur.execute("SELECT GET_LOCK('sonnenstand_migration', 60)")
        try:
            for name in migrieren(cur):
                print("Migration eingespielt:", name)
        finally:
            cur.execute("SELECT RELEASE_LOCK('sonnenstand_migration')")
        cur.execute(
            "INSERT INTO anlage (id, name, url) VALUES (%s, 'Meine PV-Anlage', %s) "
            "ON DUPLICATE KEY UPDATE url = VALUES(url)",
            (ANLAGE, url),
        )
        cur.executemany("INSERT IGNORE INTO einstellung (schluessel, wert) VALUES (%s, %s)",
                        list(STANDARD_EINSTELLUNGEN.items()))


# ================================================================== Schreiben (Sammler)

def anlage_beschreiben(modell: str | None, leistung_kwp: float) -> None:
    _ausfuehren("UPDATE anlage SET modell = %s, leistung_kwp = %s WHERE id = %s", modell, leistung_kwp, ANLAGE)


def messwerte_nachtragen(zeilen: list[tuple]) -> None:
    """Zeilen (zeit, p_pv, p_last, p_netz, e_pv, e_bezug, e_einsp); vorhandene Werte bleiben unverändert."""
    with verbinden() as cur:
        cur.executemany(
            "INSERT IGNORE INTO messwert (anlage_id, zeit, p_pv_w, p_last_w, p_netz_w, e_pv_wh, e_bezug_wh, e_einspeisung_wh) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [(ANLAGE, *z) for z in zeilen],
        )


def rohantwort_speichern(zeit: datetime, endpunkt: str, inhalt: dict) -> None:
    _ausfuehren("INSERT INTO rohantwort (anlage_id, zeit, endpunkt, json) VALUES (%s, %s, %s, %s)",
                ANLAGE, zeit, endpunkt, json.dumps(inhalt))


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
        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
        "p_pv_w = VALUES(p_pv_w), p_last_w = VALUES(p_last_w), p_netz_w = VALUES(p_netz_w), "
        "p_akku_w = VALUES(p_akku_w), soc_prozent = VALUES(soc_prozent)",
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
    if not zeilen:
        return None
    return {**zeilen[0], "json": _json(zeilen[0]["json"])}


def rohdaten(anzahl: int) -> list[dict]:
    zeilen = _abfrage("SELECT zeit, endpunkt, json FROM rohantwort WHERE anlage_id = %s ORDER BY id DESC LIMIT %s",
                      ANLAGE, anzahl)
    return [{**z, "json": _json(z["json"])} for z in zeilen]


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
    format_ = {"tag": "%Y-%m-%d", "monat": "%Y-%m", "jahr": "%Y"}[periode]
    zeilen = _abfrage(
        "SELECT DATE_FORMAT(zeit, %s) AS periode, "
        "ROUND(SUM(e_pv_wh) / 1000, 2) AS erzeugt_kwh, "
        "ROUND(SUM(e_einspeisung_wh) / 1000, 2) AS eingespeist_kwh, "
        "ROUND(SUM(e_bezug_wh) / 1000, 2) AS bezogen_kwh "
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
    with verbinden() as cur:
        cur.executemany(
            "INSERT INTO einstellung (schluessel, wert) VALUES (%s, %s) "
            "ON DUPLICATE KEY UPDATE wert = VALUES(wert)",
            list(werte.items()),
        )


def widgets_abgleichen(widgets: list[dict]) -> None:
    """Hält die Tabelle `widget` mit dem Widget-Ordner gleich."""
    with verbinden() as cur:
        cur.executemany(
            "INSERT INTO widget (id, name, beschreibung, version, mitgeliefert) VALUES (%s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE name = VALUES(name), beschreibung = VALUES(beschreibung), "
            "version = VALUES(version), mitgeliefert = VALUES(mitgeliefert)",
            [(w["id"], w["name"], w["beschreibung"], w["version"], w["mitgeliefert"]) for w in widgets],
        )


def widget_entfernen(widget_id: str) -> None:
    with verbinden() as cur:
        cur.execute("DELETE FROM dashboard_platz WHERE widget_id = %s", (widget_id,))
        cur.execute("DELETE FROM widget WHERE id = %s", (widget_id,))


def dashboard() -> list[dict]:
    zeilen = _abfrage("SELECT * FROM dashboard_platz ORDER BY y, x, id")
    return [{**z, "sichtbar": bool(z["sichtbar"]), "optionen": _json(z["optionen"])} for z in zeilen]


def dashboard_speichern(plaetze: list[dict]) -> None:
    """Ersetzt die ganze Anordnung. plaetze: widget_id, x, y, breite, hoehe, sichtbar, optionen."""
    with verbinden() as cur:
        cur.execute("DELETE FROM dashboard_platz")
        cur.executemany(
            "INSERT INTO dashboard_platz (widget_id, x, y, breite, hoehe, sichtbar, optionen) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [(p["widget_id"], p["x"], p["y"], p["breite"], p["hoehe"], p.get("sichtbar", True),
              json.dumps(p["optionen"]) if p.get("optionen") else None) for p in plaetze],
        )
