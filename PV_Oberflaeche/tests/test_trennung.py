"""Wacht darüber, dass die Teile getrennt bleiben. Schlägt an, sobald jemand eine Abkürzung einbaut."""

import ast
import json
import re
from pathlib import Path

import pytest

PROJEKT = Path(__file__).resolve().parent.parent
BACKEND = PROJEKT / "backend"
SQL = re.compile(r"\b(SELECT .+ FROM|INSERT INTO|DELETE FROM|UPDATE \w+ SET)\b")


def dateien(teil: str) -> list[Path]:
    pfad = BACKEND / teil
    return [pfad] if pfad.suffix else sorted(pfad.rglob("*.py"))


def importe(datei: Path) -> set[str]:
    """Alle Module, die eine Datei importiert, z. B. {"speicher", "speicher.vertrag"}."""
    gefunden = set()
    for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
        if isinstance(knoten, ast.Import):
            gefunden |= {n.name for n in knoten.names}
        elif isinstance(knoten, ast.ImportFrom) and knoten.module and not knoten.level:
            gefunden.add(knoten.module)
    return gefunden


@pytest.mark.parametrize(("teil", "verboten"), [
    ("api", {"datenquellen", "sammler", "requests", "pymysql", "sqlite3"}),
    ("sammler.py", {"api", "fastapi", "requests", "pymysql", "sqlite3"}),
    ("dienste", {"api", "fastapi", "datenquellen", "sammler", "requests", "pymysql", "sqlite3"}),
    ("datenquellen", {"api", "speicher", "sammler", "pymysql", "sqlite3"}),
    ("speicher", {"api", "datenquellen", "sammler", "dienste", "requests"}),
])
def test_teil_kennt_nur_vertraege(teil, verboten):
    for datei in dateien(teil):
        module = importe(datei)
        assert not {m.split(".")[0] for m in module} & verboten, datei
        assert not module & {"speicher.mariadb", "speicher.sqlite", "speicher.sql", "datenquellen.fronius"}, datei


def test_sql_steht_nur_im_speicher():
    for datei in BACKEND.rglob("*.py"):
        if "speicher" not in datei.parts:
            assert not SQL.search(datei.read_text(encoding="utf-8")), datei


def test_nur_der_adapter_kennt_fronius():
    for datei in BACKEND.rglob("*.py"):
        if "datenquellen" not in datei.parts:
            text = datei.read_text(encoding="utf-8")
            assert "solar_api" not in text and "P_PV" not in text, datei


def test_oberflaeche_und_widgets_nutzen_nur_die_api():
    quellen = [*(PROJEKT / "oberflaeche" / "src").rglob("*.svelte"), *(PROJEKT / "oberflaeche" / "src").rglob("*.js"),
               *(PROJEKT / "widgets").glob("*/index.html")]
    assert len(quellen) > 10
    for datei in quellen:
        text = datei.read_text(encoding="utf-8")
        assert not SQL.search(text) and "solar_api" not in text and ":3306" not in text, datei


def test_jedes_widget_hat_ein_gueltiges_manifest():
    for datei in (PROJEKT / "widgets").glob("*/widget.json"):
        meta = json.loads(datei.read_text(encoding="utf-8"))
        assert meta["name"] and meta["beschreibung"], datei
        assert meta.get("min_breite", 2) <= meta.get("breite", 3) <= 12, datei
        assert "pv-widget.js" in (datei.parent / "index.html").read_text(encoding="utf-8"), datei
