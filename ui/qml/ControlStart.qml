import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import QtQuick.Layouts
import Nemi
import Steuer

// Startseite des Controllcenters (control_quick.py): Gruß, großes Eingabefeld für die KI (fliegt beim ersten
// Klick als Kugel nach unten rechts), Aufträge, Schnellzugriff als Kacheln.
Rectangle {
    id: start
    width: 1150
    height: 830
    color: farbe.grund
    readonly property real f: schrift.faktor
    readonly property var st: control.start

    // Lage des Eingabefelds im Widget – Python macht daraus das fliegende Bild.
    function pillenRahmen() {
        const p = pille.mapToItem(start, 0, 0)
        return Qt.rect(p.x, p.y, pille.width, pille.height)
    }
    function senden() {
        const t = eingabe.text.trim()
        if (t === "") return
        eingabe.text = ""
        control.fragen(t)
    }

    Rectangle {                                        // Lichthof hinter dem Gruß, atmet langsam
        id: lichthof
        width: Math.min(parent.width, 900)
        height: width * 0.62
        anchors.horizontalCenter: parent.horizontalCenter
        y: inhalt.y - height * 0.32
        radius: width / 2
        opacity: 0.16
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 0.35; color: farbe.lila }
            GradientStop { position: 0.65; color: farbe.cyan }
            GradientStop { position: 1; color: "transparent" }
        }
        layer.enabled: true
        layer.effect: MultiEffect { blurEnabled: true; blur: 1.0; blurMax: 64 }
        SequentialAnimation on opacity {
            running: lichthof.Window.active            // nur im aktiven Fenster: sonst kein Dauer-Neuzeichnen
            loops: Animation.Infinite
            NumberAnimation { from: 0.12; to: 0.22; duration: 3600; easing.type: Easing.InOutSine }
            NumberAnimation { from: 0.22; to: 0.12; duration: 3600; easing.type: Easing.InOutSine }
        }
    }

    Column {
        id: inhalt
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.max(20, (parent.height - height) * 0.42)
        width: Math.min(parent.width - 60, Math.round(840 * start.f))
        spacing: Math.round(10 * start.f)

        TX {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: start.st.gruss
            gr: 24
            font.bold: true
        }
        TX {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: "Ich helfe, berate und stelle ein – oder wähle links einen Bereich."
            gr: 14.5
            color: farbe.dim
        }
        Item { width: 1; height: Math.round(12 * start.f) }

        Rectangle {
            id: pille
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(parent.width, Math.round(680 * start.f))
            height: Math.round(58 * start.f)
            radius: height / 2
            color: farbe.flaeche
            border.width: eingabe.activeFocus ? 2 : 1.5
            border.color: farbe.lila
            Rectangle {                                // Schein um das Feld
                anchors.fill: parent
                anchors.margins: -6
                radius: height / 2
                color: "transparent"
                border.width: 5
                border.color: Qt.alpha(farbe.lila, eingabe.activeFocus ? 0.25 : 0.1)
                Behavior on border.color { ColorAnimation { duration: 220 } }
            }
            TextField {
                id: eingabe
                objectName: "eingabe"
                anchors { left: parent.left; right: sendKnopf.left; verticalCenter: parent.verticalCenter
                          leftMargin: Math.round(22 * start.f); rightMargin: 8 }
                color: farbe.text
                placeholderText: "z. B. „Prüf mal, ob alles okay ist“ oder „Wie mache ich das Terminal heller?“"
                placeholderTextColor: farbe.blass
                font.family: schrift.familie
                font.pixelSize: Math.round(15 * start.f)
                selectByMouse: true
                background: Item {}
                onAccepted: start.senden()
                Connections {
                    target: control
                    function onStartFokus() { eingabe.forceActiveFocus() }
                }
            }
            Rectangle {
                id: sendKnopf
                anchors { right: parent.right; rightMargin: 7; verticalCenter: parent.verticalCenter }
                width: parent.height - 14
                height: width
                radius: width / 2
                scale: sendenMaus.pressed ? 0.9 : (sendenMaus.containsMouse ? 1.06 : 1)
                Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutBack } }
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: farbe.lila }
                    GradientStop { position: 1; color: farbe.cyan }
                }
                TX { anchors.centerIn: parent; text: "➤"; gr: 16; color: farbe.grund; font.bold: true }
                MouseArea { id: sendenMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: start.senden() }
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 8
            topPadding: 4
            Repeater {
                model: start.st.auftraege
                delegate: Knopf {
                    required property var modelData
                    titel: modelData.zeichen + "  " + modelData.text
                    tipp: modelData.tipp
                    onGeklickt: control.auftrag(modelData.nr)
                }
            }
        }
        Item { width: 1; height: Math.round(26 * start.f) }

        TX {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "SCHNELLZUGRIFF"
            gr: 11.5
            font.bold: true
            font.letterSpacing: 1.4
            color: farbe.blass
        }
        Grid {
            id: raster
            anchors.horizontalCenter: parent.horizontalCenter
            columns: start.width > 900 ? 3 : 2
            spacing: 12
            readonly property real breite: (Math.min(inhalt.width, Math.round(840 * start.f)) - (columns - 1) * spacing) / columns
            Repeater {
                model: start.st.kacheln
                delegate: Rectangle {
                    id: kachel
                    required property var modelData
                    required property int index
                    width: raster.breite
                    height: Math.round(74 * start.f)
                    radius: 16
                    color: kMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche
                    border.width: 1
                    border.color: kMaus.containsMouse ? farbe.lila : farbe.rand
                    scale: kMaus.pressed ? 0.97 : (kMaus.containsMouse ? 1.02 : 1)
                    opacity: 0
                    Behavior on color { ColorAnimation { duration: 150 } }
                    Behavior on border.color { ColorAnimation { duration: 150 } }
                    Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                    layer.enabled: kMaus.containsMouse
                    layer.effect: MultiEffect { shadowEnabled: true; shadowColor: farbe.lila; shadowBlur: 0.8
                                                shadowOpacity: 0.35; shadowVerticalOffset: 3 }
                    SequentialAnimation {                // nacheinander einblenden
                        running: true
                        PauseAnimation { duration: 60 * kachel.index }
                        ParallelAnimation {
                            NumberAnimation { target: kachel; property: "opacity"; to: 1; duration: 320 }
                            NumberAnimation { target: kachelInhalt; property: "y"; from: 10; to: 0; duration: 320
                                              easing.type: Easing.OutCubic }
                        }
                    }
                    Item {
                        id: kachelInhalt
                        width: parent.width
                        height: parent.height
                        Rectangle {
                            id: symbol
                            x: 14
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.round(44 * start.f)
                            height: width
                            radius: 12
                            color: farbe.flaeche_hoch
                            TX { anchors.centerIn: parent; text: kachel.modelData.zeichen; gr: 19 }
                        }
                        Column {
                            anchors { left: symbol.right; leftMargin: 12; right: parent.right; rightMargin: 12
                                      verticalCenter: parent.verticalCenter }
                            spacing: 1
                            TX { width: parent.width; text: kachel.modelData.titel; gr: 14; font.bold: true; elide: Text.ElideRight }
                            TX { width: parent.width; text: kachel.modelData.text; gr: 12; color: farbe.dim; elide: Text.ElideRight }
                        }
                    }
                    MouseArea { id: kMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: control.kachel(kachel.modelData.id) }
                }
            }
        }
    }
}
