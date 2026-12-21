"""Fronius-Wechselrichter über die Solar API V1, auch für den PV-Emulator.

Nur diese Datei weiß, wie Fronius seine Antworten aufbaut. Ein echter GEN24 liefert lokal weniger
als der Emulator: kein Archiv, nachts leere Felder. Fehlende Werte werden deshalb nie vorausgesetzt.
"""

from datetime import date, datetime, timedelta

import requests

import zeit
from modelle import Anlageninfo, Energie, Intervall, Messung

FLUSS = "GetPowerFlowRealtimeData.fcgi"
GERAET = "GetInverterInfo.cgi"
ZAEHLER = "GetMeterRealtimeData.cgi"

ZUSTAND_TEXT = {
    "Running": "läuft",
    "Standby": "Standby (zu wenig Sonne)",
    "Sleeping": "schläft (Nacht)",
    "Startup": "startet",
    "Error": "Fehler",
    "Idle": "wartet",
}
# Archivkanäle in der Reihenfolge Erzeugung, Bezug, Einspeisung
KANAELE = ["EnergyReal_WAC_Sum_Produced", "EnergyReal_WAC_Plus_Absolute", "EnergyReal_WAC_Minus_Absolute"]


def _erstes(geraete) -> dict:
    """Erstes Gerät aus einer Antwort. Fronius schickt je nach Modell ein Objekt, eine Liste oder nichts."""
    if isinstance(geraete, dict):
        geraete = list(geraete.values())
    return geraete[0] if geraete else {}


class Fronius:
    def __init__(self, adresse: str):
        self.adresse = adresse.rstrip("/")

    def _abrufen(self, pfad: str, **params) -> dict:
        antwort = requests.get(f"{self.adresse}/solar_api/v1/{pfad}", params=params, timeout=5)
        antwort.raise_for_status()
        return antwort.json()

    def anlage(self) -> Anlageninfo:
        info = _erstes(self._abrufen(GERAET)["Body"]["Data"])
        return Anlageninfo(info.get("CustomName"), (info.get("PVPower") or 0) / 1000)

    def lesen(self) -> Messung:
        fluss = self._abrufen(FLUSS)
        geraet = self._abrufen(GERAET)
        zaehler = self._abrufen(ZAEHLER, Scope="System")

        werte = fluss["Body"]["Data"]["Site"]
        info = _erstes(geraet["Body"]["Data"])
        netz = _erstes(zaehler["Body"]["Data"])
        zustand = ZUSTAND_TEXT.get(info.get("InverterState"), info.get("InverterState") or "unbekannt")
        if info.get("ErrorCode"):
            zustand = f"Fehler {info['ErrorCode']}"
        return Messung(
            zeit=zeit.jetzt(),
            pv_w=werte.get("P_PV") or 0.0,
            haus_w=-(werte.get("P_Load") or 0.0),
            netz_w=werte.get("P_Grid") or 0.0,
            akku_w=werte.get("P_Akku") or 0.0,
            soc_prozent=_erstes(fluss["Body"]["Data"].get("Inverters")).get("SOC"),
            zaehler=Energie(werte.get("E_Total"), netz.get("EnergyReal_WAC_Plus_Absolute"),
                            netz.get("EnergyReal_WAC_Minus_Absolute")),
            zustand=zustand,
            statuscode=info.get("StatusCode") or 0,
            roh={FLUSS: fluss, GERAET: geraet},
        )

    def verlauf(self, von: date, bis: date) -> list[Intervall]:
        """Das Archiv kennt nur Energien. Die Leistungen werden daraus berechnet (Wh in 5 Minuten mal 12)."""
        try:
            daten = self._abrufen("GetArchiveData.cgi", Scope="System", SeriesType="Detail",
                                  StartDate=von.isoformat(), EndDate=bis.isoformat(), Channel=KANAELE)
        except requests.HTTPError as fehler:
            if fehler.response.status_code == 404:   # GEN24: gibt es dort nicht
                return []
            raise
        reihen: dict[datetime, dict[str, float]] = {}
        for geraet in (daten["Body"]["Data"] or {}).values():
            start = datetime.fromisoformat(geraet["Start"])
            if start.tzinfo is None:
                start = start.replace(tzinfo=zeit.ORT)
            for kanal, inhalt in geraet["Data"].items():
                for sekunden, wert in inhalt["Values"].items():
                    t = zeit.intervall(start + timedelta(seconds=int(sekunden)))
                    reihen.setdefault(t, {})[kanal] = wert or 0.0
        ergebnis = []
        for t, w in sorted(reihen.items()):
            pv, bezug, einsp = (w.get(k, 0.0) for k in KANAELE)
            ergebnis.append(Intervall(t, Energie(pv, bezug, einsp), pv_w=pv * 12,
                                      haus_w=(pv - einsp + bezug) * 12, netz_w=(bezug - einsp) * 12))
        return ergebnis
