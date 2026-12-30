"""office_schreiben.py – ✍️ Schreiben in Nemi Office: Texteditor mit Seite, Formatleiste und Markdown-Quelltext.

Öffnet .md .txt .html .docx .odt .rtf (.pdf als Text), speichert als .md .odt .docx .txt .html .rtf .pdf.
Bilder im Dokument kommen nur aus dem Dokument selbst oder von lokalen Laufwerken – nie aus dem Netz
und nie von Netzwerkfreigaben (\\\\server\\…).
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QSizeF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QFont, QImage, QKeySequence, QPageLayout, QPageSize, QPainter, QPdfWriter, QShortcut,
                           QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument,
                           QTextFormat, QTextFrameFormat, QTextImageFormat, QTextLength, QTextListFormat, QTextTable,
                           QTextTableFormat)
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QInputDialog, QMenu,
                               QPlainTextEdit,
                               QStackedWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from fehlertext import klar
from buero import ablage
import office_markdown as MD
import office_seiten as S
from buero.textmodell import (BESCHRIFTUNG_FARBE, Absatz, Bild, Dokument, Lauf, Linie, Tabelle, bild_endung,
                              groesse_sauber, ist_beschriftung, kopf_sauber, nach_html, schrift_sauber)
from design import FARBE, schrift
from office_teile import Band, FlussLayout, Werkzeugknopf, frage_speichern, fremd_speichern, melden, waehlen

MAX_BILD_PX = 640
BILD_SCHEMA = "nemi-bild"
STANDARD_PT = 11.5                         # Grundschrift des Blatts – nicht als eigene Größe speichern
GROESSEN = (8, 9, 10, 10.5, 11, 11.5, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48, 72)
# Eigene Merkmale an Absätzen und Zeichen (bleiben im Dokument, gehen beim Speichern als Text/Format mit)
BESCHRIFTUNG = QTextFormat.Property.UserProperty + 10        # Absatz: Beschriftung „Abbildung 1: …“
FUSSNOTE = QTextFormat.Property.UserProperty + 11            # Zeichen: Text der Fußnote am hochgestellten Zeichen
FUSSNOTEN = QTextFormat.Property.UserProperty + 12           # Absatz: gehört zum Fußnoten-Bereich am Ende
VERZEICHNIS = QTextFormat.Property.UserProperty + 13         # Absatz: gehört zum Inhaltsverzeichnis
BESCHRIFTUNG_ARTEN = ("Abbildung", "Tabelle")
KONTEXT_GRENZE = 24000                     # so viel Markdown sieht die OfficeAI ganz, darüber Anfang und Ende
GEKUERZT = "[… gekürzt …]"
_NUMMER = re.compile(r"^(\s*(?:Abbildung|Tabelle)\s+)(\d+)")


def lokal_erlaubt(url: QUrl) -> bool:
    """Nur Dateien auf lokalen Laufwerken: kein Host, kein \\\\server, kein \\\\?\\-Präfix."""
    if not url.isLocalFile() or url.host():
        return False
    pfad = url.toLocalFile()
    return not pfad.startswith(("//", "\\\\")) and len(pfad) > 2 and pfad[1] == ":"


class Seite(QTextEdit):
    """Das Blatt: weiß, mit Rand; lädt Bilder nur aus dem Dokument oder von lokalen Laufwerken. Markdown wird
    beim Tippen umgewandelt (office_markdown.Live), Checkboxen sind anklickbar, Zitate haben einen Balken."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.live = MD.Live(self)
        self.seiten = True                       # Blätter wie im Druck; aus = ein durchgehendes Blatt
        self.setLineWrapMode(QTextEdit.LineWrapMode.FixedPixelWidth)
        self.setLineWrapColumnOrWidth(S.SEITE_W)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.papier = QColor("#fdfdfb")
        self.lineal = S.Lineal(self)
        self.horizontalScrollBar().valueChanged.connect(lambda _w: self._lineal_setzen())
        self._raender = (-1, -1)

    def seite_pruefen(self) -> None:
        """Seitenformat am Dokument halten (QTextEdit setzt beim Umbruch die Höhe sonst auf „endlos“)."""
        doc = self.document()
        soll = QSizeF(S.SEITE_W, S.SEITE_H if self.seiten else -1)
        if doc.pageSize() != soll:
            doc.setPageSize(soll)
        if doc.documentMargin() != S.RAND:
            doc.setDocumentMargin(S.RAND)

    def _raender_setzen(self) -> None:
        """Blatt mittig: der Platz links und rechts ist Rand der Bildlaufleiste, oben sitzt das Lineal."""
        rahmen = self.frameWidth()
        frei = self.width() - 2 * rahmen - self.verticalScrollBar().sizeHint().width()
        links = max(0, (frei - S.SEITE_W) // 2)
        rechts = max(0, frei - S.SEITE_W - links)
        if (links, rechts) != self._raender:
            self._raender = (links, rechts)
            self.setViewportMargins(links, S.OBEN, rechts, 0)
        self._lineal_setzen()

    def _lineal_setzen(self) -> None:
        rahmen = self.frameWidth()
        links = max(0, self._raender[0])
        self.lineal.setGeometry(rahmen + links, rahmen, max(0, self.viewport().width()), S.LINEAL_H)
        self.lineal.versatz = self.horizontalScrollBar().value()
        self.lineal.update()

    def resizeEvent(self, e):
        self._raender_setzen()
        super().resizeEvent(e)
        self.seite_pruefen()
        self._lineal_setzen()

    def keyPressEvent(self, e):
        if self.live.vorher(e):
            return
        super().keyPressEvent(e)
        self.live.nachher(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and MD.checkbox_klick(self, e.position().toPoint()):
            return
        super().mousePressEvent(e)

    def contextMenuEvent(self, e):
        """Rechtsklick: bei einem rot unterstrichenen Wort zuerst die Vorschläge der Rechtschreibprüfung."""
        menue = self.createStandardContextMenu(e.pos())
        pruefung = getattr(self, "rechtschreibung", None)
        c = self.cursorForPosition(e.pos())
        block = c.block()
        stelle = c.position() - block.position()
        treffer = next(((a, l) for a, l in pruefung.fehler(block.text()) if a <= stelle <= a + l), None) \
            if pruefung is not None and pruefung.an else None
        if treffer:
            anfang, laenge = treffer
            utf16 = block.text().encode("utf-16-le")        # Stellen der Prüfung zählen UTF-16 (Emoji = 2)
            wort = utf16[2 * anfang:2 * (anfang + laenge)].decode("utf-16-le", "replace")
            erste = menue.actions()[0] if menue.actions() else None
            vorschlaege = pruefung.pruefer().vorschlaege(wort)

            def ersetzen(neu: str) -> None:
                k = QTextCursor(block)
                k.setPosition(block.position() + anfang)
                k.setPosition(block.position() + anfang + laenge, QTextCursor.MoveMode.KeepAnchor)
                k.insertText(neu)

            for v in vorschlaege or []:
                a = menue.addAction(v, lambda v=v: ersetzen(v))
                menue.insertAction(erste, a)
            if not vorschlaege:
                leer = menue.addAction("(keine Vorschläge)")
                leer.setEnabled(False)
                menue.insertAction(erste, leer)
            for text, fn in (("Ignorieren", pruefung.pruefer().ignorieren), ("Zum Wörterbuch hinzufügen",
                                                                              pruefung.pruefer().lernen)):
                a = menue.addAction(text, lambda fn=fn: (fn(wort), pruefung.vergessen()))
                menue.insertAction(erste, a)
            if erste is not None:
                menue.insertSeparator(erste)
        menue.exec(e.globalPos())

    def paintEvent(self, e):
        self.seite_pruefen()
        grund = QPainter(self.viewport())                     # Papier zuerst, darauf der Text
        grund.fillRect(e.rect(), self.papier)
        grund.end()
        super().paintEvent(e)
        p = QPainter(self.viewport())
        MD.malen(self, p)
        S.blatt_malen(self, p, self.seiten)
        p.end()

    def loadResource(self, typ, name):
        url = name if isinstance(name, QUrl) else QUrl(str(name))
        if url.scheme() == BILD_SCHEMA:
            return super().loadResource(typ, url)
        if url.isRelative() and self.document().baseUrl().isLocalFile():
            url = self.document().baseUrl().resolved(url)
        if typ == QTextDocument.ResourceType.ImageResource and lokal_erlaubt(url):
            bild = QImage(url.toLocalFile())
            return bild if not bild.isNull() else None
        return None

    def insertFromMimeData(self, quelle):
        if quelle.hasImage():                             # Bild aus der Zwischenablage als Ressource
            bild = QImage(quelle.imageData())
            if not bild.isNull():
                bild_einfuegen(self, bild)
                return
        if quelle.hasHtml():                              # fremdes HTML: ohne externe Bilder und Skripte
            self.textCursor().insertHtml(quelle.html())
            return
        super().insertFromMimeData(quelle)


def bild_einfuegen(feld: QTextEdit, bild: QImage) -> None:
    name = f"{BILD_SCHEMA}:{uuid.uuid4().hex}"
    feld.document().addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), bild)
    fmt = QTextImageFormat()
    fmt.setName(name)
    breite = min(bild.width(), MAX_BILD_PX)
    if bild.width() > 0:
        fmt.setWidth(breite)
        fmt.setHeight(bild.height() * breite / bild.width())
    feld.textCursor().insertImage(fmt)


# ---------------------------------------------------------------------------
# QTextDocument <-> Textmodell
# ---------------------------------------------------------------------------

_PUNKT = {QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListCircle, QTextListFormat.Style.ListSquare}


def ausrichtung(al) -> str:
    if al & Qt.AlignmentFlag.AlignHCenter:
        return "mitte"
    if al & Qt.AlignmentFlag.AlignRight:
        return "rechts"
    if al & Qt.AlignmentFlag.AlignJustify:
        return "block"
    return ""


def _bild_bytes(doc: QTextDocument, name: str) -> bytes | None:
    res = doc.resource(QTextDocument.ResourceType.ImageResource, QUrl(name))
    bild = res if isinstance(res, QImage) else QImage()
    if bild.isNull() and isinstance(res, (bytes, QByteArray)):
        bild = QImage.fromData(bytes(res))
    if bild.isNull():
        url = QUrl(name)
        if url.isRelative() and doc.baseUrl().isLocalFile():
            url = doc.baseUrl().resolved(url)
        if lokal_erlaubt(url):
            bild = QImage(url.toLocalFile())
    if bild.isNull():
        return None
    puffer = QBuffer()
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(puffer, "PNG")
    return bytes(puffer.data())


def _absatz(block, doc: QTextDocument) -> tuple[Absatz, list[Bild]]:
    bf = block.blockFormat()
    a = Absatz(stufe=max(0, min(6, bf.headingLevel())))
    a.ausrichtung = ausrichtung(bf.alignment())
    liste = block.textList()
    if liste is not None:
        lf = liste.format()
        a.liste = "punkt" if lf.style() in _PUNKT else "zahl"
        a.ebene = max(0, min(8, lf.indent() - 1))
        if bf.marker() != QTextBlockFormat.MarkerType.NoMarker:
            a.aufgabe = "erledigt" if bf.marker() == QTextBlockFormat.MarkerType.Checked else "offen"
            a.liste = "punkt"
    a.zitat = MD.ist_zitat(bf)
    bilder = []
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        if frag.isValid():
            cf = frag.charFormat()
            if cf.isImageFormat():
                img = cf.toImageFormat()
                daten = _bild_bytes(doc, img.name())
                if daten and (art := bild_endung(daten)):
                    bilder.append(Bild(daten, art, img.width() * 0.75, img.height() * 0.75))
            else:
                text = frag.text().replace("\u2028", "\n").replace("\ufffc", "")
                code = MD.ist_code(cf)
                a.laeufe.append(Lauf(text, fett=cf.fontWeight() >= QFont.Weight.DemiBold, kursiv=cf.fontItalic(),
                                     unter=cf.fontUnderline() and not cf.isAnchor(), durch=cf.fontStrikeOut(),
                                     link=cf.anchorHref() if cf.isAnchor() else "",
                                     farbe="" if cf.isAnchor() else pinsel_farbe(cf, QTextFormat.Property.ForegroundBrush),
                                     marker="" if code and pinsel_farbe(
                                         cf, QTextFormat.Property.BackgroundBrush) == MD.CODE_HG.name()
                                     else pinsel_farbe(cf, QTextFormat.Property.BackgroundBrush),
                                     code=code, schrift="" if code else schrift_von(cf),
                                     groesse=0.0 if a.stufe else groesse_von(cf), lage=lage_von(cf)))
        it += 1
    if bf.hasProperty(BESCHRIFTUNG) or (not a.stufe and ist_beschriftung(block.text())):
        a.vorlage = "beschriftung"
    return a.zusammenfassen(), bilder


def schrift_von(cf: QTextCharFormat) -> str:
    """Eigens gesetzte Schriftart eines Zeichenformats (sonst "")."""
    if not cf.hasProperty(QTextFormat.Property.FontFamilies):
        return ""
    familien = cf.fontFamilies() or []
    return schrift_sauber(familien[0]) if familien else ""


def groesse_von(cf: QTextCharFormat) -> float:
    if not cf.hasProperty(QTextFormat.Property.FontPointSize):
        return 0.0
    g = groesse_sauber(cf.fontPointSize())
    return 0.0 if abs(g - STANDARD_PT) < 0.05 else g


def lage_von(cf: QTextCharFormat) -> str:
    va = cf.verticalAlignment()
    return {QTextCharFormat.VerticalAlignment.AlignSuperScript: "hoch",
            QTextCharFormat.VerticalAlignment.AlignSubScript: "tief"}.get(va, "")


def _rahmen(rahmen, doc: QTextDocument, ziel: list) -> None:
    it = rahmen.begin()
    while not it.atEnd():
        f = it.currentFrame()
        if f is not None:
            if isinstance(f, QTextTable):
                t = Tabelle()
                for r in range(f.rows()):
                    zeile = []
                    for c in range(f.columns()):
                        zelle = f.cellAt(r, c)
                        absaetze = []
                        b = zelle.firstCursorPosition().block()
                        ende = zelle.lastCursorPosition().block()
                        while b.isValid():
                            absatz, bilder = _absatz(b, doc)
                            if absatz.laeufe or not bilder:
                                absaetze.append(absatz)
                            absaetze.extend(bilder)
                            if b == ende:
                                break
                            b = b.next()
                        zeile.append(absaetze)
                    t.zeilen.append(zeile)
                ziel.append(t)
            else:
                _rahmen(f, doc, ziel)
        else:
            block = it.currentBlock()
            if block.isValid() and MD.ist_linie(block.blockFormat()) and not block.text().strip():
                ziel.append(Linie())
            elif block.isValid():
                absatz, bilder = _absatz(block, doc)
                if absatz.laeufe or not bilder:
                    ziel.append(absatz)
                ziel.extend(bilder)
        it += 1


def pinsel_farbe(fmt, eigenschaft) -> str:
    """Farbe eines gesetzten Pinsels (Text- oder Hintergrundfarbe) als "#rrggbb", sonst ""."""
    if not fmt.hasProperty(eigenschaft):
        return ""
    pinsel = fmt.brushProperty(eigenschaft)
    return pinsel.color().name() if pinsel.style() != Qt.BrushStyle.NoBrush else ""


def papier_von(doc: QTextDocument) -> str:
    return pinsel_farbe(doc.rootFrame().frameFormat(), QTextFormat.Property.BackgroundBrush)


def papier_setzen(doc: QTextDocument, farbe: str) -> None:
    rahmen = doc.rootFrame()
    ff = rahmen.frameFormat()
    if farbe:
        ff.setBackground(QColor(farbe))
    else:
        ff.clearBackground()
    rahmen.setFrameFormat(ff)


def hat_farben(doc: QTextDocument) -> bool:
    """Papier-, Text- oder Markerfarbe irgendwo im Dokument?"""
    if papier_von(doc):
        return True
    b = doc.begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            cf = it.fragment().charFormat()
            if not MD.ist_code(cf) and (pinsel_farbe(cf, QTextFormat.Property.BackgroundBrush) or (
                    not cf.isAnchor() and pinsel_farbe(cf, QTextFormat.Property.ForegroundBrush))):
                return True
            it += 1
        b = b.next()
    return False


def nicht_im_text(doc: QTextDocument) -> list[str]:
    """Formate des Dokuments, die Markdown und reiner Text nicht tragen (für Hinweise vor bzw. nach dem Verlust)."""
    raus = ["Farben"] if hat_farben(doc) else []
    da = set()
    b = doc.begin()
    while b.isValid():
        if ausrichtung(b.blockFormat().alignment()) and QTextCursor(b).currentTable() is None:
            da.add("Ausrichtung")
        it = b.begin()
        while not it.atEnd():
            cf = it.fragment().charFormat()
            if not cf.isImageFormat() and not MD.ist_code(cf):
                if schrift_von(cf) or (groesse_von(cf) and not b.blockFormat().headingLevel()):
                    da.add("Schriftarten und -größen")
                if lage_von(cf):
                    da.add("Hoch-/Tiefstellung")
            it += 1
        b = b.next()
    return raus + sorted(da)


def markdown_setzen(doc: QTextDocument, text: str) -> None:
    """Quelltext ins vorhandene Dokument; Papierfarbe und eingebettete Bilder bleiben (der Import leert beides)."""
    papier = papier_von(doc)
    bilder = {n: MD.bild_von(doc, n) for n in MD.bilder_namen(doc)}
    doc.setMarkdown(text)
    for name, bild in bilder.items():
        if bild is not None:
            doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), bild)
    papier_setzen(doc, papier)


def kopf_fuss(doc: QTextDocument) -> tuple[str, str, bool]:
    """(Kopfzeile, Fußzeile, Seitenzahl) – hängen am Dokument selbst."""
    return (str(doc.property("nemi_kopf") or ""), str(doc.property("nemi_fuss") or ""),
            bool(doc.property("nemi_seitenzahl")))


def kopf_fuss_setzen(doc: QTextDocument, kopf: str, fuss: str, seitenzahl: bool) -> None:
    doc.setProperty("nemi_kopf", kopf_sauber(kopf))
    doc.setProperty("nemi_fuss", kopf_sauber(fuss))
    doc.setProperty("nemi_seitenzahl", bool(seitenzahl))


def qt_zu_modell(doc: QTextDocument) -> Dokument:
    kopf, fuss, seitenzahl = kopf_fuss(doc)
    dok = Dokument(papier=papier_von(doc), kopf=kopf, fuss=fuss, seitenzahl=seitenzahl)
    _rahmen(doc.rootFrame(), doc, dok.bloecke)
    while dok.bloecke and isinstance(dok.bloecke[-1], Absatz) and not dok.bloecke[-1].text and \
            not dok.bloecke[-1].liste:
        dok.bloecke.pop()                                 # leere Absätze am Ende
    return dok


def beschriftungen_markieren(doc: QTextDocument) -> None:
    """Absätze wie „Abbildung 2: …“ als Beschriftung kennzeichnen (nach dem Laden eines Dokuments)."""
    b = doc.begin()
    while b.isValid():
        if ist_beschriftung(b.text()) and b.blockFormat().headingLevel() == 0:
            c = QTextCursor(b)
            bf = b.blockFormat()
            bf.setProperty(BESCHRIFTUNG, True)
            c.setBlockFormat(bf)
        b = b.next()


def modell_laden(doc: QTextDocument, dok: Dokument) -> None:
    text, bilder = nach_html(dok)
    for name, b in bilder.items():
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), QImage.fromData(b.daten))
    doc.setHtml(text)
    papier_setzen(doc, dok.papier)
    kopf_fuss_setzen(doc, dok.kopf, dok.fuss, dok.seitenzahl)


def pdf_schreiben(doc: QTextDocument, pfad: str) -> None:
    """Dokument als PDF: A4 mit 2 cm Rand, Seitenumbrüche genau wie die Blätter am Bildschirm."""
    import atomar
    puffer = QBuffer()
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    w = QPdfWriter(puffer)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
    w.setResolution(300)
    w.setTitle(Path(pfad).stem)
    w.setCreator("Nemi Office")
    kopie = doc.clone()
    kopie.setDefaultStyleSheet("")
    kopie.setDefaultFont(doc.defaultFont())
    kopie.setDocumentMargin(S.RAND)
    kopie.setPageSize(QSizeF(S.SEITE_W, S.SEITE_H))       # in Seiten gesetzt wie am Bildschirm
    kopf, fuss, seitenzahl = kopf_fuss(doc)
    if not (kopf or fuss or seitenzahl):
        kopie.print_(w)                                   # print_ skaliert die Seiten auf A4
    else:                                                 # Seite für Seite, Kopf- und Fußzeile in den Rand
        from PySide6.QtCore import QRectF
        p = QPainter(w)
        faktor = w.width() / S.SEITE_W
        n = S.seiten_zahl(kopie)
        for k in range(n):
            if k:
                w.newPage()
            p.save()
            p.scale(faktor, faktor)
            p.translate(0, -k * S.SEITE_H)
            kopie.drawContents(p, QRectF(0, k * S.SEITE_H, S.SEITE_W, S.SEITE_H))
            p.restore()
            p.save()
            p.scale(faktor, faktor)
            S.kopf_fuss_malen(p, 0.0, 0.0, kopf, fuss, seitenzahl, k + 1, n)
            p.restore()
        p.end()
    del w
    puffer.close()
    atomar.bytes_schreiben(pfad, bytes(puffer.data()))


# ---------------------------------------------------------------------------
# Rechtschreibung, Gliederung, Eigenschaften, Dialoge
# ---------------------------------------------------------------------------

def _feld_stil() -> str:
    return (f"QComboBox, QLineEdit, QFontComboBox {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; "
            f"border: 1px solid {FARBE['rand']}; border-radius: 7px; padding: 3px 8px; }}"
            f"QComboBox QAbstractItemView {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; }}")


class Rechtschreibung(QSyntaxHighlighter):
    """Rote Wellenlinie unter Wörtern, die die Rechtschreibprüfung von Windows nicht kennt. Aus, bis der Nutzer sie
    einschaltet; ohne Prüfung (anderes System, keine Sprache) bleibt sie aus."""

    def __init__(self, doc: QTextDocument):
        super().__init__(doc)
        self.an = False
        self._pruefer = None
        self._merker: dict[str, list[tuple[int, int]]] = {}

    def pruefer(self):
        if self._pruefer is None:
            from buero.rechtschreibung import Pruefer
            self._pruefer = Pruefer("de-DE")
        return self._pruefer

    def einschalten(self, an: bool) -> bool:
        """True, wenn die Prüfung läuft (an und verfügbar)."""
        self.an = bool(an) and self.pruefer().verfuegbar()
        self._merker.clear()
        self.rehighlight()
        return self.an

    def fehler(self, text: str) -> list[tuple[int, int]]:
        if text not in self._merker:
            if len(self._merker) > 4000:
                self._merker.clear()
            self._merker[text] = self.pruefer().fehler(text) if text.strip() else []
        return self._merker[text]

    def highlightBlock(self, text):  # noqa: N802 – Qt-Name
        if not self.an:
            return
        fmt = QTextCharFormat()
        fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
        fmt.setUnderlineColor(QColor("#e11d48"))
        for anfang, laenge in self.fehler(text):
            self.setFormat(anfang, laenge, fmt)

    def vergessen(self) -> None:
        """Nach „Ignorieren“/„Hinzufügen“: neu prüfen."""
        self._merker.clear()
        self.rehighlight()


class Gliederung(QFrame):
    """Links: die Überschriften des Dokuments – ein Klick springt hin."""

    def __init__(self, seite: "SchreibSeite"):
        super().__init__()
        from PySide6.QtWidgets import QLabel, QListWidget
        self.seite = seite
        self.setObjectName("gliederung")
        self.setFixedWidth(210)
        self.setStyleSheet(f"QFrame#gliederung {{ background: {FARBE['leiste']}; border-right: 1px solid "
                           f"{FARBE['rand']}; }} QListWidget {{ background: transparent; border: none; "
                           f"color: {FARBE['text']}; }} QListWidget::item {{ padding: 3px 4px; border-radius: 5px; }}"
                           f"QListWidget::item:hover {{ background: {FARBE['flaeche_hell']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 8, 8)
        titel = QLabel("Gliederung")
        titel.setFont(schrift(10, True))
        titel.setStyleSheet(f"color: {FARBE['text']};")
        v.addWidget(titel)
        self.liste = QListWidget()
        self.liste.setFont(schrift(9.5))
        self.liste.itemClicked.connect(self._springen)
        v.addWidget(self.liste, 1)
        self.leer = QLabel("Überschriften erscheinen hier – Formatvorlage „Überschrift 1“ oder # am Zeilenanfang.")
        self.leer.setWordWrap(True)
        self.leer.setFont(schrift(8.5))
        self.leer.setStyleSheet(f"color: {FARBE['blass']};")
        v.addWidget(self.leer)

    def fuellen(self) -> None:
        from PySide6.QtWidgets import QListWidgetItem
        self.liste.clear()
        b = self.seite.feld.document().begin()
        while b.isValid():
            stufe = b.blockFormat().headingLevel()
            if stufe and b.text().strip() and not b.blockFormat().hasProperty(VERZEICHNIS):
                it = QListWidgetItem(("    " * (stufe - 1)) + b.text().strip()[:60])
                it.setData(Qt.ItemDataRole.UserRole, b.position())
                self.liste.addItem(it)
            b = b.next()
        self.leer.setVisible(self.liste.count() == 0)

    def _springen(self, it) -> None:
        c = self.seite.feld.textCursor()
        c.setPosition(int(it.data(Qt.ItemDataRole.UserRole)))
        self.seite.feld.setTextCursor(c)
        self.seite.feld.ensureCursorVisible()
        self.seite.feld.setFocus()


class Eigenschaften(QFrame):
    """Rechts: Formatvorlage und Schrift an der Schreibmarke, Kopf-/Fußzeile und Seitenzahl, Aussehen des Office."""

    def __init__(self, seite: "SchreibSeite"):
        super().__init__()
        from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit
        self.seite = seite
        self.setObjectName("eigenschaften")
        self.setFixedWidth(250)
        self.setStyleSheet(f"QFrame#eigenschaften {{ background: {FARBE['leiste']}; border-left: 1px solid "
                           f"{FARBE['rand']}; }} QLabel {{ color: {FARBE['text']}; }} QCheckBox {{ color: "
                           f"{FARBE['text']}; }} QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid "
                           f"{FARBE['dim']}; border-radius: 4px; background: {FARBE['flaeche']}; }} "
                           f"QCheckBox::indicator:checked {{ background: {FARBE['lila']}; border-color: "
                           f"{FARBE['lila']}; }}" + _feld_stil())
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(6)

        def titel(text: str) -> None:
            t = QLabel(text)
            t.setFont(schrift(10, True))
            v.addWidget(t)

        def klein(text: str) -> QLabel:
            t = QLabel(text)
            t.setFont(schrift(8.5))
            t.setStyleSheet(f"color: {FARBE['blass']};")
            v.addWidget(t)
            return t

        titel("Eigenschaften")
        klein("Formatvorlage")
        self.vorlage = QLabel("Text")
        v.addWidget(self.vorlage)
        klein("Schrift")
        self.schrift = QLabel("")
        v.addWidget(self.schrift)
        v.addSpacing(8)
        titel("Seite")
        klein("Kopfzeile")
        self.kopf = QLineEdit()
        self.kopf.setPlaceholderText("z. B. Wochenplan")
        v.addWidget(self.kopf)
        klein("Fußzeile")
        self.fuss = QLineEdit()
        self.fuss.setPlaceholderText("z. B. Entwurf")
        v.addWidget(self.fuss)
        self.zahl = QCheckBox("Seitenzahl unten")
        self.zahl.setToolTip("„Seite x von y“ unten auf jedem Blatt")
        v.addWidget(self.zahl)
        for w in (self.kopf, self.fuss):
            w.editingFinished.connect(self._uebernehmen)
        self.zahl.toggled.connect(lambda _an: self._uebernehmen())
        v.addSpacing(8)
        titel("Farbschema")
        farben = QWidget()
        reihe = FlussLayout(farben, 5)
        reihe.setContentsMargins(0, 0, 0, 0)
        import office_aussehen as OA
        for name, schema in OA.SCHEMAS.items():
            k = Werkzeugknopf(schema["titel"], f"Farbschema „{schema['titel']}“ für das ganze Office")
            k.setFont(schrift(8.5))
            k.setStyleSheet(f"QToolButton {{ color: {FARBE['text']}; background: {FARBE['flaeche_hell']}; "
                            f"border: 1px solid {FARBE['rand']}; border-radius: 9px; padding: 3px 8px; }}"
                            f"QToolButton:hover {{ border: 1px solid {FARBE['lila']}; }}")
            k.clicked.connect(lambda _=False, n=name: self.seite._aussehen(schema=n))
            reihe.addWidget(k)
        v.addWidget(farben)
        v.addStretch(1)

    def zeigen(self) -> None:
        """Werte des Dokuments in die Felder (ohne Rückmeldung an das Dokument)."""
        kopf, fuss, zahl = kopf_fuss(self.seite.feld.document())
        for w, wert in ((self.kopf, kopf), (self.fuss, fuss)):
            w.blockSignals(True)
            w.setText(wert)
            w.blockSignals(False)
        self.zahl.blockSignals(True)
        self.zahl.setChecked(zahl)
        self.zahl.blockSignals(False)

    def festschreiben(self) -> None:
        """Gerade Getipptes übernehmen – Strg+S und Schließen nehmen dem Feld den Fokus nicht."""
        if self.kopf.isModified() or self.fuss.isModified():
            self.kopf.setModified(False)
            self.fuss.setModified(False)
            self._uebernehmen()

    def _uebernehmen(self) -> None:
        doc = self.seite.feld.document()
        neu = (kopf_sauber(self.kopf.text()), kopf_sauber(self.fuss.text()), self.zahl.isChecked())
        if neu != kopf_fuss(doc):
            kopf_fuss_setzen(doc, *neu)
            doc.setModified(True)
            self.seite.feld.viewport().update()
            self.seite._titel()


class SuchenErsetzen(QWidget):
    """Kleines Fenster: Suchen (weiter, zurück), Ersetzen, Alle ersetzen – Groß/klein und ganze Wörter."""

    def __init__(self, seite: "SchreibSeite"):
        super().__init__(seite, Qt.WindowType.Tool)
        from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QPushButton
        self.seite = seite
        self.setWindowTitle("Suchen und Ersetzen")
        self.setStyleSheet(f"QWidget {{ background: {FARBE['grund']}; color: {FARBE['text']}; }}" + _feld_stil()
                           + f"QPushButton {{ background: {FARBE['flaeche_hell']}; border: 1px solid {FARBE['rand']};"
                             f" border-radius: 7px; padding: 5px 12px; }}")
        v = QVBoxLayout(self)
        self.suche, self.ersatz = QLineEdit(), QLineEdit()
        self.suche.setPlaceholderText("Suchen …")
        self.ersatz.setPlaceholderText("Ersetzen durch …")
        v.addWidget(self.suche)
        v.addWidget(self.ersatz)
        optionen = QHBoxLayout()
        self.gross, self.wort = QCheckBox("Groß/klein beachten"), QCheckBox("Ganzes Wort")
        optionen.addWidget(self.gross)
        optionen.addWidget(self.wort)
        v.addLayout(optionen)
        knoepfe = QHBoxLayout()
        for text, fn in (("◀ Zurück", lambda: self.finden(rueckwaerts=True)), ("Weiter ▶", self.finden),
                         ("Ersetzen", self.ersetzen), ("Alle ersetzen", self.alle_ersetzen)):
            k = QPushButton(text)
            k.clicked.connect(fn)
            knoepfe.addWidget(k)
        v.addLayout(knoepfe)
        self.meldung = QLabel("")
        self.meldung.setStyleSheet(f"color: {FARBE['dim']};")
        v.addWidget(self.meldung)
        self.suche.returnPressed.connect(self.finden)

    def _flags(self, rueckwaerts: bool = False):
        f = QTextDocument.FindFlag(0)
        if self.gross.isChecked():
            f |= QTextDocument.FindFlag.FindCaseSensitively
        if self.wort.isChecked():
            f |= QTextDocument.FindFlag.FindWholeWords
        if rueckwaerts:
            f |= QTextDocument.FindFlag.FindBackward
        return f

    def finden(self, rueckwaerts: bool = False) -> bool:
        text = self.suche.text()
        if not text:
            return False
        feld = self.seite.feld
        doc = feld.document()
        c = doc.find(text, feld.textCursor(), self._flags(rueckwaerts))
        if c.isNull():                                    # am Ende: von vorn (bzw. von hinten)
            start = QTextCursor(doc)
            start.movePosition(QTextCursor.MoveOperation.End if rueckwaerts else QTextCursor.MoveOperation.Start)
            c = doc.find(text, start, self._flags(rueckwaerts))
        if c.isNull():
            self.meldung.setText("Nicht gefunden.")
            return False
        feld.setTextCursor(c)
        feld.ensureCursorVisible()
        self.meldung.setText("")
        return True

    def ersetzen(self) -> None:
        c = self.seite.feld.textCursor()
        gleich = (c.selectedText() == self.suche.text()) if self.gross.isChecked() else \
            (c.selectedText().lower() == self.suche.text().lower())
        if c.hasSelection() and gleich:
            c.insertText(self.ersatz.text())
        self.finden()

    def alle_ersetzen(self) -> int:
        """Alle Stellen in einem Schritt (ein Rückgängig holt alles zurück)."""
        text = self.suche.text()
        if not text:
            return 0
        doc = self.seite.feld.document()
        c = QTextCursor(doc)
        c.beginEditBlock()
        n = 0
        treffer = doc.find(text, 0, self._flags())
        while not treffer.isNull() and n < 100000:
            treffer.insertText(self.ersatz.text())
            n += 1
            treffer = doc.find(text, treffer, self._flags())
        c.endEditBlock()
        self.meldung.setText(f"{n} ersetzt." if n else "Nicht gefunden.")
        return n


# ---------------------------------------------------------------------------
# Die Seite der App
# ---------------------------------------------------------------------------

class SchreibSeite(QWidget):
    titel_geaendert = Signal(str)
    gespeichert = Signal(str)            # Pfad
    bild_wunsch = Signal(str)            # „Bild malen“: Beschreibung an die OfficeAI
    vorlesen_wunsch = Signal(str)        # 🔊 Text an die Sitzung (eigene Stimme), "" = anhalten

    app = "schreiben"

    def __init__(self, ordner: str, parent=None):
        super().__init__(parent)
        self.ordner = ordner
        self.pfad: str | None = None
        self.vereinfacht: str | None = None      # was beim Überschreiben einer fremden Datei verloren ginge
        self.quelle_an = False
        self._quelle_basis = ""

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.band = Band()
        v.addWidget(self.band)
        self.leiste = self.band.leiste("Start")

        self.stapel = QStackedWidget()
        v.addWidget(self.stapel, 1)

        # Gliederung links, Seite mittig auf dem Grund, Eigenschaften rechts
        grund = QWidget()
        grund.setObjectName("seitengrund")
        grund.setStyleSheet(f"QWidget#seitengrund {{ background: {FARBE['grund']}; }}")
        h = QHBoxLayout(grund)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.gliederung = Gliederung(self)
        h.addWidget(self.gliederung)
        self.feld = Seite()
        self.feld.setObjectName("blatt")
        self.feld.setMinimumWidth(320)
        self.feld.setAcceptRichText(True)
        self.feld.setTabChangesFocus(False)
        self._papier_anzeigen()
        self.feld.document().setDocumentMargin(S.RAND)
        self.feld.document().setDefaultFont(schrift(11.5))
        self.feld.document().setDefaultStyleSheet("h1 { font-size: 22pt; } h2 { font-size: 17pt; } h3 { font-size: 14pt; }"
                                                  "a { color: #5b3fd6; } table { border-collapse: collapse; }")
        h.addWidget(self.feld, 1)
        self.eigenschaften = Eigenschaften(self)
        h.addWidget(self.eigenschaften)
        self.stapel.addWidget(grund)
        self.rechtschreibung = Rechtschreibung(self.feld.document())
        self.feld.rechtschreibung = self.rechtschreibung
        self._lesemodus = False
        self.feld.installEventFilter(self)

        self.quelle = QPlainTextEdit()
        self.quelle.setObjectName("quelle")
        f = QFont("Cascadia Mono")
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSizeF(10.5)
        self.quelle.setFont(f)
        self.quelle.setStyleSheet(f"QPlainTextEdit#quelle {{ background: {FARBE['flaeche']}; color: {FARBE['text']};"
                                  f" border: none; padding: 18px; }}")
        self.stapel.addWidget(self.quelle)

        self.status = melden(self)
        v.addWidget(self.status)
        self._knoepfe()
        self.feld.document().contentsChanged.connect(self._geaendert)
        self._huebsch_von: int | None = None
        self._huebsch_bis = 0
        self.feld.document().contentsChange.connect(self._huebsch_merken)
        self.feld.cursorPositionChanged.connect(self._format_zeigen)
        self.feld.cursorPositionChanged.connect(self._seite_zeigen)
        self.feld.document().documentLayout().documentSizeChanged.connect(lambda _g: self._seite_zeigen())
        self.quelle.textChanged.connect(self._geaendert)
        self._gliederung_uhr = QTimer(self)
        self._gliederung_uhr.setSingleShot(True)
        self._gliederung_uhr.timeout.connect(self.gliederung.fuellen)
        self.feld.document().contentsChanged.connect(lambda: self._gliederung_uhr.start(400))
        self.feld.document().setModified(False)
        self._zaehlen()
        self.gliederung.fuellen()
        self.eigenschaften.zeigen()

    # -- Leiste ----------------------------------------------------------------------------
    def _knoepfe(self) -> None:
        """Band mit Reitern: Start · Einfügen · Layout · Verweise · Prüfen · Ansicht – jeder Knopf mit Wort."""
        from PySide6.QtWidgets import QComboBox, QFontComboBox
        L = self.leiste                                        # Start
        L.knopf("💾", "Speichern (Strg+S)", self.speichern, wort="Speichern")
        L.knopf("📥", "Speichern unter … (Strg+Umschalt+S)", lambda: self.speichern(unter=True), wort="Unter")
        L.knopf("📄", "Als PDF speichern", self.als_pdf, wort="PDF")
        L.trenner()
        L.knopf("↶", "Rückgängig (Strg+Z)", self.feld.undo, wort="Zurück")
        L.knopf("↷", "Wiederholen (Strg+Y)", self.feld.redo, wort="Wieder")
        L.trenner()
        self.k_schrift = QFontComboBox()
        self.k_schrift.setToolTip("Schriftart der Markierung (sonst ab der Schreibmarke)")
        self.k_schrift.setFixedWidth(160)
        self.k_schrift.setEditable(False)
        self.k_schrift.setStyleSheet(_feld_stil())
        self.k_schrift.textActivated.connect(self.schriftart)
        L.dazu(self.k_schrift)
        self.k_groesse = QComboBox()
        self.k_groesse.setToolTip("Schriftgröße in Punkt")
        self.k_groesse.setEditable(True)
        self.k_groesse.addItems([f"{g:g}".replace(".", ",") for g in GROESSEN])
        self.k_groesse.setFixedWidth(78)
        self.k_groesse.setStyleSheet(_feld_stil())
        self.k_groesse.textActivated.connect(self.schriftgroesse)
        L.dazu(self.k_groesse)
        self.k_fett = L.knopf("B", "Fett (Strg+B)", self.fett, umschalt=True, fett=True)
        self.k_kursiv = L.knopf("I", "Kursiv (Strg+I)", self.kursiv, umschalt=True, kursiv=True)
        self.k_unter = L.knopf("U", "Unterstrichen (Strg+U)", self.unter, umschalt=True, unter=True)
        self.k_durch = L.knopf("S", "Durchgestrichen", self.durch, umschalt=True, durch=True)
        self.k_hoch = L.knopf("x²", "Hochgestellt", lambda an: self.hochtief("hoch" if an else ""), umschalt=True)
        self.k_tief = L.knopf("x₂", "Tiefgestellt", lambda an: self.hochtief("tief" if an else ""), umschalt=True)
        L.farbknopf("A", "Textfarbe", self.textfarbe, "Textfarbe", "Standardfarbe", wort="Farbe")
        L.farbknopf("🖍", "Textmarker (Hintergrund des Textes)", self.marker, "Textmarker", "Kein Marker",
                    wort="Marker")
        L.trenner()
        L.knopf("•≡", "Aufzählung", lambda: self.liste(QTextListFormat.Style.ListDisc), wort="Liste")
        L.knopf("1≡", "Nummerierung", lambda: self.liste(QTextListFormat.Style.ListDecimal), wort="Nummern")
        L.knopf("⇤", "Einrückung verringern", lambda: self.einruecken(-1), wort="Einzug −")
        L.knopf("⇥", "Einrücken", lambda: self.einruecken(1), wort="Einzug +")
        k_aus = Werkzeugknopf("≡", "Ausrichtung des Absatzes")
        from office_teile import mit_wort
        mit_wort(k_aus, "≡", "Ausrichten")
        menue_a = QMenu(k_aus)
        for text, ausr in (("⯇  Links", Qt.AlignmentFlag.AlignLeft), ("≡  Zentriert", Qt.AlignmentFlag.AlignHCenter),
                           ("⯈  Rechts", Qt.AlignmentFlag.AlignRight), ("☰  Blocksatz", Qt.AlignmentFlag.AlignJustify)):
            menue_a.addAction(text, lambda a=ausr: self.feld.setAlignment(a))
        k_aus.setMenu(menue_a)
        k_aus.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        L.dazu(k_aus)
        L.trenner()
        self.vorlagen: dict[str, Werkzeugknopf] = {}
        for name, zeichen, wort in (("Text", "Aa", "Text"), ("Überschrift 1", "H1", "Titel 1"),
                                    ("Überschrift 2", "H2", "Titel 2"), ("Überschrift 3", "H3", "Titel 3"),
                                    ("Zitat", "❝", "Zitat"), ("Beschriftung", "🏷", "Beschrift.")):
            self.vorlagen[name] = L.knopf(zeichen, f"Formatvorlage „{name}“ für den Absatz",
                                          lambda n=name: self.vorlage(n), wort=wort)
        self.k_stil = self.vorlagen["Text"]
        suchen = Werkzeugknopf("🔍  Suchen && Ersetzen", "Suchen und Ersetzen (Strg+H, Suchen: Strg+F)")
        suchen.setFont(schrift(9.5))
        suchen.clicked.connect(self.suchen_ersetzen)
        self.band.rechts(suchen)

        E = self.band.leiste("Einfügen")
        k_tab = Werkzeugknopf("▦", "Tabelle einfügen")
        mit_wort(k_tab, "▦", "Tabelle")
        menue_t = QMenu(k_tab)
        for z, s in ((2, 2), (3, 3), (4, 3), (5, 4), (8, 4)):
            menue_t.addAction(f"{z} Zeilen × {s} Spalten", lambda z=z, s=s: self.tabelle(z, s))
        k_tab.setMenu(menue_t)
        k_tab.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        E.dazu(k_tab)
        E.knopf("🖼", "Bild einfügen", self.bild, wort="Bild")
        E.knopf("🎨", "Die OfficeAI malt ein Bild (Krea 2) und setzt es an der Schreibmarke ein", self.bild_malen,
                wort="Bild malen")
        E.trenner()
        E.knopf("☐", "Checkbox (auch: in einer Liste [ ] tippen) – zum Abhaken anklicken", self.aufgabe,
                wort="Checkbox")
        E.knopf("―", "Trennlinie einfügen (auch: --- und Enter)", self.linie, wort="Linie")
        E.knopf("`", "Code: Schreibmaschinenschrift an/aus (auch: `so` tippen)", self.code, wort="Code")
        E.trenner()
        E.knopf("🏷", "Beschriftung „Abbildung n: …“ unter das Bild – zählt von selbst", lambda: self.beschriftung(
            "Abbildung"), wort="Abbildung")
        E.knopf("🏷", "Beschriftung „Tabelle n: …“ – zählt von selbst", lambda: self.beschriftung("Tabelle"),
                wort="Tabellen-Text")
        E.knopf("¹", "Fußnote an der Schreibmarke (der Text steht am Ende des Dokuments)", self.fussnote,
                wort="Fußnote")
        E.knopf("📑", "Inhaltsverzeichnis aus den Überschriften (noch mal: aktualisieren)", self.inhaltsverzeichnis,
                wort="Inhalt")

        Y = self.band.leiste("Layout")
        Y.farbknopf("📄", "Papierfarbe der ganzen Seite (auch in .docx, .odt, .html und PDF)", self.papier,
                    "Papierfarbe", "Weißes Papier", wort="Papier")
        self.k_seiten = Y.knopf("📄", "A4-Blätter wie im Druck (aus: ein durchgehendes Blatt)",
                                self.seiten_umschalten, umschalt=True, wort="Seiten")
        self.k_seiten.setChecked(True)
        Y.knopf("▤", "Kopf- und Fußzeile, Seitenzahlen", self.kopf_fuss_dialog, wort="Kopf & Fuß")

        V = self.band.leiste("Verweise")
        V.knopf("📑", "Inhaltsverzeichnis einfügen oder aktualisieren", self.inhaltsverzeichnis, wort="Inhalt")
        V.knopf("¹", "Fußnote einfügen", self.fussnote, wort="Fußnote")
        V.knopf("🏷", "Beschriftung „Abbildung n: …“", lambda: self.beschriftung("Abbildung"), wort="Abbildung")
        V.knopf("🏷", "Beschriftung „Tabelle n: …“", lambda: self.beschriftung("Tabelle"), wort="Tabellen-Text")
        V.knopf("🔢", "Beschriftungen und Fußnoten neu durchzählen", self.neu_nummerieren, wort="Neu zählen")

        P = self.band.leiste("Prüfen")
        self.k_rechtschreibung = P.knopf("✓", "Rechtschreibung prüfen (rote Wellenlinie, Rechtsklick für Vorschläge)"
                                         " – mit der Prüfung von Windows", self.rechtschreibung_umschalten,
                                         umschalt=True, wort="Rechtschreibung")
        P.knopf("🔍", "Suchen und Ersetzen (Strg+H)", self.suchen_ersetzen, wort="Suchen")
        self.k_vorlesen = P.knopf("🔊", "Markierung oder ganzes Dokument mit der eigenen Stimme vorlesen",
                                  self.vorlesen, umschalt=True, wort="Vorlesen")

        A = self.band.leiste("Ansicht")
        self.k_lesen = A.knopf("📖", "Lesemodus: große Schrift, keine Leisten (Esc oder noch mal klicken beendet)",
                               self.lesemodus, umschalt=True, wort="Lesemodus")
        self.k_quelle = A.knopf("</>", "Zwischen Ansicht und Markdown-Quelltext umschalten",
                                self.quelle_umschalten, umschalt=True, wort="Markdown")
        self.k_gliederung = A.knopf("☰", "Gliederung links ein/aus", self.gliederung.setVisible, umschalt=True,
                                    wort="Gliederung")
        self.k_gliederung.setChecked(True)
        self.k_eigenschaften = A.knopf("⚙", "Eigenschaften rechts ein/aus", self.eigenschaften.setVisible,
                                       umschalt=True, wort="Eigenschaften")
        self.k_eigenschaften.setChecked(True)
        A.trenner()
        for modus in ("hell", "dunkel", "system"):
            zeichen, wort = {"hell": ("☀", "Hell"), "dunkel": ("🌙", "Dunkel"), "system": ("🖥", "System")}[modus]
            A.knopf(zeichen, f"Office in {wort}" + (" (folgt Windows)" if modus == "system" else ""),
                    lambda m=modus: self._aussehen(modus=m), wort=wort)

        for kurz, fn in (("Ctrl+S", self.speichern), ("Ctrl+B", self.fett_kurz), ("Ctrl+I", self.kursiv_kurz),
                         ("Ctrl+U", self.unter_kurz), ("Ctrl+Shift+S", lambda: self.speichern(unter=True)),
                         ("Ctrl+H", self.suchen_ersetzen), ("Ctrl+F", self.suchen_ersetzen)):
            QShortcut(QKeySequence(kurz), self, fn, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def _aussehen(self, **wahl) -> None:
        """Hell/Dunkel/System oder Farbschema – gilt für das ganze Office-Fenster."""
        fenster = self.window()
        if hasattr(fenster, "aussehen_setzen"):
            fenster.aussehen_setzen(**wahl)

    # -- Markdown-Bausteine ----------------------------------------------------------------
    def aufgabe(self):
        c = self.feld.textCursor()
        c.beginEditBlock()
        hat = c.blockFormat().marker() != QTextBlockFormat.MarkerType.NoMarker
        MD.aufgabe_setzen(c, QTextBlockFormat.MarkerType.NoMarker if hat else QTextBlockFormat.MarkerType.Unchecked)
        c.endEditBlock()
        self.feld.setFocus()

    def zitat(self):
        c = self.feld.textCursor()
        c.beginEditBlock()
        MD.zitat_setzen(c, not MD.ist_zitat(c.blockFormat()))
        c.endEditBlock()
        self.feld.viewport().update()
        self.feld.setFocus()

    def linie(self):
        c = self.feld.textCursor()
        MD.linie_einfuegen(c)
        self.feld.setTextCursor(c)
        self.feld.setFocus()

    def code(self):
        c = self.feld.textCursor()
        if not c.hasSelection():
            c.select(QTextCursor.SelectionType.WordUnderCursor)
        an = not MD.ist_code(c.charFormat())
        c.beginEditBlock()
        if an:
            c.mergeCharFormat(MD.code_format(True))
        else:
            fmt = c.charFormat()
            fmt.setFontFixedPitch(False)
            fmt.clearProperty(QTextFormat.Property.FontFamilies)
            fmt.clearBackground()
            c.setCharFormat(fmt)
        c.endEditBlock()
        self.feld.setFocus()

    def seiten_umschalten(self, an: bool):
        self.feld.seiten = bool(an)
        self.feld.seite_pruefen()
        self.feld.viewport().update()
        self._seite_zeigen()

    def bild_malen(self):
        text, ok = QInputDialog.getText(self, "Bild malen", "Was soll die OfficeAI malen? (z. B. „ein gemütliches "
                                                            "Café im Herbst“)")
        if ok and text.strip():
            self.bild_wunsch.emit(text.strip()[:500])

    # -- Schrift, Formatvorlagen ------------------------------------------------------------
    def schriftart(self, name: str) -> None:
        if (name := schrift_sauber(name)):
            fmt = QTextCharFormat()
            fmt.setFontFamilies([name])
            self._zeichen(fmt)
            self.feld.setFocus()

    def schriftgroesse(self, text: str) -> None:
        if (g := groesse_sauber(str(text).replace(",", "."))):
            fmt = QTextCharFormat()
            fmt.setFontPointSize(g)
            self._zeichen(fmt)
            self.feld.setFocus()

    def hochtief(self, lage: str) -> None:
        fmt = QTextCharFormat()
        fmt.setVerticalAlignment({"hoch": QTextCharFormat.VerticalAlignment.AlignSuperScript,
                                  "tief": QTextCharFormat.VerticalAlignment.AlignSubScript}.get(
            lage, QTextCharFormat.VerticalAlignment.AlignNormal))
        self._zeichen(fmt)
        self.feld.setFocus()

    def vorlage(self, name: str) -> None:
        """Formatvorlage für den Absatz an der Schreibmarke: Text, Überschrift 1–3, Zitat, Beschriftung."""
        c = self.feld.textCursor()
        c.beginEditBlock()
        bf = c.blockFormat()
        if bf.hasProperty(BESCHRIFTUNG) and name != "Beschriftung":
            bf.clearProperty(BESCHRIFTUNG)
            c.setBlockFormat(bf)
            c.select(QTextCursor.SelectionType.BlockUnderCursor)
            normal = QTextCharFormat()
            normal.setFontItalic(False)
            normal.setFontPointSize(STANDARD_PT)
            normal.setForeground(QColor("#1f1f24"))
            c.mergeCharFormat(normal)
            c = self.feld.textCursor()
        if MD.ist_zitat(c.blockFormat()) and name != "Zitat":
            MD.zitat_setzen(c, False)
        c.endEditBlock()
        if name.startswith("Überschrift"):
            self.ueberschrift(int(name[-1]))
        elif name == "Text":
            self.ueberschrift(0)
        elif name == "Zitat":
            self.ueberschrift(0)
            if not MD.ist_zitat(self.feld.textCursor().blockFormat()):
                self.zitat()
        elif name == "Beschriftung":
            self.ueberschrift(0)
            self._als_beschriftung(self.feld.textCursor())
        self.feld.viewport().update()
        self._format_zeigen()
        self.feld.setFocus()

    def _als_beschriftung(self, c: QTextCursor) -> None:
        c.beginEditBlock()
        bf = c.blockFormat()
        bf.setProperty(BESCHRIFTUNG, True)
        c.setBlockFormat(bf)
        fmt = QTextCharFormat()
        fmt.setFontItalic(True)
        fmt.setFontPointSize(9)
        fmt.setForeground(QColor(BESCHRIFTUNG_FARBE))
        c.select(QTextCursor.SelectionType.BlockUnderCursor)
        c.mergeCharFormat(fmt)
        c.endEditBlock()
        self.feld.mergeCurrentCharFormat(fmt)

    # -- Beschriftungen, Fußnoten, Inhaltsverzeichnis ------------------------------------------
    def beschriftung(self, art: str = "Abbildung") -> None:
        """Neue Zeile „Abbildung n: “ (bzw. Tabelle) unter dem Absatz an der Schreibmarke – n zählt von selbst."""
        art = art if art in BESCHRIFTUNG_ARTEN else "Abbildung"
        c = self.feld.textCursor()
        c.beginEditBlock()
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        c.insertBlock(QTextBlockFormat(), QTextCharFormat())
        c.insertText(f"{art} 1: ")
        self._als_beschriftung(c)
        c.endEditBlock()
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self.feld.setTextCursor(c)
        self.neu_nummerieren()
        self.feld.setFocus()

    def neu_nummerieren(self) -> int:
        """Beschriftungen je Art (Abbildung, Tabelle) und Fußnoten der Reihe nach durchzählen."""
        doc = self.feld.document()
        zaehler = {a: 0 for a in BESCHRIFTUNG_ARTEN}
        geaendert = 0
        k = QTextCursor(doc)
        k.beginEditBlock()
        b = doc.begin()
        while b.isValid():
            m = _NUMMER.match(b.text())
            if m and (b.blockFormat().hasProperty(BESCHRIFTUNG) or ist_beschriftung(b.text())):
                art = "Tabelle" if "Tabelle" in m.group(1) else "Abbildung"
                zaehler[art] += 1
                if int(m.group(2)) != zaehler[art]:
                    c = QTextCursor(b)
                    c.setPosition(b.position() + m.start(2))
                    c.setPosition(b.position() + m.end(2), QTextCursor.MoveMode.KeepAnchor)
                    c.insertText(str(zaehler[art]))
                    geaendert += 1
            b = b.next()
        k.endEditBlock()
        self._fussnoten_bauen()
        return geaendert

    def fussnote(self) -> None:
        """Hochgestellte Zahl an der Schreibmarke; der Text der Fußnote steht am Ende des Dokuments."""
        text, ok = QInputDialog.getText(self, "Fußnote", "Text der Fußnote:")
        if not ok or not text.strip():
            return
        c = self.feld.textCursor()
        c.clearSelection()
        fmt = QTextCharFormat(c.charFormat())
        fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignSuperScript)
        fmt.setProperty(FUSSNOTE, " ".join(text.split())[:1000])
        c.beginEditBlock()
        c.insertText("0", fmt)
        normal = QTextCharFormat(fmt)
        normal.clearProperty(FUSSNOTE)
        normal.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignNormal)
        c.setCharFormat(normal)
        c.endEditBlock()
        self.feld.setTextCursor(c)
        self.feld.setCurrentCharFormat(normal)
        self.neu_nummerieren()

    def _fussnoten(self) -> list[tuple[int, int, str]]:
        """(Position, Länge, Text) jeder Fußnotenmarke im Fließtext, der Reihe nach."""
        doc = self.feld.document()
        raus = []
        b = doc.begin()
        while b.isValid():
            if not b.blockFormat().hasProperty(FUSSNOTEN):
                it = b.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    if frag.isValid() and frag.charFormat().hasProperty(FUSSNOTE):
                        raus.append((frag.position(), frag.length(), str(frag.charFormat().property(FUSSNOTE))))
                    it += 1
            b = b.next()
        return raus

    def _fussnoten_bauen(self) -> None:
        """Marken 1, 2, 3 … setzen und den Bereich „Fußnoten“ am Ende neu schreiben (ein Rückgängig-Schritt)."""
        doc = self.feld.document()
        marken = self._fussnoten()
        alt = [b for b in self._bloecke() if b.blockFormat().hasProperty(FUSSNOTEN)]
        if not marken and not alt:
            return
        k = QTextCursor(doc)
        k.beginEditBlock()
        for nr, (pos, laenge, _text) in reversed(list(enumerate(marken, 1))):
            c = QTextCursor(doc)
            c.setPosition(pos)
            c.setPosition(pos + laenge, QTextCursor.MoveMode.KeepAnchor)
            if c.selectedText() != str(nr):
                fmt = c.charFormat()
                c.insertText(str(nr), fmt)
        if alt:                                            # nur die erzeugten Zeilen entfernen (samt Umbruch davor)
            bereiche = []
            for b in alt:
                if b.text() == "Fußnoten" or re.match(r"\d+  ", b.text()):
                    bereiche.append((max(0, b.position() - 1), b.position() + b.length() - 1))
                else:                                      # danach Getipptes erbt die Eigenschaft: bleibt als Text
                    c = QTextCursor(b)
                    bf = b.blockFormat()
                    bf.clearProperty(FUSSNOTEN)
                    c.setBlockFormat(bf)
            for von, bis in reversed(bereiche):
                c = QTextCursor(doc)
                c.setPosition(von)
                c.setPosition(bis, QTextCursor.MoveMode.KeepAnchor)
                c.removeSelectedText()
        if marken:
            c = QTextCursor(doc)
            c.movePosition(QTextCursor.MoveOperation.End)
            bf = QTextBlockFormat()
            bf.setProperty(FUSSNOTEN, True)
            bf.setTopMargin(18)
            klein = QTextCharFormat()
            klein.setFontPointSize(9)
            klein.setForeground(QColor("#4a4558"))
            titel = QTextCharFormat(klein)
            titel.setFontWeight(QFont.Weight.Bold)
            c.insertBlock(bf, titel)
            c.insertText("Fußnoten")
            bf.setTopMargin(2)
            for nr, (_p, _l, text) in enumerate(self._fussnoten(), 1):
                c.insertBlock(bf, klein)
                c.insertText(f"{nr}  {text}")
        k.endEditBlock()

    def _bloecke(self):
        b = self.feld.document().begin()
        while b.isValid():
            yield b
            b = b.next()

    def inhaltsverzeichnis(self) -> None:
        """Inhaltsverzeichnis aus den Überschriften mit Seitenzahlen – ein vorhandenes wird erneuert."""
        doc = self.feld.document()
        alt = [b for b in self._bloecke() if b.blockFormat().hasProperty(VERZEICHNIS)]
        eintraege = []
        for b in self._bloecke():
            stufe = b.blockFormat().headingLevel()
            if stufe and b.text().strip() and not b.blockFormat().hasProperty(VERZEICHNIS):
                y = doc.documentLayout().blockBoundingRect(b).top()
                eintraege.append((stufe, b.text().strip()[:120], int(y // S.SEITE_H) + 1))
        if not eintraege:
            self.status.zeigen("Noch keine Überschriften – erst mit „Überschrift 1“ gliedern.", "warn")
            return
        c = QTextCursor(doc)
        c.beginEditBlock()
        if alt:
            c.setPosition(alt[0].position())
            c.setPosition(alt[-1].position() + alt[-1].length() - 1, QTextCursor.MoveMode.KeepAnchor)
            c.removeSelectedText()
        else:
            c = self.feld.textCursor()
            c.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            c.insertBlock()
            c.movePosition(QTextCursor.MoveOperation.PreviousBlock)
        titel_bf = QTextBlockFormat()
        titel_bf.setProperty(VERZEICHNIS, True)
        titel_cf = QTextCharFormat()
        titel_cf.setFontWeight(QFont.Weight.Bold)
        titel_cf.setFontPointSize(14)
        c.setBlockFormat(titel_bf)
        c.setCharFormat(titel_cf)
        c.insertText("Inhalt", titel_cf)
        for stufe, text, seite in eintraege:
            bf = QTextBlockFormat()
            bf.setProperty(VERZEICHNIS, True)
            bf.setLeftMargin(18 * (stufe - 1))
            cf = QTextCharFormat()
            cf.setFontPointSize(STANDARD_PT)
            c.insertBlock(bf, cf)
            c.insertText(f"{text}  ·  {seite}", cf)
        c.endEditBlock()
        self.status.zeigen(f"📑 Inhaltsverzeichnis mit {len(eintraege)} Einträgen – noch mal klicken aktualisiert.",
                           "ok")

    def kopf_fuss_dialog(self) -> None:
        """Kopf- und Fußzeile stehen rechts unter „Eigenschaften“ – dorthin."""
        self.eigenschaften.setVisible(True)
        self.k_eigenschaften.setChecked(True)
        self.eigenschaften.kopf.setFocus()
        self.status.zeigen("▤ Kopf- und Fußzeile rechts eintragen – sie stehen auf jeder Seite und im PDF, .docx, "
                           ".odt und .rtf.", "dim", 10)

    # -- Prüfen, Vorlesen, Lesemodus ----------------------------------------------------------
    def rechtschreibung_umschalten(self, an: bool) -> None:
        laeuft = self.rechtschreibung.einschalten(an)
        if an and not laeuft:
            self.k_rechtschreibung.blockSignals(True)
            self.k_rechtschreibung.setChecked(False)
            self.k_rechtschreibung.blockSignals(False)
            self.status.zeigen("Die Rechtschreibprüfung von Windows ist hier nicht da (Windows-Sprachpaket "
                               "Deutsch fehlt).", "warn", 10)
        elif laeuft:
            self.status.zeigen(f"✓ Rechtschreibung ({self.rechtschreibung.pruefer().sprache}) – Rechtsklick auf ein "
                               "rot unterstrichenes Wort zeigt Vorschläge.", "ok")

    def suchen_ersetzen(self) -> None:
        if not hasattr(self, "_suchen"):
            self._suchen = SuchenErsetzen(self)
        c = self.feld.textCursor()
        if c.hasSelection() and " " not in c.selectedText():
            self._suchen.suche.setText(c.selectedText())
        self._suchen.show()
        self._suchen.raise_()
        self._suchen.suche.setFocus()
        self._suchen.suche.selectAll()

    def vorlesen(self, an: bool) -> None:
        if not an:
            self.vorlesen_wunsch.emit("")
            return
        c = self.feld.textCursor()
        text = c.selectedText().replace(" ", "\n") if c.hasSelection() else self.feld.toPlainText()
        if not text.strip():
            self.k_vorlesen.setChecked(False)
            self.status.zeigen("Nichts zum Vorlesen – erst Text schreiben oder markieren.", "warn")
            return
        self.vorlesen_wunsch.emit(text)
        self.status.zeigen("🔊 liest vor … (noch mal klicken hält an)", "dim", 0)

    def vorlesen_ende(self, hinweis: str = "") -> None:
        self.k_vorlesen.blockSignals(True)
        self.k_vorlesen.setChecked(False)
        self.k_vorlesen.blockSignals(False)
        self.status.zeigen(hinweis or "🔊 fertig vorgelesen.", "warn" if hinweis else "dim")

    def lesemodus(self, an: bool) -> None:
        """Große Schrift, keine Leisten und Seitenleisten – zum ruhigen Lesen."""
        if an == self._lesemodus:
            return
        self._lesemodus = an
        self.band.setVisible(not an)
        if an:
            self._vorher = (self.gliederung.isVisible(), self.eigenschaften.isVisible())
            self.gliederung.hide()
            self.eigenschaften.hide()
            self.feld.zoomIn(4)
            self.feld.setReadOnly(True)
            self.status.zeigen("📖 Lesemodus – Esc beendet ihn.", "dim", 0)
        else:
            self.feld.zoomOut(4)
            self.feld.setReadOnly(False)
            self.gliederung.setVisible(self._vorher[0])
            self.eigenschaften.setVisible(self._vorher[1])
            self.status.zeigen("", "dim")
        self.feld.setFocus()

    def eventFilter(self, obj, e):  # noqa: N802 – Qt-Name
        """Esc im Blatt beendet den Lesemodus."""
        from PySide6.QtCore import QEvent
        if obj is self.feld and self._lesemodus and e.type() == QEvent.Type.KeyPress and \
                e.key() == Qt.Key.Key_Escape:
            self.k_lesen.setChecked(False)
            return True
        return super().eventFilter(obj, e)

    def _huebsch_merken(self, pos: int, _weg: int, dazu: int) -> None:
        """Geänderten Bereich merken; aufgehübscht wird gleich danach (nicht mitten in der Änderung)."""
        if self._huebsch_von is None:
            self._huebsch_von, self._huebsch_bis = pos, pos + dazu
            QTimer.singleShot(0, self, self._huebsch_jetzt)
        else:
            self._huebsch_von = min(self._huebsch_von, pos)
            self._huebsch_bis = max(self._huebsch_bis, pos + dazu)

    def _huebsch_jetzt(self) -> None:
        von, bis = self._huebsch_von, self._huebsch_bis
        self._huebsch_von = None
        if von is not None:
            geaendert = self.feld.document().isModified()
            MD.aufhuebschen(self.feld.document(), von, bis + 1)
            self.feld.document().setModified(geaendert)

    # -- Farben ----------------------------------------------------------------------------
    def textfarbe(self, farbe: str) -> None:
        self._pinsel(QTextFormat.Property.ForegroundBrush, farbe)

    def marker(self, farbe: str) -> None:
        self._pinsel(QTextFormat.Property.BackgroundBrush, farbe)

    def _pinsel(self, eigenschaft, farbe: str) -> None:
        """Text- oder Markerfarbe für die Markierung (sonst das Wort an der Schreibmarke); "" entfernt sie."""
        c = self.feld.textCursor()
        if not c.hasSelection():
            c.select(QTextCursor.SelectionType.WordUnderCursor)
        aktuell = self.feld.currentCharFormat()
        if farbe:
            fmt = QTextCharFormat()
            if eigenschaft == QTextFormat.Property.ForegroundBrush:
                fmt.setForeground(QColor(farbe))
            else:
                fmt.setBackground(QColor(farbe))
            c.mergeCharFormat(fmt)
            aktuell.merge(fmt)
        else:
            self._eigenschaft_weg(c, eigenschaft)
            aktuell.clearProperty(eigenschaft)
        self.feld.setCurrentCharFormat(aktuell)
        self.feld.setFocus()

    def _eigenschaft_weg(self, c: QTextCursor, eigenschaft) -> None:
        """Eine Zeichen-Eigenschaft im markierten Bereich entfernen (Stück für Stück, andere Formate bleiben)."""
        doc = self.feld.document()
        start, ende = c.selectionStart(), c.selectionEnd()
        k = QTextCursor(doc)
        k.beginEditBlock()
        b = doc.findBlock(start)
        while b.isValid() and b.position() <= ende:
            it = b.begin()
            while not it.atEnd():
                frag = it.fragment()
                a, e = max(frag.position(), start), min(frag.position() + frag.length(), ende)
                if frag.isValid() and a < e:
                    fmt = frag.charFormat()
                    fmt.clearProperty(eigenschaft)
                    k.setPosition(a)
                    k.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
                    k.setCharFormat(fmt)
                it += 1
            b = b.next()
        k.endEditBlock()

    def papier(self, farbe: str) -> None:
        papier_setzen(self.feld.document(), farbe)
        self.feld.document().setModified(True)
        self._papier_anzeigen()
        self._titel()

    def _papier_anzeigen(self) -> None:
        """Hintergrund des Blatts nach der Papierfarbe des Dokuments."""
        farbe = papier_von(self.feld.document()) or "#fdfdfb"
        self.feld.papier = QColor(farbe)
        self.feld.setStyleSheet(
            "QTextEdit#blatt { background: transparent; color: #1f1f24; border: none;"
            " selection-background-color: #c7b8f5; selection-color: #1f1f24; }")
        self.feld.viewport().update()

    # -- Format ----------------------------------------------------------------------------
    def _zeichen(self, fmt: QTextCharFormat) -> None:
        c = self.feld.textCursor()
        if not c.hasSelection():
            c.select(QTextCursor.SelectionType.WordUnderCursor)
        c.mergeCharFormat(fmt)
        self.feld.mergeCurrentCharFormat(fmt)

    def fett(self, an: bool | None = None):
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Weight.Bold if self.k_fett.isChecked() else QFont.Weight.Normal)
        self._zeichen(fmt)

    def kursiv(self, *_):
        fmt = QTextCharFormat()
        fmt.setFontItalic(self.k_kursiv.isChecked())
        self._zeichen(fmt)

    def unter(self, *_):
        fmt = QTextCharFormat()
        fmt.setFontUnderline(self.k_unter.isChecked())
        self._zeichen(fmt)

    def durch(self, *_):
        fmt = QTextCharFormat()
        fmt.setFontStrikeOut(self.k_durch.isChecked())
        self._zeichen(fmt)

    def fett_kurz(self):
        self.k_fett.setChecked(not self.k_fett.isChecked())
        self.fett()

    def kursiv_kurz(self):
        self.k_kursiv.setChecked(not self.k_kursiv.isChecked())
        self.kursiv()

    def unter_kurz(self):
        self.k_unter.setChecked(not self.k_unter.isChecked())
        self.unter()

    def ueberschrift(self, stufe: int):
        c = self.feld.textCursor()
        c.beginEditBlock()
        bf = c.blockFormat()
        bf.setHeadingLevel(stufe)
        c.setBlockFormat(bf)
        groesse = {0: 11.5, 1: 22, 2: 17, 3: 14}[stufe]
        cf = QTextCharFormat()
        cf.setFontWeight(QFont.Weight.Bold if stufe else QFont.Weight.Normal)
        cf.setFontPointSize(groesse)
        c.select(QTextCursor.SelectionType.BlockUnderCursor)
        c.mergeCharFormat(cf)
        c.endEditBlock()
        self.feld.mergeCurrentCharFormat(cf)

    def liste(self, stil):
        c = self.feld.textCursor()
        aktuell = c.currentList()
        c.beginEditBlock()
        if aktuell is not None and aktuell.format().style() == stil:
            for i in range(aktuell.count() - 1, -1, -1):        # gleiche Liste noch mal: aufheben
                b = aktuell.item(i)
                if b.position() <= c.selectionEnd() and b.position() + b.length() > c.selectionStart():
                    aktuell.remove(b)
                    bc = QTextCursor(b)
                    bf = bc.blockFormat()
                    bf.setIndent(0)
                    bc.setBlockFormat(bf)
        else:
            lf = QTextListFormat()
            lf.setStyle(stil)
            lf.setIndent(aktuell.format().indent() if aktuell is not None else 1)
            c.createList(lf)
        c.endEditBlock()

    def einruecken(self, d: int):
        c = self.feld.textCursor()
        aktuell = c.currentList()
        if aktuell is None:
            bf = c.blockFormat()
            bf.setIndent(max(0, bf.indent() + d))
            c.setBlockFormat(bf)
            return
        lf = QTextListFormat(aktuell.format())
        lf.setIndent(max(1, min(9, lf.indent() + d)))
        stile = [QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListCircle, QTextListFormat.Style.ListSquare]
        if lf.style() in stile:
            lf.setStyle(stile[(lf.indent() - 1) % 3])
        c.createList(lf)

    def tabelle(self, zeilen: int, spalten: int):
        fmt = QTextTableFormat()
        fmt.setBorder(0.8)
        fmt.setBorderBrush(QColor("#9a9aa6"))
        fmt.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
        fmt.setCellPadding(5)
        fmt.setCellSpacing(0)
        fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        self.feld.textCursor().insertTable(zeilen, spalten, fmt)

    def bild(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Bild einfügen", self.ordner,
                                              "Bilder (*.png *.jpg *.jpeg *.gif *.bmp *.webp)")
        if not pfad:
            return
        url = QUrl.fromLocalFile(pfad)
        if not lokal_erlaubt(url):
            self.status.zeigen("Bilder nur von lokalen Laufwerken.", "warn")
            return
        bild = QImage(pfad)
        if bild.isNull():
            self.status.zeigen("Das Bild ließ sich nicht lesen.", "warn")
            return
        bild_einfuegen(self.feld, bild)

    def _format_zeigen(self):
        cf = self.feld.currentCharFormat()
        lage = lage_von(cf)
        for k, an in ((self.k_fett, cf.fontWeight() >= QFont.Weight.DemiBold), (self.k_kursiv, cf.fontItalic()),
                      (self.k_unter, cf.fontUnderline()), (self.k_durch, cf.fontStrikeOut()),
                      (self.k_hoch, lage == "hoch"), (self.k_tief, lage == "tief")):
            k.blockSignals(True)
            k.setChecked(an)
            k.blockSignals(False)
        bf = self.feld.textCursor().blockFormat()
        stufe = bf.headingLevel()
        name = (f"Überschrift {stufe}" if 1 <= stufe <= 3 else "Beschriftung" if bf.hasProperty(BESCHRIFTUNG)
                else "Zitat" if MD.ist_zitat(bf) else "Text")
        for n, k in self.vorlagen.items():
            k.setCheckable(True)
            k.setChecked(n == name)
        familie = schrift_von(cf) or self.feld.document().defaultFont().family()
        groesse = cf.fontPointSize() if cf.hasProperty(QTextFormat.Property.FontPointSize) else STANDARD_PT
        for box, text in ((self.k_schrift, familie), (self.k_groesse, f"{groesse:g}".replace(".", ","))):
            box.blockSignals(True)
            box.setCurrentText(text)
            box.blockSignals(False)
        if hasattr(self, "eigenschaften"):
            self.eigenschaften.vorlage.setText(name)
            self.eigenschaften.schrift.setText(f"{familie} · {groesse:g} pt".replace(".", ","))

    # -- Markdown-Quelltext ----------------------------------------------------------------
    def quelle_umschalten(self, *_):
        if self.k_quelle.isChecked():
            self._quelle_basis = MD.markdown(self.feld.document())
            self.quelle.blockSignals(True)
            self.quelle.setPlainText(self._quelle_basis)
            self.quelle.blockSignals(False)
            self.stapel.setCurrentIndex(1)
            self.quelle.setFocus()
            if (weg := nicht_im_text(self.feld.document())):
                self.status.zeigen(f"⚠ Nicht im Markdown-Quelltext: {', '.join(weg)}. Änderst du hier etwas, gehen sie "
                                   "im ganzen Dokument verloren.", "warn", 14)
        else:
            self._quelle_uebernehmen()
            self.stapel.setCurrentIndex(0)
            self.feld.setFocus()
        self.quelle_an = self.k_quelle.isChecked()

    def _quelle_uebernehmen(self):
        text = self.quelle.toPlainText()
        if text != self._quelle_basis:                 # nur bei echter Änderung neu aufbauen (Formate bleiben sonst)
            markdown_setzen(self.feld.document(), text)
            self.feld.document().setModified(True)
            self._quelle_basis = text

    def dokument_zum_sichern(self) -> QTextDocument:
        """Aktueller Stand für die automatische Sicherung: in der Quellansicht eine Kopie mit dem Quelltext –
        Ansicht und Dokument bleiben unberührt."""
        doc = self.feld.document()
        text = self.quelle.toPlainText()
        if not self.k_quelle.isChecked() or text == self._quelle_basis:
            return doc
        kopie = doc.clone()
        kopie.setBaseUrl(doc.baseUrl())
        markdown_setzen(kopie, text)
        kopf_fuss_setzen(kopie, *kopf_fuss(doc))
        return kopie

    # -- Laden / Speichern -----------------------------------------------------------------
    def laden(self, pfad: str) -> None:
        art, inhalt = ablage.text_laden(pfad)
        doc = self.feld.document()
        doc.setBaseUrl(QUrl.fromLocalFile(str(Path(pfad).parent) + "/"))
        if art == "markdown":
            doc.setMarkdown(inhalt)
        elif art == "text":
            doc.setPlainText(inhalt)
        elif art == "html":
            doc.setHtml(inhalt)
        else:
            modell_laden(doc, inhalt)
        if art in ("markdown", "text", "html"):
            kopf_fuss_setzen(doc, "", "", False)
        MD.aufhuebschen(doc)
        beschriftungen_markieren(doc)
        self._papier_anzeigen()
        self.eigenschaften.zeigen()
        self.gliederung.fuellen()
        self.pfad = pfad if Path(pfad).suffix.lower() in ablage.TEXT_SPEICHERN and \
            Path(pfad).suffix.lower() != ".pdf" else None
        self.vereinfacht = ablage.VEREINFACHT_TEXT.get(Path(pfad).suffix.lower()) if self.pfad else None
        doc.setModified(False)
        self.feld.moveCursor(QTextCursor.MoveOperation.Start)
        self._titel()

    def ungespeichert(self) -> bool:
        return self.feld.document().isModified() or self.quelle.document().isModified()

    def speichern(self, unter: bool = False) -> bool:
        self.eigenschaften.festschreiben()
        if self.k_quelle.isChecked():
            self._quelle_uebernehmen()
        pfad = self.pfad
        if pfad and not unter and (verlust := getattr(self, "vereinfacht", None)):
            wahl = fremd_speichern(self, Path(pfad).name, verlust)        # nie still das Original vereinfachen
            if wahl == "abbrechen":
                return False
            if wahl == "kopie":
                pfad, unter = str(ablage.kopie_vorschlag(pfad)), True
            else:
                ablage.sicherung_vor_ueberschreiben(pfad)
        if unter or not pfad:
            vorschlag = pfad or str(ablage.neuer_pfad(self.ordner, self._name_vorschlag(), ".md"))
            pfad, _ = QFileDialog.getSaveFileName(self, "Speichern unter", vorschlag,
                                                  ablage.filter_text(ablage.TEXT_SPEICHERN, alle=False))
            if not pfad:
                return False
            if not Path(pfad).suffix:
                pfad += ".md"
        end = Path(pfad).suffix.lower()
        if end == ".pdf":
            return self.als_pdf(pfad)
        doc = self.feld.document()
        try:
            if end in (".md", ".markdown"):
                mit = self._md_bilder_wahl(pfad, unter)
                if mit is None:
                    return False
                text, dateien = MD.markdown_speichern(doc, pfad, mit)
                for rel, daten in dateien:                      # Bilder in „<Name>_Bilder“ neben die .md
                    import atomar
                    ziel = Path(pfad).parent / rel
                    ziel.parent.mkdir(parents=True, exist_ok=True)
                    atomar.bytes_schreiben(str(ziel), daten)
                ablage.text_speichern(pfad, "markdown", text)
            elif end in (".txt", ".log"):
                ablage.text_speichern(pfad, "text", doc.toPlainText())
            elif end in (".html", ".htm"):
                ablage.text_speichern(pfad, "html", MD.html_mit_bildern(doc))
            elif end in (".docx", ".odt", ".rtf"):
                ablage.text_speichern(pfad, end[1:], qt_zu_modell(doc))
            else:
                self.status.zeigen(f"Als {end} kann Schreiben nicht speichern.", "warn")
                return False
        except Exception as e:
            self.status.zeigen(f"Nicht gespeichert: {klar(e)}", "fehler")
            return False
        self.pfad = pfad
        self.vereinfacht = None                     # die Kopie oder das gesicherte Original: jetzt Nemis eigene
        doc.setModified(False)
        self.quelle.document().setModified(False)
        self._titel()
        fehlt = nicht_im_text(doc) if end in (".md", ".markdown", ".txt", ".log") else []
        if end in (".txt", ".log") and MD.bilder_namen(doc):
            fehlt.append("Bilder")
        if end in (".md", ".markdown", ".txt", ".log", ".html", ".htm") and any(kopf_fuss(doc)):
            fehlt.append("Kopf-/Fußzeile und Seitenzahl")
        if fehlt:
            self.status.zeigen(f"✓ Gespeichert: {Path(pfad).name} – {', '.join(fehlt)} kann {end} nicht speichern; "
                               "dafür .docx oder .odt wählen.", "warn", 12)
        else:
            self.status.zeigen(f"✓ Gespeichert: {Path(pfad).name}", "ok")
        self.gespeichert.emit(pfad)
        return True

    def _md_bilder_wahl(self, pfad: str, unter: bool) -> bool | None:
        """Hat das Dokument Bilder: mit (Ordner daneben) oder ohne speichern? Gilt für weitere Strg+S in diese
        Datei; „Speichern unter“ fragt neu. None = abgebrochen."""
        n = len(MD.bilder_namen(self.feld.document()))
        if not n:
            return True
        if not unter and getattr(self, "_md_bilder", None) and self._md_bilder[0] == pfad:
            return self._md_bilder[1]
        wahl = waehlen(self, f"Das Dokument hat {n} {'Bild' if n == 1 else 'Bilder'}. Wie soll die Markdown-Datei "
                             f"gespeichert werden?\n\nMit Bildern: als PNG im Ordner „{MD.bilder_ordner(pfad)}“ neben "
                             "der Datei, im Text verlinkt.\nOhne Bilder: nur der Text.",
                       [("🖼 Mit Bildern", "mit", True), ("Nur Text", "ohne", False), ("Abbrechen", "ab", False)], "ab")
        if wahl == "ab":
            return None
        self._md_bilder = (pfad, wahl == "mit")
        return wahl == "mit"

    def als_pdf(self, pfad: str | None = None) -> bool:
        self.eigenschaften.festschreiben()
        if self.k_quelle.isChecked():
            self._quelle_uebernehmen()
        if not pfad:
            basis = Path(self.pfad).with_suffix(".pdf") if self.pfad else \
                ablage.neuer_pfad(self.ordner, self._name_vorschlag(), ".pdf")
            pfad, _ = QFileDialog.getSaveFileName(self, "Als PDF speichern", str(basis), "PDF (*.pdf)")
            if not pfad:
                return False
        try:
            pdf_schreiben(self.feld.document(), pfad)
        except Exception as e:
            self.status.zeigen(f"PDF nicht geschrieben: {klar(e)}", "fehler")
            return False
        self.status.zeigen(f"✓ PDF gespeichert: {Path(pfad).name}"
                           + (" – das Dokument selbst ist noch nicht gespeichert." if self.ungespeichert() else ""), "ok")
        self.gespeichert.emit(pfad)
        return True

    def _name_vorschlag(self) -> str:
        erste = self.feld.document().firstBlock().text().strip()
        name = "".join(ch for ch in erste if ch.isalnum() or ch in " -_")[:40].strip()
        return name or "Dokument"

    def name(self) -> str:
        return Path(self.pfad).name if self.pfad else "Neues Dokument"

    def _titel(self):
        self.titel_geaendert.emit(("● " if self.ungespeichert() else "") + self.name())

    def _geaendert(self):
        self._titel()
        self._zaehlen()

    def _zaehlen(self):
        text = self.quelle.toPlainText() if self.quelle_an else self.feld.toPlainText()
        self._zahlen = f"{len(text.split())} Wörter · {len(text)} Zeichen"
        self._seite_zeigen()

    def _seite_zeigen(self):
        zahlen = getattr(self, "_zahlen", "")
        if self.quelle_an or not self.feld.seiten:
            self.status.rechts(zahlen)
            return
        jetzt, gesamt = S.seite_von(self.feld)
        self.status.rechts(f"Seite {jetzt} von {gesamt} · {zahlen}")

    # -- für Nemi --------------------------------------------------------------------------
    def kontext(self, grenze: int = KONTEXT_GRENZE) -> dict:
        if self.k_quelle.isChecked():
            text = self.quelle.toPlainText()
            auswahl = self.quelle.textCursor().selectedText().replace("\u2029", "\n")
        else:
            text = MD.markdown(self.feld.document())
            c = self.feld.textCursor()
            auswahl = c.selection().toMarkdown() if c.hasSelection() else ""
        if len(text) > grenze:                       # langer Text: Anfang und Ende
            text = text[: grenze * 2 // 3] + f"\n\n{GEKUERZT}\n\n" + text[-grenze // 3:]
        return {"app": self.app, "name": self.name(), "kontext": text, "auswahl": auswahl[:8000]}

    def uebernehmen(self, text_md: str) -> str:
        """Text von Nemi einsetzen: ersetzt die Markierung, sonst an der Schreibmarke."""
        if self.k_quelle.isChecked():
            self.quelle.textCursor().insertText(text_md)
            return "eingefügt"
        c = self.feld.textCursor()
        ersetzt = c.hasSelection()
        c.beginEditBlock()
        if ersetzt:
            c.removeSelectedText()
        c.insertMarkdown(text_md)
        c.endEditBlock()
        self.feld.setTextCursor(c)
        self.feld.setFocus()
        return "ersetzt" if ersetzt else "eingefügt"

    def schliessen_ok(self) -> bool:
        self.eigenschaften.festschreiben()
        if not self.ungespeichert():
            return True
        wahl = frage_speichern(self, self.name())
        if wahl == "speichern":
            return self.speichern() and not self.ungespeichert()     # ein PDF allein ist kein Dokument
        return wahl == "verwerfen"

