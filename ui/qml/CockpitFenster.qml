import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Shapes
import Nemi

// Cockpit (cockpit_quick.py): Live-Werte der Sitzung, jede Sekunde neu. Daten und Klicks über `cockpit`.
Item {
    id: fenster
    width: 420
    height: 780
    readonly property var w: cockpit.werte

    readonly property color tuerkis: "#3ddbc8"
    readonly property color orange: "#f5a54a"
    readonly property color pink: "#f472b6"
    readonly property color gold: "#f2c94c"
    readonly property color blau: "#60a5fa"

    Rectangle { anchors.fill: parent; color: farbe.grund }

    // Runde Anzeige: Bogen gleitet zum Wert
    component Ring: Item {
        id: ring
        property real wert: 0
        property color ton: fenster.tuerkis
        property string oben
        property string unten
        property string titel
        property real angezeigt: wert
        Behavior on angezeigt { NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
        Behavior on ton { ColorAnimation { duration: 400 } }
        width: 140; height: 160
        Shape {
            id: bogen
            width: 120; height: 120
            anchors.horizontalCenter: parent.horizontalCenter
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: farbe.flaeche_hell; strokeWidth: 10; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                PathAngleArc { centerX: 60; centerY: 60; radiusX: 52; radiusY: 52; startAngle: 135; sweepAngle: 270 }
            }
            ShapePath {
                strokeColor: ring.ton; strokeWidth: 10; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                PathAngleArc { centerX: 60; centerY: 60; radiusX: 52; radiusY: 52; startAngle: 135
                               sweepAngle: Math.max(0.5, 270 * Math.max(0, Math.min(1, ring.angezeigt))) }
            }
        }
        Column {
            anchors.centerIn: bogen
            T { anchors.horizontalCenter: parent.horizontalCenter; text: ring.oben; font.bold: true; font.pixelSize: Math.round(17 * schrift.faktor) }
            T { anchors.horizontalCenter: parent.horizontalCenter; text: ring.unten; color: farbe.dim; font.pixelSize: Math.round(11 * schrift.faktor) }
        }
        T { anchors { horizontalCenter: parent.horizontalCenter; top: bogen.bottom; topMargin: -6 } text: ring.titel; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor) }
    }

    component Balken: Rectangle {
        id: balken
        property real wert: 0
        property color ton: fenster.tuerkis
        height: 12; radius: 6
        color: farbe.flaeche_hell
        Rectangle {
            height: parent.height; radius: 6
            width: Math.max(parent.height, parent.width * Math.max(0, Math.min(1, balken.wert)))
            color: balken.ton
            Behavior on width { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
            Behavior on color { ColorAnimation { duration: 400 } }
        }
    }

    component Fach: Karte {
        id: fach
        property string titel
        property color ton: farbe.text
        property bool sichtbar: true
        default property alias inhalt: spalte.data
        signal geklickt()
        property bool klickbar: false
        hebtSich: klickbar
        width: parent ? parent.width : 300
        height: sichtbar ? spalte.implicitHeight + 24 : 0
        opacity: sichtbar ? 1 : 0
        visible: opacity > 0.01
        clip: true
        Behavior on opacity { NumberAnimation { duration: 300 } }
        Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        Column {
            id: spalte
            x: 14; y: 12; width: parent.width - 28
            spacing: 8
            T { text: fach.titel; color: fach.ton; font.bold: true; font.pixelSize: Math.round(16 * schrift.faktor) }
        }
        MouseArea { anchors.fill: parent; enabled: fach.klickbar; cursorShape: Qt.PointingHandCursor; onClicked: fach.geklickt() }
    }

    Item {
        id: kopf
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
        height: 36
        T { anchors.verticalCenter: parent.verticalCenter; text: "🧭 NemiCLI Cockpit"; font.pixelSize: Math.round(19 * schrift.faktor); font.bold: true }
        Rectangle {
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            width: pinText.implicitWidth + 22; height: 30; radius: 9
            color: "transparent"
            border.color: cockpit.oben ? farbe.cyan : farbe.rand
            T { id: pinText; anchors.centerIn: parent; text: "📌 oben"; font.pixelSize: Math.round(13 * schrift.faktor); color: cockpit.oben ? farbe.cyan : farbe.dim }
            ToolTip.visible: pinMaus.containsMouse; ToolTip.delay: 400; ToolTip.text: "Immer im Vordergrund"
            MouseArea { id: pinMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: cockpit.obenUmschalten(!cockpit.oben) }
        }
    }

    Flickable {
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: fuss.top; margins: 12; topMargin: 10 }
        contentHeight: faecher.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        Column {
            id: faecher
            width: parent.width
            spacing: 10

            Fach {
                titel: "🎮 Grafikkarte"; ton: fenster.tuerkis
                Row {
                    visible: !!fenster.w.gpu.da
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 18
                    Ring { titel: "VRAM"; wert: fenster.w.gpu.vram || 0; ton: fenster.w.gpu.vram_farbe || fenster.tuerkis
                           oben: Math.round((fenster.w.gpu.vram || 0) * 100) + " %"; unten: fenster.w.gpu.vram_text || "" }
                    Ring { titel: "Last"; wert: fenster.w.gpu.last || 0; ton: fenster.tuerkis
                           oben: fenster.w.gpu.last_text || ""; unten: fenster.w.gpu.temp || "" }
                }
                T { width: parent.width; text: fenster.w.gpu.name || ""; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor); elide: Text.ElideRight }
            }

            Fach {
                titel: "⚡ Tempo"; ton: fenster.orange
                Item {
                    width: parent.width; height: 34
                    T { anchors.verticalCenter: parent.verticalCenter; text: fenster.w.tempo.text; font.pixelSize: Math.round(14 * schrift.faktor) }
                    Row {
                        anchors { right: parent.right; bottom: parent.bottom }
                        spacing: 3
                        Repeater {
                            model: fenster.w.tempo.verlauf
                            delegate: Rectangle {
                                required property real modelData
                                width: 6; radius: 2
                                height: Math.max(2, modelData * 30)
                                anchors.bottom: parent.bottom
                                color: fenster.tuerkis
                                Behavior on height { NumberAnimation { duration: 400; easing.type: Easing.OutBack } }
                            }
                        }
                    }
                }
            }

            Fach {
                titel: "🧠 Kontext"; ton: fenster.pink
                Row {
                    width: parent.width
                    spacing: 10
                    Balken { width: parent.width - kontextText.width - 10; anchors.verticalCenter: parent.verticalCenter
                             wert: fenster.w.kontext.anteil; ton: fenster.w.kontext.farbe }
                    T { id: kontextText; text: fenster.w.kontext.text; font.pixelSize: Math.round(14 * schrift.faktor) }
                }
                T { width: parent.width; visible: text !== ""; text: fenster.w.kontext.modell; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor); elide: Text.ElideRight }
            }

            Fach {
                titel: "⏳ Im Hintergrund"; ton: fenster.gold
                sichtbar: !!fenster.w.hg.sichtbar
                T { width: parent.width; wrapMode: Text.WordWrap; text: fenster.w.hg.text; font.pixelSize: Math.round(14 * schrift.faktor) }
                T { width: parent.width; visible: text !== ""; wrapMode: Text.WordWrap; text: fenster.w.hg.stand; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor) }
                Balken { width: parent.width; visible: fenster.w.hg.anteil >= 0; wert: Math.max(0, fenster.w.hg.anteil); ton: farbe.lila }
            }

            Fach {
                titel: fenster.w.todo.titel; ton: farbe.lila
                sichtbar: !!fenster.w.todo.sichtbar
                T { width: parent.width; wrapMode: Text.WordWrap; text: fenster.w.todo.text; font.pixelSize: Math.round(14 * schrift.faktor) }
            }

            Fach {
                titel: "🛡 Wache"; ton: fenster.blau
                sichtbar: !!fenster.w.wache.sichtbar
                klickbar: true
                onGeklickt: cockpit.klick("wache")
                T { width: parent.width; wrapMode: Text.WordWrap; text: fenster.w.wache.text; font.pixelSize: Math.round(14 * schrift.faktor) }
                T { text: "Klick öffnet das Wache-Fenster"; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor) }
            }
        }
    }

    T {
        id: fuss
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
        text: "F3 im Terminal öffnet und schließt das Fenster"; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor)
    }
}
