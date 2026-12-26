import QtQuick
import QtQuick.Controls.Basic
import Nemi

// Kern-Fenster (kern_quick.py): der Kern-Stand als JSON, eingefärbt; Daten und Klicks über `kern`.
Item {
    id: fenster
    width: 820
    height: 700
    readonly property var st: kern.stand

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    Column {
        id: kopf
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 22 }
        spacing: 10
        Item {
            width: parent.width; height: 42
            T { anchors.verticalCenter: parent.verticalCenter; text: fenster.st.kopf; font.pixelSize: Math.round(26 * schrift.faktor); font.bold: true }
            Rectangle {
                visible: fenster.st.gesperrt !== null && fenster.st.gesperrt !== undefined
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                readonly property color ton: fenster.st.gesperrt ? farbe.ok : farbe.warn
                width: sperrText.implicitWidth + 30; height: 36; radius: 18
                color: Qt.rgba(ton.r, ton.g, ton.b, 0.16)
                border.color: Qt.rgba(ton.r, ton.g, ton.b, 0.7)
                T { id: sperrText; anchors.centerIn: parent; font.bold: true
                    text: fenster.st.gesperrt ? "🔒 gesperrt" : "🔓 offen" }
            }
        }
        T { width: parent.width; visible: text !== ""; text: fenster.st.sperre; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
        Karte {
            id: hilfe
            hebtSich: false
            width: parent.width
            property bool offen: false
            height: hilfeKopf.height + (offen ? hilfeText.implicitHeight + 12 : 0) + 16
            clip: true
            Behavior on height { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
            T { id: hilfeKopf; x: 16; y: 8; height: 24; verticalAlignment: Text.AlignVCenter
                text: (hilfe.offen ? "▾" : "▸") + "  Was steht wo?"; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
            T { id: hilfeText; x: 16; y: 40; width: parent.width - 32; wrapMode: Text.WordWrap
                text: fenster.st.hilfe; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: hilfe.offen = !hilfe.offen }
        }
    }

    Rectangle {
        id: rahmen
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: unten.top; margins: 22; topMargin: 14; bottomMargin: 12 }
        radius: rund.mittel
        color: farbe.flaeche
        border.width: editor.activeFocus ? 2 : 1
        border.color: editor.activeFocus ? farbe.cyan : farbe.rand
        Behavior on border.color { ColorAnimation { duration: 180 } }

        ScrollView {
            anchors { fill: parent; margins: 2 }
            TextArea {
                id: editor
                font.family: "Cascadia Mono"
                font.pixelSize: Math.round(14 * schrift.faktor)
                color: farbe.text
                selectionColor: Qt.alpha(farbe.lila, 0.5)
                selectedTextColor: farbe.text
                wrapMode: TextArea.Wrap
                selectByMouse: true
                persistentSelection: true
                padding: 14
                background: null
                readOnly: !fenster.st.verbunden
                Component.onCompleted: kern.faerben(textDocument)
                onTextChanged: kern.textGeaendert(text)
            }
        }
        Connections {
            target: kern
            function onTextNeu(text) { editor.text = text }
        }
    }

    Item {
        id: unten
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 22 }
        height: 48
        T { anchors { left: parent.left; right: knoepfe.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            text: fenster.st.status; color: fenster.f(fenster.st.status_farbe); wrapMode: Text.WordWrap; font.pixelSize: Math.round(13 * schrift.faktor) }
        Row {
            id: knoepfe
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            spacing: 10
            WellenKnopf { text: "↻  Neu laden"; grundfarbe: farbe.flaeche_hoch; enabled: fenster.st.verbunden; onGeklickt: kern.neuLaden() }
            WellenKnopf {
                text: (fenster.st.ungespeichert ? "● " : "") + "💾  Speichern"
                enabled: fenster.st.verbunden
                onGeklickt: kern.speichern()
                SequentialAnimation on scale {
                    running: fenster.st.ungespeichert; loops: Animation.Infinite
                    NumberAnimation { to: 1.04; duration: 700; easing.type: Easing.InOutSine }
                    NumberAnimation { to: 1.0; duration: 700; easing.type: Easing.InOutSine }
                }
            }
        }
    }
}
