"""Erfundene Anlage zum Ausprobieren: kein Wechselrichter, kein Emulator, kein Netzwerk nötig.

8 kWp Solarmodule, 7-kWh-Batterie, ein Haushalt mit Morgen- und Abendspitze. Alles ist aus Datum und
Uhrzeit berechnet, derselbe Tag sieht also immer gleich aus. Zugleich der Beweis, dass der Sammler
nicht an Fronius hängt.
"""

import math
import random
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache

import zeit
from modelle import Anlageninfo, Energie, Intervall, Messung

KWP = 8.0
AKKU_WH = 7000.0
AKKU_MAX_W = 4000.0
ZAEHLER_START = date(2026, 1, 1)   # hier standen alle Zähler auf 0


@lru_cache(maxsize=2000)
def _tag(tag: date) -> tuple[dict, ...]:
    """Alle 288 Intervalle eines UTC-Tages: Leistungen in W und Ladestand in %."""
    zufall = random.Random(tag.toordinal())
    jahr = math.cos((tag.timetuple().tm_yday - 172) / 365 * 2 * math.pi)       # 1 = Sommer, -1 = Winter
    tageslaenge, staerke = 12.2 + 4 * jahr, 0.62 + 0.26 * jahr
    wetter, wolke = zufall.choice([1.0, 0.9, 0.7, 0.45, 0.2]), 1.0
    ladung, werte = AKKU_WH * 0.1, []
    for i in range(288):
        stunde = (i + 0.5) / 12
        sonne = math.cos((stunde - 11) / tageslaenge * math.pi) if abs(stunde - 11) < tageslaenge / 2 else 0.0
        wolke += (zufall.uniform(0.6, 1.05) - wolke) * 0.25
        pv = KWP * 1000 * staerke * wetter * wolke * max(0.0, sonne) ** 1.3
        haus = (260 + 1300 * math.exp(-((stunde - 6.2) ** 2) / 1.2) + 1900 * math.exp(-((stunde - 18) ** 2) / 5)
                + (1800 if zufall.random() < 0.03 else 0) + zufall.uniform(0, 150))
        # Batterie: Überschuss laden, bei Mangel entladen, nie unter 10 % und nie über 100 %
        akku = max(-AKKU_MAX_W, min(AKKU_MAX_W, haus - pv))
        akku = min(akku, (ladung - AKKU_WH * 0.1) * 12) if akku > 0 else max(akku, (ladung - AKKU_WH) * 12)
        ladung -= akku / 12
        werte.append({"pv": pv, "haus": haus, "akku": akku, "netz": haus - pv - akku, "soc": ladung / AKKU_WH * 100})
    return tuple(werte)


def _energie(w: dict) -> Energie:
    return Energie(w["pv"] / 12, max(0.0, w["netz"]) / 12, max(0.0, -w["netz"]) / 12)


def _plus(a: Energie, b: Energie, anteil: float = 1.0) -> Energie:
    return Energie(a.pv_wh + b.pv_wh * anteil, a.bezug_wh + b.bezug_wh * anteil,
                   a.einspeisung_wh + b.einspeisung_wh * anteil)


@lru_cache(maxsize=2000)
def _zaehler_am(tag: date) -> Energie:
    """Zählerstände um Mitternacht UTC."""
    stand = Energie(0.0, 0.0, 0.0)
    for n in range((tag - ZAEHLER_START).days):
        for w in _tag(ZAEHLER_START + timedelta(days=n)):
            stand = _plus(stand, _energie(w))
    return stand


class Demo:
    def __init__(self, adresse: str = "", uhr=zeit.jetzt):
        self.adresse = "demo"
        self.uhr = uhr   # für Tests austauschbar

    def anlage(self) -> Anlageninfo:
        return Anlageninfo("Demo-Anlage", KWP)

    def lesen(self) -> Messung:
        t = self.uhr()
        tag, i = _tag(t.date()), (t.hour * 60 + t.minute) // 5
        stand = _zaehler_am(t.date())
        for w in tag[:i]:
            stand = _plus(stand, _energie(w))
        w = tag[i]
        stand = _plus(stand, _energie(w), ((t.minute % 5) * 60 + t.second) / 300)
        return Messung(t, w["pv"], w["haus"], w["netz"], w["akku"], round(w["soc"], 1), stand,
                       zustand="läuft" if w["pv"] > 0 else "schläft (Nacht)", statuscode=7 if w["pv"] > 0 else 3,
                       roh={"demo": {"hinweis": "erfundene Werte", **{k: round(v, 1) for k, v in w.items()}}})

    def verlauf(self, von: date, bis: date) -> list[Intervall]:
        a, b = zeit.tage(von, bis)
        ergebnis, t = [], a
        while t < min(b, self.uhr()):
            w = _tag(t.date())[(t.hour * 60 + t.minute) // 5]
            ergebnis.append(Intervall(datetime(t.year, t.month, t.day, t.hour, t.minute, tzinfo=UTC), _energie(w),
                                      w["pv"], w["haus"], w["netz"]))
            t += zeit.INTERVALL
        return ergebnis
