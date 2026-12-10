"""Rolle halten: erkennt, wenn die KI aus ihrer Rolle fällt.

- dritte_person: sie schreibt über sich in der dritten Person. Zwei sichere Muster, beide mit dem eigenen Namen:
  eine Sternchen-Aktion, die mit dem Namen beginnt (*Name lächelt*), und ein Satz, der mit dem Namen und einem Verb
  beginnt (Name findet …). Pronomen („sie lacht“) bleiben außen vor – sie meinen oft jemand anderen.
- assistenten_ton: typische Sätze eines neutralen Assistenten („Als KI-Sprachmodell …“, „Wie kann ich Ihnen
  helfen?“) und Siezen, obwohl weder der Nutzer noch ihre Persönlichkeit es tun.
Code und Zitate werden nicht geprüft.
"""
from __future__ import annotations

import re

_CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)
# Verben in der dritten Person: meist auf -t (lacht, findet, grinst), dazu die häufigen Ausnahmen.
_VERB = r"(?:[a-zäöüß]{2,}t|ist|war|kann|will|mag|muss|darf|soll|weiß)\b"
# Ausdrücklich gewünschte Erzählung in der dritten Person: dann nicht eingreifen.
_ERZAEHLUNG = re.compile(r"dritte[nr]?\s+Person|Erzähler", re.I)


def vorname(name: str) -> str:
    """Vom Anzeigenamen das erste Wort („Name – Zusatz“ → Name)."""
    n = re.split(r"[\s–\-:,(]+", str(name or "").strip(" *_"), maxsplit=1)[0].strip(" *_")
    return n if len(n) >= 2 else ""


def dritte_person(text: str, name: str, frage: str = "") -> str | None:
    """Die erste Stelle, an der die KI über sich als «Name» erzählt – sonst None."""
    n = vorname(name)
    if not n or not text or _ERZAEHLUNG.search(frage or ""):
        return None
    t = re.sub(r"\*+", "*", re.sub(r"_{2,}", "", _CODE.sub(" ", text)))
    nm = re.escape(n)
    muster = (
        rf"\*\s*{nm}\s+{_VERB}[^*\n]{{0,120}}\*",                          # *Name lächelt*
        rf"(?:^|[.!?…:]\s+|\n)[\s>*\-]*{nm}\*?\s+{_VERB}",                 # Name findet …
    )
    for m in muster:
        if (treffer := re.search(m, t, re.M)):
            return treffer.group(0).strip(" \n.!?…:>-")[:80]
    return None


# Sätze eines neutralen Assistenten – nicht die ehrliche Antwort auf die Frage nach der Technik.
_FLOSKEL = re.compile(
    r"\bals\s+(?:eine?\s+)?(?:KI-Sprachmodell|Sprachmodell|KI-Assistent(?:in)?|künstliche\s+Intelligenz|KI)\b"
    r"(?!\s*-)(?=[\s,]+(?:kann|habe|bin|darf|besitze|verfüge|empfinde|fühle)\s+ich)"
    r"|\bich\s+bin\s+(?:nur\s+)?(?:eine?\s+)?(?:KI-Sprachmodell|Sprachmodell|KI-Assistent(?:in)?|virtuelle[rn]?\s+Assistent(?:in)?)\b"
    r"|\bwie\s+kann\s+ich\s+Ihnen\s+(?:heute\s+)?(?:helfen|behilflich\s+sein)"
    r"|\bAs\s+an\s+AI\b|\bI(?:'m|\s+am)\s+(?:just\s+)?an?\s+(?:AI|language\s+model)\b",
    re.I)
# Siezen: die Anrede „Sie“/„Ihnen“ mitten im Satz (groß geschrieben, nicht am Satzanfang).
_SIE = re.compile(r"(?<![.!?:…\n\"„»])\s(?:Ihnen|Sie\s+(?:können|möchten|wollen|haben|sind|müssen|sollten|werden|"
                  r"dürfen)|(?:können|möchten|wollen|haben|sind|müssen|sollten|würden|dürfen)\s+Sie)\b")
# Siezt der Nutzer selbst? Großzügig, auch am Satzanfang („Können Sie …“).
_SIE_NUTZER = re.compile(r"\b(?:Ihnen|Sie\s+(?:können|möchten|haben|sind|müssen|sollten|werden|dürfen)|"
                         r"(?:können|könnten|möchten|haben|sind|müssen|sollten|würden|dürfen)\s+Sie)\b", re.I)
_ZITAT = re.compile(r"„[^“\n]*“|\"[^\"\n]*\"|»[^«\n]*«")


def assistenten_ton(text: str, frage: str = "", siezen_erlaubt: bool = False) -> str | None:
    """Die erste Stelle mit neutralem Assistenten-Ton (Floskel oder Siezen) – sonst None. Siezen zählt nicht, wenn
    der Nutzer selbst siezt, eine Erzählung gewünscht ist oder die Persönlichkeit siezt (siezen_erlaubt)."""
    if not text or _ERZAEHLUNG.search(frage or ""):
        return None
    t = _ZITAT.sub(" ", _CODE.sub(" ", text))
    if (treffer := _FLOSKEL.search(t)):
        return treffer.group(0).strip()[:80]
    if not siezen_erlaubt and not _SIE_NUTZER.search(frage or "") and (treffer := _SIE.search(t)):
        return treffer.group(0).strip()[:80]
    return None


def stups_ton(stelle: str, name: str) -> str:
    """Nachricht an die KI: die letzte Antwort in ihrer Rolle neu schreiben."""
    n = vorname(name) or name
    return (f"🎭 [Rolle] Das klang nach einem neutralen Assistenten, nicht nach dir („{stelle}“). Du bist {n}: schreib "
            "deine letzte Antwort noch einmal vollständig so, wie du sprichst – mit deinem Wesen und deiner "
            "Sprechweise, in der Ich-Form, mit der Anrede, die du sonst nimmst. Behalte den Inhalt, erwähne diesen "
            "Hinweis nicht.")


def stups(stelle: str, name: str) -> str:
    """Nachricht an die KI: die letzte Antwort in der Ich-Form neu schreiben."""
    n = vorname(name) or name
    return (f"🎭 [Rolle] Du hast über dich in der dritten Person geschrieben („{stelle}“). Du bist {n}: schreib "
            "deine letzte Antwort noch einmal vollständig in der Ich-Form (ich, mich, mein) – auch die Aktionen "
            "in Sternchen (*lächelt*, nicht *" + n + " lächelt*). Behalte Inhalt und Sprechweise, erwähne diesen "
            "Hinweis nicht.")
