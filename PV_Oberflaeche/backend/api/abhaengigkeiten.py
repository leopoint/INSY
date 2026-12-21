"""Was die Endpunkte brauchen, bekommen sie hier (FastAPI-Dependencies). Welche Datenbank es ist, sehen sie nicht."""

import os
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from speicher import Speicher

from .widgetordner import WidgetOrdner

ENTWICKLER = os.environ.get("PV_ENTWICKLER", "1") != "0"


def _speicher(request: Request) -> Speicher:
    return request.app.state.speicher


def _widgets(request: Request) -> WidgetOrdner:
    return request.app.state.widgets


def nur_entwickler() -> None:
    if not ENTWICKLER:
        raise HTTPException(403, "Entwicklermodus ist abgeschaltet (PV_ENTWICKLER=0)")


SpeicherDep = Annotated[Speicher, Depends(_speicher)]
WidgetsDep = Annotated[WidgetOrdner, Depends(_widgets)]
