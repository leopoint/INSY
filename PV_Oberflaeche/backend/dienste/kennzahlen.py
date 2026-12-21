"""Kennzahlen aus den gespeicherten Messwerten. Alle Widgets bekommen sie von hier und zeigen so dieselben Werte."""

from collections import defaultdict
from datetime import date, timedelta

import zeit
from speicher.vertrag import Speicher

PERIODE = {"tag": "%Y-%m-%d", "monat": "%Y-%m", "jahr": "%Y"}


def _prozent(teil: float, ganzes: float) -> float | None:
    return round(min(100.0, max(0.0, teil / ganzes * 100)), 1) if ganzes > 0 else None


def live(speicher: Speicher) -> dict | None:
    m = speicher.live()
    if not m:
        return None
    pv, haus, netz = m["p_pv_w"], m["p_last_w"], m["p_netz_w"]
    heute = kennzahlen(speicher, zeit.heute(), zeit.heute())
    return {
        "zeit": m["zeit"], "pv_w": pv, "haus_w": haus,
        "netz_w": netz,                  # + Bezug, - Einspeisung
        "akku_w": m["p_akku_w"],         # + Entladen, - Laden
        "soc_prozent": m["soc_prozent"],
        "autarkie_prozent": _prozent(haus - max(netz, 0), haus),
        "eigenverbrauch_prozent": _prozent(pv - max(-netz, 0), pv),
        "tag_wh": round(heute["erzeugt_kwh"] * 1000),
    }


def ertrag(speicher: Speicher, periode: str, anzahl: int, heute: date) -> list[dict]:
    """kWh je Tag, Monat oder Jahr in Ortszeit, älteste zuerst. Perioden ohne Daten fehlen."""
    if periode == "tag":
        ab = heute - timedelta(days=anzahl - 1)
    elif periode == "monat":
        monate = heute.year * 12 + heute.month - anzahl
        ab = date(monate // 12, monate % 12 + 1, 1)
    else:
        ab = date(max(1970, heute.year - anzahl + 1), 1, 1)
    summen: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for z in speicher.energie_je_stunde(*zeit.tage(ab, heute)):
        name = zeit.in_ortszeit(z["zeit"]).strftime(PERIODE[periode])
        for g in ("pv_wh", "einspeisung_wh", "bezug_wh"):
            summen[name][g] += z[g]
    return [{"periode": name, "erzeugt_kwh": round(s["pv_wh"] / 1000, 2),
             "eingespeist_kwh": round(s["einspeisung_wh"] / 1000, 2), "bezogen_kwh": round(s["bezug_wh"] / 1000, 2)}
            for name, s in sorted(summen.items())]


def _summen(stunden: list[dict]) -> dict[str, float]:
    return {g: sum(z[g] for z in stunden) for g in ("pv_wh", "bezug_wh", "einspeisung_wh", "eigen_wh")}


def _euro(s: dict[str, float], preis: float, tarif: float) -> float:
    return round(s["eigen_wh"] / 1000 * preis + s["einspeisung_wh"] / 1000 * tarif, 2)


def _preise(speicher: Speicher) -> tuple[float, float]:
    e = speicher.einstellungen()
    return float(e["strompreis_eur_kwh"]), float(e["einspeisetarif_eur_kwh"])


def kennzahlen(speicher: Speicher, von: date, bis: date) -> dict:
    """Autarkie, Eigenverbrauch und Ersparnis eines Zeitraums, alles aus denselben Messwerten.

    Autarkie: Welcher Teil des Verbrauchs kam nicht aus dem Netz?
    Eigenverbrauch: Welcher Teil des Solarstroms wurde selbst genutzt statt eingespeist?
    """
    s = _summen(speicher.energie_je_stunde(*zeit.tage(von, bis)))
    verbrauch = s["eigen_wh"] + s["bezug_wh"]
    return {
        "von": von, "bis": bis,
        "erzeugt_kwh": round(s["pv_wh"] / 1000, 3),
        "verbraucht_kwh": round(verbrauch / 1000, 3),
        "bezogen_kwh": round(s["bezug_wh"] / 1000, 3),
        "eingespeist_kwh": round(s["einspeisung_wh"] / 1000, 3),
        "eigenverbrauch_kwh": round(s["eigen_wh"] / 1000, 3),
        "autarkie_prozent": _prozent(s["eigen_wh"], verbrauch),
        "eigenverbrauch_prozent": _prozent(s["eigen_wh"], s["pv_wh"]),
        "ersparnis_eur": _euro(s, *_preise(speicher)),
    }


def ersparnis(speicher: Speicher, heute: date) -> dict:
    preis, tarif = _preise(speicher)
    stunden = speicher.energie_je_stunde(*zeit.tage(date(1970, 1, 2), heute))
    ab = {"heute": heute, "monat": heute.replace(day=1), "jahr": heute.replace(month=1, day=1), "gesamt": date(1970, 1, 2)}
    return {"strompreis_eur_kwh": preis, "einspeisetarif_eur_kwh": tarif,
            **{name: _euro(_summen([z for z in stunden if z["zeit"] >= zeit.tagesbeginn(tag)]), preis, tarif)
               for name, tag in ab.items()}}
