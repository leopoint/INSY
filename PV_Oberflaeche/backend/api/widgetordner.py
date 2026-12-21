"""Widgets als Ordner auf der Festplatte: jedes mit widget.json und index.html."""

import json
import re
import shutil
from pathlib import Path

from fastapi import HTTPException

WIDGET_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,39}")


class WidgetOrdner:
    def __init__(self, wurzel: Path):
        self.wurzel = wurzel

    def alle(self) -> list[dict]:
        gefunden = []
        for ordner in sorted(self.wurzel.iterdir()):
            if not (ordner / "widget.json").is_file() or ordner.name.startswith("_"):
                continue
            meta = self._meta(ordner)
            gefunden.append({
                "id": ordner.name,
                "name": meta.get("name", ordner.name),
                "beschreibung": meta.get("beschreibung", ""),
                "version": meta.get("version", "1.0"),
                "mitgeliefert": bool(meta.get("mitgeliefert", False)),
                "breite": meta.get("breite", 3),
                "hoehe": meta.get("hoehe", 2),
                "rahmenlos": bool(meta.get("rahmenlos", False)),   # ohne Kachel, direkt auf dem Himmel
                "min_breite": meta.get("min_breite", 2),
                "min_hoehe": meta.get("min_hoehe", 2),
                "x": meta.get("x"),          # Standardplatz beim ersten Start (optional)
                "y": meta.get("y"),
            })
        return gefunden

    def quelltext(self, widget_id: str) -> dict:
        ordner = self._ordner(widget_id)
        return {
            "widget_json": (ordner / "widget.json").read_text(encoding="utf-8"),
            "index_html": (ordner / "index.html").read_text(encoding="utf-8"),
            "mitgeliefert": bool(self._meta(ordner).get("mitgeliefert")),
        }

    def anlegen(self, widget_id: str, kopie_von: str | None) -> None:
        ziel = self._ordner(widget_id, muss_existieren=False)
        if ziel.exists():
            raise HTTPException(409, f"Widget {widget_id} gibt es schon")
        shutil.copytree(self._ordner(kopie_von) if kopie_von else self.wurzel / "_vorlage", ziel)
        meta = self._meta(ziel)
        if kopie_von:
            meta["name"] = f"{meta.get('name', kopie_von)} (Kopie)"
        else:
            meta |= {"name": widget_id.replace("-", " ").capitalize(), "beschreibung": "Eigenes Widget"}
        for schluessel in ("x", "y"):
            meta.pop(schluessel, None)
        self._meta_schreiben(ziel, meta)

    def speichern(self, widget_id: str, widget_json: str, index_html: str) -> None:
        ordner = self._eigenes(widget_id, "Mitgelieferte Widgets bleiben unverändert. Bitte als Kopie bearbeiten.")
        try:
            meta = json.loads(widget_json)
        except json.JSONDecodeError as fehler:
            raise HTTPException(400, f"widget.json ist kein gültiges JSON: {fehler}") from None
        if not isinstance(meta, dict) or not meta.get("name"):
            raise HTTPException(400, "widget.json braucht mindestens einen \"name\"")
        self._meta_schreiben(ordner, meta)
        (ordner / "index.html").write_text(index_html, encoding="utf-8")

    def loeschbar(self, widget_id: str) -> None:
        self._eigenes(widget_id, "Mitgelieferte Widgets können nicht gelöscht werden.")

    def loeschen(self, widget_id: str) -> None:
        self.loeschbar(widget_id)
        shutil.rmtree(self._ordner(widget_id))

    # ---- Hilfen

    def _ordner(self, widget_id: str, muss_existieren: bool = True) -> Path:
        """Der Name wird streng geprüft, damit niemand mit ../ aus dem Widget-Ordner herauskommt."""
        if not WIDGET_ID.fullmatch(widget_id):
            raise HTTPException(400, "Name nur aus Kleinbuchstaben, Ziffern und Bindestrich, 2 bis 40 Zeichen")
        ordner = self.wurzel / widget_id
        if muss_existieren and not (ordner / "widget.json").is_file():
            raise HTTPException(404, f"Widget {widget_id} gibt es nicht")
        return ordner

    def _eigenes(self, widget_id: str, meldung: str) -> Path:
        ordner = self._ordner(widget_id)
        if self._meta(ordner).get("mitgeliefert"):
            raise HTTPException(403, meldung)
        return ordner

    @staticmethod
    def _meta(ordner: Path) -> dict:
        return json.loads((ordner / "widget.json").read_text(encoding="utf-8"))

    @staticmethod
    def _meta_schreiben(ordner: Path, meta: dict) -> None:
        meta["mitgeliefert"] = False   # was über die API kommt, ist nie ein mitgeliefertes Widget
        (ordner / "widget.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
