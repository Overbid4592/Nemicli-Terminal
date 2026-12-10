import QtQuick
import QtQuick.Effects
import Nemi
import Steuer

// Drei Vorschläge unter der Eingabe des leeren Chats (gui_quick.py); ein Klick setzt den Text in die Eingabe.
// Durchsichtig über dem Fenster. Daten: gui.gruss.vorschlaege.
Item {
    id: vor
    width: 760
    height: 124
    readonly property real f: schrift.faktor
    readonly property int abstand: Math.round(12 * f)

    Row {
        id: reihe
        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: Math.round(14 * vor.f) }
        spacing: vor.abstand
        Repeater {
            model: gui.gruss.vorschlaege
            Item {
                id: karte
                required property var modelData
                required property int index
                width: (reihe.width - 2 * vor.abstand) / 3
                height: vor.height - Math.round(24 * vor.f)
                opacity: 0
                Component.onCompleted: auftauchen.start()
                SequentialAnimation {
                    id: auftauchen
                    PauseAnimation { duration: 70 * karte.index }
                    ParallelAnimation {
                        NumberAnimation { target: karte; property: "opacity"; from: 0; to: 1; duration: 320 }
                        NumberAnimation { target: flaeche; property: "anchors.topMargin"; from: 10; to: 0; duration: 380
                                          easing.type: Easing.OutCubic }
                    }
                }
                Rectangle {
                    id: flaeche
                    anchors { left: parent.left; right: parent.right; top: parent.top }
                    anchors.topMargin: 0
                    height: parent.height
                    radius: 16
                    color: kMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche
                    border.width: 1
                    border.color: kMaus.containsMouse ? farbe.cyan : farbe.rand
                    scale: kMaus.pressed ? 0.97 : 1
                    transform: Translate { y: kMaus.containsMouse ? -3 : 0
                                           Behavior on y { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } } }
                    Behavior on color { ColorAnimation { duration: 160 } }
                    Behavior on border.color { ColorAnimation { duration: 160 } }
                    Behavior on scale { NumberAnimation { duration: 110 } }
                    layer.enabled: true
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: "#000000"
                        shadowBlur: kMaus.containsMouse ? 0.8 : 0.4
                        shadowOpacity: kMaus.containsMouse ? 0.5 : 0.25
                        shadowVerticalOffset: kMaus.containsMouse ? 6 : 2
                        Behavior on shadowBlur { NumberAnimation { duration: 180 } }
                        Behavior on shadowOpacity { NumberAnimation { duration: 180 } }
                    }
                    Rectangle {
                        id: zeichen
                        x: Math.round(12 * vor.f)
                        y: Math.round(12 * vor.f)
                        width: Math.round(30 * vor.f)
                        height: width
                        radius: width / 2
                        color: farbe.flaeche_hoch
                        TX { anchors.centerIn: parent; text: karte.modelData.zeichen; gr: 14 }
                    }
                    TX {
                        anchors { left: parent.left; right: parent.right; top: zeichen.bottom; bottom: parent.bottom
                                  leftMargin: Math.round(14 * vor.f); rightMargin: Math.round(12 * vor.f)
                                  topMargin: Math.round(6 * vor.f); bottomMargin: Math.round(8 * vor.f) }
                        text: karte.modelData.text
                        gr: 12
                        wrapMode: Text.WordWrap
                        elide: Text.ElideRight
                        maximumLineCount: 3
                        color: kMaus.containsMouse ? farbe.text : farbe.dim
                        Behavior on color { ColorAnimation { duration: 160 } }
                    }
                    MouseArea { id: kMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: gui.vorschlag(karte.modelData.nr) }
                }
            }
        }
    }
}
