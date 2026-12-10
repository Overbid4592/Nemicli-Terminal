import QtQuick

// Fläche mit Rand; unter der Maus leuchtet der Rand im Akzent und die Karte hebt sich leicht.
Rectangle {
    id: karte
    property bool hebtSich: true
    readonly property bool schwebt: schwebeFuehler.hovered
    radius: rund.gross
    color: farbe.flaeche
    border.width: 1
    border.color: schwebt ? farbe.cyan : farbe.rand
    scale: hebtSich && schwebt ? 1.015 : 1
    Behavior on border.color { ColorAnimation { duration: 200 } }
    Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
    HoverHandler { id: schwebeFuehler }
}
