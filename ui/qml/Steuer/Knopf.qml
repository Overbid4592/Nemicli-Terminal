import QtQuick
import QtQuick.Controls.Basic

// Knopf des Controllcenters: Fläche mit Rand, unter der Maus cyan; `aktiv` = gewählt (lila), `akzent` = Verlauf.
Rectangle {
    id: kn
    property string titel
    property string tipp
    property bool akzent: false
    property bool aktiv: false
    property bool klein: true
    property real gr: klein ? 12.5 : 14
    signal geklickt()
    activeFocusOnTab: true
    Keys.onReturnPressed: if (enabled) geklickt()
    Keys.onEnterPressed: if (enabled) geklickt()
    Keys.onSpacePressed: if (enabled) geklickt()
    Rectangle {                                    // Tastatur-Fokus sichtbar
        anchors.fill: parent; radius: parent.radius; z: 1
        color: "transparent"; border.width: 2; border.color: farbe.text
        visible: parent.activeFocus
    }
    readonly property real f: schrift.faktor
    implicitWidth: knText.implicitWidth + Math.round((klein ? 24 : 36) * f)
    implicitHeight: Math.round((klein ? 32 : 40) * f)
    radius: Math.round((klein ? 9 : 11) * f)
    opacity: enabled ? 1 : 0.4
    color: aktiv ? farbe.flaeche_hoch : (knMaus.containsMouse && enabled ? farbe.flaeche_hell : farbe.flaeche)
    border.width: aktiv ? 1.5 : 1
    border.color: aktiv ? farbe.lila : (knMaus.containsMouse && enabled ? farbe.cyan : farbe.rand)
    scale: knMaus.pressed ? 0.95 : 1
    Behavior on color { ColorAnimation { duration: 140 } }
    Behavior on border.color { ColorAnimation { duration: 140 } }
    Behavior on scale { NumberAnimation { duration: 110 } }
    Rectangle {
        anchors.fill: parent
        radius: parent.radius
        opacity: kn.akzent ? (knMaus.containsMouse ? 1 : 0.88) : 0
        border.width: 1.5
        border.color: farbe.lila
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: farbe.blase_a }
            GradientStop { position: 1; color: farbe.blase_b }
        }
        Behavior on opacity { NumberAnimation { duration: 200 } }
    }
    TX { id: knText; anchors.centerIn: parent; text: kn.titel; gr: kn.gr; font.bold: kn.akzent || kn.aktiv }
    ToolTip.visible: knMaus.containsMouse && kn.tipp !== ""
    ToolTip.delay: 500
    ToolTip.text: kn.tipp
    MouseArea {
        id: knMaus
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: kn.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (kn.enabled) kn.geklickt()
    }
}
