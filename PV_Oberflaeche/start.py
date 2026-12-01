"""Startet alles mit einem Befehl (M8): Sammler im Hintergrund + API-Server mit Oberfläche.

    python start.py                      Wechselrichter/Emulator unter http://localhost:8080
    set PV_URL=http://192.168.1.50       (Windows) andere Adresse, danach python start.py

Danach im Browser: http://localhost:8000  (API-Doku: http://localhost:8000/docs)
"""

import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

import uvicorn  # noqa: E402

import sammler  # noqa: E402

if __name__ == "__main__":
    threading.Thread(target=sammler.main, daemon=True).start()
    print("Oberfläche: http://localhost:8000   API-Doku: http://localhost:8000/docs")
    uvicorn.run("api:app", host="0.0.0.0", port=8000, log_level="warning")
