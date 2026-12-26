import QtQuick

// Text in Schrift und Farbe der Oberfläche. Reiner Text: Formatierung setzt die Stelle selbst (textFormat).
Text {
    textFormat: Text.PlainText
    color: farbe.text
    font.family: schrift.familie
    font.pixelSize: schrift.px
}
