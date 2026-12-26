import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import Nemi

// Scan-Fenster der Wache (scan_fenster.py). Daten und Klicks über `scan`; Farben kommen als Namen.
Item {
    id: fenster
    width: 860
    height: 560

    readonly property var s: scan.stand
    readonly property bool aktiv: s.zustand === "laeuft"
    readonly property string farbname: ({ laeuft: "cyan", pausiert: "warn", fertig: "ok", abgebrochen: "dim",
                                           fehler: "fehler", bereit: "cyan" })[s.zustand] || "cyan"

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }
    function hauch(name, a) {
        const c = Qt.color(f(name))
        return Qt.rgba(c.r, c.g, c.b, a)
    }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Knopf: Rectangle {
        id: kn
        property string text
        property bool voll: false
        signal geklickt()
        implicitWidth: Math.max(170, knText.implicitWidth + 40)
        implicitHeight: 46
        radius: 12
        activeFocusOnTab: true
        color: voll ? fenster.hauch("cyan", knMaus.containsMouse ? 0.5 : 0.36)
                    : (knMaus.containsMouse ? fenster.hauch("cyan", 0.16) : farbe.flaeche)
        border.color: fenster.hauch("cyan", knMaus.containsMouse || activeFocus ? 1 : 0.6)
        border.width: activeFocus ? 2 : 1.5
        scale: knMaus.pressed ? 0.95 : 1
        Behavior on color { ColorAnimation { duration: 160 } }
        Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutBack } }
        T { id: knText; anchors.centerIn: parent; text: kn.text; font.bold: true }
        MouseArea { id: knMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: kn.geklickt() }
        Keys.onReturnPressed: geklickt()
        Keys.onSpacePressed: geklickt()
    }

    // ------------------------------------------------------------------ links: Schild im Ring
    Item {
        id: ringFeld
        anchors { left: parent.left; top: parent.top; bottom: knopfReihe.top; leftMargin: 40 }
        width: 280

        Item {
            id: ring
            width: 240; height: 240
            anchors.centerIn: parent

            Rectangle {                       // Glut hinter dem Ring
                id: glut
                anchors.centerIn: parent
                width: 200; height: 200; radius: 100
                color: fenster.f(fenster.farbname)
                visible: false
            }
            MultiEffect {
                source: glut; anchors.fill: glut
                blurEnabled: true; blur: 1.0; blurMax: 64
                opacity: fenster.aktiv ? 0.45 : 0.22
                Behavior on opacity { NumberAnimation { duration: 400 } }
            }

            Canvas {                          // Spur und Fortschritt
                id: spur
                anchors.fill: parent
                property real anteil: fenster.s.anteil !== undefined ? fenster.s.anteil : -1
                property color tinte: fenster.f(fenster.farbname)
                onAnteilChanged: requestPaint()
                onTinteChanged: requestPaint()
                onPaint: {
                    const c = getContext("2d"), m = width / 2, r = m - 10
                    c.reset()
                    c.lineWidth = 6
                    c.strokeStyle = fenster.hauch("blass", 0.25)
                    c.beginPath(); c.arc(m, m, r, 0, 2 * Math.PI); c.stroke()
                    if (anteil >= 0) {
                        c.lineWidth = 10; c.lineCap = "round"
                        c.strokeStyle = tinte
                        c.beginPath(); c.arc(m, m, r, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * Math.max(0.01, anteil)); c.stroke()
                    }
                }
            }

            Canvas {                          // kreisende Bögen, solange der Scan läuft
                id: kreis
                anchors.fill: parent
                visible: fenster.aktiv || fenster.s.zustand === "pausiert"
                property color tinte: fenster.f(fenster.farbname)
                onTinteChanged: requestPaint()
                onPaint: {
                    const c = getContext("2d"), m = width / 2, r = m - 26
                    c.reset()
                    c.lineWidth = 4; c.lineCap = "round"
                    for (let i = 0; i < 3; i++) {
                        c.strokeStyle = Qt.rgba(tinte.r, tinte.g, tinte.b, 0.85 - i * 0.22)
                        const a = i * 2 * Math.PI / 3
                        c.beginPath(); c.arc(m, m, r, a, a + 0.9); c.stroke()
                    }
                }
                RotationAnimation on rotation {
                    running: fenster.aktiv
                    from: 0; to: 360; duration: 2400; loops: Animation.Infinite
                }
            }

            Canvas {                          // das Schild der Wache
                id: schild
                width: 104; height: 120
                anchors.centerIn: parent
                property color tinte: fenster.f(fenster.farbname)
                onTinteChanged: requestPaint()
                onPaint: {
                    const c = getContext("2d"), w = width, h = height
                    c.reset()
                    c.beginPath()
                    c.moveTo(w / 2, h * 0.04); c.lineTo(w - w * 0.07, h * 0.19)
                    c.bezierCurveTo(w - w * 0.07, h * 0.62, w / 2 + w * 0.14, h * 0.87, w / 2, h * 0.96)
                    c.bezierCurveTo(w / 2 - w * 0.14, h * 0.87, w * 0.07, h * 0.62, w * 0.07, h * 0.19)
                    c.closePath()
                    c.fillStyle = Qt.rgba(tinte.r, tinte.g, tinte.b, 0.22); c.fill()
                    c.lineWidth = 3; c.strokeStyle = tinte; c.stroke()
                }
                SequentialAnimation on scale {
                    running: fenster.aktiv
                    loops: Animation.Infinite
                    NumberAnimation { from: 1; to: 1.06; duration: 900; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 1.06; to: 1; duration: 900; easing.type: Easing.InOutSine }
                }
                T { anchors.centerIn: parent; anchors.verticalCenterOffset: -4; text: fenster.s.zeichen || ""; font.pixelSize: Math.round(38 * schrift.faktor) }
            }
        }
        T {
            anchors { top: ring.bottom; topMargin: 14; horizontalCenter: ring.horizontalCenter }
            visible: fenster.s.anteil >= 0
            text: Math.round((fenster.s.anteil || 0) * 100) + " %"
            color: fenster.f(fenster.farbname); font.bold: true; font.pixelSize: Math.round(18 * schrift.faktor)
        }
    }

    // ------------------------------------------------------------------ rechts: Stand und Zahlen
    Flickable {
        anchors { left: ringFeld.right; right: parent.right; top: parent.top; bottom: knopfReihe.top
                  leftMargin: 36; rightMargin: 44; topMargin: 40; bottomMargin: 16 }
        contentHeight: rechts.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: rechts
            width: parent.width
            spacing: 12
            T { text: (fenster.s.titel || "").toUpperCase(); color: fenster.f("cyan"); font.pixelSize: Math.round(13 * schrift.faktor); font.bold: true; font.letterSpacing: 2 }
            T { objectName: "kopf"; text: fenster.s.kopf || ""; font.pixelSize: Math.round(40 * schrift.faktor); font.bold: true }
            T { width: parent.width; visible: text !== ""; text: fenster.s.unter || ""; color: farbe.dim; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight }
            Rectangle { width: parent.width; height: 1; color: farbe.rand }
            Repeater {
                model: fenster.s.zahlen || []
                delegate: Item {
                    required property var modelData
                    width: rechts.width; height: 26
                    T { text: modelData.titel; color: farbe.dim }
                    T { anchors.right: parent.right; text: modelData.wert; font.bold: true; color: fenster.f(modelData.farbe) }
                }
            }
            Rectangle { width: parent.width; height: 1; color: farbe.rand; visible: (fenster.s.funde || []).length > 0 }
            Repeater {
                model: fenster.s.funde || []
                delegate: Column {
                    required property var modelData
                    width: rechts.width
                    spacing: 1
                    T { width: parent.width; text: modelData.text; elide: Text.ElideRight }
                    T { width: parent.width; text: modelData.unter; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor); elide: Text.ElideMiddle }
                }
            }
            T { visible: (fenster.s.mehr || 0) > 0; text: "… und " + fenster.s.mehr + " weitere im Bericht"; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }
            T { width: parent.width; visible: text !== ""; text: fenster.s.meldung || ""; color: fenster.f("cyan"); wrapMode: Text.WordWrap }
        }
    }

    // ------------------------------------------------------------------ unten: Knöpfe
    Row {
        id: knopfReihe
        anchors { bottom: parent.bottom; bottomMargin: 30; horizontalCenter: parent.horizontalCenter }
        spacing: 18
        Repeater {
            model: fenster.s.knoepfe || []
            delegate: Knopf {
                required property var modelData
                required property int index
                objectName: "knopf_" + modelData.was
                text: modelData.text
                voll: index === 0 && (modelData.was === "starten" || modelData.was === "weiter")
                onGeklickt: scan.knopf(modelData.was)
            }
        }
    }
}
