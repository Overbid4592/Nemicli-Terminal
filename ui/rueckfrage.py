"""Gemeinsame Rückfrage aller Fenster: beschriftete Knöpfe statt der englischen Standardknöpfe von Qt.

Vorgabe (Enter, Esc, Fenster schließen) ist die Absage – eine Rückfrage schützt vor einem Versehen.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget


def fragen(eltern: QWidget | None, titel: str, text: str, ja: str = "Ja", nein: str = "Abbrechen",
           vorgabe_ja: bool = False) -> bool:
    """True, wenn der Knopf `ja` gewählt wurde. `vorgabe_ja`: Enter bestätigt (nur für Unkritisches)."""
    box = QMessageBox(eltern)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(titel)
    box.setText(text)
    k_ja = box.addButton(ja, QMessageBox.ButtonRole.AcceptRole)
    k_nein = box.addButton(nein, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(k_ja if vorgabe_ja else k_nein)
    box.setEscapeButton(k_nein)
    box.exec()
    return box.clickedButton() is k_ja
