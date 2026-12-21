"""Sammler: fragt die Datenquelle alle 10 Sekunden ab und speichert die Werte.

Ablauf:
  1. Beim Start fehlende Tage (Standard: 14) aus dem Archiv des Geräts nachladen, falls es eines hat.
  2. Danach laufend: Leistungen und Zählerstände ins aktuelle 5-Minuten-Intervall schreiben,
     Statuswechsel und Verbindungsabbrüche als Ereignis festhalten.

Eigenständiger Teil: läuft ohne API und ohne Oberfläche. Er kennt nur zwei Verträge, die Datenquelle
(datenquellen/vertrag.py) und den Speicher (speicher/vertrag.py). Welcher Wechselrichter und welche
Datenbank dahinterstecken, weiß er nicht.

Start:  python backend/sammler.py      (PV_QUELLE, PV_URL, PV_DATENBANK, siehe README)
"""

import os
import time
from datetime import timedelta

import zeit
from datenquellen import Datenquelle, quelle_oeffnen
from dienste.energiezaehler import Energiezaehler
from speicher import Speicher, SpeicherFehler, speicher_oeffnen

INTERVALL_S = int(os.environ.get("PV_INTERVALL", "10"))
NACHLADEN_TAGE = int(os.environ.get("PV_NACHLADEN_TAGE", "14"))
ROH_AUFHEBEN = timedelta(days=7)


class Sammler:
    def __init__(self, quelle: Datenquelle, speicher: Speicher):
        self.quelle, self.speicher = quelle, speicher
        self.zaehler = Energiezaehler(speicher)
        self.erreichbar = True
        self.aufgeraeumt = None

    def ereignis(self, code: int, meldung: str) -> None:
        self.speicher.ereignis_eintragen(zeit.jetzt(), code, meldung)
        print(f"[{zeit.in_ortszeit(zeit.jetzt()):%H:%M:%S}] Ereignis: {meldung}")

    def vorbereiten(self, warten_s: int = 60) -> None:
        """Anlage beschreiben und nachladen. Startet das Gerät gleichzeitig mit uns, wird kurz gewartet."""
        ende = time.monotonic() + warten_s
        while True:
            try:
                info = self.quelle.anlage()
                break
            except Exception as fehler:
                if time.monotonic() > ende:
                    print("Anlage noch nicht erreichbar:", fehler)
                    return
                time.sleep(3)
        self.speicher.anlage_beschreiben(info.modell, info.leistung_kwp, self.quelle.adresse)
        self.nachladen()

    def nachladen(self, tage: int = NACHLADEN_TAGE) -> None:
        bis = zeit.heute()
        von = bis - timedelta(days=tage - 1)
        try:
            verlauf = self.quelle.verlauf(von, bis)
        except Exception as fehler:
            print("Nachladen nicht möglich:", fehler)
            return
        laufend = zeit.intervall(zeit.jetzt())   # das laufende Intervall füllt der Live-Teil
        fertig = [i for i in verlauf if i.zeit < laufend]
        self.speicher.intervalle_nachtragen(fertig)
        if fertig:
            print(f"Archiv gelesen: {len(fertig)} Intervalle ({von} bis {bis}), fehlende nachgetragen")
        else:
            print("Diese Quelle hat kein Archiv")

    def abfragen(self) -> None:
        """Eine Runde: Werte holen, speichern, Status prüfen."""
        try:
            m = self.quelle.lesen()
        except Exception as fehler:
            if self.erreichbar:
                self.ereignis(-1, "Wechselrichter nicht erreichbar")
            self.erreichbar = False
            print(f"[{zeit.in_ortszeit(zeit.jetzt()):%H:%M:%S}] Abfrage fehlgeschlagen: {fehler}")
            return
        if not self.erreichbar:
            self.ereignis(0, "Wechselrichter wieder erreichbar")
            self.erreichbar = True
        if self.speicher.letzter_zustand() != m.zustand:
            self.ereignis(m.statuscode, m.zustand)

        intervall = zeit.intervall(m.zeit)
        self.speicher.messung_speichern(intervall, m, self.zaehler.energie(intervall, m.zaehler))
        self.speicher.rohantworten_speichern(m.zeit, m.roh)
        if self.aufgeraeumt != intervall:
            self.speicher.rohdaten_aufraeumen(m.zeit - ROH_AUFHEBEN)
            self.aufgeraeumt = intervall


def main(speicher: Speicher | None = None) -> None:
    speicher = speicher or speicher_oeffnen()
    try:
        speicher.anlegen()
    except SpeicherFehler as fehler:
        raise SystemExit(str(fehler)) from None
    quelle = quelle_oeffnen()
    print(f"Sammler startet, Quelle: {type(quelle).__name__} ({quelle.adresse}), alle {INTERVALL_S} s")
    sammler = Sammler(quelle, speicher)
    sammler.vorbereiten()
    while True:
        beginn = time.monotonic()
        try:
            sammler.abfragen()
        except Exception as fehler:   # z. B. Datenbank kurz weg: weiterlaufen, nächste Runde neu versuchen
            print("Speichern fehlgeschlagen:", fehler)
        time.sleep(max(0.0, INTERVALL_S - (time.monotonic() - beginn)))


if __name__ == "__main__":
    main()
