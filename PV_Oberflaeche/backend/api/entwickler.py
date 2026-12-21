"""Entwicklermodus (W3, W5): eigene Widgets im Browser schreiben.

Der Server schreibt dabei Dateien in widgets/. Wer das Dashboard ins Internet stellt, schützt das
Schreiben mit einem Passwort (server/) oder schaltet es mit PV_ENTWICKLER=0 ab.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from . import abhaengigkeiten
from .abhaengigkeiten import SpeicherDep, WidgetsDep, nur_entwickler

router = APIRouter(tags=["Entwickler"])
NUR_ENTWICKLER = [Depends(nur_entwickler)]


class Quelltext(BaseModel):
    widget_json: str
    index_html: str


class NeuesWidget(BaseModel):
    id: str
    kopie_von: str | None = None     # leer = aus der Vorlage


@router.get("/entwickler", summary="Ist der Entwicklermodus eingeschaltet?")
def entwickler_status():
    return {"aktiv": abhaengigkeiten.ENTWICKLER}


@router.get("/widgets/{widget_id}/quelltext", summary="widget.json und index.html eines Widgets")
def quelltext_lesen(widget_id: str, ordner: WidgetsDep):
    return ordner.quelltext(widget_id)


@router.post("/widgets", dependencies=NUR_ENTWICKLER, summary="Neues Widget aus der Vorlage oder als Kopie anlegen")
def widget_anlegen(neu: NeuesWidget, speicher: SpeicherDep, ordner: WidgetsDep):
    ordner.anlegen(neu.id, neu.kopie_von)
    speicher.widgets_abgleichen(ordner.alle())
    return ordner.quelltext(neu.id)


@router.put("/widgets/{widget_id}/quelltext", dependencies=NUR_ENTWICKLER, summary="Eigenes Widget speichern")
def quelltext_speichern(widget_id: str, quelltext: Quelltext, speicher: SpeicherDep, ordner: WidgetsDep):
    ordner.speichern(widget_id, quelltext.widget_json, quelltext.index_html)
    speicher.widgets_abgleichen(ordner.alle())
    return ordner.quelltext(widget_id)


@router.delete("/widgets/{widget_id}", dependencies=NUR_ENTWICKLER, summary="Eigenes Widget löschen")
def widget_loeschen(widget_id: str, speicher: SpeicherDep, ordner: WidgetsDep):
    ordner.loeschbar(widget_id)
    speicher.widget_entfernen(widget_id)
    ordner.loeschen(widget_id)
    return {"geloescht": widget_id}
