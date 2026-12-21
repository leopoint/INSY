"""Energie eines Intervalls aus Zählerständen, auch über Ausfälle hinweg.

Regel: Energie = Zählerstand jetzt minus letzter Zählerstand davor. War der Sammler dazwischen aus,
steckt in der Differenz auch die Energie der Lücke. Sie wird gleichmäßig auf die fehlenden Intervalle
verteilt, die Leistungskurve bleibt dort leer. Springt ein Zähler zurück (Gerät getauscht), wird
neu begonnen statt eine negative Energie zu speichern.
"""

from dataclasses import fields
from datetime import datetime

import zeit
from modelle import Energie, Intervall
from speicher.vertrag import Speicher

GROESSEN = [f.name for f in fields(Energie)]


class Energiezaehler:
    def __init__(self, speicher: Speicher):
        self.speicher = speicher
        self.intervall: datetime | None = None
        self.basis: dict[str, float] = {}

    def energie(self, intervall: datetime, stand: Energie) -> Energie:
        """Energie seit Beginn des Intervalls. Füllt beim Wechsel ins nächste Intervall Lücken davor auf."""
        if intervall != self.intervall:
            self._beginnen(intervall, stand)
        ergebnis = {}
        for g in GROESSEN:
            wert = getattr(stand, g)
            if wert is None:
                continue
            if g not in self.basis or wert < self.basis[g]:
                self.basis[g] = wert
            ergebnis[g] = wert - self.basis[g]
        return Energie(**ergebnis)

    def _beginnen(self, intervall: datetime, stand: Energie) -> None:
        self.intervall, self.basis = intervall, {}
        fehlend: dict[datetime, dict[str, float]] = {}
        for g in GROESSEN:
            wert, davor = getattr(stand, g), self.speicher.letzter_zaehlerstand(g, intervall)
            if wert is None or davor is None:
                continue
            seit, alt = davor
            self.basis[g] = alt
            if wert < alt or seit + zeit.INTERVALL >= intervall:
                continue
            # Lücke: Was das Archiv des Geräts schon nachgeliefert hat, nicht doppelt zählen
            da = {z["zeit"]: z[f"e_{g}"] or 0.0 for z in self.speicher.messwerte(seit + zeit.INTERVALL, intervall)}
            self.basis[g] += sum(da.values())
            offen, t = [], seit + zeit.INTERVALL
            while t < intervall:
                if t not in da:
                    offen.append(t)
                t += zeit.INTERVALL
            rest = max(0.0, wert - self.basis[g])
            for t in offen:
                fehlend.setdefault(t, {})[g] = rest / len(offen)
            if offen:
                self.basis[g] += rest
        self.speicher.intervalle_nachtragen([Intervall(t, Energie(**e)) for t, e in fehlend.items()])
