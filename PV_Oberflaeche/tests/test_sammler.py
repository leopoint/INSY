"""Sammler: Energie aus Zählerständen, Ausfälle, Zeitumstellung. Läuft gegen beide Datenbanken."""

from datetime import timedelta

import pytest
from conftest import utc

import zeit
from modelle import Anlageninfo, Energie, Intervall, Messung
from sammler import Sammler

T = utc(2026, 6, 1, 10, 0)


class Vorgabegeraet:
    """Datenquelle, deren Antworten der Test vorgibt."""
    adresse = "test"

    def __init__(self):
        self.antwort = None

    def anlage(self):
        return Anlageninfo("Testgerät", 5.0)

    def verlauf(self, von, bis):
        return []

    def lesen(self):
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return self.antwort


@pytest.fixture
def lauf(speicher):
    geraet = Vorgabegeraet()
    sammler = Sammler(geraet, speicher)

    def messen(t, pv=None, bezug=None, einspeisung=None, **werte):
        geraet.antwort = Messung(t, 1000.0, 500.0, -500.0, zaehler=Energie(pv, bezug, einspeisung), **werte)
        sammler.abfragen()

    messen.sammler, messen.geraet, messen.speicher = sammler, geraet, speicher
    messen.energien = lambda: [w["e_pv_wh"] for w in speicher.messwerte(T - timedelta(days=9), T + timedelta(days=9))]
    return messen


def test_energie_ist_die_zaehlerdifferenz(lauf):
    lauf(T, pv=1000)
    lauf(T + timedelta(minutes=4, seconds=50), pv=1080)
    lauf(T + timedelta(minutes=5), pv=1083)
    lauf(T + timedelta(minutes=9, seconds=50), pv=1170)
    assert lauf.energien() == [80, 90]   # zusammen genau 1170 - 1000


def test_neustart_mitten_im_intervall_verliert_nichts(lauf):
    lauf(T, pv=1000)
    lauf(T + timedelta(minutes=5), pv=1050)
    lauf.sammler.zaehler = type(lauf.sammler.zaehler)(lauf.speicher)   # Neustart: Gedächtnis weg
    lauf(T + timedelta(minutes=8), pv=1090)
    assert lauf.energien() == [0, 90]


def test_ausfall_wird_aus_dem_zaehler_nachgerechnet(lauf):
    lauf(T, pv=1000)
    lauf(T + timedelta(minutes=20), pv=1300)   # 5, 10 und 15 fehlen
    assert lauf.energien() == [0, 100, 100, 100, 0]
    luecke = lauf.speicher.messwerte(T + timedelta(minutes=5), T + timedelta(minutes=10))[0]
    assert luecke["p_pv_w"] is None            # die Kurve bleibt dort leer


def test_ausfall_zaehlt_archivwerte_nicht_doppelt(lauf):
    lauf(T, pv=1000)
    lauf.speicher.intervalle_nachtragen([Intervall(T + timedelta(minutes=5), Energie(200.0, 0.0, 0.0))])
    lauf(T + timedelta(minutes=15), pv=1300)
    assert lauf.energien() == [0, 200, 100, 0]


def test_zaehler_springt_zurueck(lauf):
    lauf(T, pv=9_000_000)
    lauf(T + timedelta(minutes=5), pv=10)      # neues Gerät
    lauf(T + timedelta(minutes=6), pv=30)
    assert lauf.energien() == [0, 20]


def test_geraet_ohne_zaehler(lauf):
    lauf(T)
    lauf(T + timedelta(minutes=5))
    assert lauf.energien() == [None, None]


def test_statuswechsel_und_verbindungsabbruch_werden_ereignisse(lauf):
    lauf(T, zustand="läuft")
    lauf(T + timedelta(seconds=10), zustand="läuft")
    lauf.geraet.antwort = ConnectionError("weg")
    lauf.sammler.abfragen()
    lauf.sammler.abfragen()
    lauf(T + timedelta(minutes=1), zustand="läuft")
    assert [e["meldung"] for e in reversed(lauf.speicher.ereignisse(10))] == [
        "läuft", "Wechselrichter nicht erreichbar", "Wechselrichter wieder erreichbar", "läuft"]


def test_doppelte_stunde_im_oktober_bleibt_erhalten(lauf):
    """25.10.2026: 02:00 bis 03:00 Ortszeit gibt es zweimal. In UTC sind es zwei verschiedene Stunden."""
    start = zeit.tagesbeginn(utc(2026, 10, 25, 12).date())
    for i in range(25 * 12):
        lauf(start + i * zeit.INTERVALL, pv=float(i))
    werte = lauf.speicher.messwerte(*zeit.tage(utc(2026, 10, 25).date(), utc(2026, 10, 25).date()))
    assert len(werte) == 300                    # der Tag hat 25 Stunden
    assert sum(zeit.in_ortszeit(w["zeit"]).hour == 2 for w in werte) == 24


def test_nachladen_laesst_das_laufende_intervall_frei(lauf, monkeypatch):
    monkeypatch.setattr(zeit, "jetzt", lambda: T + timedelta(minutes=7))
    archiv = [Intervall(T + timedelta(minutes=5 * i), Energie(1.0, 0.0, 0.0)) for i in range(3)]
    lauf.geraet.verlauf = lambda von, bis: archiv
    lauf.sammler.vorbereiten()
    assert len(lauf.energien()) == 1
    assert lauf.speicher.anlage()["modell"] == "Testgerät"
