"""Startet alles mit einem Befehl (M8): Sammler im Hintergrund + API-Server mit Oberfläche.

    python start.py --demo               ohne Datenbank-Server und ohne Wechselrichter ausprobieren
    python start.py                      MariaDB auf localhost, Wechselrichter/Emulator auf Port 8080

Andere Teile einsetzen über Umgebungsvariablen (Windows: set, sonst export), danach python start.py:

    PV_URL=http://192.168.1.50                          Adresse des Wechselrichters
    PV_QUELLE=fronius | demo                            welche Datenquelle
    PV_DATENBANK=mysql://pv:pv@server:3306/pv           MariaDB auf einem anderen Rechner
    PV_DATENBANK=sqlite:///daten/pv.db                  SQLite-Datei statt MariaDB
    PV_PORT=8001                                        anderer Port für die Oberfläche
    PV_HOST=0.0.0.0                                     auch aus dem Netzwerk erreichbar (Standard: nur dieser Rechner)

Sammler und API laufen hier im selben Prozess, bleiben aber getrennte Teile. Mit Docker hat jeder
Teil seinen eigenen Container (siehe docker-compose.yml).
"""

import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

if __name__ == "__main__":
    if "--demo" in sys.argv:
        os.environ.setdefault("PV_QUELLE", "demo")
        os.environ.setdefault("PV_DATENBANK", "sqlite:///daten/demo.db")

    import uvicorn

    import sammler
    from api import app
    from speicher import SpeicherFehler

    try:
        app.state.speicher.anlegen()
    except SpeicherFehler as fehler:
        raise SystemExit(str(fehler)) from None
    port = int(os.environ.get("PV_PORT", "8000"))
    threading.Thread(target=sammler.main, daemon=True).start()
    print(f"Oberfläche: http://localhost:{port}   API-Doku: http://localhost:{port}/docs")
    # Standard: nur von diesem Rechner erreichbar. PV_HOST=0.0.0.0 öffnet es fürs ganze Netzwerk (z. B. Handy im WLAN).
    uvicorn.run(app, host=os.environ.get("PV_HOST", "127.0.0.1"), port=port, log_level="warning")
