import QtQuick
import QtQuick.Controls.Basic
import Nemi

// Kompass (kompass_quick.py): Befehle neben dem Terminal; der passende leuchtet. Daten und Klicks über `kompass`.
Item {
    id: fenster
    width: 520
    height: 680

    Rectangle { anchors.fill: parent; color: farbe.grund }

    Column {
        id: kopf
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
        spacing: 6
        T { text: "🧭 Kompass"; font.pixelSize: Math.round(24 * schrift.faktor); font.bold: true }
        T { width: parent.width; wrapMode: Text.WordWrap; text: kompass.hinweis; color: farbe.dim }
    }

    ListView {
        id: liste
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: fuss.top; margins: 16; topMargin: 12; bottomMargin: 8 }
        clip: true
        spacing: 10
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        model: kompass.karten
        onCountChanged: positionViewAtBeginning()

        delegate: Karte {
            id: k
            required property string name
            required property string kurz
            required property string thema
            required property var saetze
            required property var unter
            required property int spalten
            required property bool bester
            required property int index
            property bool ganz: false
            width: ListView.view.width - 8
            height: inhalt.implicitHeight + 26
            hebtSich: false
            color: bester ? farbe.flaeche_hell : farbe.flaeche
            border.width: bester ? 2 : 1
            border.color: bester ? farbe.cyan : (schwebt ? Qt.lighter(farbe.rand, 1.6) : farbe.rand)
            Behavior on color { ColorAnimation { duration: 200 } }

            // sanftes Atmen des besten Treffers
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: "transparent"
                border.width: 2
                border.color: farbe.cyan
                visible: k.bester
                SequentialAnimation on opacity {
                    running: k.bester; loops: Animation.Infinite
                    NumberAnimation { from: 0.0; to: 0.7; duration: 1100; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.7; to: 0.0; duration: 1100; easing.type: Easing.InOutSine }
                }
            }

            opacity: 0
            transform: Translate { id: rein; y: 14 }
            Component.onCompleted: einflug.start()
            ParallelAnimation {
                id: einflug
                SequentialAnimation { PauseAnimation { duration: Math.min(k.index, 6) * 45 }
                    NumberAnimation { target: k; property: "opacity"; to: 1; duration: 240 } }
                SequentialAnimation { PauseAnimation { duration: Math.min(k.index, 6) * 45 }
                    NumberAnimation { target: rein; property: "y"; to: 0; duration: 320; easing.type: Easing.OutCubic } }
            }

            Column {
                id: inhalt
                x: 16; y: 13; width: parent.width - 32
                spacing: 6
                Item {
                    width: parent.width; height: nameText.implicitHeight
                    T { id: nameText; text: k.name; font.pixelSize: Math.round(19 * schrift.faktor); font.bold: true; color: k.bester ? farbe.cyan : farbe.text }
                    T { anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: k.thema; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
                }
                T { width: parent.width; wrapMode: Text.WordWrap; text: k.kurz; font.pixelSize: Math.round(15 * schrift.faktor) }
                Column {
                    width: parent.width
                    spacing: 2
                    Repeater {
                        model: k.ganz ? k.saetze : k.saetze.slice(0, 2)
                        delegate: T { required property string modelData; width: inhalt.width; wrapMode: Text.WordWrap
                            text: "• " + modelData; color: farbe.dim; font.pixelSize: Math.round(14 * schrift.faktor) }
                    }
                }
                T {
                    visible: k.saetze.length > 2
                    text: k.ganz ? "Weniger ▴" : "Mehr lesen ▾"; color: farbe.lila; font.pixelSize: Math.round(13 * schrift.faktor)
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: k.ganz = !k.ganz }
                }
                Grid {
                    id: raster
                    width: parent.width
                    columns: k.spalten
                    spacing: 8
                    Repeater {
                        model: k.unter
                        delegate: Rectangle {
                            id: u
                            required property var modelData
                            required property int index
                            width: (raster.width - (k.spalten - 1) * raster.spacing) / k.spalten
                            height: uText.implicitHeight + 18
                            radius: 9
                            color: uMaus.pressed ? farbe.flaeche_hoch : farbe.flaeche_hell
                            border.color: uMaus.containsMouse ? farbe.cyan : farbe.rand
                            scale: uMaus.pressed ? 0.97 : 1
                            Behavior on border.color { ColorAnimation { duration: 140 } }
                            Behavior on scale { NumberAnimation { duration: 110 } }
                            T { id: uText; x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter
                                text: u.modelData.anzeige; wrapMode: Text.WordWrap; font.pixelSize: Math.round(14 * schrift.faktor)
                                color: uMaus.containsMouse ? farbe.cyan : farbe.text }
                            ToolTip.visible: uMaus.containsMouse; ToolTip.delay: 500; ToolTip.text: u.modelData.tipp
                            MouseArea { id: uMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: kompass.waehlen(k.name, u.index) }
                        }
                    }
                }
            }
        }
    }

    T {
        id: fuss
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 }
        wrapMode: Text.WordWrap
        text: "Klick setzt den Befehl ins Terminal – Enter führt ihn aus."; color: farbe.blass; font.pixelSize: Math.round(13 * schrift.faktor)
    }
}
