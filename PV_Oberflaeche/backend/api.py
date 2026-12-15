"""API-Server (FastAPI): der einzige Weg zu den Daten, für Widgets und eigene Skripte.

Liefert außerdem die Oberfläche (frontend/) und die Widgets (widgets/) aus.
Automatische Dokumentation zum Ausprobieren: http://localhost:8000/docs

Start:  uvicorn api:app --app-dir backend --port 8000
"""

import csv
import io
import json
import os
import re
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from pydantic import BaseModel

import db

BASIS = Path(__file__).resolve().parent.parent
WIDGET_ORDNER = Path(os.environ.get("PV_WIDGETS", BASIS / "widgets"))
ANLAGE = 1

app = FastAPI(
    title="PV-Oberfläche API",
    version="1.0",
    description="Lesender Zugriff auf alle gespeicherten Messwerte der PV-Anlage. "
    "Dieselbe API nutzen die mitgelieferten Widgets, eigene Widgets und eigene Programme.",
)
# Widgets laufen in einem abgeschotteten iframe (eigener "Origin"), deshalb CORS für Lesezugriffe
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

db.anlegen(os.environ.get("PV_URL", "http://localhost:8080"))


# ------------------------------------------------------------------ Hilfsfunktionen

def abfrage(sql: str, *params) -> list[dict]:
    with db.verbinden() as con:
        return [dict(z) for z in con.execute(sql, params).fetchall()]


def einstellungen_lesen() -> dict[str, str]:
    return {z["schluessel"]: z["wert"] for z in abfrage("SELECT * FROM einstellung")}


def letzte_rohantwort(endpunkt: str) -> dict | None:
    zeilen = abfrage(
        "SELECT zeit, json FROM rohantwort WHERE anlage_id = %s AND endpunkt = %s ORDER BY id DESC LIMIT 1",
        ANLAGE, endpunkt,
    )
    return zeilen[0] if zeilen else None


def zeitraum(von: str | None, bis: str | None) -> tuple[str, str]:
    """Standard ist heute; 'bis' gilt inklusive des ganzen Tages."""
    von = von or date.today().isoformat()
    bis = bis or von
    return von, (date.fromisoformat(bis[:10]) + timedelta(days=1)).isoformat()


# ------------------------------------------------------------------ Messdaten

@app.get("/api/v1/live", tags=["Messdaten"], summary="Aktuelle Leistungen (M1)")
def live():
    roh = letzte_rohantwort("GetPowerFlowRealtimeData.fcgi")
    if not roh:
        raise HTTPException(503, "Noch keine Daten, läuft der Sammler?")
    daten = roh["json"]["Body"]["Data"]
    site = daten["Site"]
    wr = next(iter(daten["Inverters"].values()), {})
    return {
        "zeit": roh["zeit"],
        "pv_w": site.get("P_PV") or 0,
        "haus_w": -(site.get("P_Load") or 0),
        "netz_w": site.get("P_Grid") or 0,          # + Bezug, - Einspeisung
        "akku_w": site.get("P_Akku") or 0,          # + Entladen, - Laden
        "soc_prozent": wr.get("SOC"),
        "autarkie_prozent": site.get("rel_Autonomy"),
        "eigenverbrauch_prozent": site.get("rel_SelfConsumption"),
        "tag_wh": site.get("E_Day"),
    }


@app.get("/api/v1/status", tags=["Messdaten"], summary="Zustand und letzter Kontakt (M5)")
def status():
    roh = letzte_rohantwort("GetPowerFlowRealtimeData.fcgi")
    ereignisse = abfrage(
        "SELECT zeit, statuscode, meldung FROM ereignis WHERE anlage_id = %s ORDER BY id DESC LIMIT 10", ANLAGE
    )
    sekunden = None
    if roh:
        sekunden = int((datetime.now() - roh["zeit"]).total_seconds())
    aktuell = ereignisse[0] if ereignisse else None
    return {
        "zustand": aktuell["meldung"] if aktuell else "noch keine Daten",
        "statuscode": aktuell["statuscode"] if aktuell else None,
        "seit": aktuell["zeit"] if aktuell else None,
        "letzter_kontakt": roh["zeit"] if roh else None,
        "sekunden_seit_kontakt": sekunden,
        "erreichbar": sekunden is not None and sekunden < 30,
        "ereignisse": ereignisse,
    }


@app.get("/api/v1/messwerte", tags=["Messdaten"], summary="5-Minuten-Werte eines Zeitraums (M3)")
def messwerte(von: str | None = Query(None, description="YYYY-MM-DD, Standard heute"),
              bis: str | None = Query(None, description="YYYY-MM-DD inklusive")):
    a, b = zeitraum(von, bis)
    return abfrage(
        "SELECT zeit, p_pv_w, p_last_w, p_netz_w, p_akku_w, soc_prozent, e_pv_wh, e_bezug_wh, e_einspeisung_wh "
        "FROM messwert WHERE anlage_id = %s AND zeit >= %s AND zeit < %s ORDER BY zeit",
        ANLAGE, a, b,
    )


@app.get("/api/v1/ertrag", tags=["Messdaten"], summary="Ertrag in kWh je Tag, Monat oder Jahr (M4)")
def ertrag(periode: Literal["tag", "monat", "jahr"] = "tag", anzahl: int = Query(14, ge=1, le=366)):
    format_ = {"tag": "YYYY-MM-DD", "monat": "YYYY-MM", "jahr": "YYYY"}[periode]
    zeilen = abfrage(
        "SELECT to_char(zeit, %s) AS periode, "
        "ROUND((SUM(e_pv_wh) / 1000)::numeric, 2)::float AS erzeugt_kwh, "
        "ROUND((SUM(e_einspeisung_wh) / 1000)::numeric, 2)::float AS eingespeist_kwh, "
        "ROUND((SUM(e_bezug_wh) / 1000)::numeric, 2)::float AS bezogen_kwh "
        "FROM messwert WHERE anlage_id = %s GROUP BY periode ORDER BY periode DESC LIMIT %s",
        format_, ANLAGE, anzahl,
    )
    return list(reversed(zeilen))


@app.get("/api/v1/ersparnis", tags=["Messdaten"], summary="Gespartes Geld in Euro")
def ersparnis():
    e = einstellungen_lesen()
    preis, tarif = float(e["strompreis_eur_kwh"]), float(e["einspeisetarif_eur_kwh"])
    heute = date.today()
    grenzen = {
        "heute": heute.isoformat(),
        "monat": heute.replace(day=1).isoformat(),
        "jahr": heute.replace(month=1, day=1).isoformat(),
        "gesamt": "1970-01-01",
    }
    ergebnis = {"strompreis_eur_kwh": preis, "einspeisetarif_eur_kwh": tarif}
    for name, ab in grenzen.items():
        z = abfrage(
            "SELECT COALESCE(SUM(GREATEST(COALESCE(e_pv_wh, 0) - COALESCE(e_einspeisung_wh, 0), 0)), 0) AS eigen, "
            "COALESCE(SUM(e_einspeisung_wh), 0) AS einsp FROM messwert WHERE anlage_id = %s AND zeit >= %s",
            ANLAGE, ab,
        )[0]
        ergebnis[name] = round(z["eigen"] / 1000 * preis + z["einsp"] / 1000 * tarif, 2)
    return ergebnis


@app.get("/api/v1/export", tags=["Messdaten"], summary="Messwerte als CSV oder JSON herunterladen (M6)")
def export(von: str | None = None, bis: str | None = None, format: Literal["csv", "json"] = "csv"):
    zeilen = messwerte(von, bis)
    name = f"pv_{von or date.today()}_{bis or von or date.today()}"
    if format == "json":
        return JSONResponse(zeilen, headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    puffer = io.StringIO()
    if zeilen:
        schreiber = csv.DictWriter(puffer, fieldnames=list(zeilen[0]))
        schreiber.writeheader()
        schreiber.writerows(zeilen)
    return Response(puffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@app.get("/api/v1/rohdaten", tags=["Messdaten"], summary="Original-Antworten des Wechselrichters (S1)")
def rohdaten(anzahl: int = Query(1, ge=1, le=50)):
    return abfrage(
        "SELECT zeit, endpunkt, json FROM rohantwort WHERE anlage_id = %s ORDER BY id DESC LIMIT %s", ANLAGE, anzahl
    )


@app.get("/api/v1/anlage", tags=["Messdaten"], summary="Name, Modell und Leistung der Anlage")
def anlage():
    return abfrage("SELECT * FROM anlage WHERE id = %s", ANLAGE)[0]


# ------------------------------------------------------------------ Widgets und Dashboard

@app.get("/api/v1/widgets", tags=["Oberfläche"], summary="Alle Widgets im Widget-Ordner (W0, W3)")
def widgets():
    """Liest jeden Unterordner mit widget.json ein und gleicht die Tabelle `widget` ab."""
    gefunden = []
    for ordner in sorted(WIDGET_ORDNER.iterdir()):
        datei = ordner / "widget.json"
        if not datei.is_file() or ordner.name.startswith("_"):
            continue
        meta = json.loads(datei.read_text(encoding="utf-8"))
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
    with db.verbinden() as con:
        con.cursor().executemany(
            "INSERT INTO widget (id, name, beschreibung, version, mitgeliefert) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET name = excluded.name, beschreibung = excluded.beschreibung, "
            "version = excluded.version, mitgeliefert = excluded.mitgeliefert",
            [(w["id"], w["name"], w["beschreibung"], w["version"], w["mitgeliefert"]) for w in gefunden],
        )
    return gefunden


class Platz(BaseModel):
    widget_id: str
    x: int
    y: int
    breite: int
    hoehe: int
    sichtbar: bool = True
    optionen: dict | None = None


@app.get("/api/v1/dashboard", tags=["Oberfläche"], summary="Welche Widgets wo sitzen (W1)")
def dashboard_lesen():
    return abfrage("SELECT * FROM dashboard_platz ORDER BY y, x, id")


@app.put("/api/v1/dashboard", tags=["Oberfläche"], summary="Anordnung speichern (W0, W1)")
def dashboard_speichern(plaetze: list[Platz]):
    bekannt = {w["id"] for w in widgets()}
    for p in plaetze:
        if p.widget_id not in bekannt:
            raise HTTPException(400, f"Unbekanntes Widget: {p.widget_id}")
    with db.verbinden() as con:
        con.execute("DELETE FROM dashboard_platz")
        con.cursor().executemany(
            "INSERT INTO dashboard_platz (widget_id, x, y, breite, hoehe, sichtbar, optionen) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [(p.widget_id, p.x, p.y, p.breite, p.hoehe, p.sichtbar,
              Jsonb(p.optionen) if p.optionen else None) for p in plaetze],
        )
    return dashboard_lesen()


ERLAUBTE_EINSTELLUNGEN = {"strompreis_eur_kwh", "einspeisetarif_eur_kwh", "farbschema", "farben", "einrichtung_fertig"}


@app.get("/api/v1/einstellungen", tags=["Oberfläche"], summary="Preise, Farbschema und Farben")
def einstellungen():
    return {k: v for k, v in einstellungen_lesen().items() if k in ERLAUBTE_EINSTELLUNGEN}


@app.put("/api/v1/einstellungen", tags=["Oberfläche"], summary="Einstellungen ändern (Startfenster, W8)")
def einstellungen_speichern(werte: dict[str, str]):
    unbekannt = set(werte) - ERLAUBTE_EINSTELLUNGEN
    if unbekannt:
        raise HTTPException(400, f"Unbekannte Einstellung: {', '.join(sorted(unbekannt))}")
    with db.verbinden() as con:
        con.cursor().executemany(
            "INSERT INTO einstellung (schluessel, wert) VALUES (%s, %s) "
            "ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert",
            list(werte.items()),
        )
    return einstellungen()


# ------------------------------------------------------------------ Entwicklermodus (W3, W5)
# Eigene Widgets im Browser schreiben: Quelltext lesen, neu anlegen, speichern, löschen.
# Der Server schreibt dabei Dateien in widgets/. Wer das Dashboard ins Internet stellt,
# schaltet den Entwicklermodus mit PV_ENTWICKLER=0 ab.

ENTWICKLER = os.environ.get("PV_ENTWICKLER", "1") != "0"
WIDGET_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")


def widget_ordner(widget_id: str, muss_existieren: bool = True) -> Path:
    if not WIDGET_ID.match(widget_id):
        raise HTTPException(400, "Name nur aus Kleinbuchstaben, Ziffern und Bindestrich, 2 bis 40 Zeichen")
    ordner = WIDGET_ORDNER / widget_id
    if muss_existieren and not (ordner / "widget.json").is_file():
        raise HTTPException(404, f"Widget {widget_id} gibt es nicht")
    return ordner


def nur_entwickler() -> None:
    if not ENTWICKLER:
        raise HTTPException(403, "Entwicklermodus ist abgeschaltet (PV_ENTWICKLER=0)")


def mitgeliefert(ordner: Path) -> bool:
    return bool(json.loads((ordner / "widget.json").read_text(encoding="utf-8")).get("mitgeliefert"))


class Quelltext(BaseModel):
    widget_json: str
    index_html: str


class NeuesWidget(BaseModel):
    id: str
    kopie_von: str | None = None     # leer = aus der Vorlage


@app.get("/api/v1/entwickler", tags=["Entwickler"], summary="Ist der Entwicklermodus eingeschaltet?")
def entwickler_status():
    return {"aktiv": ENTWICKLER}


@app.get("/api/v1/widgets/{widget_id}/quelltext", tags=["Entwickler"], summary="widget.json und index.html eines Widgets")
def quelltext_lesen(widget_id: str):
    ordner = widget_ordner(widget_id)
    return {
        "widget_json": (ordner / "widget.json").read_text(encoding="utf-8"),
        "index_html": (ordner / "index.html").read_text(encoding="utf-8"),
        "mitgeliefert": mitgeliefert(ordner),
    }


@app.post("/api/v1/widgets", tags=["Entwickler"], summary="Neues Widget aus der Vorlage oder als Kopie anlegen")
def widget_anlegen(neu: NeuesWidget):
    nur_entwickler()
    ziel = widget_ordner(neu.id, muss_existieren=False)
    if ziel.exists():
        raise HTTPException(409, f"Widget {neu.id} gibt es schon")
    quelle = widget_ordner(neu.kopie_von) if neu.kopie_von else WIDGET_ORDNER / "_vorlage"
    shutil.copytree(quelle, ziel)
    meta = json.loads((ziel / "widget.json").read_text(encoding="utf-8"))
    meta["mitgeliefert"] = False
    if neu.kopie_von:
        meta["name"] = f"{meta.get('name', neu.kopie_von)} (Kopie)"
    else:
        meta["name"] = neu.id.replace("-", " ").capitalize()
        meta["beschreibung"] = "Eigenes Widget"
    for schluessel in ("x", "y"):
        meta.pop(schluessel, None)
    (ziel / "widget.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    widgets()
    return quelltext_lesen(neu.id)


@app.put("/api/v1/widgets/{widget_id}/quelltext", tags=["Entwickler"], summary="Eigenes Widget speichern")
def quelltext_speichern(widget_id: str, quelltext: Quelltext):
    nur_entwickler()
    ordner = widget_ordner(widget_id)
    if mitgeliefert(ordner):
        raise HTTPException(403, "Mitgelieferte Widgets bleiben unverändert. Bitte als Kopie bearbeiten.")
    try:
        meta = json.loads(quelltext.widget_json)
    except json.JSONDecodeError as fehler:
        raise HTTPException(400, f"widget.json ist kein gültiges JSON: {fehler}")
    if not isinstance(meta, dict) or not meta.get("name"):
        raise HTTPException(400, "widget.json braucht mindestens einen \"name\"")
    meta["mitgeliefert"] = False
    (ordner / "widget.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ordner / "index.html").write_text(quelltext.index_html, encoding="utf-8")
    widgets()
    return quelltext_lesen(widget_id)


@app.delete("/api/v1/widgets/{widget_id}", tags=["Entwickler"], summary="Eigenes Widget löschen")
def widget_loeschen(widget_id: str):
    nur_entwickler()
    ordner = widget_ordner(widget_id)
    if mitgeliefert(ordner):
        raise HTTPException(403, "Mitgelieferte Widgets können nicht gelöscht werden.")
    with db.verbinden() as con:
        con.execute("DELETE FROM dashboard_platz WHERE widget_id = %s", (widget_id,))
        con.execute("DELETE FROM widget WHERE id = %s", (widget_id,))
    shutil.rmtree(ordner)
    return {"geloescht": widget_id}


# ------------------------------------------------------------------ Oberfläche ausliefern

app.mount("/widgets", StaticFiles(directory=WIDGET_ORDNER), name="widgets")
app.mount("/static", StaticFiles(directory=BASIS / "frontend"), name="static")


@app.get("/", include_in_schema=False)
def startseite():
    return FileResponse(BASIS / "frontend" / "index.html")
