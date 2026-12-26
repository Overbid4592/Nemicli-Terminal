import QtQuick
import QtQuick.Controls.Basic

// Senkrechte Leiste mit Seiten-Knöpfen; der Akzentstrich federt zur gewählten Seite.
// eintraege: [{ zeichen: "🛡️", titel: "Übersicht" }, …]
Rectangle {
    id: leiste
    property var eintraege: []
    property int aktuell: 0
    signal gewechselt(int index)
    implicitWidth: 80
    color: farbe.leiste

    Rectangle {
        width: 4; height: 36; radius: 2
        color: farbe.cyan
        visible: leiste.eintraege.length > 0
        y: knoepfe.y + leiste.aktuell * 66 + 15
        Behavior on y { SpringAnimation { spring: 3; damping: 0.22 } }
    }

    Column {
        id: knoepfe
        y: 28
        anchors.horizontalCenter: parent.horizontalCenter
        Repeater {
            model: leiste.eintraege
            delegate: Item {
                id: eintrag
                required property var modelData
                required property int index
                width: 58; height: 66
                Rectangle {
                    anchors.centerIn: parent
                    width: 50; height: 50; radius: 15
                    color: leiste.aktuell === eintrag.index ? farbe.flaeche_hoch
                                                             : (maus.containsMouse ? farbe.flaeche : "transparent")
                    scale: maus.pressed ? 0.88 : 1
                    Behavior on color { ColorAnimation { duration: 160 } }
                    Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutBack } }
                    Text { anchors.centerIn: parent; text: eintrag.modelData.zeichen; font.pixelSize: Math.round(22 * schrift.faktor) }
                }
                ToolTip.visible: maus.containsMouse
                ToolTip.delay: 350
                ToolTip.text: eintrag.modelData.titel
                MouseArea {
                    id: maus
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    // Nur melden: `aktuell` bindet das einbindende Fenster; eine Zuweisung hier löste die Bindung
                    onClicked: leiste.gewechselt(eintrag.index)
                }
            }
        }
    }
}
