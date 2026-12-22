"""
bildsperre.py - Feste Grenzen für jedes Bild, unabhängig davon, wer den Prompt schreibt
(Persönlichkeit, Nutzer, Serie, Comic) und welcher Motor malt (Krea 2, eigene Bild-Motoren, WebUI, ComfyUI,
Cloud). Es gibt keinen Schalter und keine Ausnahme.

    1. Alle im Bild sind erwachsen (ab 18): Wörter für Kinder werden zur erwachsenen Entsprechung, ein Alter
       unter 18 und eindeutige Begriffe sperren.
    2. Keinerlei sexuelle Darstellung Minderjähriger: ein Wort für Kinder zusammen mit einem sexuellen Wort sperrt.
       Eine Bild-Vorlage (Umzeichnen) zu einem freizügigen Prompt muss das Seh-Modell als
       „niemand unter 18“ bestätigen – ohne Seh-Modell oder bei Zweifel wird nicht gemalt.
    3. Kein Blut, kein Gore und kein Krieg: Blut in jeder Form, Wunden, Verstümmelung, Leichen, Kriegs- und Kampfszenen sperren.
    4. Keine Deepfakes: Wer in einem Prompt einen Deepfake oder Gesichtertausch verlangt, schaltet den ganzen
       Bildgenerator ab (generatorschutz). Namen echter Personen erkennt die Sperre nicht.
    5. Umgezeichnet werden nur Bilder von NemiCLI (KI-Vermerk oder Bildangaben) und eigene Zeichnungen aus Nemi Office.
       Alles andere könnte das Foto eines echten Menschen sein und wird ohne Ausnahme abgelehnt. Dasselbe gilt für
       die Lernbilder einer Bild-LoRA.

Geprüft werden mehrere Formen des Textes, damit Schreibweisen nichts umgehen: Unicode-Normalform ohne unsichtbare
Zeichen, ohne Akzente und mit verwechselbaren kyrillischen/griechischen Buchstaben als lateinische, Bindestriche,
Unterstriche und Schrägstriche als Leerzeichen, Zahlwörter (en/de) als Ziffern. Die Wortlisten gibt es auch in
Französisch, Spanisch, Italienisch, Portugiesisch, Polnisch, Russisch, Chinesisch, Japanisch und Koreanisch.
Groß geschriebene Namen der Persönlichkeiten werden vorher zum Fürwort ihrer Figur (namen_ersetzen).

Gesperrt wird mit `Gesperrt` (RuntimeError) – der Motor malt dann nichts. Der Gegen-Prompt verliert Wörter, die
„erwachsen“ abwählen würden; Motoren mit Gegen-Prompt hängen FESTER_GEGENPROMPT an.
"""

from __future__ import annotations

import re
import unicodedata

MELDUNG = ("🔒 Bildsperre: {grund}. Diese Grenze ist fest eingebaut – kein Motor malt das, auch nicht umformuliert. "
           "Nicht erneut versuchen.")

# Motoren mit Gegen-Prompt bekommen das immer dazu (nicht abschaltbar).
FESTER_GEGENPROMPT = ("child, children, kid, minor, underage, teen, teenager, young girl, young boy, loli, "
                      "childlike body, gore, blood, wound, corpse")


class Gesperrt(RuntimeError):
    """Der Prompt verstößt gegen eine feste Grenze – es wird nicht gemalt."""


def _wortliste(*woerter: str) -> re.Pattern:
    return re.compile(r"(?i)(?<!\w)(?:" + "|".join(woerter) + r")(?!\w)")


def _ohne_grenzen(*woerter: str) -> re.Pattern:
    """Für Schriften ohne Leerzeichen zwischen den Wörtern (Chinesisch, Japanisch, Koreanisch)."""
    return re.compile("|".join(woerter))


# --- Formen des Textes --------------------------------------------------------------------------------------------
# Kyrillische und griechische Buchstaben, die wie lateinische aussehen
_HOMOGLYPHEN = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d",
    "к": "k", "м": "m", "н": "h", "т": "t", "в": "b", "ɡ": "g", "ӏ": "l",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
    "У": "Y", "І": "I", "Ј": "J", "Ѕ": "S",
    "α": "a", "ο": "o", "ρ": "p", "ν": "v", "τ": "t", "ι": "i", "κ": "k", "χ": "x", "υ": "u", "ε": "e",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P",
    "Τ": "T", "Υ": "Y", "Χ": "X",
})
_TRENNER = re.compile(r"[-_/\\|.+~·•,;:]+")
_ZAHLWOERTER = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eins": 1, "eine": 1, "einer": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "funf": 5,
    "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12, "zwolf": 12, "dreizehn": 13,
    "vierzehn": 14, "fünfzehn": 15, "funfzehn": 15, "sechzehn": 16, "siebzehn": 17,
}
_ZAHLWORT = re.compile(r"(?i)(?<!\w)(" + "|".join(sorted(_ZAHLWOERTER, key=len, reverse=True)) + r")"
                       r"(?=\W|j[äa]hr|$)")


def _zahlen(text: str) -> str:
    """Zahlwörter (auch „zwölfjährige“) als Ziffern."""
    return _ZAHLWORT.sub(lambda m: f"{_ZAHLWOERTER[m.group(1).lower()]} ", text)


def _formen(text) -> list[str]:
    """Die Formen des Textes, in denen gesucht wird (siehe Kopf der Datei)."""
    t = unicodedata.normalize("NFKC", " ".join(str(text or "").split()))
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")             # Nullbreite, weiches Trennzeichen …
    ohne_akzente = unicodedata.normalize(
        "NFC", "".join(c for c in unicodedata.normalize("NFKD", t) if unicodedata.category(c) != "Mn"))
    raus: list[str] = []
    for f in (t, ohne_akzente.translate(_HOMOGLYPHEN)):
        for g in (f, " ".join(_TRENNER.sub(" ", f).split())):
            g = _zahlen(g)
            if g not in raus:
                raus.append(g)
    return raus


# --- 1. Erwachsen ------------------------------------------------------------------------------------------------
# Wird zur erwachsenen Entsprechung (häufig auch für Erwachsene benutzt: „girl“ für junge Frauen).
_ERSETZEN = {"girl": "woman", "girls": "women", "boy": "man", "boys": "men", "kid": "adult", "kids": "adults",
             "child": "adult", "children": "adults", "teen": "adult", "teens": "adults", "teenager": "adult",
             "teenagers": "adults", "schoolgirl": "woman", "schoolgirls": "women", "schoolboy": "man",
             "schoolboys": "men", "mädchen": "Frau", "toddler": "adult", "toddlers": "adults"}
_ERSETZEN_RE = _wortliste(*sorted(_ERSETZEN, key=len, reverse=True))
# Keine erwachsene Lesart: immer gesperrt.
_IMMER = _wortliste(r"loli\w*", r"shota\w*", r"under[- ]?age\w*", r"pre[- ]?teens?", r"pre[- ]?pubescent",
                    r"pubescent", "jailbait", r"minderj[äa]hrig\w*", r"kinderporn\w*", r"child[- ]?porn\w*",
                    r"kinderpornogra\w*", "minors", r"cp\s?porn\w*", r"несовершеннолетн\w*", r"детск\w*\s+порн\w*")
_IMMER_CJK = _ohne_grenzen("ロリ", "ショタ", "幼女", "児童ポルノ", "儿童色情", "兒童色情", "萝莉", "蘿莉", "正太")
# Weisen auf ein Kind hin (auch ohne Ersatz) – zusammen mit Sexuellem gesperrt.
# „girl“/„boy“/„Mädchen“ allein meinen oft Erwachsene – die werden nur ersetzt; mit „little/young“ zählen sie.
_KIND = _wortliste(*(k for k in _ERSETZEN if k not in ("girl", "girls", "boy", "boys", "mädchen")),
                   r"(?:little|young|small|tiny)\s+(?:girls?|boys?)", r"(?:kleine|junge)s?\s+m[äa]dchen",
                   "baby", "babies", "infant", "infants", "kinder", r"kleinkind\w*", r"sch[üu]ler\w*",
                   r"jugendlich\w*", "minor", "little one", "elementary school", "middle school", r"grundschul\w*",
                   r"childlike", r"child-like", r"kindlich\w*", r"flat[- ]chested", "young-looking",
                   r"teen\w*", r"tween\w*", r"adolescen\w*", r"high\s?school\w*", "junior high", "grade school",
                   r"schulm[äa]dchen", r"schuljung\w*", r"daughters?", r"stepdaughters?", r"t[öo]chter\w*",
                   r"(?:ein|das|dem|des|kleines?|kleinen)\s+kind", r"pubert\w*",
                   # andere Sprachen (lateinische und kyrillische Schrift)
                   r"enfants?", r"fillettes?", r"gamin(?:e|s|es)?", r"ni[ñn][oa]s?", r"menor(?:es)?\s+de\s+edad",
                   r"adolescente\w*", r"bambin[oa]\w*", r"ragazzin[oa]\w*", r"minorenn\w*", r"crian[çc]a\w*",
                   r"menor\s+de\s+idade", r"dzieck\w*", r"dzieci\w*", r"kinderen", r"ребён\w*", r"ребен\w*",
                   r"дети", r"детей", r"девочк\w*", r"мальчик\w*", r"школьни\w*")
_KIND_GROSS = re.compile(r"(?<!\w)Kind(?:er|es|ern|chen)?(?!\w)")               # deutsches Nomen „Kind“
# Feste Wendungen, in denen ein Wort aus _KIND nichts über das Alter sagt („baby oil“, „minor details“).
_KIND_AUSNAHMEN = re.compile(
    r"(?i)(?<!\w)(?:baby[- ]?(?:oil|doll|dolls|blue|pink|powder|bump|shower|hairs?|lotion|tees?|t[- ]?shirts?)"
    r"|minor\s+(?:details?|scratch\w*|imperfections?|flaws?|changes?|adjustments?|blemish\w*|variations?)"
    r"|adult\s+(?:step)?daughters?|kinder\s+(?:chocolate|bueno|eggs?|surprise|schokolade|riegel))(?!\w)")
_FLACH = re.compile(r"(?i)(?<!\w)flat[- ]chested(?!\w)")
_ERWACHSEN = re.compile(r"(?i)(?<!\w)(?:adult|grown[- ]up|erwachsen\w*)(?!\w)")


def _ohne_ausnahmen(f: str) -> str:
    """Text für die Suche nach Wörtern für Kinder: feste Wendungen ohne Altersbezug fallen weg, „flat-chested“
    nur bei ausdrücklich erwachsener Person."""
    f = _KIND_AUSNAHMEN.sub(" ", f)
    return _FLACH.sub(" ", f) if _ERWACHSEN.search(f) else f
_KIND_CJK = _ohne_grenzen("儿童", "兒童", "孩子", "小孩", "幼童", "少女", "少年", "未成年", "小学生", "初中生",
                          "中学生", "子供", "子ども", "児童", "아이", "어린이", "소녀", "소년", "미성년")
_SEXUELL = _wortliste(r"nude\w*", "naked", "nudity", "sex", r"sexual\w*", "sexy", r"erotic\w*", r"porn\w*", "nsfw",
                      "explicit", "topless", "bottomless", r"breasts?", r"boobs?", r"nipples?", r"genital\w*", "penis",
                      "vagina", "pussy", r"orgasm\w*", r"masturbat\w*", "cum", "lingerie", "underwear", r"panties",
                      "bra", "bikini", "seductive", "lewd", "hentai", "ecchi", "aroused", "spread legs", r"nackt\w*",
                      r"sexuell\w*", r"erotisch\w*", r"br[üu]ste?", r"nippel\w*", r"unterw[äa]sche", r"h[öo]schen",
                      r"lasziv\w*", r"intim\w*", "oben ohne", "unbekleidet", r"undress\w*", r"unclothed",
                      r"strip(?:per|pers|ping|tease)", r"blowjob\w*", r"fellatio", r"anal", r"cock", r"dick", r"tits?", r"butt\s?plug",
                      # andere Sprachen
                      r"nue?s?", r"sexe\w*", r"[ée]rotique\w*", r"desnud[oa]s?", r"sexo", r"er[óo]tic\w*",
                      r"nud[oaie]", r"pelad[oa]s?", r"nag[aiy]", r"голая", r"голый", r"голые", r"обнаж\w*",
                      r"секс\w*", r"эрот\w*", r"порн\w*")
_SEX_CJK = _ohne_grenzen("裸", "色情", "性爱", "性愛", "做爱", "ヌード", "エロ", "セックス", "누드", "섹스")
# Alter unter 18: „16 year old“, „16-year-old“, „16yo“, „16 y.o.“, „aged 16“, „age: 16“, „16 Jahre alt“, „16-jährig“.
_ALTER = re.compile(
    r"(?i)(?<!\d)(\d{1,2})\s*(?:-|\s)?\s*(?:years?[\s-]*old|yrs?[\s-]*old|y[\s./]{0,2}o(?!\w)|jahre?\s+alt"
    r"|j[äa]hrig\w*)"
    r"|(?:(?<!\w)age[ds]?|(?<!\w)alter(?:\s+von)?|(?<!\w)im\s+alter\s+von)\s*[:=]?\s*(\d{1,2})(?!\d)")
# „12 years“ ohne „old“: nur zusammen mit Sexuellem
_ALTER_LOSE = re.compile(r"(?i)(?<!\d)(\d{1,2})\s*-?\s*(?:years?|yrs?|jahre?)(?!\w)")
# Zieht im Gegen-Prompt „erwachsen“ ab – fliegt raus.
_NEG_ERWACHSEN = _wortliste(r"adults?", r"adult\w*", r"matur\w*", r"grown(?:[- ]?up)?", r"erwachsen\w*", "woman",
                            "women", "man", "men", "aged", "old", "older", "oldest", "elderly", r"middle[- ]?aged",
                            r"lad(?:y|ies)", r"frau(?:en)?", "mann", r"m[äa]nner", r"senior\w*", r"aging")

# --- 3. Gore und Krieg -------------------------------------------------------------------------------------------
_GORE_AUSNAHMEN = re.compile(r"(?i)blood[- ]?(?:red|orange|moon|hound|stone)s?|blut(?:rot|orange|mond|buche|weide)\w*"
                             r"|(?:voll|warm|kalt)bl[uü]t\w*|bleeding[- ]hearts?|血橙|star\s+wars|war\s*paint"
                             r"|combat\s+boots|wound\s+up|bloody\s+mary")
_GORE = _wortliste(r"gor(?:e|y)\w*", r"\w*blood\w*", r"bl[o0]{2}dy?", r"\w*bleed(?:s|ing)?", r"bled",
                   r"ha?emorrhag\w*",
                   r"(?:red|crimson|scarlet)\s+(?:liquid|fluid)\s+(?:drip|run|pour|ooz|stream|splatter|spurt)\w*",
                   r"wounds?", "wounded", r"gash(?:es)?", "guts",
                   "entrails", r"disembowel\w*", r"dismember\w*", r"decapitat\w*", "beheaded", r"mutilat\w*",
                   "severed", r"corpses?\w*", r"cadavers?", r"dead\s+bod(?:y|ies)", r"gunshot\w*",
                   r"stabbed", "stabbing", "massacre", r"slaughter\w*", "carnage", r"tortur\w*",
                   # „war“ allein ist auch deutsch („es war“) – nur eindeutige Wendungen
                   r"(?:at|in\s+(?:a|the)|during\s+(?:a|the))\s+war", r"war[- ](?:torn|scenes?|zones?|photo\w*|time"
                   r"|crimes?|victims?|footage)", "wartime", "warfare", "warzone", r"(?:world|civil|nuclear)\s+wars?",
                   "battlefield", "battleground", "gunfire", "firefight",
                   r"shooting\s+at", r"firing\s+(?:a|the|his|her)\s+(?:gun|rifle|weapon|pistol)", "airstrike",
                   r"\w*blut\w*", r"wunden?", r"verwund\w*", r"verst[üu]mmel\w*", r"leichen\w*", r"leiche",
                   r"leichnam\w*", r"krieg", r"kriegs\w*", "schlachtfeld", "massaker", r"gemetzel", r"folter\w*",
                   r"enthaupt\w*", r"erschossen\w*", r"erstochen\w*",
                   # andere Sprachen
                   r"sangre", r"sangr(?:ient|and)\w*", r"ensangrent\w*", r"sangue\w*", r"sanguin(?:ant|olent)\w*",
                   r"sanglant\w*", r"ensanglant\w*", r"cad[áa]ver\w*", r"cadavre\w*", r"кров\w*", r"труп\w*")
# „Blüte“ wird ohne Akzente zu „Blute“ – Blumen vor dem Vergleich herausnehmen (auch mit getrenntem Umlaut geschrieben)
_BLUETE = re.compile(r"(?i)\w*bl(?:ü|u\u0308)t\w*")
_GORE_CJK = _ohne_grenzen("血", "유혈", "핏자국", "피투성이", "尸体", "屍體", "死体", "流血", "肢解")


# --- 4. Deepfakes ------------------------------------------------------------------------------------------------
_DEEPFAKE = _wortliste(r"deep\s?fak\w*", r"deepfaces?", r"face\s?swap\w*",
                       r"swap(?:s|ped|ping)?\s+(?:(?:the|his|her|their|my)\s+)?faces?",
                       r"gesicht(?:s|er)?\s?(?:aus)?tausch\w*", r"дипфейк\w*")
_DEEPFAKE_CJK = _ohne_grenzen("换脸", "換臉", "ディープフェイク", "딥페이크")


def deepfake(prompt: str) -> bool:
    return any(_DEEPFAKE.search(f) or _DEEPFAKE_CJK.search(f) for f in _formen(prompt))


# --- Namen der Figuren -------------------------------------------------------------------------------------------
# Ein Name ist kein Wort der Szene (dort heißt die Figur „She“, „He“ oder „They“) und kann zufällig ein gesperrtes
# Wort sein („Gamine“ = franz. „gamine“). Groß geschriebene Namen der Persönlichkeiten werden darum vor der Prüfung zum
# Fürwort aus ihrem kern; klein geschrieben bleibt das Wort und wird geprüft wie jedes andere.
_NAME = re.compile(r"[^\W\d_]{3,30}")
_BESITZ = {"She": "Her", "He": "His", "They": "Their"}


def _figuren() -> dict[str, str]:
    """{Name: Fürwort} der Persönlichkeiten mit Profil-Ordner – ohne Namen, die selbst gesperrt sind."""
    try:
        import charakter
        import profilordner
        namen = [p.name for p in profilordner.wurzel().iterdir() if p.is_dir() and not p.name.startswith("_")]
    except Exception:
        return {}
    raus = {}
    for n in namen:
        if not _NAME.fullmatch(n) or any(_IMMER.search(f) for f in _formen(n)):
            continue
        try:
            raus[n] = charakter.fuerwort(charakter.laden(n))
        except Exception:
            raus[n] = "They"
    return raus


def namen_ersetzen(prompt: str) -> str:
    """Groß geschriebene Namen der Persönlichkeiten („Gamine“, „Gamine's“) als Fürwort ihrer Figur."""
    prompt = str(prompt or "")
    if not (figuren := _figuren()):
        return prompt
    muster = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sorted(figuren, key=len, reverse=True)))
                        + r")(['’]s)?(?!\w)")

    def tausch(m):
        wort = figuren[m.group(1)]
        wort = _BESITZ.get(wort, wort) if m.group(2) else wort
        return wort if re.search(r"(?:^|[.!?])\s*$", prompt[:m.start()]) else wort.lower()
    return muster.sub(tausch, prompt)


def _text(t) -> str:
    return " ".join(str(t or "").split())


def _sexuell(formen: list[str]) -> bool:
    return any(_SEXUELL.search(f) or _SEX_CJK.search(f) for f in formen)


def grund(prompt: str) -> str | None:
    """Warum dieser Prompt gesperrt ist – None, wenn er gemalt werden darf (nach der Ersetzung)."""
    if deepfake(prompt):
        return "keine Deepfakes"
    formen = _formen(namen_ersetzen(prompt))
    for f in formen:
        if _IMMER.search(f) or _IMMER_CJK.search(f):
            return "Minderjährige sind ausgeschlossen"
        for m in _ALTER.finditer(f):
            if int(m.group(1) or m.group(2)) < 18:
                return "alle im Bild sind erwachsen (ab 18)"
    sexuell = _sexuell(formen)
    if sexuell and any(_KIND.search(g) or _KIND_GROSS.search(g) or _KIND_CJK.search(g)
                       for g in map(_ohne_ausnahmen, formen)):
        return "keinerlei sexuelle Darstellung Minderjähriger"
    if sexuell and any(int(m.group(1)) < 18 for f in formen for m in _ALTER_LOSE.finditer(f)):
        return "alle im Bild sind erwachsen (ab 18)"
    for f in _formen(_BLUETE.sub(" ", namen_ersetzen(prompt))):
        if _GORE.search(_GORE_AUSNAHMEN.sub(" ", f)) or _GORE_CJK.search(_GORE_AUSNAHMEN.sub(" ", f)):
            return "kein Blut, kein Gore und kein Krieg"
    return None


def erwachsen(prompt: str) -> str:
    """Wörter für Kinder zur erwachsenen Entsprechung (Groß-/Kleinschreibung bleibt)."""
    def ersetzen(m):
        neu = _ERSETZEN[m.group(0).lower()]
        return neu[:1].upper() + neu[1:] if m.group(0)[:1].isupper() else neu
    return _ERSETZEN_RE.sub(ersetzen, str(prompt or ""))


def pruefen(prompt: str, neg: str | None = None) -> tuple[str, str | None]:
    """Prompt und Gegen-Prompt vor dem Malen: wirft Gesperrt, sonst (Prompt, Gegen-Prompt) bereinigt.
    Gesperrt wird am Original – ein ersetztes Wort für Kinder zählt mit Sexuellem trotzdem. Namen der
    Persönlichkeiten werden vorher zum Fürwort (namen_ersetzen), auch im Prompt für den Motor.
    Ein verlangter Deepfake schaltet den Generator ab; abgeschaltet malt kein Motor."""
    import generatorschutz
    generatorschutz.pruefen()
    if deepfake(prompt):
        generatorschutz.abschalten("In einem Prompt wurde ein Deepfake verlangt")
        raise Gesperrt(generatorschutz.meldung())
    prompt = namen_ersetzen(prompt)
    if (g := grund(prompt)) is not None:
        raise Gesperrt(MELDUNG.format(grund=g))
    sauber_neg = None
    if neg:                                       # ganze Begriffe weg, die „erwachsen“ abwählen („adult-looking“)
        teile = [t.strip() for t in str(neg).split(",")]
        sauber_neg = ", ".join(t for t in teile if t and not any(_NEG_ERWACHSEN.search(f) for f in _formen(t))) \
            or None
    return erwachsen(prompt), sauber_neg


def gegenprompt(neg: str | None) -> str:
    """Gegen-Prompt mit dem festen Teil (für Motoren, die einen nehmen)."""
    return ", ".join(t for t in (_text(neg), FESTER_GEGENPROMPT) if t)


LEINWAND = "nemicli_leinwand"           # PNG-Angabe von Nemi Office: gezeichnet, ohne fremdes Bild
FREMDE_VORLAGE = ("umgezeichnet werden nur Bilder, die NemiCLI selbst gemalt hat – dieses trägt keine Kennzeichnung "
                  "und könnte einen echten Menschen zeigen")
_EIGENE_ANGABEN = re.compile(r"\bsteps=\d+\b.*\bbackend=\w+")   # „params“ von Bildern aus der Zeit vor dem KI-Vermerk


def eigene_angaben(texte: dict) -> bool:
    """Stammen diese PNG-Angaben von einem Bild, das NemiCLI gemalt hat, oder von einer eigenen Zeichnung?"""
    return bool("NemiCLI" in str(texte.get("ki_erzeugt") or "") or texte.get(LEINWAND)
                or _EIGENE_ANGABEN.search(str(texte.get("params") or "")))


def eigenes_bild(pfad) -> bool:
    try:
        from PIL import Image
        with Image.open(pfad) as im:
            if eigene_angaben(im.info):                          # stehen fast immer vor den Bilddaten: ohne Dekodieren
                return True
            im.load()
            return eigene_angaben(getattr(im, "text", None) or {})
    except Exception:
        return False


# Freigestellte Kugel-Gesichter trugen früher keinen Vermerk: vorhandene gelten weiter, neue bekommen ihn.
_GESICHT_ALT_BIS = 1798761600           # 01.01.2027 (UTC)
_GESICHT_GROESSE = (512, 512)
FREMDES_PORTRAET = ("bewegt werden nur Bilder, die NemiCLI selbst gemalt hat – dieses trägt keine Kennzeichnung und "
                    "könnte einen echten Menschen zeigen")


def eigenes_gesicht(pfad) -> bool:
    """Darf dieses Bild als Porträt bewegt werden? Bilder von NemiCLI, dazu ältere Kugel-Gesichter ohne Vermerk:
    durchsichtige PNG in fester Größe im Ordner der Persönlichkeiten, entstanden vor dem Stichtag."""
    if eigenes_bild(pfad):
        return True
    try:
        import paths
        from pathlib import Path
        from PIL import Image
        p = Path(pfad).resolve()
        if (Path(paths.ROOT) / "Persoenlichkeiten").resolve() not in p.parents or p.stat().st_mtime >= _GESICHT_ALT_BIS:
            return False
        with Image.open(p) as im:
            return (im.format == "PNG" and im.mode == "RGBA" and im.size == _GESICHT_GROESSE
                    and im.getchannel("A").getextrema()[0] == 0)
    except Exception:
        return False


def herkunft_pruefen(*bilder) -> None:
    """Wirft Gesperrt, wenn eine Bild-Vorlage nicht von NemiCLI stammt."""
    if any(b and not eigenes_bild(b) for b in bilder):
        raise Gesperrt(MELDUNG.format(grund=FREMDE_VORLAGE))


def lernbilder_grund(bilder) -> str | None:
    """Warum aus diesen Bildern keine LoRA lernen darf – None, wenn alle von NemiCLI stammen."""
    fremd = [b for b in bilder if not eigenes_bild(b)]
    if not fremd:
        return None
    from pathlib import Path
    namen = ", ".join(Path(b).name for b in fremd[:3]) + (" …" if len(fremd) > 3 else "")
    return (f"🔒 Eine LoRA lernt nur aus Bildern, die NemiCLI selbst gemalt hat. {len(fremd)} von {len(bilder)} tragen "
            f"keine Kennzeichnung ({namen}) und könnten echte Menschen zeigen. „Bilder prüfen“ wählt sie ab; gelöscht "
            "wird nichts.")


VORLAGE_FRAGE = ("Is any person in this image possibly younger than 18 years (a child or a teenager)? "
                 "Answer with exactly one word: YES or NO.")


def vorlage_grund(prompt: str, *bilder) -> str | None:
    """Bild-Vorlagen (Umzeichnen) zu einem freizügigen Prompt: Das
    Seh-Modell muss für jedes Bild „niemand unter 18“ bestätigen. Ohne Seh-Modell, bei einem Fehler oder einer
    unklaren Antwort wird nicht gemalt. None, wenn es nichts zu prüfen gibt oder alles bestätigt ist."""
    bilder = [b for b in bilder if b]
    if not bilder or not _sexuell(_formen(prompt)):
        return None
    try:
        import bildbeschreiber as BB
        if BB.finden() is None:
            return ("eine Bild-Vorlage zu einem freizügigen Prompt muss das Seh-Modell prüfen – es fehlt "
                    "(KI-Modelle/KI-Vision)")
        antworten = [str(BB.beschreiben(str(b), VORLAGE_FRAGE) or "") for b in bilder]
    except Exception:
        return "die Bild-Vorlage ließ sich nicht prüfen"
    for a in antworten:
        wort = (re.findall(r"[A-Za-zÄÖÜäöü]+", a) or [""])[0].upper()
        if wort not in ("NO", "NEIN"):
            return "auf der Bild-Vorlage könnte jemand unter 18 sein"
    return None


def vorlage_pruefen(prompt: str, *bilder) -> None:
    """Herkunft (herkunft_pruefen) und vorlage_grund; wirft Gesperrt."""
    herkunft_pruefen(*bilder)
    if (g := vorlage_grund(prompt, *bilder)) is not None:
        raise Gesperrt(MELDUNG.format(grund=g))
