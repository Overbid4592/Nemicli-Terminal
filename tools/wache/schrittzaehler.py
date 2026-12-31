"""Zwei zählende Agent-Wächter für Abfolgen, neben dem Folgen-Netz (agenten.py).

  Zaehler      Wie oft folgte dieser Schritt auf die zwei davor? Sieht nur die Reihenfolge, nicht das Programm.
  Gewohnheit   Wie oft tat dieses Programm diesen Schritt überhaupt? Sieht nur das Programm, nicht die Reihenfolge.

Beide zählen nur und schätzen Seltenes vorsichtig: Je weniger ein Zusammenhang belegt ist, desto mehr zählt die
allgemeine Häufigkeit (Witten-Bell). Der Rang entsteht wie beim Folgen-Netz an zurückgehaltenen Folgen.
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

BESITZER = ("E:", "S:", "P:")          # Zeichen, die sagen, wessen Schritte folgen


def besitzer_ids(zeichen: list[str]) -> frozenset[int]:
    return frozenset(i for i, z in enumerate(zeichen) if z[:2] in BESITZER)


class _Zaehlend:
    def __init__(self, vokabular: int = 0, besitzer: frozenset[int] = frozenset()):
        self.V = vokabular
        self.besitzer = besitzer
        self.allgemein: Counter = Counter()
        self.n: dict[tuple[int, ...], Counter] = {}
        self.referenz = np.zeros(0)

    def anfang(self) -> tuple[int, ...]:
        return ()

    def weiter(self, h: tuple[int, ...], z: int) -> tuple[int, ...]:
        raise NotImplementedError

    def _zusammenhaenge(self, h: tuple[int, ...]) -> list[tuple[int, ...]]:
        """Vom allgemeinen zum genauen."""
        raise NotImplementedError

    def lernen(self, folgen: list[tuple[list[int], list[bool]]]) -> "_Zaehlend":
        for ids, bewerten in folgen:
            h = self.anfang()
            for i, z in enumerate(ids):
                if i and bewerten[i]:
                    self.allgemein[z] += 1
                    for zus in self._zusammenhaenge(h):
                        self.n.setdefault(zus, Counter())[z] += 1
                h = self.weiter(h, z)
        return self

    def p(self, h: tuple[int, ...], z: int) -> float:
        p = (self.allgemein.get(z, 0) + 0.5) / (sum(self.allgemein.values()) + 0.5 * max(1, self.V))
        for zus in self._zusammenhaenge(h):
            c = self.n.get(zus)
            if c:
                summe, arten = sum(c.values()), len(c)
                p = (c.get(z, 0) + arten * p) / (summe + arten)
        return p

    def eichen(self, folgen: list[tuple[list[int], list[bool]]]) -> "_Zaehlend":
        werte = []
        for ids, bewerten in folgen:
            h = self.anfang()
            for i, z in enumerate(ids):
                if i and bewerten[i]:
                    werte.append(-math.log(self.p(h, z)))
                h = self.weiter(h, z)
        self.referenz = np.sort(np.asarray(werte, dtype=np.float64))
        return self

    def rang(self, h: tuple[int, ...], z: int) -> float:
        if not len(self.referenz):
            return 0.0
        return float(np.searchsorted(self.referenz, -math.log(self.p(h, z)) - 1e-9, side="left")) / len(self.referenz)

    def zustand(self) -> dict:
        return {"V": self.V, "besitzer": sorted(self.besitzer), "allgemein": list(self.allgemein.items()),
                "n": [[list(k), list(c.items())] for k, c in self.n.items()], "referenz": self.referenz.tolist()}

    @classmethod
    def aus_zustand(cls, z: dict):
        x = cls(int(z["V"]), frozenset(z["besitzer"]))
        x.allgemein = Counter({int(a): int(b) for a, b in z["allgemein"]})
        x.n = {tuple(k): Counter({int(a): int(b) for a, b in c}) for k, c in z["n"]}
        x.referenz = np.asarray(z["referenz"], dtype=np.float64)
        return x


class Zaehler(_Zaehlend):
    def weiter(self, h, z):
        return (*h, z)[-2:]

    def _zusammenhaenge(self, h):
        return [h[-1:], h] if len(h) == 2 else [h] if h else []


class Gewohnheit(_Zaehlend):
    def weiter(self, h, z):
        return (z,) if z in self.besitzer else h

    def _zusammenhaenge(self, h):
        return [h] if h else []
