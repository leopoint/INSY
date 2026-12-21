"""Messdaten: Live-Werte, Verlauf, Ertrag, Kennzahlen, Export."""

import csv
import io
import json
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

import zeit
from dienste import kennzahlen as rechnen

from .abhaengigkeiten import SpeicherDep

router = APIRouter(tags=["Messdaten"])

Von = Annotated[date | None, Query(description="YYYY-MM-DD, Standard heute")]
Bis = Annotated[date | None, Query(description="YYYY-MM-DD inklusive, Standard wie von")]


def zeitraum(von: date | None, bis: date | None) -> tuple[date, date]:
    von = von or zeit.heute()
    bis = bis or von
    if bis < von:
        raise HTTPException(400, "\"bis\" liegt vor \"von\"")
    return von, bis


def ortszeit(zeilen: list[dict]) -> list[dict]:
    return [{**z, "zeit": zeit.in_ortszeit(z["zeit"])} for z in zeilen]


@router.get("/live", summary="Aktuelle Leistungen (M1)")
def live(speicher: SpeicherDep):
    werte = rechnen.live(speicher)
    if not werte:
        raise HTTPException(503, "Noch keine Daten, läuft der Sammler?")
    return {**werte, "zeit": zeit.in_ortszeit(werte["zeit"])}


@router.get("/status", summary="Zustand und letzter Kontakt (M5)")
def status(speicher: SpeicherDep):
    letzte, ereignisse = speicher.live(), ortszeit(speicher.ereignisse(10))
    aktuell = ereignisse[0] if ereignisse else {}
    sekunden = int((zeit.jetzt() - letzte["zeit"]).total_seconds()) if letzte else None
    return {
        "zustand": aktuell.get("meldung", "noch keine Daten"),
        "statuscode": aktuell.get("statuscode"),
        "seit": aktuell.get("zeit"),
        "letzter_kontakt": zeit.in_ortszeit(letzte["zeit"]) if letzte else None,
        "sekunden_seit_kontakt": sekunden,
        "erreichbar": sekunden is not None and sekunden < 30,
        "ereignisse": ereignisse,
    }


@router.get("/messwerte", summary="5-Minuten-Werte eines Zeitraums (M3)")
def messwerte(speicher: SpeicherDep, von: Von = None, bis: Bis = None):
    return ortszeit(speicher.messwerte(*zeit.tage(*zeitraum(von, bis))))


@router.get("/ertrag", summary="Ertrag in kWh je Tag, Monat oder Jahr (M4)")
def ertrag(speicher: SpeicherDep, periode: Literal["tag", "monat", "jahr"] = "tag",
           anzahl: Annotated[int, Query(ge=1, le=366)] = 14):
    return rechnen.ertrag(speicher, periode, anzahl, zeit.heute())


@router.get("/kennzahlen", summary="Autarkie, Eigenverbrauch und Ersparnis eines Zeitraums")
def kennzahlen(speicher: SpeicherDep, von: Von = None, bis: Bis = None):
    return rechnen.kennzahlen(speicher, *zeitraum(von, bis))


@router.get("/ersparnis", summary="Gespartes Geld in Euro")
def ersparnis(speicher: SpeicherDep):
    return rechnen.ersparnis(speicher, zeit.heute())


@router.get("/export", summary="Messwerte als CSV oder JSON herunterladen (M6)")
def export(speicher: SpeicherDep, von: Von = None, bis: Bis = None, format: Literal["csv", "json"] = "csv"):
    von, bis = zeitraum(von, bis)
    zeilen = messwerte(speicher, von, bis)
    kopf = {"Content-Disposition": f'attachment; filename="pv_{von}_{bis}.{format}"'}
    if format == "json":
        inhalt = json.dumps([{**z, "zeit": z["zeit"].isoformat()} for z in zeilen])
        return Response(inhalt, media_type="application/json", headers=kopf)
    puffer = io.StringIO()
    if zeilen:
        # Zwei Zeitspalten: Ortszeit, wie Excel sie versteht, und UTC, die auch bei der Zeitumstellung eindeutig ist
        zeilen = [{"zeit": f"{z['zeit']:%Y-%m-%d %H:%M:%S}",
                   "zeit_utc": f"{z['zeit'].astimezone(zeit.UTC):%Y-%m-%dT%H:%M:%SZ}",
                   **{k: v for k, v in z.items() if k != "zeit"}} for z in zeilen]
        schreiber = csv.DictWriter(puffer, fieldnames=list(zeilen[0]))
        schreiber.writeheader()
        schreiber.writerows(zeilen)
    return Response(puffer.getvalue(), media_type="text/csv", headers=kopf)


@router.get("/rohdaten", summary="Original-Antworten des Geräts (S1)")
def rohdaten(speicher: SpeicherDep, anzahl: Annotated[int, Query(ge=1, le=50)] = 1):
    return ortszeit(speicher.rohdaten(anzahl))


@router.get("/anlage", summary="Name, Modell und Leistung der Anlage")
def anlage(speicher: SpeicherDep):
    return speicher.anlage()
