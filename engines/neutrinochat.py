"""neutrinochat.py - Chat mit Neutrino-2: wie jeder OpenAI-kompatible Anbieter, der Server startet bei Bedarf."""
from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

import neutrino
from cloud import CloudChat


def _funktion(name: str, beschreibung: str, felder: dict, pflicht: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": beschreibung, "parameters": {
        "type": "object", "properties": felder, "required": pflicht}}}


# Das Modell kündigt eine ```aktion oft nur an; angebotene Funktionen ruft es zuverlässig auf. Eigene Einträge für das
# Häufigste, der Rest geht über `werkzeug`.
WERKZEUGE = [
    _funktion("bild_malen", "Malt ein Bild. Bei jedem Bildwunsch sofort aufrufen, nicht nur ankündigen.",
              {"prompt": {"type": "string", "description": "ausführliche englische Bildbeschreibung"},
               "size": {"type": "string", "description": "Breite x Höhe, z. B. 1024x1024, 1344x768 quer, 768x1344 hoch"}},
              ["prompt"]),
    _funktion("werkzeug", "Führt jede andere Aktion aus der Anleitung aus.",
              {"tool": {"type": "string", "description": "Name der Aktion aus der Anleitung"},
               "felder": {"type": "object", "description": "die Felder dieser Aktion"}}, ["tool"]),
]


BILD_ERSATZ = "[Hier war ein Bild. Du kannst es nicht sehen.]"


def _ohne_bilder(nachrichten: list[dict]) -> list[dict]:
    """Der Verlauf für ein reines Textmodell: Bilder werden zu einem Hinweis, der Server lehnt sie sonst mit 400 ab.
    Das Original bleibt, wie es ist – ein anderes Modell sieht die Bilder danach wieder."""
    raus = []
    for m in nachrichten:
        if isinstance(m.get("content"), list):
            teile = [t.get("text") or "" if t.get("type") == "text" else BILD_ERSATZ
                     for t in m["content"] if isinstance(t, dict)]
            m = {**m, "content": "\n".join(t for t in teile if t)}
        raus.append(m)
    return raus


def _auspacken(name: str, argumente: str) -> tuple[str, str]:
    """`werkzeug` mit Name und Feldern als Aufruf der gemeinten Aktion."""
    if name != "werkzeug":
        return name, argumente
    try:
        d = json.loads(argumente)
        felder = d.get("felder")
        if not isinstance(felder, dict):
            felder = {k: v for k, v in d.items() if k not in ("tool", "felder")}
        return str(d["tool"]), json.dumps(felder, ensure_ascii=False)
    except (ValueError, KeyError, TypeError, AttributeError):
        return name, "unlesbar"


class _Client:
    """Hülle um den OpenAI-Client: Vor jeder Anfrage läuft der Server, Port und Schlüssel sind die aktuellen."""

    def __init__(self, echt):
        self.echt = echt
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        abbruch = threading.Event()
        try:
            await asyncio.to_thread(neutrino.bereit, abbruch)
        except asyncio.CancelledError:
            abbruch.set()                            # ESC: der Start im Faden hört auf
            raise
        self.echt.base_url = neutrino.basis()
        self.echt.api_key = neutrino.schluessel()
        kwargs["messages"] = _ohne_bilder(kwargs.get("messages") or [])
        if kwargs.get("stream"):                     # nur das Gespräch, keine Helfer-Anfragen
            kwargs.setdefault("tools", WERKZEUGE)
        antwort = await self.echt.chat.completions.create(**kwargs)
        neutrino.benutzt()
        return antwort


class NeutrinoChat(CloudChat):
    def __init__(self, model_id: str = neutrino.MODELL, **kw):
        super().__init__(neutrino.ANBIETER, model_id, **kw)
        self.kompakter_prompt = True
        self.client = _Client(self.client)

    async def _auswerten(self, stream):
        rufe: dict[int, list[str]] = {}
        async for teil in super()._auswerten(stream):
            neutrino.benutzt()                       # eine lange Antwort ist kein Leerlauf
            if teil["type"] != "werkzeug":
                yield teil
                continue
            r = rufe.setdefault(teil["index"], ["", ""])
            r[0] = r[0] or teil["name"]
            r[1] += teil["argumente"]
        for i, (name, argumente) in rufe.items():
            name, argumente = _auspacken(name, argumente)
            yield {"type": "werkzeug", "index": i, "name": name, "argumente": argumente}
