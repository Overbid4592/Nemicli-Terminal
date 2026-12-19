import QtQuick
import Nemi
import Steuer

// Vier Vorschläge des leeren Chats als 2 × 2 Karten (gui_quick.py): Symbol in der Akzentfläche, Titel und Text;
// ein Klick setzt den Text in die Eingabe. Durchsichtig über dem Fenster. Daten: gui.gruss.vorschlaege.
Item {
    id: vor
    width: 760
    height: 150
    readonly property real f: schrift.faktor
    readonly property int abstand: Math.round(10 * f)
    readonly property color glut: farbe.cyan
    readonly property int breite: Math.min(width, Math.round(660 * f))

    Grid {
        id: gitter
        anchors.horizontalCenter: parent.horizontalCenter
        columns: 2
        spacing: vor.abstand
        Repeater {
            model: gui.gruss.vorschlaege
            Item {
                id: karte
                required property var modelData
                required property int index
                width: (vor.breite - vor.abstand) / 2
                height: Math.round(64 * vor.f)
                opacity: 0
                Component.onCompleted: auftauchen.start()
                SequentialAnimation {
                    id: auftauchen
                    PauseAnimation { duration: 60 * karte.index }
                    ParallelAnimation {
                        NumberAnimation { target: karte; property: "opacity"; from: 0; to: 1; duration: 300 }
                        NumberAnimation { target: hoch; property: "y"; from: 8; to: 0; duration: 360
                                          easing.type: Easing.OutCubic }
                    }
                }
                Rectangle {
                    id: flaeche
                    anchors.fill: parent
                    radius: 14
                    color: farbe.flaeche
                    opacity: 0.88
                    border.width: 1
                    border.color: kMaus.containsMouse ? Qt.rgba(vor.glut.r, vor.glut.g, vor.glut.b, 0.4) : farbe.rand
                    Behavior on border.color { ColorAnimation { duration: 160 } }
                    transform: Translate { id: hoch }
                }
                Item {
                    anchors.fill: parent
                    transform: Translate { y: (kMaus.containsMouse ? -2 : 0) + hoch.y
                                           Behavior on y { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } } }
                    Rectangle {
                        id: zeichen
                        anchors { left: parent.left; leftMargin: Math.round(14 * vor.f); verticalCenter: parent.verticalCenter }
                        width: Math.round(34 * vor.f)
                        height: width
                        radius: Math.round(10 * vor.f)
                        color: Qt.rgba(vor.glut.r, vor.glut.g, vor.glut.b, 0.13)
                        Ikon { anchors.centerIn: parent; name: karte.modelData.ikon; ton: farbe.cyan
                               width: Math.round(18 * vor.f); height: width }
                    }
                    Column {
                        anchors { left: zeichen.right; leftMargin: Math.round(12 * vor.f); right: parent.right
                                  rightMargin: Math.round(12 * vor.f); verticalCenter: parent.verticalCenter }
                        spacing: 1
                        TX { width: parent.width; text: karte.modelData.titel; gr: 14.5; font.weight: Font.DemiBold
                             elide: Text.ElideRight }
                        TX { width: parent.width; text: karte.modelData.text; gr: 12.5; elide: Text.ElideRight
                             color: farbe.blass }
                    }
                }
                MouseArea { id: kMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: gui.vorschlag(karte.modelData.nr) }
            }
        }
    }
}
