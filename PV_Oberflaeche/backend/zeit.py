"""Zeitregeln an einer Stelle.

Gespeichert und gerechnet wird immer in Weltzeit (UTC). Ortszeit gibt es nur an den Rändern:
wenn jemand nach einem Tag fragt und wenn die API Zeiten ausgibt. So geht bei der Umstellung
auf Winterzeit, wo es eine Stunde doppelt gibt, kein Messwert verloren.
"""

import os
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ORT = ZoneInfo(os.environ.get("PV_ZEITZONE", "Europe/Vienna"))
INTERVALL = timedelta(minutes=5)


def jetzt() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def heute() -> date:
    return jetzt().astimezone(ORT).date()


def intervall(t: datetime) -> datetime:
    """Beginn des 5-Minuten-Intervalls, in dem t liegt."""
    t = t.astimezone(UTC)
    return t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)


def tagesbeginn(tag: date) -> datetime:
    """Mitternacht Ortszeit als UTC-Zeitpunkt."""
    return datetime.combine(tag, time(), ORT).astimezone(UTC)


def tage(von: date, bis: date) -> tuple[datetime, datetime]:
    """Zeitraum von..bis (beide Tage inklusive) als UTC-Grenzen, Ende ausschließlich."""
    return tagesbeginn(von), tagesbeginn(bis + timedelta(days=1))


def in_ortszeit(t: datetime | None) -> datetime | None:
    """Für die Ausgabe: Ortszeit mit Abstand zu UTC, z. B. 2026-12-15T15:22:24+01:00."""
    return t.astimezone(ORT) if t else None
