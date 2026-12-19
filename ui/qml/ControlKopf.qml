import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi
import Steuer

// Kopfleiste des Controllcenters (control_quick.py): Logo, Suche über alle Befehle, Schriftgröße A−/A+.
Rectangle {
    id: kopf
    width: 1400
    height: 72
    color: farbe.leiste
    readonly property real f: schrift.faktor
    readonly property var k: control.kopf

    Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: farbe.rand }

    RowLayout {
        anchors { fill: parent; leftMargin: Math.round(18 * kopf.f); rightMargin: Math.round(18 * kopf.f) }
        spacing: Math.round(14 * kopf.f)

        Rectangle {                                    // Logo: Verlauf Lila → Cyan, atmet ganz leicht
            id: logo
            Layout.preferredWidth: Math.round(42 * kopf.f)
            Layout.preferredHeight: Layout.preferredWidth
            radius: width * 0.36
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: farbe.lila }
                GradientStop { position: 1; color: farbe.cyan }
            }
            SequentialAnimation on scale {
                running: logo.Window.active            // nur im aktiven Fenster
                loops: Animation.Infinite
                NumberAnimation { from: 1; to: 1.05; duration: 2400; easing.type: Easing.InOutSine }
                NumberAnimation { from: 1.05; to: 1; duration: 2400; easing.type: Easing.InOutSine }
            }
            TX { anchors.centerIn: parent; text: "🎛"; gr: 19 }
        }
        Column {
            spacing: 0
            TX { text: "Nemi Controllcenter"; gr: 17; font.bold: true }
            TX { text: "alle Befehle und Einstellungen"; gr: 11.5; color: farbe.cyan }
        }
        Item { Layout.preferredWidth: Math.round(20 * kopf.f) }

        TextField {
            id: suche
            objectName: "suche"
            Layout.fillWidth: true
            Layout.maximumWidth: Math.round(760 * kopf.f)
            Layout.alignment: Qt.AlignVCenter
            implicitHeight: Math.round(42 * kopf.f)
            leftPadding: Math.round(40 * kopf.f)
            rightPadding: Math.round(70 * kopf.f)
            color: farbe.text
            placeholderText: "Befehl oder Einstellung suchen …  z. B. „emoji“, „/theme“, „dunkel“"
            placeholderTextColor: farbe.blass
            font.family: schrift.familie
            font.pixelSize: Math.round(13.5 * kopf.f)
            selectByMouse: true
            background: Rectangle {
                radius: height / 2
                color: farbe.flaeche
                border.width: suche.activeFocus ? 1.5 : 1
                border.color: suche.activeFocus ? farbe.lila : (sucheMaus.containsMouse ? farbe.blass : farbe.rand)
                Behavior on border.color { ColorAnimation { duration: 160 } }
                Rectangle {                            // weicher Schein, solange gesucht wird
                    anchors.fill: parent
                    anchors.margins: -4
                    radius: height / 2
                    color: "transparent"
                    border.width: 3
                    border.color: Qt.alpha(farbe.lila, 0.22)
                    opacity: suche.activeFocus ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 200 } }
                }
                TX { x: Math.round(15 * kopf.f); anchors.verticalCenter: parent.verticalCenter; text: "🔍"; gr: 13
                     opacity: suche.activeFocus ? 1 : 0.7 }
                Rectangle {
                    anchors { right: parent.right; rightMargin: Math.round(10 * kopf.f); verticalCenter: parent.verticalCenter }
                    width: tasten.implicitWidth + 14
                    height: tasten.implicitHeight + 6
                    radius: 6
                    color: farbe.flaeche_hell
                    border.width: 1
                    border.color: farbe.rand
                    visible: suche.text === ""
                    TX { id: tasten; anchors.centerIn: parent; text: "Strg+K"; gr: 10.5; color: farbe.blass }
                }
                MouseArea { id: sucheMaus; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
            }
            onTextEdited: control.suchen(text)
            Keys.onEscapePressed: (ev) => { ev.accepted = false }     // ESC gilt dem ganzen Fenster
            Connections {
                target: control
                function onSucheNeu(wert) { if (suche.text !== wert) suche.text = wert }
                function onSucheFokus() { suche.forceActiveFocus(); suche.selectAll() }
            }
        }
        Item { Layout.fillWidth: true; Layout.minimumWidth: 0 }

        Rectangle {                                    // Schriftgröße des Controllcenters
            Layout.alignment: Qt.AlignVCenter
            implicitWidth: pille.implicitWidth + 12
            implicitHeight: Math.round(38 * kopf.f)
            radius: height / 2
            color: farbe.flaeche
            border.width: 1
            border.color: farbe.rand
            Row {
                id: pille
                anchors.centerIn: parent
                spacing: 4
                Knopf { titel: "A−"; tipp: "Schrift kleiner"; enabled: kopf.k.kleiner
                        implicitHeight: Math.round(28 * kopf.f); radius: height / 2; onGeklickt: control.schrift(-1) }
                TX { anchors.verticalCenter: parent.verticalCenter; width: Math.round(46 * kopf.f)
                     horizontalAlignment: Text.AlignHCenter; text: kopf.k.px + " px"; gr: 11.5; color: farbe.blass }
                Knopf { titel: "A+"; tipp: "Schrift größer"; enabled: kopf.k.groesser
                        implicitHeight: Math.round(28 * kopf.f); radius: height / 2; onGeklickt: control.schrift(1) }
            }
        }
    }
}
