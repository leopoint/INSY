"""Gemeinsame Bausteine der Tests.

Das Fixture `speicher` gibt es in zwei Ausführungen: Jeder Test, der es benutzt, läuft einmal mit SQLite
und einmal mit MariaDB. MariaDB wird übersprungen, wenn PV_TEST_MARIADB nicht gesetzt ist, z. B.
    PV_TEST_MARIADB=mysql://root:test@localhost:3306/test
Achtung: Diese Datenbank wird vor jedem Test geleert.
"""

import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

os.environ["PV_DATENBANK"] = "sqlite:///daten/unbenutzt.db"   # beim Import der API keine echte Datenbank anfassen
os.environ["PV_ZEITZONE"] = "Europe/Vienna"

from speicher import speicher_oeffnen  # noqa: E402

PROJEKT = Path(__file__).resolve().parent.parent


def utc(*teile: int) -> datetime:
    return datetime(*teile, tzinfo=UTC)


def leeren(speicher) -> None:
    with speicher.verbinden() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        cur.execute("SHOW TABLES")
        for zeile in cur.fetchall():
            cur.execute(f"DROP TABLE `{next(iter(zeile.values()))}`")


def leerer_speicher(art: str, ordner: Path):
    """Datenbank ohne Tabellen."""
    if art == "sqlite":
        return speicher_oeffnen(f"sqlite:///{ordner / 'test.db'}")
    adresse = os.environ.get("PV_TEST_MARIADB")
    if not adresse:
        pytest.skip("PV_TEST_MARIADB ist nicht gesetzt")
    speicher = speicher_oeffnen(adresse)
    leeren(speicher)
    return speicher


@pytest.fixture(params=["sqlite", "mariadb"])
def speicher(request, tmp_path):
    s = leerer_speicher(request.param, tmp_path)
    s.anlegen()
    return s


@pytest.fixture
def widget_ordner(tmp_path):
    ziel = tmp_path / "widgets"
    shutil.copytree(PROJEKT / "widgets", ziel, ignore=shutil.ignore_patterns("_bibliothek"))
    return ziel
