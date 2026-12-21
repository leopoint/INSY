"""Setzt die API zusammen: Speicher, Widget-Ordner, die drei Bereiche und (optional) die Oberfläche."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from speicher import Speicher, speicher_oeffnen

from . import entwickler, messdaten, oberflaeche
from .widgetordner import WidgetOrdner

BASIS = Path(__file__).resolve().parent.parent.parent

# Zweite Schutzschicht für Widgets: Auch wenn jemand eine Widget-Seite direkt im Browser öffnet
# (neuer Tab, Popup aus einem Widget), läuft sie abgeschottet wie im iframe. Ohne das hätte ein
# böses Widget dort denselben Origin wie das Dashboard und könnte mit dessen Anmeldung schreiben.
WIDGET_SANDBOX = "sandbox allow-scripts allow-downloads allow-popups"


def app_bauen(speicher: Speicher | None = None, widgets: Path | None = None) -> FastAPI:
    """Ohne Angaben gelten die Umgebungsvariablen. Tests geben Speicher und Widget-Ordner selbst vor."""
    speicher = speicher or speicher_oeffnen()
    widgets = widgets or Path(os.environ.get("PV_WIDGETS", BASIS / "widgets"))

    @asynccontextmanager
    async def lebenszeit(_: FastAPI):
        speicher.anlegen()
        yield

    app = FastAPI(
        title="PV-Oberfläche API", version="1.1", lifespan=lebenszeit,
        description="Lesender Zugriff auf alle gespeicherten Messwerte der PV-Anlage. Dieselbe API nutzen die "
                    "mitgelieferten Widgets, eigene Widgets und eigene Programme. Zeiten kommen als Ortszeit "
                    "mit Abstand zu UTC, z. B. 2026-12-15T15:22:24+01:00.",
    )
    app.state.speicher = speicher
    app.state.widgets = WidgetOrdner(widgets)
    # Widgets laufen in einem abgeschotteten iframe (eigener "Origin"), deshalb CORS für Lesezugriffe
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

    @app.middleware("http")
    async def widgets_abschotten(request, call_next):
        antwort = await call_next(request)
        if request.url.path.startswith("/widgets/"):
            antwort.headers["Content-Security-Policy"] = WIDGET_SANDBOX
            antwort.headers["X-Content-Type-Options"] = "nosniff"
        return antwort

    for bereich in (messdaten, oberflaeche, entwickler):
        app.include_router(bereich.router, prefix="/api/v1")
    app.mount("/widgets", StaticFiles(directory=widgets), name="widgets")

    # Die Oberfläche ist ein eigener Teil (oberflaeche/ → frontend/). Für den Start mit einem Befehl liefert
    # die API sie mit aus, mit PV_OBERFLAECHE=0 läuft sie ganz ohne (siehe docker-compose.yml).
    ordner = os.environ.get("PV_OBERFLAECHE", str(BASIS / "frontend"))
    if ordner != "0" and (Path(ordner) / "index.html").is_file():
        app.mount("/static", StaticFiles(directory=ordner), name="static")

        @app.get("/", include_in_schema=False)
        def startseite():
            return FileResponse(Path(ordner) / "index.html")

    return app


app = app_bauen()
