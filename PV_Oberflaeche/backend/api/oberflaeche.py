"""Was die Oberfläche braucht: Widget-Liste, Anordnung, Einstellungen."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .abhaengigkeiten import SpeicherDep, WidgetsDep

router = APIRouter(tags=["Oberfläche"])

ERLAUBTE_EINSTELLUNGEN = {"strompreis_eur_kwh", "einspeisetarif_eur_kwh", "farbschema", "farben", "einrichtung_fertig"}


class Platz(BaseModel):
    widget_id: str
    x: int
    y: int
    breite: int
    hoehe: int
    sichtbar: bool = True
    optionen: dict | None = None


@router.get("/widgets", summary="Alle Widgets im Widget-Ordner (W0, W3)")
def widgets(speicher: SpeicherDep, ordner: WidgetsDep):
    """Liest den Widget-Ordner und gleicht die Tabelle `widget` damit ab."""
    gefunden = ordner.alle()
    speicher.widgets_abgleichen(gefunden)
    return gefunden


@router.get("/dashboard", summary="Welche Widgets wo sitzen (W1)")
def dashboard_lesen(speicher: SpeicherDep):
    return speicher.dashboard()


@router.put("/dashboard", summary="Anordnung speichern (W0, W1)")
def dashboard_speichern(plaetze: list[Platz], speicher: SpeicherDep, ordner: WidgetsDep):
    bekannt = {w["id"] for w in widgets(speicher, ordner)}
    for p in plaetze:
        if p.widget_id not in bekannt:
            raise HTTPException(400, f"Unbekanntes Widget: {p.widget_id}")
    speicher.dashboard_speichern([p.model_dump() for p in plaetze])
    return speicher.dashboard()


@router.get("/einstellungen", summary="Preise, Farbschema und Farben")
def einstellungen(speicher: SpeicherDep):
    return {k: v for k, v in speicher.einstellungen().items() if k in ERLAUBTE_EINSTELLUNGEN}


@router.put("/einstellungen", summary="Einstellungen ändern (Startfenster, W8)")
def einstellungen_speichern(werte: dict[str, str], speicher: SpeicherDep):
    unbekannt = set(werte) - ERLAUBTE_EINSTELLUNGEN
    if unbekannt:
        raise HTTPException(400, f"Unbekannte Einstellung: {', '.join(sorted(unbekannt))}")
    for name in ("strompreis_eur_kwh", "einspeisetarif_eur_kwh"):
        try:
            float(werte.get(name, 0))
        except ValueError:
            raise HTTPException(400, f"{name} muss eine Zahl sein") from None
    speicher.einstellungen_speichern(werte)
    return einstellungen(speicher)
