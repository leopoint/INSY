"""Datenquelle auswählen: PV_QUELLE sagt, welches Gerät, PV_URL sagt, wo es steht."""

import os

from .demo import Demo
from .fronius import Fronius
from .vertrag import Datenquelle

QUELLEN: dict[str, type] = {
    "fronius": Fronius,   # echter Wechselrichter oder PV-Emulator (Solar API V1)
    "demo": Demo,         # erfundene Anlage, braucht kein Gerät
}


def quelle_oeffnen(name: str | None = None, adresse: str | None = None) -> Datenquelle:
    name = name or os.environ.get("PV_QUELLE", "fronius")
    if name not in QUELLEN:
        raise SystemExit(f"PV_QUELLE={name} kenne ich nicht, möglich sind: {', '.join(QUELLEN)}")
    return QUELLEN[name](adresse or os.environ.get("PV_URL", "http://localhost:8080"))


__all__ = ["QUELLEN", "Datenquelle", "quelle_oeffnen"]
