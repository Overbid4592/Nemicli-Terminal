"""
chat.py - Der Cloud-Chat-Kern (Anthropic).

Unterstützt verschiedene Denk-Stärken (effort) + adaptives Thinking, damit man –
wie bei Claude selbst – zwischen "schnell" und "max" wählen kann.

Der Stream liefert kleine Ereignisse:
    {"type": "thinking", "text": ...}  -> das Nachdenken (wird gedimmt angezeigt)
    {"type": "text",     "text": ...}  -> die eigentliche Antwort
So funktioniert er gleich wie der lokale Motor (der nur "text" liefert).

Werkzeuge gehen als echte Tool-Aufrufe (tool_use) an Claude: so denkt Claude zwischen den
Schritten einer Werkzeug-Kette weiter (interleaved thinking) – die Denk-Blöcke mit Signatur
gehen mit den Ergebnissen zurück. Für das übrige NemiCLI bleibt alles Text: Aufrufe werden
als ```aktion-Block ausgegeben, Ergebnisse kommen als „Ergebnis von '…'“-Nachricht; nur für
die laufende Kette hält Chat die echten Blöcke (`_kette`).
"""

from __future__ import annotations

import asyncio
import os
import re
from typing import AsyncIterator

from anthropic import AsyncAnthropic

import gespraechsstand as GS
import persona
import wiederholung
from textproc import als_aktion
import models as M
import pricing

# Prompt-Caching: Werkzeuge und Systemprompt bleiben über die Runden gleich und werden aus dem Cache gelesen
# (Lesen kostet ein Zehntel). Was sich je Runde ändert, hängt an der Nachricht.
CACHE = {"type": "ephemeral"}
FAEHIGKEITEN_S = 5.0         # so lange wartet die Frage nach den Fähigkeiten des Modells


def _claude_content(text: str, images: list[str] | None):
    """Baut den Nachrichten-Inhalt im Anthropic-Format (Bilder als base64-Blöcke)."""
    if not images:
        return text
    blocks = [{"type": "text", "text": text}]
    for uri in images:
        media, _, data = uri.partition(",")          # data:image/png;base64,XXXX
        mime = "image/png"
        if media.startswith("data:") and ";" in media:
            mime = media[5:].split(";")[0] or mime
        blocks.append({"type": "image", "source": {
            "type": "base64", "media_type": mime, "data": data}})
    return blocks


def _mit_vorsatz(m: dict, vorsatz: str) -> dict:
    """Nachricht in der gesendeten Fassung: Hintergrund (Treffer, nachgereichte Anleitungen) davor; bei
    Werkzeug-Ergebnissen dahinter (tool_result-Blöcke müssen vorn stehen)."""
    inhalt = m.get("content")
    if isinstance(inhalt, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in inhalt):
        return dict(m, content=list(inhalt) + [{"type": "text", "text": vorsatz.strip()}])
    kopf = vorsatz.strip() + "\n\n" + GS.NACHRICHT_MARKE
    return dict(m, content=kopf + inhalt if isinstance(inhalt, str)
                else [{"type": "text", "text": kopf}] + list(inhalt or []))


def _mit_hinweis(verlauf: list[dict], hinweis: str) -> list[dict]:
    """Denkwerk-Hinweis hinter die letzte Nutzernachricht – nur in der gesendeten Fassung."""
    if not hinweis or not verlauf or verlauf[-1].get("role") != "user":
        return verlauf
    letzte = verlauf[-1]
    inhalt = letzte.get("content")
    if isinstance(inhalt, str):
        neu = f"{inhalt}\n\n{hinweis}"
    elif any(isinstance(b, dict) and b.get("type") == "tool_result" for b in inhalt or []):
        return verlauf                             # Werkzeug-Ergebnisse bleiben unberührt
    else:
        neu = list(inhalt or []) + [{"type": "text", "text": hinweis}]
    return verlauf[:-1] + [dict(letzte, content=neu)]


_ERGEBNIS = re.compile(r"(?m)^(?=Ergebnis von '\w+' \()")
INTERLEAVED_BETA = "interleaved-thinking-2025-05-14"     # ältere Claude-4-Modelle; neuere denken so ohnehin


def werkzeug_schemas() -> list[dict]:
    """NemiCLIs Werkzeuge als Tool-Definitionen; Bedeutung und Felder erklärt der System-Prompt. Die letzte trägt
    den Cache-Punkt: die ganze Liste kommt ab der zweiten Anfrage aus dem Cache."""
    import actions
    raus = [{"name": name, "description": "Siehe Werkzeug-Liste im System-Prompt.",
             "input_schema": {"type": "object", "properties": {f: {} for f in a.get("felder", [])},
                              "required": list(a.get("felder", [])), "additionalProperties": True}}
            for name, a in actions.ACTIONS.items()]
    if raus:
        raus[-1]["cache_control"] = CACHE
    return raus


def nutzung(u) -> dict:
    """Token-Zahlen einer Antwort: `input` ist die ganze Eingabe (auch aus dem Cache gelesen oder neu hineingelegt),
    damit die Kontext-Anzeige stimmt; die Cache-Anteile stehen getrennt für die Kosten."""
    lesen = getattr(u, "cache_read_input_tokens", 0) or 0
    schreiben = getattr(u, "cache_creation_input_tokens", 0) or 0
    return {"type": "usage", "input": (getattr(u, "input_tokens", 0) or 0) + lesen + schreiben,
            "output": getattr(u, "output_tokens", 0) or 0, "cache_lesen": lesen, "cache_schreiben": schreiben}


def ergebnisse_zuordnen(text: str, offen: list[tuple[str, str]]) -> list[dict]:
    """tool_result-Blöcke für die offenen Aufrufe (id, name) aus der gesammelten Ergebnis-
    Nachricht. Passt die Zahl nicht, bekommt der erste Aufruf den ganzen Text."""
    teile = [t.strip() for t in _ERGEBNIS.split(text) if t.strip()]
    if len(teile) != len(offen):
        teile = [text] + ["(Ergebnis steht beim ersten Aufruf.)"] * (len(offen) - 1)
    return [{"type": "tool_result", "tool_use_id": tid, "content": inhalt} for (tid, _), inhalt in zip(offen, teile)]


def _block(b) -> dict:
    d = b.model_dump(exclude_none=True) if hasattr(b, "model_dump") else dict(b)
    d.pop("citations", None)
    return d


class Chat:
    def __init__(self, model: str = "claude-sonnet-4-6", strength: str = M.DEFAULT_STRENGTH):
        self.client = AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model = model
        self.strength = strength
        self.messages: list[dict] = []
        self._tools: list[dict] | None = None
        self.denk_hinweis = ""                     # Denkwerk: nur mit der nächsten gesendeten Nachricht
        self.rollen_anker = ""                     # Ich-Form/Sprechweise: ebenso
        # Gedächtnis-Treffer und nachgereichte Anleitungen je Nachricht (id → (Nachricht, Text)). Sie bleiben an
        # ihrer Nachricht: der gesendete Verlauf wächst nur am Ende und kommt aus dem Prompt-Cache.
        self._vorsaetze: dict[int, tuple[dict, str]] = {}
        self._gefragt, self._faehig = False, None  # was das Modell annimmt (_aufwand)
        self._kette_leeren()

    denkt_selbst = True                            # adaptives Thinking, solange das Modell es annimmt

    async def _aufwand(self, stufe: str) -> dict:
        """output_config für diese Denkstufe, passend zum Modell: ältere Modelle lehnen effort, einzelne Stufen
        oder adaptives Thinking mit 400 ab. Die Models-API sagt es (einmal gefragt); ohne Auskunft gilt alles."""
        if not self._gefragt:
            self._gefragt = True
            try:
                info = await self.client.with_options(max_retries=0).models.retrieve(
                    self.model, timeout=FAEHIGKEITEN_S)
                self._faehig = info.capabilities
                if self._faehig is not None and not self._faehig.thinking.types.adaptive.supported:
                    self.denkt_selbst = False
            except Exception:
                pass
        e = getattr(self._faehig, "effort", None)
        if e is None:
            return {"output_config": {"effort": stufe}}
        if not e.supported:
            return {}
        if not getattr(getattr(e, stufe, None), "supported", False):
            stufe = "high"                         # Vorgabe der API
        return {"output_config": {"effort": stufe}}

    def reset(self) -> None:
        self.messages = []
        self._vorsaetze = {}
        self._kette_leeren()

    async def _vorsatz_merken(self, frage: dict, text: str, schlank: bool) -> None:
        """Hintergrund für die neue Nachricht: nur, was im gesendeten Verlauf noch nicht steht."""
        da = self.messages + (self._kette or [])
        self._vorsaetze = {k: v for k, v in self._vorsaetze.items() if any(v[0] is m for m in da)}
        try:
            teile = await asyncio.to_thread(persona.runden_teile, text, schlank)
        except Exception:
            return
        schon = "\n".join(v[1] for v in self._vorsaetze.values())
        if neu := [t for t in teile if t not in schon]:
            self._vorsaetze[id(frage)] = (frage, "\n\n".join(neu))

    def _mit_vorsaetzen(self, verlauf: list[dict]) -> list[dict]:
        raus = []
        for m in verlauf:
            v = self._vorsaetze.get(id(m))
            raus.append(_mit_vorsatz(m, v[1]) if v is not None and v[0] is m else m)
        return raus

    def _kette_leeren(self) -> None:
        self._kette: list[dict] | None = None     # echte Blöcke der laufenden Werkzeug-Kette
        self._kette_ab = 0                         # ab diesem Index ersetzen sie den Text-Verlauf
        self._offen: list[tuple[str, str]] = []    # unbeantwortete Tool-Aufrufe (id, name)

    def _api_verlauf(self, user_text: str) -> list[dict]:
        """Verlauf für die API: Text, nur die laufende Werkzeug-Kette mit echten Blöcken."""
        if self._offen and self._kette is not None and user_text.startswith("Ergebnis von '"):
            inhalt = self.messages[-1].get("content") if self.messages else None
            bilder = [b for b in inhalt if b.get("type") == "image"] if isinstance(inhalt, list) else []
            self._kette.append({"role": "user",      # Bilder eines Werkzeugs hinter die tool_result-Blöcke
                                "content": ergebnisse_zuordnen(user_text, self._offen) + bilder})
            self._offen = []
            return self.messages[:self._kette_ab] + self._kette
        self._kette_leeren()
        return self.messages

    def _gesendet(self, user_text: str) -> list[dict]:
        """Verlauf für die API mit gekürzten alten Werkzeug-Ergebnissen; die laufende Kette bleibt ganz."""
        verlauf = self._api_verlauf(user_text)
        if self._kette is not None and verlauf is not self.messages:
            return GS.alte_ergebnisse_kuerzen(self.messages[:self._kette_ab]) + self._kette
        return GS.alte_ergebnisse_kuerzen(verlauf)

    async def ask_once(self, prompt: str, system: str) -> str:
        """Eine fokussierte Einzel-Antwort (für Helfer-Agenten), ohne den Hauptverlauf."""
        system = persona.mit_gesetzbuch(system)
        r = await self.client.messages.create(
            model=self.model,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2048,
            extra_body=await self._aufwand("low"),            # Helfer: schnell & günstig
        )
        return "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")

    async def ask_arbeit(self, prompt: str, system: str, mehr: bool = False) -> tuple[str, bool]:
        """Einzel-Antwort für Arbeits-Agenten (Office): mehr Luft als ein Helfer, mit `mehr` so viel wie der
        Haupt-Agent; abgeschnitten ergibt (Text, True) statt stillschweigend halber Aktionen."""
        system = persona.mit_gesetzbuch(system)
        async with self.client.messages.stream(       # ohne Stream lehnt das SDK so große Antworten ab
            model=self.model,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=32000 if mehr else 16000,
            extra_body=await self._aufwand("low"),
        ) as strom:
            r = await strom.get_final_message()
        text = "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")
        return text, getattr(r, "stop_reason", "") == "max_tokens"

    async def ask_messages(self, system: str, messages: list[dict]) -> str:
        """Eine Antwort auf einen EIGENEN Verlauf (Helfer-Agent mit mehreren
        Schritten) – der Hauptverlauf bleibt unberührt."""
        system = persona.mit_gesetzbuch(system)
        r = await self.client.messages.create(
            model=self.model,
            system=system,
            messages=messages,
            max_tokens=4096,
            extra_body=await self._aufwand("low"),            # Helfer: schnell & günstig
        )
        return "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")

    async def stream(self, user_text: str, images: list[str] | None = None) -> AsyncIterator[dict]:
        self.messages.append({"role": "user", "content": _claude_content(user_text, images)})
        self.abgeschnitten = False                     # für /staerke auto: die Hauptschleife schaltet dann höher
        self.gefiltert = False                         # abgelehnt: eine leere Antwort nicht noch einmal anfragen

        # Verlauf kürzen – sonst wächst er hier (anders als bei cloud/local)
        # unbegrenzt weiter und kostet mit jedem Zug mehr.
        vorher = len(self.messages)
        pricing.kuerzen(self)
        if len(self.messages) < vorher:                # Kette verschoben: diesmal als Text
            self._kette_leeren()
        schlank = persona.anleitung_schlank()
        verlauf = self._gesendet(user_text)
        await self._vorsatz_merken(verlauf[-1] if self._kette else self.messages[-1], user_text, schlank)
        api_verlauf = _mit_hinweis(self._mit_vorsaetzen(wiederholung.verlauf_entschaerfen(verlauf)),
                                   "\n\n".join(t for t in (self.denk_hinweis, self.rollen_anker) if t))
        self.denk_hinweis = self.rollen_anker = ""
        if self._tools is None:
            self._tools = werkzeug_schemas()
        if hinweis := pricing.aufraeum_hinweis(self):
            yield {"type": "note", "text": hinweis}

        # Thinking + Stärke über extra_body -> kompatibel mit allen SDK-Versionen
        extra_body = {
            **await self._aufwand(M.effort_for(self.strength)),
            "cache_control": CACHE,                 # dritter Cache-Punkt: der Verlauf bis zur neuen Nachricht
        }
        if self.denkt_selbst:
            extra_body["thinking"] = {"type": "adaptive", "display": "summarized"}

        system_prompt = [{"type": "text", "cache_control": CACHE,
                           "text": await persona.build_system_prompt_async("", kompakt_fuer_lokal=schlank,
                                                                           mit_gedaechtnis=False)}]
        full = ""
        waechter, schleife = wiederholung.Waechter(), False
        try:
            async with self.client.messages.stream(
                model=self.model,
                system=system_prompt,
                messages=api_verlauf,
                max_tokens=32000,                       # lange Dateien + adaptives Denken
                tools=self._tools,
                extra_body=extra_body,
                extra_headers={"anthropic-beta": INTERLEAVED_BETA},
            ) as stream:
                async for event in stream:
                    et = event.type
                    # Anthropic schickt die Token-Zahlen live mit:
                    if et == "message_start":
                        u = getattr(event.message, "usage", None)
                        if u:
                            yield nutzung(u)
                        continue
                    if et == "message_delta":
                        u = getattr(event, "usage", None)
                        if u and getattr(u, "output_tokens", None) is not None:
                            yield {"type": "usage", "output": u.output_tokens}
                        continue
                    if et != "content_block_delta":
                        continue
                    d = event.delta
                    if getattr(d, "type", None) == "thinking_delta":
                        yield {"type": "thinking", "text": getattr(d, "thinking", "")}
                    elif getattr(d, "type", None) == "text_delta":
                        full += d.text
                        yield {"type": "text", "text": d.text}
                        if (schnitt := waechter.pruefen(full)) is not None:
                            full = full[:schnitt].rstrip() + wiederholung.MARKE
                            schleife = True
                            break
                final = None if schleife else await stream.get_final_message()
        except Exception:
            # Verlauf konsistent halten: mit angezeigtem Teiltext bleiben Frage und Teiltext stehen,
            # sonst fällt der angehängte User-Eintrag wieder heraus.
            if full.strip():
                self._kette_leeren()
                self.messages.append({"role": "assistant", "content": full})
            elif self.messages and self.messages[-1]["role"] == "user":
                self.messages.pop()
            raise

        # Anthropic lehnt einen leeren Assistant-Turn beim nächsten Aufruf ab
        # (z.B. wenn das Modell nur "thinking" lieferte). Platzhalter sichert die
        # gültige user/assistant-Abwechslung im Verlauf.
        if schleife:
            yield {"type": "note", "text": "🔁 Die Antwort lief in eine Wiederholung – abgebrochen. Im Verlauf "
                                           "bleibt nur der Anfang, das Modell kopiert den Müll nicht weiter."}
            self._kette_leeren()
            self.abgeschnitten = False
            self.messages.append({"role": "assistant", "content": full})
            return
        aufrufe = [b for b in final.content if getattr(b, "type", "") == "tool_use"]
        self.abgeschnitten = getattr(final, "stop_reason", "") == "max_tokens"
        self.gefiltert = getattr(final, "stop_reason", "") == "refusal"
        if aufrufe and getattr(final, "stop_reason", "") == "max_tokens":
            # Am Längenlimit abgerissen: der letzte Aufruf hat womöglich nur halbe Felder (z. B. eine
            # halbe Datei als Inhalt) – nichts davon ausführen.
            aufrufe = []
            hinweis = ("\n\n⚠ Antwort am Längenlimit abgeschnitten – den Werkzeugaufruf habe ich verworfen. "
                       "Bitte in kleineren Schritten (z. B. Datei in Teilen) weitermachen.")
            full += hinweis
            yield {"type": "text", "text": hinweis}
        for a in aufrufe:                              # fürs Hauptprogramm: als ```aktion-Block
            text = als_aktion(a.name, a.input)
            full += text
            yield {"type": "text", "text": text}
        if aufrufe:
            if self._kette is None:
                self._kette, self._kette_ab = [], len(self.messages)
            self._kette.append({"role": "assistant", "content": [_block(b) for b in final.content]})
            self._offen = [(a.id, a.name) for a in aufrufe]
        else:
            self._kette_leeren()
        self.messages.append({"role": "assistant", "content": full or "(keine Antwort)"})
