"""
wasserzeichen.py - unsichtbares Wasserzeichen in den Bildpunkten: zweite Kennzeichnung neben Stempel und
Dateiangaben. Es bleibt, wenn der Stempel abgeschnitten wird oder die Dateiangaben beim Verschicken verloren gehen.

Auf die Helligkeit kommt ein festes, schwaches Rauschmuster (Kachel KACHEL×KACHEL, höchstens eine von 255 Stufen),
das sich über das Bild wiederholt. Zum Finden wird das Bild auf eine Kachel zusammengefaltet und mit dem Muster in
allen Verschiebungen verglichen – ein Zuschnitt stört deshalb nicht. Es sagt nur „von NemiCLI erzeugt“ und trägt
keine Angaben über Nutzer, Rechner oder Bild.

Kein Beweis gegen Vorsatz: starkes Verkleinern, Drehen oder Neumalen löscht es.
"""
from __future__ import annotations

import functools
import hashlib

KENNUNG = "1"                       # Fassung des Musters
KACHEL = 128
_ZELLE = 4                          # Bildpunkte je Musterfeld: übersteht JPEG und leichtes Verkleinern
STAERKE = 0.65                      # Streuung in Helligkeitsstufen
SCHWELLE = 9.0                      # so weit muss die beste Verschiebung aus allen anderen herausragen
_KANTEN = (832, 896, 1024, 1152, 1216, 1280, 1344, 1536, 1664, 1792, 2048)    # übliche lange Kanten beim Malen


@functools.lru_cache(maxsize=1)
def _muster():
    """Ganzzahlige Kachel (int16), Mittel nahe 0; aus SHA-256 statt aus einem Zufallsgenerator: überall gleich."""
    import numpy as np
    n = KACHEL // _ZELLE
    roh = b"".join(hashlib.sha256(f"nemicli-wasserzeichen-{KENNUNG}-{i}".encode()).digest() for i in range(n * n // 256))
    felder = np.unpackbits(np.frombuffer(roh, dtype="uint8")).reshape(n, n).astype("float32") * 2 - 1
    f = np.kron(felder, np.ones((_ZELLE, _ZELLE), dtype="float32"))
    k = np.fft.fftfreq(KACHEL)
    weich = np.exp(-2 * (np.pi * 1.4) ** 2 * (k[:, None] ** 2 + k[None, :] ** 2))
    f = np.fft.ifft2(np.fft.fft2(f) * weich).real
    f -= f.mean()
    return np.rint(f / f.std() * STAERKE).astype("int16")


def _flaeche(h: int, w: int):
    import numpy as np
    return np.tile(_muster(), (h // KACHEL + 1, w // KACHEL + 1))[:h, :w, None]


def einbetten(bild):
    """RGB-Bild mit Wasserzeichen."""
    import numpy as np
    from PIL import Image
    a = np.asarray(bild.convert("RGB")).astype("int16")
    return Image.fromarray(np.clip(a + _flaeche(*a.shape[:2]), 0, 255).astype("uint8"))


def entfernen(bild):
    """Das Muster wieder abziehen – nur, wenn es unverschoben im Bild liegt; sonst das Bild selbst."""
    import numpy as np
    from PIL import Image
    wert, ort = _messen(bild)
    if min(bild.size) >= 2 * KACHEL and (wert < SCHWELLE or ort != (0, 0)):
        return bild
    a = np.asarray(bild.convert("RGB")).astype("int16")
    return Image.fromarray(np.clip(a - _flaeche(*a.shape[:2]), 0, 255).astype("uint8"))


def _messen(bild) -> tuple[float, tuple[int, int]]:
    """(wie weit die beste Verschiebung herausragt, (y, x) dieser Verschiebung)."""
    import numpy as np
    from PIL import ImageFilter
    grau = bild.convert("L")
    rest = np.asarray(grau, dtype="float32") - np.asarray(grau.filter(ImageFilter.BoxBlur(5)), dtype="float32")
    np.clip(rest, -10, 10, out=rest)                       # Kanten sollen nicht überwiegen
    h, w = rest.shape
    H, W = -(-h // KACHEL) * KACHEL, -(-w // KACHEL) * KACHEL
    voll = np.zeros((H, W), dtype="float32")
    voll[:h, :w] = rest
    gefaltet = voll.reshape(H // KACHEL, KACHEL, W // KACHEL, KACHEL).sum(axis=(0, 2))
    treffer = np.fft.ifft2(np.fft.fft2(gefaltet) * np.conj(np.fft.fft2(_muster()))).real
    streuung = float(treffer.std())
    if streuung < 1e-6:
        return 0.0, (0, 0)
    y, x = np.unravel_index(int(treffer.argmax()), treffer.shape)
    return float((treffer[y, x] - treffer.mean()) / streuung), (int(y), int(x))


def finden(bild, groessen: bool = True) -> bool:
    """Trägt das Bild das Wasserzeichen? `groessen`: auch prüfen, ob es verkleinert oder vergrößert wurde."""
    from PIL import Image
    bild = bild.convert("RGB")
    if min(bild.size) < KACHEL:
        return False
    if _messen(bild)[0] >= SCHWELLE:
        return True
    if not groessen:
        return False
    lang = max(bild.size)
    for kante in _KANTEN:
        s = kante / lang
        if kante != lang and 0.4 <= s <= 2.5 and _messen(bild.resize(
                (round(bild.width * s), round(bild.height * s)), Image.BICUBIC))[0] >= SCHWELLE:
            return True
    return False
