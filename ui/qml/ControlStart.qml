import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import QtQuick.Layouts
import Nemi
import Steuer

// Startseite des Controllcenters (control_quick.py): Gruß, großes Eingabefeld für die KI (fliegt beim ersten
// Klick als Kugel nach unten rechts), Aufträge, Lage mit Lösung,
// Schnellzugriff als Kacheln mit lebenden Werten.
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

    Flickable {                                        // rollt nur, wenn das Fenster zu niedrig ist
        id: rolle
        anchors.fill: parent
        contentHeight: Math.max(height, inhalt.height + 40)
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar { policy: rolle.interactive ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }

    Column {
        id: inhalt
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.max(20, (rolle.height - height) * 0.42)
        width: Math.min(rolle.width - 60, Math.round(840 * start.f))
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
        Item { width: 1; height: Math.round(8 * start.f) }

        Rectangle {                                    // Lage: alles gut oder was zu tun ist, Lösung daneben
            id: lageKarte
            readonly property var lage: control.lage
            readonly property color ton: lage.stufe === "ok" ? farbe.ok : lage.stufe === "fehler" ? farbe.fehler
                                         : lage.stufe === "warn" ? farbe.warn : farbe.rand
            width: parent.width
            height: lageInhalt.height + Math.round(28 * start.f)
            radius: 18
            color: farbe.flaeche
            border.width: 1
            border.color: Qt.alpha(ton, 0.55)
            Behavior on height { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
            Behavior on border.color { ColorAnimation { duration: 300 } }
            Column {
                id: lageInhalt
                x: Math.round(18 * start.f)
                y: Math.round(14 * start.f)
                width: parent.width - 2 * x
                spacing: Math.round(9 * start.f)
                Item {
                    width: parent.width
                    height: lageTitel.height
                    Rectangle {
                        id: punkt
                        width: Math.round(11 * start.f); height: width; radius: width / 2
                        anchors.verticalCenter: parent.verticalCenter
                        color: lageKarte.ton
                    }
                    TX { id: lageTitel; anchors { left: punkt.right; leftMargin: 10 }
                         text: lageKarte.lage.titel; gr: 17; font.bold: true }
                    TX {
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        text: lageKarte.lage.mehr || lageKarte.lage.satz
                        gr: 12
                        color: satzMaus.containsMouse ? farbe.cyan : farbe.dim
                        MouseArea { id: satzMaus; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor; onClicked: control.gesundheit() }
                    }
                }
                Repeater {
                    model: lageKarte.lage.punkte
                    delegate: Rectangle {
                        id: aufgabe
                        required property var modelData
                        width: lageInhalt.width
                        height: Math.max(aufgabeText.height, loesen.height) + Math.round(14 * start.f)
                        radius: 12
                        color: farbe.flaeche_hell
                        Column {
                            id: aufgabeText
                            anchors { left: parent.left; leftMargin: 14; right: loesen.left; rightMargin: 12
                                      verticalCenter: parent.verticalCenter }
                            TX { width: parent.width; text: aufgabe.modelData.bereich; gr: 13.5; font.bold: true }
                            TX { width: parent.width; text: aufgabe.modelData.text; gr: 12.5; color: farbe.dim
                                 wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight }
                        }
                        Knopf {
                            id: loesen
                            anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            visible: titel !== ""
                            width: visible ? implicitWidth : 0
                            titel: aufgabe.modelData.loesung.knopf
                            akzent: true
                            enabled: !lageKarte.lage.arbeitet
                            onGeklickt: control.beheben(aufgabe.modelData.nr)
                        }
                    }
                }
                TX { visible: text !== ""; width: parent.width; text: lageKarte.lage.meldung; gr: 12.5
                     color: farbe.dim; wrapMode: Text.WordWrap }
                Flow {
                    width: parent.width
                    spacing: Math.round(20 * start.f)
                    visible: control.fakten.length > 0
                    Repeater {
                        model: control.fakten
                        delegate: Row {
                            id: fakt
                            required property var modelData
                            required property int index
                            spacing: 7
                            TX { text: fakt.modelData.zeichen; gr: 13 }
                            TX {
                                text: fakt.modelData.text; gr: 12.5
                                color: faktMaus.containsMouse ? farbe.cyan : farbe.dim
                                MouseArea { id: faktMaus; anchors.fill: parent; hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor; onClicked: control.fakt(fakt.index) }
                            }
                        }
                    }
                }
            }
        }
        Item { width: 1; height: Math.round(8 * start.f) }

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
                model: control.kacheln
                delegate: Rectangle {
                    id: kachel
                    required property var modelData
                    required property int index
                    readonly property var wert: control.werte[modelData.id] || { text: modelData.text, balken: -1 }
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
                            TX { width: parent.width; text: kachel.wert.text; gr: 12; color: farbe.dim; elide: Text.ElideRight }
                            Item { width: 1; height: 4; visible: kachel.wert.balken >= 0 }
                            Rectangle {                  // Auslastung
                                visible: kachel.wert.balken >= 0
                                width: parent.width; height: 5; radius: 2.5
                                color: farbe.flaeche_hoch
                                Rectangle {
                                    width: parent.width * Math.max(0, kachel.wert.balken); height: parent.height; radius: 2.5
                                    color: kachel.wert.balken > 0.9 ? farbe.warn : farbe.lila
                                    Behavior on width { NumberAnimation { duration: 500; easing.type: Easing.OutCubic } }
                                }
                            }
                        }
                    }
                    MouseArea { id: kMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: control.kachel(kachel.modelData.id) }
                }
            }
        }
    }
    }
}
