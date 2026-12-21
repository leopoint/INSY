"""Speicher in MariaDB (MySQL 8 spricht fast dasselbe SQL). Für den normalen Betrieb, auch auf einem Server.

Adresse: mysql://benutzer:passwort@rechner:3306/datenbank
"""

import re
import time
from contextlib import contextmanager
from urllib.parse import unquote, urlparse

import pymysql
from pymysql.cursors import DictCursor

from .sql import SqlSpeicher
from .vertrag import SpeicherFehler


class MariaDbSpeicher(SqlSpeicher):
    dialekt = "mariadb"

    def __init__(self, adresse: str):
        self.adresse = adresse

    @contextmanager
    def verbinden(self):
        a = urlparse(self.adresse)
        con = pymysql.connect(
            host=a.hostname or "localhost", port=a.port or 3306,
            user=unquote(a.username or ""), password=unquote(a.password or ""),
            database=a.path.lstrip("/"), charset="utf8mb4", cursorclass=DictCursor,
            init_command="SET time_zone = '+00:00'",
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

    def anlegen(self, versuche: int = 15) -> None:
        """Startet die Datenbank gerade erst (Docker), wird ein paar Mal gewartet."""
        for versuch in range(1, versuche + 1):
            try:
                return self._anlegen()
            except pymysql.err.OperationalError as fehler:
                if versuch == versuche:
                    ohne_passwort = re.sub(r":[^:@/]*@", ":***@", self.adresse)
                    raise SpeicherFehler(
                        f"Datenbank nicht erreichbar ({ohne_passwort}).\n"
                        "Läuft der MariaDB-Server? Am einfachsten: docker compose up -d db\n"
                        "Ganz ohne Datenbank-Server ausprobieren: python start.py --demo\n"
                        f"Details: {fehler}") from fehler
            time.sleep(2)

    def _anlegen(self) -> None:
        with self.verbinden() as cur:
            # Starten Sammler und API gleichzeitig, migriert nur einer, der andere wartet
            cur.execute("SELECT GET_LOCK('sonnenstand_migration', 60)")
            try:
                for name in self.migrieren(cur):
                    print("Migration eingespielt:", name)
                self._grundwerte(cur)
            finally:
                cur.execute("SELECT RELEASE_LOCK('sonnenstand_migration')")

    def _migration_fertig(self, cur):
        cur.connection.commit()   # MariaDB kann CREATE/ALTER nicht zurücknehmen, also jede einzeln abschließen

    def _upsert(self, tabelle, spalten, schluessel, behalten=()):
        aendern = ", ".join(
            f"{s} = COALESCE(VALUES({s}), {s})" if s in behalten else f"{s} = VALUES({s})"
            for s in spalten if s not in schluessel)
        return (f"INSERT INTO {tabelle} ({', '.join(spalten)}) VALUES ({', '.join(['%s'] * len(spalten))}) "
                f"ON DUPLICATE KEY UPDATE {aendern}")

    def _nur_neue(self, tabelle, spalten):
        return f"INSERT IGNORE INTO {tabelle} ({', '.join(spalten)}) VALUES ({', '.join(['%s'] * len(spalten))})"

    def _stunde(self):
        return "DATE_FORMAT(zeit, '%%Y-%%m-%%d %%H:00:00')"   # %% weil PyMySQL einzelne % als Platzhalter liest
