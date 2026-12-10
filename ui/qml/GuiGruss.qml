import QtQuick
import QtQuick.Effects
import Nemi
import Steuer

// Gruß über der Eingabe, solange der Chat leer ist (gui_quick.py): Lichthof, Zeichen der Persönlichkeit, Gruß und
// was der Modus kann. Durchsichtig über dem Fenster. Daten: gui.gruss.
Item {
    id: gruss
    width: 900
    height: 210
    readonly property real f: schrift.faktor
    readonly property var g: gui.gruss
    readonly property bool work: g.modus === "work"

    Rectangle {                                        // Lichthof, atmet langsam
        width: Math.min(parent.width - 160, Math.round(620 * gruss.f))
        height: parent.height * 0.38                  // mit der Unschärfe bleibt der Rand im Widget
        anchors.centerIn: parent
        radius: height / 2
        opacity: 0.16
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 0.35; color: gruss.work ? farbe.cyan : farbe.lila }
            GradientStop { position: 0.65; color: gruss.work ? farbe.lila : farbe.cyan }
            GradientStop { position: 1; color: "transparent" }
        }
        layer.enabled: true
        layer.effect: MultiEffect { blurEnabled: true; blur: 1.0; blurMax: 64 }
        SequentialAnimation on opacity {
            loops: Animation.Infinite
            NumberAnimation { from: 0.1; to: 0.2; duration: 3600; easing.type: Easing.InOutSine }
            NumberAnimation { from: 0.2; to: 0.1; duration: 3600; easing.type: Easing.InOutSine }
        }
    }

    Column {
        id: inhalt
        anchors.centerIn: parent
        width: parent.width - 40
        spacing: Math.round(10 * gruss.f)

        Item {                                         // Zeichen der Persönlichkeit: Verlaufsring, atmet
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.round(62 * gruss.f)
            height: width
            Rectangle {
                id: ring
                anchors.fill: parent
                radius: width / 2
                rotation: 0
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: farbe.cyan }
                    GradientStop { position: 1; color: farbe.lila }
                }
                layer.enabled: true
                layer.effect: MultiEffect {
                    shadowEnabled: true
                    shadowColor: gruss.work ? farbe.cyan : farbe.lila
                    shadowBlur: 1.0
                    shadowOpacity: 0.55
                    shadowVerticalOffset: 0
                    shadowHorizontalOffset: 0
                }
                NumberAnimation on rotation { from: 0; to: 360; duration: 14000; loops: Animation.Infinite }
            }
            Rectangle {
                anchors.fill: parent
                anchors.margins: Math.round(3 * gruss.f)
                radius: width / 2
                color: farbe.flaeche_hoch
                TX { anchors.centerIn: parent; text: gruss.g.buchstabe; gr: 24; font.bold: true }
            }
            SequentialAnimation on scale {
                loops: Animation.Infinite
                NumberAnimation { from: 1; to: 1.05; duration: 2400; easing.type: Easing.InOutSine }
                NumberAnimation { from: 1.05; to: 1; duration: 2400; easing.type: Easing.InOutSine }
            }
        }
        TX {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: gruss.g.gruss
            gr: 24
            font.bold: true
        }
        TX {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: gruss.work ? "Work: alle Werkzeuge – Dateien, Web und System. Nachfragen erscheinen als Karte."
                             : "Chat: Gespräch mit Bildern und Gedächtnis."
            gr: 13.5
            color: gruss.work ? farbe.cyan : farbe.dim
            Behavior on color { ColorAnimation { duration: 260 } }
        }
    }

    // Beim Wechsel Chat/Work blendet der Text sanft neu ein
    Connections {
        target: gui
        function onGrussGeaendert() { einblenden.restart() }
    }
    NumberAnimation { id: einblenden; target: inhalt; property: "opacity"; from: 0.35; to: 1; duration: 320
                      easing.type: Easing.OutCubic }
}
