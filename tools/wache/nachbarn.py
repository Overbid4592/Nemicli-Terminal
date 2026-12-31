"""Nachbarn: Wie weit ist ein Ereignis vom nächsten gewohnten entfernt? (k nächste Beispiele, numpy)

Dritter Agent-Wächter neben Isolation Forest und Nachbildern (agenten.py). Er merkt sich zufällige Beispiele des
Gelernten und misst den mittleren Abstand zu den K nächsten – ohne Bäume und ohne Netz, also mit anderen Fehlern.
"""

from __future__ import annotations

import numpy as np

from .nachbilder import KLEMME, SPIEL

BEISPIELE = 512
K = 3
REFERENZ_MAX = 2048
_BLOCK = 256


class Nachbarn:
    def __init__(self, zufall: int = 42):
        self.zufall = zufall
        self.beispiele = np.zeros((0, 0))
        self.referenz = np.zeros(0)

    def anpassen(self, X: np.ndarray) -> "Nachbarn":
        X = np.clip(np.asarray(X, dtype=np.float64), -KLEMME, KLEMME)
        reihe = np.random.default_rng(self.zufall).permutation(len(X))
        n = min(BEISPIELE, max(1, len(X) // 2))
        self.beispiele = X[reihe[:n]]
        # Referenz nur aus Ereignissen, die kein Beispiel sind: ein Beispiel hätte zu sich selbst Abstand 0
        rest = reihe[n:n + REFERENZ_MAX]
        self.referenz = np.sort(self.abstand(X[rest if len(rest) else reihe[:n]]))
        return self

    def abstand(self, X: np.ndarray) -> np.ndarray:
        X = np.clip(np.asarray(X, dtype=np.float64), -KLEMME, KLEMME)
        k = min(K, len(self.beispiele))
        out = []
        for ab in range(0, len(X), _BLOCK):
            d = np.abs(X[ab:ab + _BLOCK, None, :] - self.beispiele[None]).mean(axis=2)
            out.append(np.partition(d, k - 1, axis=1)[:, :k].mean(axis=1))
        return np.concatenate(out) if out else np.zeros(0)

    def rang(self, X: np.ndarray) -> np.ndarray:
        """Anteil des Gelernten, der näher am Gewohnten lag (0 … 1)."""
        return np.searchsorted(self.referenz, self.abstand(X) - SPIEL, side="left") / max(1, len(self.referenz))

    def zustand(self) -> dict:
        return {"beispiele": np.round(self.beispiele, 4).tolist(), "referenz": self.referenz.tolist()}

    @classmethod
    def aus_zustand(cls, z: dict) -> "Nachbarn":
        n = cls()
        n.beispiele = np.asarray(z["beispiele"], dtype=np.float64)
        n.referenz = np.asarray(z["referenz"], dtype=np.float64)
        return n
