"""Gemeinsamer Teil aller SQL-Datenbanken: die Abfragen in SQL, das überall gleich ist.

Was sich zwischen den Datenbanken unterscheidet (Verbindung, "einfügen oder ändern", Stunde aus
einem Zeitpunkt, Sperre beim Migrieren), steht in mariadb.py und sqlite.py.
"""

import json
import re
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path

from modelle import Energie, Intervall, Messung

MIGRATIONEN = Path(__file__).resolve().parent.parent.parent / "datenbank" / "migrationen"
ANLAGE = 1   # eine Anlage pro Installation; die Tabellen könnten mehrere
ZAEHLER = {"pv_wh": "z_pv_wh", "bezug_wh": "z_bezug_wh", "einspeisung_wh": "z_einspeisung_wh"}

# Startwerte, die das Startfenster später überschreibt
STANDARD_EINSTELLUNGEN = {
    "strompreis_eur_kwh": "0.30",
    "einspeisetarif_eur_kwh": "0.08",
    "farbschema": "himmel",
    "farben": "",          # leer = Farben des gewählten Schemas
    "einrichtung_fertig": "0",
}


class SqlSpeicher:
    dialekt: str   # Unterordner von datenbank/migrationen/

    # ---------------------------------------------------------------- je Datenbank verschieden

    def verbinden(self) -> AbstractContextManager:
        """Cursor als `with`-Block: am Ende speichern, bei einem Fehler alles zurücknehmen."""
        raise NotImplementedError

    def _upsert(self, tabelle: str, spalten: list[str], schluessel: list[str],
                behalten: tuple[str, ...] = ()) -> str:
        """SQL für "einfügen, und wenn es die Zeile schon gibt, ändern". `behalten`: NULL überschreibt nichts."""
        raise NotImplementedError

    def _nur_neue(self, tabelle: str, spalten: list[str]) -> str:
        """SQL für "einfügen, und wenn es die Zeile schon gibt, nichts tun"."""
        raise NotImplementedError

    def _stunde(self) -> str:
        """SQL-Ausdruck: Spalte `zeit` auf die volle Stunde abgerundet, als Text."""
        raise NotImplementedError

    def _migration_fertig(self, cur) -> None:
        """Nach jeder einzelnen Migration. Nur nötig, wo Tabellenänderungen nicht zur Transaktion gehören."""

    # ---------------------------------------------------------------- Hilfen

    @staticmethod
    def _rein(wert):
        """Zeitpunkte gehen als UTC ohne Zeitzone in die Datenbank."""
        return wert.astimezone(UTC).replace(tzinfo=None) if isinstance(wert, datetime) else wert

    @staticmethod
    def _raus(wert):
        return wert.replace(tzinfo=UTC) if isinstance(wert, datetime) else wert

    def _ausfuehren(self, cur, sql: str, *werte) -> None:
        cur.execute(sql, tuple(self._rein(w) for w in werte))

    def _viele(self, cur, sql: str, zeilen: list[tuple]) -> None:
        if zeilen:
            cur.executemany(sql, [tuple(self._rein(w) for w in z) for z in zeilen])

    def _abfrage(self, sql: str, *werte) -> list[dict]:
        with self.verbinden() as cur:
            self._ausfuehren(cur, sql, *werte)
            return [{k: self._raus(v) for k, v in dict(z).items()} for z in cur.fetchall()]

    def _schreiben(self, sql: str, *werte) -> None:
        with self.verbinden() as cur:
            self._ausfuehren(cur, sql, *werte)

    # ---------------------------------------------------------------- Anlegen und Migrieren

    def migrieren(self, cur) -> list[str]:
        """Spielt alle Dateien aus datenbank/migrationen/<dialekt>/ ein, die hier noch fehlen."""
        cur.execute("CREATE TABLE IF NOT EXISTS schema_version ("
                    "version INT PRIMARY KEY, name VARCHAR(200) NOT NULL, "
                    "eingespielt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        cur.execute("SELECT version FROM schema_version")
        vorhanden = {z["version"] for z in cur.fetchall()}
        dateien = sorted((MIGRATIONEN / self.dialekt).glob("[0-9][0-9][0-9]_*.sql"))
        unbekannt = vorhanden - {int(d.name[:3]) for d in dateien}
        if unbekannt:
            print(f"Achtung: Die Datenbank hat Migrationen {sorted(unbekannt)}, die dieser Code nicht kennt. "
                  "Ist der Code älter als die Datenbank?")
        neu = []
        for datei in dateien:
            version = int(datei.name[:3])
            if version in vorhanden:
                continue
            text = re.sub(r"--[^\n]*", "", datei.read_text(encoding="utf-8"))
            for befehl in filter(None, (b.strip() for b in text.split(";"))):
                cur.execute(befehl)
            self._ausfuehren(cur, "INSERT INTO schema_version (version, name) VALUES (%s, %s)", version, datei.name)
            self._migration_fertig(cur)
            neu.append(datei.name)
        return neu

    def _grundwerte(self, cur) -> None:
        self._ausfuehren(cur, self._nur_neue("anlage", ["id", "name", "url"]), ANLAGE, "Meine PV-Anlage", "")
        self._viele(cur, self._nur_neue("einstellung", ["schluessel", "wert"]), list(STANDARD_EINSTELLUNGEN.items()))

    # ---------------------------------------------------------------- Sammler schreibt

    def anlage_beschreiben(self, modell: str | None, leistung_kwp: float, url: str) -> None:
        self._schreiben("UPDATE anlage SET modell = %s, leistung_kwp = %s, url = %s WHERE id = %s",
                        modell, leistung_kwp, url, ANLAGE)

    def messung_speichern(self, intervall: datetime, m: Messung, energie: Energie) -> None:
        z = m.zaehler
        energien = ("e_pv_wh", "e_bezug_wh", "e_einspeisung_wh", *ZAEHLER.values())
        leistung = ["p_pv_w", "p_last_w", "p_netz_w", "p_akku_w", "soc_prozent"]
        with self.verbinden() as cur:
            self._ausfuehren(cur, self._upsert("live", ["anlage_id", "zeit", *leistung], ["anlage_id"]),
                             ANLAGE, m.zeit, m.pv_w, m.haus_w, m.netz_w, m.akku_w, m.soc_prozent)
            self._ausfuehren(
                cur, self._upsert("messwert", ["anlage_id", "zeit", *leistung, *energien],
                                  ["anlage_id", "zeit"], behalten=energien),
                ANLAGE, intervall, m.pv_w, m.haus_w, m.netz_w, m.akku_w, m.soc_prozent,
                energie.pv_wh, energie.bezug_wh, energie.einspeisung_wh, z.pv_wh, z.bezug_wh, z.einspeisung_wh)

    def intervalle_nachtragen(self, zeilen: list[Intervall]) -> None:
        spalten = ["anlage_id", "zeit", "p_pv_w", "p_last_w", "p_netz_w", "e_pv_wh", "e_bezug_wh", "e_einspeisung_wh"]
        with self.verbinden() as cur:
            self._viele(cur, self._nur_neue("messwert", spalten), [
                (ANLAGE, i.zeit, i.pv_w, i.haus_w, i.netz_w,
                 i.energie.pv_wh, i.energie.bezug_wh, i.energie.einspeisung_wh) for i in zeilen])

    def letzter_zaehlerstand(self, groesse: str, vor: datetime) -> tuple[datetime, float] | None:
        spalte = ZAEHLER[groesse]   # nur feste Namen, nie Text von außen
        zeilen = self._abfrage(f"SELECT zeit, {spalte} AS wert FROM messwert WHERE anlage_id = %s AND zeit < %s "
                               f"AND {spalte} IS NOT NULL ORDER BY zeit DESC LIMIT 1", ANLAGE, vor)
        return (zeilen[0]["zeit"], zeilen[0]["wert"]) if zeilen else None

    def ereignis_eintragen(self, zeit: datetime, statuscode: int, meldung: str) -> None:
        self._schreiben("INSERT INTO ereignis (anlage_id, zeit, statuscode, meldung) VALUES (%s, %s, %s, %s)",
                        ANLAGE, zeit, statuscode, meldung)

    def letzter_zustand(self) -> str | None:
        zeilen = self.ereignisse(1)
        return zeilen[0]["meldung"] if zeilen else None

    def rohantworten_speichern(self, zeit: datetime, roh: dict[str, dict]) -> None:
        with self.verbinden() as cur:
            self._viele(cur, "INSERT INTO rohantwort (anlage_id, zeit, endpunkt, json) VALUES (%s, %s, %s, %s)",
                        [(ANLAGE, zeit, endpunkt, json.dumps(inhalt)) for endpunkt, inhalt in roh.items()])

    def rohdaten_aufraeumen(self, aelter_als: datetime) -> None:
        self._schreiben("DELETE FROM rohantwort WHERE zeit < %s", aelter_als)

    # ---------------------------------------------------------------- API liest

    def anlage(self) -> dict:
        return self._abfrage("SELECT * FROM anlage WHERE id = %s", ANLAGE)[0]

    def live(self) -> dict | None:
        zeilen = self._abfrage("SELECT zeit, p_pv_w, p_last_w, p_netz_w, p_akku_w, soc_prozent "
                               "FROM live WHERE anlage_id = %s", ANLAGE)
        return zeilen[0] if zeilen else None

    def ereignisse(self, anzahl: int) -> list[dict]:
        return self._abfrage("SELECT zeit, statuscode, meldung FROM ereignis WHERE anlage_id = %s "
                             "ORDER BY id DESC LIMIT %s", ANLAGE, anzahl)

    def rohdaten(self, anzahl: int) -> list[dict]:
        zeilen = self._abfrage("SELECT zeit, endpunkt, json FROM rohantwort WHERE anlage_id = %s "
                               "ORDER BY id DESC LIMIT %s", ANLAGE, anzahl)
        return [{**z, "json": json.loads(z["json"])} for z in zeilen]

    def messwerte(self, von: datetime, bis: datetime) -> list[dict]:
        return self._abfrage(
            "SELECT zeit, p_pv_w, p_last_w, p_netz_w, p_akku_w, soc_prozent, e_pv_wh, e_bezug_wh, e_einspeisung_wh "
            "FROM messwert WHERE anlage_id = %s AND zeit >= %s AND zeit < %s ORDER BY zeit", ANLAGE, von, bis)

    def energie_je_stunde(self, von: datetime, bis: datetime) -> list[dict]:
        eigen = "COALESCE(e_pv_wh, 0) - COALESCE(e_einspeisung_wh, 0)"
        zeilen = self._abfrage(
            f"SELECT {self._stunde()} AS stunde, COALESCE(SUM(e_pv_wh), 0) AS pv_wh, "
            "COALESCE(SUM(e_bezug_wh), 0) AS bezug_wh, COALESCE(SUM(e_einspeisung_wh), 0) AS einspeisung_wh, "
            f"SUM(CASE WHEN {eigen} > 0 THEN {eigen} ELSE 0 END) AS eigen_wh "
            "FROM messwert WHERE anlage_id = %s AND zeit >= %s AND zeit < %s GROUP BY stunde ORDER BY stunde",
            ANLAGE, von, bis)
        return [{"zeit": datetime.fromisoformat(z.pop("stunde")).replace(tzinfo=UTC), **z} for z in zeilen]

    # ---------------------------------------------------------------- Oberfläche

    def einstellungen(self) -> dict[str, str]:
        return {z["schluessel"]: z["wert"] for z in self._abfrage("SELECT schluessel, wert FROM einstellung")}

    def einstellungen_speichern(self, werte: dict[str, str]) -> None:
        with self.verbinden() as cur:
            self._viele(cur, self._upsert("einstellung", ["schluessel", "wert"], ["schluessel"]), list(werte.items()))

    def widgets_abgleichen(self, widgets: list[dict]) -> None:
        spalten = ["id", "name", "beschreibung", "version", "mitgeliefert"]
        with self.verbinden() as cur:
            self._viele(cur, self._upsert("widget", spalten, ["id"]), [tuple(w[s] for s in spalten) for w in widgets])

    def widget_entfernen(self, widget_id: str) -> None:
        with self.verbinden() as cur:
            self._ausfuehren(cur, "DELETE FROM dashboard_platz WHERE widget_id = %s", widget_id)
            self._ausfuehren(cur, "DELETE FROM widget WHERE id = %s", widget_id)

    def dashboard(self) -> list[dict]:
        zeilen = self._abfrage("SELECT * FROM dashboard_platz ORDER BY y, x, id")
        return [{**z, "sichtbar": bool(z["sichtbar"]), "optionen": json.loads(z["optionen"]) if z["optionen"] else None}
                for z in zeilen]

    def dashboard_speichern(self, plaetze: list[dict]) -> None:
        with self.verbinden() as cur:
            cur.execute("DELETE FROM dashboard_platz")
            self._viele(
                cur, "INSERT INTO dashboard_platz (widget_id, x, y, breite, hoehe, sichtbar, optionen) "
                     "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [(p["widget_id"], p["x"], p["y"], p["breite"], p["hoehe"], p.get("sichtbar", True),
                  json.dumps(p["optionen"]) if p.get("optionen") else None) for p in plaetze])
