"""Vertrag Datenquelle: Was jedes Gerät können muss, damit der Sammler es abfragen kann.

Eine neue Marke ist eine neue Klasse mit diesen Methoden, eingetragen in datenquellen/__init__.py.
Sammler, Datenbank, API und Oberfläche bleiben dabei unverändert, denn nach außen sieht jede
Quelle gleich aus (modelle.py). Geprüft wird das in tests/test_datenquellen.py.
"""

from datetime import date
from typing import Protocol

from modelle import Anlageninfo, Intervall, Messung


class Datenquelle(Protocol):
    adresse: str

    def anlage(self) -> Anlageninfo:
        """Modell und Spitzenleistung. Fehler, wenn das Gerät nicht antwortet."""

    def lesen(self) -> Messung:
        """Aktuelle Werte. Fehler, wenn das Gerät nicht antwortet."""

    def verlauf(self, von: date, bis: date) -> list[Intervall]:
        """Vergangene 5-Minuten-Werte zum Nachladen. Leere Liste, wenn das Gerät kein Archiv hat."""
