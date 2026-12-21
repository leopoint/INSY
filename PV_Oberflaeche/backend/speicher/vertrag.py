"""Vertrag Speicher: Was jede Datenbank können muss.

Sammler und API kennen nur diesen Vertrag. Eine neue Datenbank ist eine neue Klasse mit diesen
Methoden, eingetragen in speicher/__init__.py. Ob sie den Vertrag wirklich erfüllt, prüft
tests/test_speicher.py: Dieselben Tests laufen gegen jede Datenbank.

Alle Zeiten gehen als UTC-Zeitpunkte mit Zeitzone hinein und kommen genauso heraus.
Zeiträume sind immer [von, bis), das Ende gehört nicht mehr dazu.
"""

from datetime import datetime
from typing import Protocol

from modelle import Energie, Intervall, Messung


class SpeicherFehler(Exception):
    """Die Datenbank ist nicht erreichbar."""


class Speicher(Protocol):
    def anlegen(self) -> None:
        """Tabellen anlegen bzw. fehlende Migrationen einspielen. Darf beliebig oft aufgerufen werden."""

    # ---- Sammler schreibt
    def anlage_beschreiben(self, modell: str | None, leistung_kwp: float, url: str) -> None: ...

    def messung_speichern(self, intervall: datetime, m: Messung, energie: Energie) -> None:
        """Live-Werte ersetzen und das laufende Intervall fortschreiben (letzter Wert gewinnt)."""

    def intervalle_nachtragen(self, zeilen: list[Intervall]) -> None:
        """Fehlende Intervalle ergänzen. Vorhandene bleiben unverändert."""

    def letzter_zaehlerstand(self, groesse: str, vor: datetime) -> tuple[datetime, float] | None:
        """Jüngster Zählerstand vor einem Zeitpunkt. groesse: pv_wh, bezug_wh oder einspeisung_wh."""

    def ereignis_eintragen(self, zeit: datetime, statuscode: int, meldung: str) -> None: ...
    def letzter_zustand(self) -> str | None: ...
    def rohantworten_speichern(self, zeit: datetime, roh: dict[str, dict]) -> None: ...
    def rohdaten_aufraeumen(self, aelter_als: datetime) -> None: ...

    # ---- API liest
    def anlage(self) -> dict: ...
    def live(self) -> dict | None: ...
    def ereignisse(self, anzahl: int) -> list[dict]: ...
    def rohdaten(self, anzahl: int) -> list[dict]: ...
    def messwerte(self, von: datetime, bis: datetime) -> list[dict]: ...

    def energie_je_stunde(self, von: datetime, bis: datetime) -> list[dict]:
        """Je Stunde: zeit, pv_wh, bezug_wh, einspeisung_wh, eigen_wh (selbst verbrauchter Solarstrom)."""

    # ---- Oberfläche
    def einstellungen(self) -> dict[str, str]: ...
    def einstellungen_speichern(self, werte: dict[str, str]) -> None: ...
    def widgets_abgleichen(self, widgets: list[dict]) -> None: ...
    def widget_entfernen(self, widget_id: str) -> None: ...
    def dashboard(self) -> list[dict]: ...
    def dashboard_speichern(self, plaetze: list[dict]) -> None: ...
