"""Datenbank auswählen: Die Adresse in PV_DATENBANK entscheidet, sonst weiß es niemand im Projekt.

Neue Datenbank anschließen: Klasse nach vertrag.py schreiben, hier eintragen, tests/test_speicher.py
laufen lassen.
"""

import os

from .vertrag import Speicher, SpeicherFehler

STANDARD = "mysql://pv:pv@localhost:3306/pv"


def speicher_oeffnen(adresse: str | None = None) -> Speicher:
    adresse = adresse or os.environ.get("PV_DATENBANK") or STANDARD
    art = adresse.split(":", 1)[0]
    if art in ("mysql", "mariadb"):
        from .mariadb import MariaDbSpeicher
        return MariaDbSpeicher(adresse)
    if art == "sqlite":
        from .sqlite import SqliteSpeicher
        return SqliteSpeicher(adresse)
    raise SpeicherFehler(f"PV_DATENBANK beginnt mit \"{art}:\", bekannt sind mysql:// und sqlite:///")


__all__ = ["Speicher", "SpeicherFehler", "speicher_oeffnen"]
