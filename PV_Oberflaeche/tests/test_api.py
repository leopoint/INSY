"""API: Kennzahlen, Zeiten, Eingaben, Widgets und Sicherheit. Läuft gegen beide Datenbanken."""

from datetime import timedelta

import pytest
from conftest import utc
from fastapi.testclient import TestClient

import zeit
from api import app_bauen
from modelle import Energie, Intervall, Messung

MITTAG = utc(2026, 6, 15, 10, 0)   # 12:00 in Wien


@pytest.fixture
def api(speicher, widget_ordner, monkeypatch):
    monkeypatch.setattr(zeit, "jetzt", lambda: MITTAG + timedelta(seconds=20))
    with TestClient(app_bauen(speicher, widget_ordner)) as client:
        client.speicher = speicher
        yield client


@pytest.fixture
def mit_daten(api):
    def tag(t, pv, bezug, einspeisung):
        return Intervall(t, Energie(pv, bezug, einspeisung), 0.0, 0.0, 0.0)
    api.speicher.intervalle_nachtragen([
        tag(MITTAG - timedelta(minutes=5), 6000.0, 1000.0, 2000.0),                # heute
        tag(utc(2026, 6, 14, 21, 55), 1000.0, 0.0, 0.0),                            # gestern 23:55 Ortszeit
        tag(utc(2026, 6, 14, 22, 0), 2000.0, 3000.0, 0.0),                          # heute 00:00 Ortszeit
        tag(utc(2026, 5, 1, 10, 0), 10000.0, 0.0, 10000.0),                         # voriger Monat
    ])
    api.speicher.messung_speichern(MITTAG, Messung(MITTAG, 4000.0, 1000.0, -2500.0, -500.0, 80.0), Energie())
    return api


def test_ohne_daten(api):
    assert api.get("/api/v1/live").status_code == 503
    assert api.get("/api/v1/status").json()["erreichbar"] is False
    assert api.get("/api/v1/kennzahlen").json()["autarkie_prozent"] is None
    assert api.get("/api/v1/ertrag").json() == []


def test_live(mit_daten):
    live = mit_daten.get("/api/v1/live").json()
    assert live["zeit"] == "2026-06-15T12:00:00+02:00"
    assert (live["pv_w"], live["haus_w"], live["netz_w"], live["akku_w"]) == (4000, 1000, -2500, -500)
    assert (live["autarkie_prozent"], live["eigenverbrauch_prozent"]) == (100, 37.5)
    assert live["tag_wh"] == 8000
    status = mit_daten.get("/api/v1/status").json()
    assert (status["erreichbar"], status["sekunden_seit_kontakt"]) == (True, 20)


def test_ein_tag_beginnt_um_mitternacht_ortszeit(mit_daten):
    tage = mit_daten.get("/api/v1/ertrag?periode=tag&anzahl=2").json()
    assert [(t["periode"], t["erzeugt_kwh"]) for t in tage] == [("2026-06-14", 1.0), ("2026-06-15", 8.0)]
    zeiten = [w["zeit"][11:16] for w in mit_daten.get("/api/v1/messwerte").json()]
    assert zeiten == ["00:00", "11:55", "12:00"]


def test_ertrag_je_monat_und_jahr(mit_daten):
    monate = mit_daten.get("/api/v1/ertrag?periode=monat&anzahl=2").json()
    assert [(m["periode"], m["erzeugt_kwh"]) for m in monate] == [("2026-05", 10.0), ("2026-06", 9.0)]
    assert mit_daten.get("/api/v1/ertrag?periode=jahr").json()[0]["erzeugt_kwh"] == 19.0


def test_kennzahlen(mit_daten):
    k = mit_daten.get("/api/v1/kennzahlen").json()
    assert (k["erzeugt_kwh"], k["eigenverbrauch_kwh"], k["bezogen_kwh"], k["verbraucht_kwh"]) == (8, 6, 4, 10)
    assert (k["autarkie_prozent"], k["eigenverbrauch_prozent"]) == (60, 75)
    assert k["ersparnis_eur"] == round(6 * 0.30 + 2 * 0.08, 2)


def test_ersparnis_passt_zu_den_kennzahlen(mit_daten):
    e = mit_daten.get("/api/v1/ersparnis").json()
    k = mit_daten.get("/api/v1/kennzahlen?von=2026-06-01&bis=2026-06-15").json()
    assert e["monat"] == k["ersparnis_eur"]
    assert e["gesamt"] == round(7 * 0.30 + 12 * 0.08, 2)


def test_export(mit_daten):
    csv = mit_daten.get("/api/v1/export").text.splitlines()
    assert csv[0].startswith("zeit,zeit_utc,p_pv_w")
    assert csv[1].startswith("2026-06-15 00:00:00,2026-06-14T22:00:00Z")
    assert len(mit_daten.get("/api/v1/export?format=json").json()) == 3


@pytest.mark.parametrize("pfad", [
    "messwerte?von=gestern", "messwerte?von=2026-02-30", "messwerte?von=2026-06-15&bis=2026-06-01",
    "ertrag?periode=woche", "ertrag?anzahl=0", "rohdaten?anzahl=9999"])
def test_falsche_eingaben_werden_abgelehnt(api, pfad):
    assert api.get(f"/api/v1/{pfad}").status_code in (400, 422)


def test_einstellungen(api):
    assert api.put("/api/v1/einstellungen", json={"strompreis_eur_kwh": "0.35"}).json()["strompreis_eur_kwh"] == "0.35"
    assert api.put("/api/v1/einstellungen", json={"admin": "1"}).status_code == 400
    assert api.put("/api/v1/einstellungen", json={"strompreis_eur_kwh": "billig"}).status_code == 400


def test_dashboard_speichern(api):
    platz = {"widget_id": "status", "x": 0, "y": 0, "breite": 4, "hoehe": 2}
    assert api.put("/api/v1/dashboard", json=[platz]).json()[0]["widget_id"] == "status"
    assert api.put("/api/v1/dashboard", json=[{**platz, "widget_id": "fehlt"}]).status_code == 400
    assert len(api.get("/api/v1/dashboard").json()) == 1


# ---- Entwicklermodus und Sicherheit

def test_eigenes_widget_anlegen_aendern_loeschen(api, widget_ordner):
    assert api.post("/api/v1/widgets", json={"id": "mein-widget"}).status_code == 200
    assert api.post("/api/v1/widgets", json={"id": "mein-widget"}).status_code == 409
    neu = {"widget_json": '{"name": "Meins", "mitgeliefert": true}', "index_html": "<p>Hallo</p>"}
    gespeichert = api.put("/api/v1/widgets/mein-widget/quelltext", json=neu).json()
    assert gespeichert["index_html"] == "<p>Hallo</p>" and gespeichert["mitgeliefert"] is False
    assert "mein-widget" in {w["id"] for w in api.get("/api/v1/widgets").json()}
    assert api.put("/api/v1/widgets/mein-widget/quelltext", json={**neu, "widget_json": "{"}).status_code == 400
    assert api.delete("/api/v1/widgets/mein-widget").status_code == 200
    assert not (widget_ordner / "mein-widget").exists()


def test_mitgelieferte_widgets_sind_geschuetzt(api):
    neu = {"widget_json": '{"name": "x"}', "index_html": ""}
    assert api.put("/api/v1/widgets/status/quelltext", json=neu).status_code == 403
    assert api.delete("/api/v1/widgets/status").status_code == 403


@pytest.mark.parametrize("name", ["../boese", "..", "_vorlage", "a/b", "Gross", "x\n", "a" * 41])
def test_niemand_kommt_aus_dem_widget_ordner(api, name):
    assert api.post("/api/v1/widgets", json={"id": name}).status_code == 400
    assert api.post("/api/v1/widgets", json={"id": "kopie", "kopie_von": name}).status_code == 400


def test_widget_seiten_sind_immer_abgeschottet(api):
    regel = api.get("/widgets/status/index.html").headers["content-security-policy"]
    assert regel.startswith("sandbox") and "allow-same-origin" not in regel


def test_widgets_duerfen_nur_lesen(api):
    """Ein Widget hat den Origin "null". Der Browser fragt vor dem Schreiben nach, die API sagt nein."""
    frage = {"Origin": "null", "Access-Control-Request-Method": "PUT"}
    assert api.options("/api/v1/einstellungen", headers=frage).status_code == 400


def test_entwicklermodus_laesst_sich_abschalten(api, monkeypatch):
    monkeypatch.setattr("api.abhaengigkeiten.ENTWICKLER", False)
    assert api.get("/api/v1/entwickler").json() == {"aktiv": False}
    assert api.post("/api/v1/widgets", json={"id": "neu"}).status_code == 403
    assert api.delete("/api/v1/widgets/status").status_code == 403
