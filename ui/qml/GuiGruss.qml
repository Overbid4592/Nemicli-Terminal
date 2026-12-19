import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import Nemi
import Steuer

// Gruß des leeren Chats (gui_quick.py): Profilbild der Persönlichkeit (ohne Bild das Glut-Zeichen), Datum und
// Uhrzeit, der Gruß zur Tageszeit und darunter ein Satz, den die Persönlichkeit selbst geschrieben hat (Klick =
// nächster; im Work-Modus, was er kann). Durchsichtig – die Aurora malt das Fenster dahinter.
// Daten: gui.gruss, gui.leiste.nutzer, gui.leiste.bild.
Item {
    id: gruss
    width: 900
    height: 280
    readonly property real f: schrift.faktor
    readonly property var g: gui.gruss
    readonly property bool work: g.modus === "work"
    readonly property color glut: farbe.cyan
    property date jetzt: new Date()

    Timer { interval: 1000; running: gruss.visible; repeat: true; onTriggered: gruss.jetzt = new Date() }

    function tageszeit(stunde) {
        return stunde < 5 ? "Gute Nacht" : stunde < 11 ? "Guten Morgen" : stunde < 18 ? "Guten Tag" : "Guten Abend"
    }
    readonly property string nutzer: gui.leiste.nutzer !== "Du" ? gui.leiste.nutzer : ""

    Column {
        id: inhalt
        anchors.centerIn: parent
        width: parent.width - 40
        spacing: Math.round(12 * gruss.f)

        Item {                                         // Profilbild oder Glut-Zeichen: Schein, atmet
            id: zeichen
            anchors.horizontalCenter: parent.horizontalCenter
            readonly property bool mitBild: profil.bereit
            width: Math.round((mitBild ? 108 : 64) * gruss.f)
            height: width
            Behavior on width { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }
            Rectangle {                                // Schein unter dem Bild: eigene Ebene, nie um die Bildmaske
                anchors.fill: parent
                visible: zeichen.mitBild
                radius: width / 2
                color: gruss.glut
                layer.enabled: true
                layer.effect: MultiEffect {
                    shadowEnabled: true
                    shadowColor: gruss.glut
                    shadowOpacity: 0.55
                    shadowBlur: 1.0
                    shadowVerticalOffset: Math.round(6 * gruss.f)
                }
            }
            Portraet {
                id: profil
                anchors.fill: parent
                url: gui.leiste.bild
                ring: Math.max(2, Math.round(3 * gruss.f))
            }
            Rectangle {
                visible: !zeichen.mitBild
                anchors.fill: parent
                radius: Math.round(20 * gruss.f)
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: farbe.cyan }
                    GradientStop { position: 1; color: farbe.lila }
                }
                layer.enabled: true
                layer.effect: MultiEffect {
                    shadowEnabled: true
                    shadowColor: gruss.glut
                    shadowOpacity: 0.6
                    shadowBlur: 1.0
                    shadowVerticalOffset: Math.round(8 * gruss.f)
                }
            }
            Ikon { anchors.centerIn: parent; name: "spark"; ton: "white"; visible: !zeichen.mitBild
                   width: Math.round(30 * gruss.f); height: width }
            SequentialAnimation on scale {
                running: gruss.visible && gruss.Window.active
                loops: Animation.Infinite
                NumberAnimation { from: 1; to: 1.05; duration: 2000; easing.type: Easing.InOutSine }
                NumberAnimation { from: 1.05; to: 1; duration: 2000; easing.type: Easing.InOutSine }
            }
        }

        Rectangle {                                    // Datum und Uhrzeit
            anchors.horizontalCenter: parent.horizontalCenter
            width: zeitZeile.implicitWidth + 28
            height: Math.round(30 * gruss.f)
            radius: height / 2
            color: "transparent"
            border.width: 1
            border.color: farbe.rand
            Rectangle { anchors.fill: parent; radius: parent.radius; color: farbe.flaeche; opacity: 0.7 }
            Row {
                id: zeitZeile
                anchors.centerIn: parent
                spacing: 8
                TX { text: gruss.jetzt.toLocaleDateString(Qt.locale("de_DE"), "dddd, d. MMMM"); gr: 13.5
                     color: farbe.dim }
                TX { text: "·"; gr: 13.5; color: farbe.blass }
                TX { text: Qt.formatTime(gruss.jetzt, "hh:mm"); gr: 13.5; font.weight: Font.DemiBold }
            }
        }

        Item {                                         // Gruß, der Name im Verlauf
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(parent.width, kopfZeile.implicitWidth)
            height: kopfZeile.implicitHeight
            Row {
                id: kopfZeile
                anchors.horizontalCenter: parent.horizontalCenter
                TX {
                    id: anrede
                    text: gruss.work ? gruss.g.gruss
                                     : gruss.tageszeit(gruss.jetzt.getHours()) + (gruss.nutzer !== "" ? ", " : "")
                    gr: 36
                    font.bold: true
                }
                Item {
                    visible: !gruss.work && gruss.nutzer !== ""
                    width: nameText.implicitWidth
                    height: nameText.implicitHeight
                    TX { id: nameText; text: gruss.nutzer; gr: 36; font.bold: true; visible: false; layer.enabled: true }
                    Rectangle {
                        id: nameVerlauf
                        anchors.fill: parent
                        visible: false
                        layer.enabled: true
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: farbe.cyan }
                            GradientStop { position: 1; color: farbe.lila }
                        }
                    }
                    MultiEffect {
                        anchors.fill: parent
                        source: nameVerlauf
                        maskEnabled: true
                        maskSource: nameText
                        maskThresholdMin: 0.5
                        maskSpreadAtMin: 1.0
                    }
                }
            }
        }

        TX {                                           // ihr eigener Satz – Klick: der nächste
            id: spruch
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(parent.width, Math.round(660 * gruss.f))
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            readonly property bool eigen: !gruss.work && gruss.g.spruch !== ""
            text: eigen ? gruss.g.spruch
                : gruss.work ? "Work: alle Werkzeuge – Dateien, Web und System. Nachfragen erscheinen als Karte."
                             : "Chat: Gespräch mit Bildern und Gedächtnis."
            gr: 17
            color: gruss.work ? farbe.cyan : spruchMaus.containsMouse ? farbe.text : farbe.dim
            transform: Translate { id: spruchVersatz }
            Behavior on color { ColorAnimation { duration: 200 } }
            ToolTip.visible: spruchMaus.containsMouse && eigen
            ToolTip.delay: 900
            ToolTip.text: "Klick: noch ein Satz von " + gruss.g.name
            MouseArea {
                id: spruchMaus
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: spruch.eigen ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: if (spruch.eigen) gui.neuerSpruch()
            }
        }
    }

    // Neuer Satz oder Wechsel Chat/Work: sanft neu einblenden
    Connections {
        target: gui
        function onGrussGeaendert() { einblenden.restart() }
    }
    ParallelAnimation {
        id: einblenden
        NumberAnimation { target: spruch; property: "opacity"; from: 0; to: 1; duration: 450; easing.type: Easing.OutCubic }
        NumberAnimation { target: spruchVersatz; property: "y"; from: 6; to: 0; duration: 450; easing.type: Easing.OutCubic }
    }
}
