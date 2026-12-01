"""Sammler: fragt den Wechselrichter über die Fronius Solar API V1 ab und speichert die Werte.

Ablauf:
  1. Beim Start fehlende Tage (Standard: 14) über GetArchiveData nachladen,
     damit Verlauf und Ertrag sofort etwas zeigen.
  2. Danach alle 10 s die Live-Endpunkte abfragen:
     - Original-JSON in `rohantwort` (für "Rohdaten ansehen" und /api/v1/live)
     - Leistungen ins aktuelle 5-Minuten-Intervall von `messwert`
     - Energien je Intervall aus der Differenz der Zählerstände
     - Statuswechsel und Verbindungsabbrüche in `ereignis`

Start:  python backend/sammler.py          (Adresse über PV_URL, Standard http://localhost:8080)
"""

import os
import time
from datetime import date, datetime, timedelta

import requests
from psycopg.types.json import Jsonb

import db

PV_URL = os.environ.get("PV_URL", "http://localhost:8080").rstrip("/")
INTERVALL_S = int(os.environ.get("PV_INTERVALL", "10"))
NACHLADEN_TAGE = int(os.environ.get("PV_NACHLADEN_TAGE", "14"))
ROH_AUFHEBEN_TAGE = 7
ANLAGE = 1

ZUSTAND_TEXT = {
    "Running": "läuft",
    "Standby": "Standby (zu wenig Sonne)",
    "Sleeping": "schläft (Nacht)",
    "Startup": "startet",
    "Error": "Fehler",
    "Idle": "wartet",
}


def jetzt() -> datetime:
    return datetime.now().replace(microsecond=0)


def intervall(t: datetime) -> str:
    """Rundet einen Zeitpunkt auf den Beginn seines 5-Minuten-Intervalls ab."""
    return t.replace(minute=t.minute - t.minute % 5, second=0).strftime("%Y-%m-%d %H:%M")


def solar_api(pfad: str, **params) -> dict:
    """Ruft einen Endpunkt der Solar API auf und gibt die ganze Antwort zurück."""
    antwort = requests.get(f"{PV_URL}/solar_api/v1/{pfad}", params=params, timeout=5)
    antwort.raise_for_status()
    return antwort.json()


def ereignis_eintragen(con, code: int, meldung: str) -> None:
    con.execute(
        "INSERT INTO ereignis (anlage_id, zeit, statuscode, meldung) VALUES (%s, %s, %s, %s)",
        (ANLAGE, jetzt(), code, meldung),
    )
    print(f"[{jetzt():%H:%M:%S}] Ereignis: {meldung}")


def letzter_zustand(con) -> str | None:
    zeile = con.execute(
        "SELECT meldung FROM ereignis WHERE anlage_id = %s ORDER BY id DESC LIMIT 1", (ANLAGE,)
    ).fetchone()
    return zeile["meldung"] if zeile else None


def anlage_beschreiben() -> None:
    """Liest Modell und Spitzenleistung aus GetInverterInfo und speichert sie bei der Anlage."""
    try:
        info = next(iter(solar_api("GetInverterInfo.cgi")["Body"]["Data"].values()))
    except Exception as fehler:  # Wechselrichter beim Start nicht erreichbar: später erneut
        print("Anlage noch nicht erreichbar:", fehler)
        return
    with db.verbinden() as con:
        con.execute(
            "UPDATE anlage SET modell = %s, leistung_kwp = %s WHERE id = %s",
            (info.get("CustomName"), (info.get("PVPower") or 0) / 1000, ANLAGE),
        )


def nachladen(tage: int = NACHLADEN_TAGE) -> None:
    """Füllt fehlende 5-Minuten-Werte der letzten Tage aus GetArchiveData auf.

    Das Archiv kennt nur Erzeugung, Bezug und Einspeisung. Der Hausverbrauch wird daraus
    berechnet (Erzeugung - Einspeisung + Bezug), die Batterie bleibt leer.
    Bestehende Werte werden nicht überschrieben.
    """
    kanaele = ["EnergyReal_WAC_Sum_Produced", "EnergyReal_WAC_Plus_Absolute", "EnergyReal_WAC_Minus_Absolute"]
    bis = date.today()
    von = bis - timedelta(days=tage - 1)
    try:
        daten = solar_api(
            "GetArchiveData.cgi", Scope="System", SeriesType="Detail",
            StartDate=von.isoformat(), EndDate=bis.isoformat(), Channel=kanaele,
        )
    except Exception as fehler:
        print("Nachladen nicht möglich:", fehler)
        return

    reihen: dict[str, dict[str, float]] = {}
    start = None
    for geraet in daten["Body"]["Data"].values():
        start = datetime.fromisoformat(geraet["Start"]).replace(tzinfo=None)
        for kanal, inhalt in geraet["Data"].items():
            for sekunden, wert in inhalt["Values"].items():
                zeit = intervall(start + timedelta(seconds=int(sekunden)))
                reihen.setdefault(zeit, {})[kanal] = wert or 0.0

    aktuell = intervall(jetzt())
    zeilen = []
    for zeit, w in reihen.items():
        if zeit >= aktuell:      # laufendes Intervall füllt der Live-Teil
            continue
        pv, bezug, einsp = (w.get(k, 0.0) for k in kanaele)
        zeilen.append((ANLAGE, zeit, pv * 12, (pv - einsp + bezug) * 12, (bezug - einsp) * 12, pv, bezug, einsp))
    with db.verbinden() as con:
        con.cursor().executemany(
            "INSERT INTO messwert (anlage_id, zeit, p_pv_w, p_last_w, p_netz_w, "
            "e_pv_wh, e_bezug_wh, e_einspeisung_wh) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT DO NOTHING",
            zeilen,
        )
    print(f"Nachgeladen: {len(zeilen)} Intervalle ({von} bis {bis})")


class Sammler:
    """Merkt sich die Zählerstände am Anfang des laufenden Intervalls."""

    def __init__(self):
        self.intervall_start: str | None = None
        self.zaehler_start: tuple[float, float, float] | None = None
        self.erreichbar = True

    def abfragen(self) -> None:
        """Eine Abfrage: Live-Werte holen, speichern, Status prüfen."""
        t = jetzt()
        try:
            fluss = solar_api("GetPowerFlowRealtimeData.fcgi")
            info = solar_api("GetInverterInfo.cgi")
            zaehler = solar_api("GetMeterRealtimeData.cgi", Scope="System")
        except Exception as fehler:
            with db.verbinden() as con:
                if self.erreichbar:
                    ereignis_eintragen(con, -1, "Wechselrichter nicht erreichbar")
            self.erreichbar = False
            print(f"[{t:%H:%M:%S}] Abfrage fehlgeschlagen: {fehler}")
            return

        site = fluss["Body"]["Data"]["Site"]
        wr = next(iter(fluss["Body"]["Data"]["Inverters"].values()), {})
        wr_info = next(iter(info["Body"]["Data"].values()), {})
        meter = next(iter(zaehler["Body"]["Data"].values()), {})

        with db.verbinden() as con:
            for endpunkt, inhalt in (("GetPowerFlowRealtimeData.fcgi", fluss), ("GetInverterInfo.cgi", info)):
                con.execute(
                    "INSERT INTO rohantwort (anlage_id, zeit, endpunkt, json) VALUES (%s, %s, %s, %s)",
                    (ANLAGE, t, endpunkt, Jsonb(inhalt)),
                )

            # Status: nur Änderungen werden als Ereignis gespeichert
            zustand = ZUSTAND_TEXT.get(wr_info.get("InverterState"), wr_info.get("InverterState", "unbekannt"))
            if wr_info.get("ErrorCode"):
                zustand = f"Fehler {wr_info['ErrorCode']}"
            if not self.erreichbar:
                ereignis_eintragen(con, 0, "Wechselrichter wieder erreichbar")
                self.erreichbar = True
            if letzter_zustand(con) != zustand:
                ereignis_eintragen(con, wr_info.get("StatusCode", 0), zustand)

            # Leistungen ins laufende 5-Minuten-Intervall schreiben (letzter Wert gewinnt)
            jetzt_intervall = intervall(t)
            con.execute(
                "INSERT INTO messwert (anlage_id, zeit, p_pv_w, p_last_w, p_netz_w, p_akku_w, soc_prozent) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (anlage_id, zeit) DO UPDATE SET "
                "p_pv_w = excluded.p_pv_w, p_last_w = excluded.p_last_w, p_netz_w = excluded.p_netz_w, "
                "p_akku_w = excluded.p_akku_w, soc_prozent = excluded.soc_prozent",
                (ANLAGE, jetzt_intervall, site.get("P_PV") or 0, -(site.get("P_Load") or 0),
                 site.get("P_Grid") or 0, site.get("P_Akku") or 0, wr.get("SOC")),
            )

            # Energien: Zählerstand jetzt minus Zählerstand am Intervallanfang
            stand = (site.get("E_Total") or 0, meter.get("EnergyReal_WAC_Plus_Absolute") or 0,
                     meter.get("EnergyReal_WAC_Minus_Absolute") or 0)
            if self.intervall_start != jetzt_intervall:
                if self.intervall_start and self.zaehler_start:
                    diff = [max(0.0, a - b) for a, b in zip(stand, self.zaehler_start)]
                    con.execute(
                        "UPDATE messwert SET e_pv_wh = %s, e_bezug_wh = %s, e_einspeisung_wh = %s "
                        "WHERE anlage_id = %s AND zeit = %s",
                        (*diff, ANLAGE, self.intervall_start),
                    )
                self.intervall_start, self.zaehler_start = jetzt_intervall, stand

            # Alte Rohdaten aufräumen
            con.execute(
                "DELETE FROM rohantwort WHERE zeit < %s",
                (t - timedelta(days=ROH_AUFHEBEN_TAGE),),
            )


def main() -> None:
    db.anlegen(PV_URL)
    print(f"Sammler startet, Wechselrichter: {PV_URL}, alle {INTERVALL_S} s")
    anlage_beschreiben()
    nachladen()
    sammler = Sammler()
    while True:
        beginn = time.monotonic()
        sammler.abfragen()
        time.sleep(max(0.0, INTERVALL_S - (time.monotonic() - beginn)))


if __name__ == "__main__":
    main()
