"""Gemeinsame Sprache aller Teile: So sehen Messungen aus, egal von welchem Gerät und in welcher Datenbank.

Vorzeichen: Netz + Bezug / - Einspeisung, Akku + Entladen / - Laden. Leistung in W, Energie in Wh.
Zeiten sind immer UTC (siehe zeit.py).
"""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Energie:
    """Energiemengen oder Zählerstände in Wh. None heißt: Das Gerät liefert diesen Wert nicht."""
    pv_wh: float | None = None
    bezug_wh: float | None = None
    einspeisung_wh: float | None = None


@dataclass(frozen=True)
class Messung:
    """Was eine Datenquelle bei einer Live-Abfrage liefert."""
    zeit: datetime
    pv_w: float
    haus_w: float
    netz_w: float
    akku_w: float = 0.0
    soc_prozent: float | None = None
    zaehler: Energie = field(default_factory=Energie)
    zustand: str = "läuft"
    statuscode: int = 0
    roh: dict[str, dict] = field(default_factory=dict)   # Originalantworten je Endpunkt, nur zum Ansehen


@dataclass(frozen=True)
class Intervall:
    """Ein fertiger 5-Minuten-Wert, z. B. aus dem Archiv des Geräts. Leistung None = unbekannt."""
    zeit: datetime
    energie: Energie
    pv_w: float | None = None
    haus_w: float | None = None
    netz_w: float | None = None


@dataclass(frozen=True)
class Anlageninfo:
    modell: str | None
    leistung_kwp: float
