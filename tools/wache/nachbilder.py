"""Nachbilder: kleines neuronales Netz (Autoencoder, numpy), das Normales nachzeichnen lernt.

Das Netz presst die skalierten Merkmale durch eine enge Mitte und stellt sie wieder her. Gewohntes gelingt,
Fremdes nicht – der Fehler ist der Rohwert. Anders als der Isolation Forest sieht es, wenn Merkmale nicht
zusammenpassen, die einzeln normal sind. Es läuft neben dem Wald im Schatten: Funde stehen am Ereignis
(`extra.nb`), es gibt keinen Alarm. Ob es besser ist, misst pruefstand.py nach jedem Training.
"""

from __future__ import annotations

import numpy as np

SCHICHTEN = (24, 6, 24)
SCHRITTE_MAX = 3000                    # Obergrenze je Training: wenige Sekunden, auch bei 100.000 Ereignissen
STAPEL = 128
LERNRATE = 2e-3
KLEMME = 10.0                          # Merkmale auf ± so viele Standardabweichungen begrenzen
REFERENZ_MAX = 2048
SPIEL = 1e-3                           # kleinere Unterschiede sind Rundung, kein Befund


class Nachbilder:
    def __init__(self, zufall: int = 42):
        self.zufall = zufall
        self.gewichte: list[np.ndarray] = []           # abwechselnd W, b je Schicht
        self.referenz = np.zeros(0)

    def _vor(self, X: np.ndarray) -> list[np.ndarray]:
        a = [X]
        letzte = len(self.gewichte) // 2 - 1
        for i in range(letzte + 1):
            y = a[-1] @ self.gewichte[2 * i] + self.gewichte[2 * i + 1]
            a.append(np.tanh(y) if i < letzte else y)
        return a

    def anpassen(self, X: np.ndarray, durchgaenge: int = 30) -> "Nachbilder":
        X = np.clip(np.asarray(X, dtype=np.float64), -KLEMME, KLEMME)
        r = np.random.default_rng(self.zufall)
        groessen = (X.shape[1], *SCHICHTEN, X.shape[1])
        self.gewichte = []
        for ein, aus in zip(groessen, groessen[1:]):
            self.gewichte += [r.normal(0.0, np.sqrt(1.0 / ein), (ein, aus)), np.zeros(aus)]
        m = [np.zeros_like(p) for p in self.gewichte]
        v = [np.zeros_like(p) for p in self.gewichte]
        n, schichten = 0, len(groessen) - 1
        for _ in range(durchgaenge):
            reihe = r.permutation(len(X))
            for ab in range(0, len(reihe), STAPEL):
                if n >= SCHRITTE_MAX:
                    break
                n += 1
                x = X[reihe[ab:ab + STAPEL]]
                a = self._vor(x + r.normal(0.0, 0.05, x.shape))
                g = np.clip(a[-1] - x, -1.0, 1.0) / len(x)          # Huber: einzelne Ausreißer ziehen nicht
                for i in range(schichten - 1, -1, -1):
                    paar = (a[i].T @ g, g.sum(axis=0))
                    if i:
                        g = (g @ self.gewichte[2 * i].T) * (1.0 - a[i] ** 2)
                    for j, grad in zip((2 * i, 2 * i + 1), paar):    # Adam
                        m[j] = 0.9 * m[j] + 0.1 * grad
                        v[j] = 0.999 * v[j] + 0.001 * grad ** 2
                        self.gewichte[j] = self.gewichte[j] - LERNRATE * (m[j] / (1 - 0.9 ** n)) / (
                            np.sqrt(v[j] / (1 - 0.999 ** n)) + 1e-8)
        ref = np.sort(self.fehler(X))
        self.referenz = np.quantile(ref, np.linspace(0.0, 1.0, REFERENZ_MAX)) if len(ref) > REFERENZ_MAX else ref
        return self

    def fehler(self, X: np.ndarray) -> np.ndarray:
        X = np.clip(np.asarray(X, dtype=np.float64), -KLEMME, KLEMME)
        return np.minimum(np.abs(self._vor(X)[-1] - X), 5.0).mean(axis=1)

    def rang(self, X: np.ndarray) -> np.ndarray:
        """Anteil des Gelernten, der leichter nachzuzeichnen war (0 … 1). Gleiche Werte zählen nicht als leichter."""
        return np.searchsorted(self.referenz, self.fehler(X) - SPIEL, side="left") / max(1, len(self.referenz))

    def zustand(self) -> dict:
        return {"gewichte": [np.round(p, 6).tolist() for p in self.gewichte], "referenz": self.referenz.tolist()}

    @classmethod
    def aus_zustand(cls, z: dict) -> "Nachbilder":
        n = cls()
        n.gewichte = [np.asarray(p, dtype=np.float64) for p in z["gewichte"]]
        n.referenz = np.asarray(z["referenz"], dtype=np.float64)
        return n
