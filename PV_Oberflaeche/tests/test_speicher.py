"""Vertragstests für den Speicher: Jede Datenbank muss sich genau gleich verhalten."""

from datetime import timedelta
from threading import Thread

import pytest
from conftest import leerer_speicher, utc

from modelle import Energie, Intervall, Messung

T = utc(2026, 6, 1, 10, 0)


def messung(t=T, **werte):
    return Messung(**{"zeit": t, "pv_w": 3000.0, "haus_w": 1000.0, "netz_w": -2000.0, "soc_prozent": 50.0, **werte})


def test_anlegen_darf_oft_laufen(speicher):
    speicher.einstellungen_speichern({"strompreis_eur_kwh": "0.42"})
    speicher.anlegen()
    assert speicher.einstellungen()["strompreis_eur_kwh"] == "0.42"
    assert speicher.anlage()["name"] == "Meine PV-Anlage"


@pytest.mark.parametrize("art", ["sqlite", "mariadb"])
def test_sammler_und_api_starten_gleichzeitig(art, tmp_path):
    s, fehler = leerer_speicher(art, tmp_path), []

    def starten():
        try:
            s.anlegen()
        except Exception as e:
            fehler.append(e)

    laeufe = [Thread(target=starten) for _ in range(4)]
    [t.start() for t in laeufe]
    [t.join() for t in laeufe]
    assert not fehler
    with s.verbinden() as cur:
        cur.execute("SELECT version FROM schema_version")
        versionen = [z["version"] for z in cur.fetchall()]
    assert len(versionen) == len(set(versionen)) >= 1


def test_live_zeigt_die_letzte_messung(speicher):
    assert speicher.live() is None
    speicher.messung_speichern(T, messung(), Energie())
    speicher.messung_speichern(T, messung(T + timedelta(seconds=10), pv_w=3100.0), Energie())
    live = speicher.live()
    assert live["zeit"] == T + timedelta(seconds=10)
    assert live["zeit"].utcoffset() == timedelta(0)
    assert (live["p_pv_w"], live["soc_prozent"]) == (3100.0, 50.0)


def test_letzter_wert_gewinnt_aber_fehlende_werte_loeschen_nichts(speicher):
    speicher.messung_speichern(T, messung(zaehler=Energie(500.0, 10.0, 5.0)), Energie(20.0, 1.0, 2.0))
    speicher.messung_speichern(T, messung(pv_w=10.0), Energie())   # Gerät liefert gerade keine Zähler
    [zeile] = speicher.messwerte(T, T + timedelta(minutes=5))
    assert (zeile["p_pv_w"], zeile["e_pv_wh"], zeile["e_einspeisung_wh"]) == (10.0, 20.0, 2.0)
    assert speicher.letzter_zaehlerstand("pv_wh", T + timedelta(minutes=5)) == (T, 500.0)


def test_letzter_zaehlerstand_liegt_davor(speicher):
    assert speicher.letzter_zaehlerstand("bezug_wh", T) is None
    for i in range(3):
        t = T + timedelta(minutes=5 * i)
        speicher.messung_speichern(t, messung(t, zaehler=Energie(bezug_wh=100.0 + i)), Energie())
    assert speicher.letzter_zaehlerstand("bezug_wh", T + timedelta(minutes=10)) == (T + timedelta(minutes=5), 101.0)
    assert speicher.letzter_zaehlerstand("pv_wh", T + timedelta(hours=1)) is None


def test_nachtragen_ueberschreibt_nichts(speicher):
    speicher.messung_speichern(T, messung(), Energie(20.0, 0.0, 0.0))
    speicher.intervalle_nachtragen([Intervall(T, Energie(999.0, 0.0, 0.0), 1.0, 1.0, 1.0),
                                    Intervall(T + timedelta(minutes=5), Energie(30.0, 0.0, 0.0))])
    werte = speicher.messwerte(T, T + timedelta(hours=1))
    assert [w["e_pv_wh"] for w in werte] == [20.0, 30.0]
    assert werte[1]["p_pv_w"] is None
    speicher.intervalle_nachtragen([])


def test_zeitraum_ende_gehoert_nicht_dazu(speicher):
    speicher.intervalle_nachtragen([Intervall(T + timedelta(minutes=5 * i), Energie(1.0, 0.0, 0.0)) for i in range(4)])
    werte = speicher.messwerte(T, T + timedelta(minutes=15))
    assert [w["zeit"] for w in werte] == [T + timedelta(minutes=5 * i) for i in range(3)]


def test_energie_je_stunde(speicher):
    speicher.intervalle_nachtragen([
        Intervall(T, Energie(100.0, 0.0, 40.0)),
        Intervall(T + timedelta(minutes=55), Energie(50.0, 5.0, 60.0)),    # mehr eingespeist als erzeugt: Akku
        Intervall(T + timedelta(minutes=60), Energie(None, 7.0, None)),
    ])
    a, b = speicher.energie_je_stunde(T, T + timedelta(hours=2))
    assert (a["zeit"], a["pv_wh"], a["bezug_wh"], a["einspeisung_wh"], a["eigen_wh"]) == (T, 150.0, 5.0, 100.0, 60.0)
    assert (b["zeit"], b["pv_wh"], b["bezug_wh"], b["eigen_wh"]) == (T + timedelta(hours=1), 0.0, 7.0, 0.0)


def test_ereignisse_neuestes_zuerst(speicher):
    assert speicher.letzter_zustand() is None
    speicher.ereignis_eintragen(T, 7, "läuft")
    speicher.ereignis_eintragen(T + timedelta(hours=8), 3, "schläft (Nacht)")
    assert speicher.letzter_zustand() == "schläft (Nacht)"
    assert [e["statuscode"] for e in speicher.ereignisse(10)] == [3, 7]
    assert speicher.ereignisse(1)[0]["zeit"] == T + timedelta(hours=8)


def test_rohdaten_kommen_unveraendert_zurueck(speicher):
    roh = {"a.cgi": {"Body": {"Zahl": 1.5, "Text": "Größe", "leer": None}}}
    speicher.rohantworten_speichern(T, roh)
    speicher.rohantworten_speichern(T + timedelta(days=1), roh)
    speicher.rohdaten_aufraeumen(T + timedelta(hours=1))
    [zeile] = speicher.rohdaten(10)
    assert (zeile["endpunkt"], zeile["json"]) == ("a.cgi", roh["a.cgi"])


def test_dashboard_merkt_sich_anordnung_und_optionen(speicher):
    w = {"name": "Uhr", "beschreibung": "", "version": "1.0", "mitgeliefert": False}
    speicher.widgets_abgleichen([{"id": "uhr", **w}, {"id": "wetter", **w}])
    speicher.widgets_abgleichen([{"id": "uhr", **w, "name": "Große Uhr"}])
    platz = {"x": 0, "y": 0, "breite": 4, "hoehe": 2}
    speicher.dashboard_speichern([{"widget_id": "wetter", **platz, "y": 2, "sichtbar": False},
                                  {"widget_id": "uhr", **platz, "optionen": {"ort": "Wien"}}])
    uhr, wetter = speicher.dashboard()
    assert (uhr["widget_id"], uhr["optionen"], uhr["sichtbar"]) == ("uhr", {"ort": "Wien"}, True)
    assert (wetter["optionen"], wetter["sichtbar"]) == (None, False)
    speicher.widget_entfernen("uhr")
    assert [p["widget_id"] for p in speicher.dashboard()] == ["wetter"]


def test_fehler_nimmt_alles_zurueck(speicher):
    platz = {"x": 0, "y": 0, "breite": 4, "hoehe": 2}
    speicher.widgets_abgleichen([{"id": "uhr", "name": "Uhr", "beschreibung": "", "version": "1", "mitgeliefert": False}])
    speicher.dashboard_speichern([{"widget_id": "uhr", **platz}])
    with pytest.raises(Exception, match="(?i)foreign key"):
        speicher.dashboard_speichern([{"widget_id": "gibt-es-nicht", **platz}])
    assert [p["widget_id"] for p in speicher.dashboard()] == ["uhr"]


def test_migration_rechnet_alte_ortszeit_in_utc_um(tmp_path):
    """Nur MariaDB: Dort gab es schon Daten in Ortszeit, bevor auf UTC umgestellt wurde."""
    s = leerer_speicher("mariadb", tmp_path)
    s.anlegen()
    with s.verbinden() as cur:   # zurück auf den Stand vor Migration 002
        cur.execute("DELETE FROM schema_version WHERE version > 1")
        cur.execute("INSERT INTO messwert (anlage_id, zeit, e_pv_wh) VALUES "
                    "(1, '2026-12-15 12:00:00', 1), (1, '2026-12-15 12:55:00', 2), (1, '2026-12-15 13:00:00', 3)")
    s.anlegen()
    s.anlegen()   # darf nicht noch einmal verschieben
    werte = s.messwerte(utc(2026, 12, 15), utc(2026, 12, 16))
    assert [(w["zeit"].hour, w["zeit"].minute, w["e_pv_wh"]) for w in werte] == [(11, 0, 1), (11, 55, 2), (12, 0, 3)]
