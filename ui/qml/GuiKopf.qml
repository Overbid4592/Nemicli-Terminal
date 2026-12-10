import QtQuick
import QtQuick.Controls.Basic
import Nemi
import Steuer

// Kopf über dem Chat (gui_quick.py): Seitenleiste aufklappen, Chat | Work, Modell und Einlese-Speicher.
// Durchsichtig – das Leuchten des Fensters scheint durch. Daten: gui.kopf, gui.leiste.offen.
Item {
    id: kopf
    width: 1100
    height: 56
    readonly property real f: schrift.faktor
    readonly property var k: gui.kopf
    readonly property var sp: k.speicher

    Knopf {
        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
        visible: !gui.leiste.offen
        titel: "☰"
        gr: 15
        tipp: "Seitenleiste aufklappen"
        implicitWidth: Math.round(36 * kopf.f)
        onGeklickt: gui.leisteOffen(true)
    }

    Rectangle {                                        // Chat | Work: der Knopf gleitet zur Wahl
        id: pille
        anchors.centerIn: parent
        width: Math.round(208 * kopf.f)
        height: Math.round(38 * kopf.f)
        radius: height / 2
        color: farbe.flaeche
        border.width: 1
        border.color: farbe.rand
        readonly property bool work: kopf.k.modus === "work"
        Rectangle {
            id: wahl
            width: parent.width / 2 - 6
            height: parent.height - 6
            y: 3
            x: pille.work ? parent.width / 2 + 3 : 3
            radius: height / 2
            color: farbe.flaeche_hoch
            Behavior on x { SpringAnimation { spring: 4; damping: 0.32; epsilon: 0.25 } }
            Rectangle {                                // Verlaufsrand
                anchors.fill: parent
                radius: height / 2
                color: "transparent"
                border.width: 1.5
                border.color: pille.work ? farbe.cyan : farbe.lila
                Behavior on border.color { ColorAnimation { duration: 220 } }
            }
        }
        Repeater {
            model: [{ id: "chat", text: "💬  Chat", tipp: "Gespräch mit Bildern und Gedächtnis" },
                    { id: "work", text: "🛠  Work", tipp: "Mit allen Werkzeugen arbeiten – Nachfragen erscheinen als Karte" }]
            Item {
                id: teil
                required property var modelData
                required property int index
                x: index * pille.width / 2
                width: pille.width / 2
                height: pille.height
                readonly property bool an: kopf.k.modus === modelData.id
                TX {
                    anchors.centerIn: parent
                    text: teil.modelData.text
                    gr: 13
                    font.bold: teil.an
                    color: teil.an || teilMaus.containsMouse ? farbe.text : farbe.dim
                    Behavior on color { ColorAnimation { duration: 160 } }
                }
                ToolTip.visible: teilMaus.containsMouse
                ToolTip.delay: 700
                ToolTip.text: modelData.tipp
                MouseArea { id: teilMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: gui.modus(teil.modelData.id) }
            }
        }
    }

    Row {
        anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
        spacing: 12
        TX {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, Math.min(implicitWidth, kopf.width / 2 - pille.width / 2 - 44
                                        - (kopf.sp.an ? speicher.width + 12 : 0)))
            elide: Text.ElideRight
            text: kopf.k.status
            gr: 11.5
            color: kopf.k.status.startsWith("●") ? farbe.fehler : farbe.blass
        }
        Rectangle {                                    // Einlese-Speicher: Aufschrift mittig, Farbe nach Füllstand
            id: speicher
            anchors.verticalCenter: parent.verticalCenter
            visible: kopf.sp.an
            width: Math.round(110 * kopf.f)
            height: Math.round(20 * kopf.f)
            radius: 6
            color: farbe.flaeche_hell
            clip: true
            Rectangle {
                width: Math.max(height, parent.width * kopf.sp.anteil)
                height: parent.height
                radius: 6
                color: kopf.sp.farbe !== "" ? kopf.sp.farbe : farbe.ok
                visible: kopf.sp.anteil > 0
                Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
            }
            TX { anchors.centerIn: parent; text: kopf.sp.text; gr: 10.5; font.bold: true; color: "#ffffff" }
            ToolTip.visible: spMaus.containsMouse
            ToolTip.delay: 400
            ToolTip.text: kopf.sp.tipp
            MouseArea { id: spMaus; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
        }
    }
}
