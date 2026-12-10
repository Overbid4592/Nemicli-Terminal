import QtQuick
import QtQuick.Controls.Basic

// Kippschalter: an = Verlauf Lila → Cyan, der Knopf federt hinüber. Ein Klick meldet `umschalten` – den neuen
// Stand setzt erst die Antwort der Sitzung.
Item {
    id: kp
    property bool an: false
    property string tipp
    signal umschalten()
    implicitWidth: Math.round(46 * schrift.faktor)
    implicitHeight: Math.round(24 * schrift.faktor)
    scale: kpMaus.pressed ? 0.92 : 1
    Behavior on scale { NumberAnimation { duration: 110 } }

    Rectangle {
        id: bahn
        anchors.fill: parent
        radius: height / 2
        color: farbe.flaeche_hell
        border.width: kp.an ? 0 : 1.2
        border.color: kpMaus.containsMouse ? farbe.cyan : farbe.blass
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            opacity: kp.an ? 1 : 0
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: farbe.lila }
                GradientStop { position: 1; color: farbe.cyan }
            }
            Behavior on opacity { NumberAnimation { duration: 220 } }
        }
        Rectangle {
            width: height
            height: parent.height - 8
            radius: height / 2
            y: 4
            x: kp.an ? parent.width - width - 4 : 4
            color: kp.an ? farbe.grund : farbe.blass
            Behavior on x { SpringAnimation { spring: 4; damping: 0.3 } }
            Behavior on color { ColorAnimation { duration: 200 } }
        }
    }
    ToolTip.visible: kpMaus.containsMouse && kp.tipp !== ""
    ToolTip.delay: 500
    ToolTip.text: kp.tipp
    MouseArea {
        id: kpMaus
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: kp.umschalten()
    }
}
