"""API-Server (FastAPI): der einzige Weg zu den Daten, für Widgets, Oberfläche und eigene Skripte.

Eigenständiger Teil: kennt den Speicher nur über seinen Vertrag (speicher/vertrag.py) und die Oberfläche
nur über HTTP. Vom Wechselrichter weiß er nichts.
Automatische Dokumentation zum Ausprobieren: http://localhost:8000/docs

Start allein:  uvicorn api:app --app-dir backend --port 8000
"""

from .app import app, app_bauen

__all__ = ["app", "app_bauen"]
