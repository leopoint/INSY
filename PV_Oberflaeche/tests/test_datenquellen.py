"""Vertragstests für die Datenquellen: Fronius und Demo müssen für den Sammler gleich aussehen."""

import copy
from datetime import date, timedelta

import pytest
import requests
from conftest import utc

import zeit
from datenquellen.demo import Demo
from datenquellen.fronius import Fronius
from modelle import Anlageninfo, Energie, Messung

FLUSS = {"Body": {"Data": {
    "Inverters": {"1": {"DT": 1, "P": 3400, "SOC": 63.0}},
    "Site": {"P_PV": 3500.0, "P_Load": -1200.0, "P_Grid": -1800.0, "P_Akku": -500.0, "E_Total": 9123456.0,
             "E_Day": 12000.0, "rel_Autonomy": 100.0}}}}
GERAET = {"Body": {"Data": {"1": {"CustomName": "Symo GEN24 8.0 Plus", "PVPower": 8000, "InverterState": "Running",
                                  "StatusCode": 7, "ErrorCode": 0}}}}
ZAEHLER = {"Body": {"Data": {"0": {"EnergyReal_WAC_Plus_Absolute": 400000.0, "EnergyReal_WAC_Minus_Absolute": 700000.0}}}}
ARCHIV = {"Body": {"Data": {"inverter/1": {"Start": "2026-06-01T00:00:00+02:00", "Data": {
    "EnergyReal_WAC_Sum_Produced": {"Values": {"43200": 100.0, "43500": 120.0}}}},
    "meter:1": {"Start": "2026-06-01T00:00:00+02:00", "Data": {
        "EnergyReal_WAC_Minus_Absolute": {"Values": {"43200": 60.0, "43500": 70.0}},
        "EnergyReal_WAC_Plus_Absolute": {"Values": {"43200": 0.0, "43500": 5.0}}}}}}}


@pytest.fixture
def geraet(monkeypatch):
    """Fronius ohne Gerät: Antworten kommen aus diesem Wörterbuch. Fehlt eine, antwortet es mit 404."""
    antworten = copy.deepcopy({"GetPowerFlowRealtimeData.fcgi": FLUSS, "GetInverterInfo.cgi": GERAET,
                               "GetMeterRealtimeData.cgi": ZAEHLER, "GetArchiveData.cgi": ARCHIV})

    def get(url, params=None, timeout=None):
        antwort = requests.Response()
        inhalt = antworten.get(url.rsplit("/", 1)[1])
        antwort.status_code = 200 if inhalt else 404
        antwort.json = lambda: inhalt
        return antwort

    monkeypatch.setattr(requests, "get", get)
    return antworten


@pytest.fixture(params=["fronius", "demo"])
def quelle(request, geraet):
    return Fronius("http://wechselrichter") if request.param == "fronius" else Demo(uhr=lambda: utc(2026, 6, 1, 10, 2))


# ---- gilt für jede Quelle

def test_liefert_das_gemeinsame_format(quelle):
    info, m = quelle.anlage(), quelle.lesen()
    assert isinstance(info, Anlageninfo) and info.leistung_kwp == 8.0
    assert isinstance(m, Messung) and m.zeit.utcoffset() == timedelta(0)
    assert m.pv_w >= 0 and m.haus_w >= 0
    assert m.zaehler.pv_wh > 0 and m.zustand == "läuft"


def test_leistungen_gehen_sich_aus(quelle):
    m = quelle.lesen()
    assert m.pv_w + m.netz_w + m.akku_w == pytest.approx(m.haus_w, abs=1)


def test_verlauf_ist_lueckenlos_und_in_utc(quelle):
    werte = quelle.verlauf(date(2026, 6, 1), date(2026, 6, 1))
    assert len(werte) >= 2
    assert all(b.zeit - a.zeit == zeit.INTERVALL for a, b in zip(werte, werte[1:], strict=False))
    assert all(w.zeit.utcoffset() == timedelta(0) for w in werte)


# ---- Eigenheiten von Fronius

def test_fronius_vorzeichen_und_zaehler(geraet):
    m = Fronius("http://x").lesen()
    assert (m.pv_w, m.haus_w, m.netz_w, m.akku_w, m.soc_prozent) == (3500, 1200, -1800, -500, 63)
    assert m.zaehler == Energie(9123456.0, 400000.0, 700000.0)


def test_fronius_archiv_wird_in_utc_umgerechnet(geraet):
    a, b = Fronius("http://x").verlauf(date(2026, 6, 1), date(2026, 6, 1))
    assert a.zeit == utc(2026, 6, 1, 10, 0)   # 12:00 Sommerzeit
    assert (a.energie, a.pv_w, a.haus_w, a.netz_w) == (Energie(100, 0, 60), 1200, 480, -720)
    assert b.energie == Energie(120, 5, 70)


def test_fronius_ohne_archiv_wie_beim_echten_gen24(geraet):
    del geraet["GetArchiveData.cgi"]
    assert Fronius("http://x").verlauf(date(2026, 6, 1), date(2026, 6, 1)) == []


def test_fronius_nachts_mit_leeren_feldern(geraet):
    geraet["GetPowerFlowRealtimeData.fcgi"]["Body"]["Data"] = {
        "Site": {"P_PV": None, "P_Load": None, "P_Grid": 300.0, "P_Akku": None, "E_Total": None}}
    geraet["GetMeterRealtimeData.cgi"]["Body"]["Data"] = []   # kein Smart Meter
    geraet["GetInverterInfo.cgi"]["Body"]["Data"]["1"] |= {"InverterState": "Sleeping", "StatusCode": None}
    m = Fronius("http://x").lesen()
    assert (m.pv_w, m.netz_w, m.soc_prozent, m.zaehler) == (0, 300, None, Energie())
    assert m.zustand == "schläft (Nacht)"


def test_fronius_meldet_fehlercode(geraet):
    geraet["GetInverterInfo.cgi"]["Body"]["Data"]["1"]["ErrorCode"] = 567
    assert Fronius("http://x").lesen().zustand == "Fehler 567"


# ---- Eigenheiten der Demo

def test_demo_ist_immer_gleich_und_zaehler_laufen_vorwaerts():
    uhr = utc(2026, 6, 1, 10, 2)
    assert Demo(uhr=lambda: uhr).lesen() == Demo(uhr=lambda: uhr).lesen()
    spaeter = [Demo(uhr=lambda t=t: t).lesen().zaehler.pv_wh
               for t in (uhr, uhr + timedelta(seconds=10), uhr + timedelta(hours=1), uhr + timedelta(days=1))]
    assert spaeter == sorted(set(spaeter))


def test_demo_zaehler_passt_zum_verlauf():
    a, b = utc(2026, 6, 1, 22, 0), utc(2026, 6, 2, 22, 0)
    d = Demo(uhr=lambda: b)
    summe = sum(i.energie.pv_wh for i in d.verlauf(date(2026, 6, 2), date(2026, 6, 2)))
    assert d.lesen().zaehler.pv_wh - Demo(uhr=lambda: a).lesen().zaehler.pv_wh == pytest.approx(summe)
