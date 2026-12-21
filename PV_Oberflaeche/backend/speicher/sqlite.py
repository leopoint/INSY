"""Speicher in einer SQLite-Datei. Braucht keinen Server: für Demo, Tests und den schnellen Einstieg.

Adresse: sqlite:///pfad/zur/datei.db   (relativ zum Projektordner, absolut mit vier Schrägstrichen)
Sammler und API müssen dafür auf demselben Rechner laufen. Für den Server ist MariaDB gedacht.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .sql import SqlSpeicher

sqlite3.register_adapter(datetime, lambda t: t.strftime("%Y-%m-%d %H:%M:%S"))
sqlite3.register_converter("DATETIME", lambda b: datetime.fromisoformat(b.decode()))


class _Cursor(sqlite3.Cursor):
    """Gleiche Platzhalter wie bei MariaDB: %s statt ?"""

    def execute(self, sql, werte=()):
        return super().execute(sql.replace("%s", "?"), werte)

    def executemany(self, sql, zeilen):
        return super().executemany(sql.replace("%s", "?"), zeilen)


class SqliteSpeicher(SqlSpeicher):
    dialekt = "sqlite"

    def __init__(self, adresse: str):
        self.datei = Path(adresse.removeprefix("sqlite:///"))
        if not self.datei.is_absolute():
            self.datei = Path(__file__).resolve().parent.parent.parent / self.datei
        self.datei.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def verbinden(self):
        con = sqlite3.connect(self.datei, timeout=30, detect_types=sqlite3.PARSE_DECLTYPES)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            yield con.cursor(_Cursor)
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def anlegen(self) -> None:
        with self.verbinden() as cur:
            cur.execute("PRAGMA journal_mode = WAL")   # Lesen und Schreiben gleichzeitig möglich
            cur.execute("BEGIN IMMEDIATE")             # nur einer migriert, der andere wartet
            for name in self.migrieren(cur):
                print("Migration eingespielt:", name)
            self._grundwerte(cur)

    def _upsert(self, tabelle, spalten, schluessel, behalten=()):
        aendern = ", ".join(
            f"{s} = COALESCE(excluded.{s}, {tabelle}.{s})" if s in behalten else f"{s} = excluded.{s}"
            for s in spalten if s not in schluessel)
        return (f"INSERT INTO {tabelle} ({', '.join(spalten)}) VALUES ({', '.join(['%s'] * len(spalten))}) "
                f"ON CONFLICT ({', '.join(schluessel)}) DO UPDATE SET {aendern}")

    def _nur_neue(self, tabelle, spalten):
        return (f"INSERT INTO {tabelle} ({', '.join(spalten)}) VALUES ({', '.join(['%s'] * len(spalten))}) "
                "ON CONFLICT DO NOTHING")

    def _stunde(self):
        return "strftime('%Y-%m-%d %H:00:00', zeit)"
