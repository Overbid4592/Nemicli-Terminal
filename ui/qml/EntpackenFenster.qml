import QtQuick
import QtQuick.Controls.Basic
import Nemi

// Entpacken (entpacken_quick.py): Phase, Fortschritt, Protokoll, Ergebnis. Daten und Klicks über `entpacken`.
Item {
    id: fenster
    width: 820
    height: 680
    readonly property var st: entpacken.stand

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    Column {
        id: kopf
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 22 }
        spacing: 8
        T { width: parent.width; text: fenster.st.titel; font.pixelSize: Math.round(24 * schrift.faktor); font.bold: true; elide: Text.ElideMiddle }
        T { width: parent.width; text: fenster.st.ziel; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor); elide: Text.ElideMiddle }
        T { width: parent.width; text: fenster.st.phase; color: farbe.cyan; font.bold: true; wrapMode: Text.WordWrap }

        // Fortschritt mit Verlauf und Schimmer
        Rectangle {
            id: bahn
            width: parent.width; height: 22; radius: 11
            color: farbe.flaeche
            border.color: farbe.rand
            clip: true
            Rectangle {
                id: fuellung
                height: parent.height; radius: 11
                width: Math.max(height, parent.width * fenster.st.prozent / 1000)
                visible: fenster.st.prozent > 0
                Behavior on width { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: farbe.cyan }
                    GradientStop { position: 1; color: farbe.lila }
                }
                Rectangle {
                    width: 80; height: parent.height
                    visible: !fenster.st.fertig
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.35) }
                        GradientStop { position: 1; color: "transparent" }
                    }
                    NumberAnimation on x { from: -80; to: fuellung.width; duration: 1300; loops: Animation.Infinite; running: !fenster.st.fertig }
                }
            }
            T { anchors.centerIn: parent; text: Math.round(fenster.st.prozent / 10) + " %"; font.bold: true; font.pixelSize: Math.round(12 * schrift.faktor) }
        }
        T { width: parent.width; visible: text !== ""; text: fenster.st.status; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor); elide: Text.ElideMiddle }
        T { width: parent.width; visible: text !== ""; text: fenster.st.datei; font.pixelSize: Math.round(13 * schrift.faktor); elide: Text.ElideMiddle }
    }

    Rectangle {
        id: rahmen
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: ende.top; margins: 22; topMargin: 12; bottomMargin: 12 }
        radius: rund.mittel
        color: farbe.flaeche
        border.color: farbe.rand
        ListView {
            id: protokoll
            anchors { fill: parent; margins: 10 }
            clip: true
            model: entpacken.zeilen
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            onCountChanged: Qt.callLater(positionViewAtEnd)
            delegate: Text {
                required property string zeile
                required property string ton
                required property bool fett
                width: ListView.view.width - 12
                wrapMode: Text.WrapAnywhere
                font.family: "Cascadia Mono"
                font.pixelSize: Math.round(13 * schrift.faktor)
                font.bold: fett
                color: fenster.f(ton)
                text: zeile
            }
        }
        Rectangle {
            anchors { right: parent.right; top: parent.top; margins: 8 }
            width: kopierText.implicitWidth + 18; height: 26; radius: 13
            visible: protokoll.count > 0
            color: kopierMaus.containsMouse ? farbe.flaeche_hoch : farbe.flaeche_hell
            opacity: kopierMaus.containsMouse ? 1 : 0.75
            T { id: kopierText; anchors.centerIn: parent; text: "⧉ Protokoll kopieren"; font.pixelSize: Math.round(12 * schrift.faktor); color: farbe.dim }
            MouseArea { id: kopierMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: entpacken.kopieren() }
        }
    }

    Item {
        id: ende
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 22 }
        height: (endeKarte.visible ? endeKarte.height + 12 : 0) + knoepfe.height
        Karte {
            id: endeKarte
            visible: fenster.st.fertig
            hebtSich: false
            width: parent.width
            height: endeText.implicitHeight + 26
            readonly property color ton: [0, 1, 5].indexOf(fenster.st.code) >= 0 ? farbe.ok : farbe.warn
            border.color: Qt.rgba(ton.r, ton.g, ton.b, 0.7)
            color: Qt.rgba(ton.r, ton.g, ton.b, 0.07)
            opacity: visible ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 300 } }
            T { id: endeText; x: 16; y: 13; width: parent.width - 32; wrapMode: Text.WordWrap; text: fenster.st.ende; font.bold: true }
        }
        Row {
            id: knoepfe
            anchors { right: parent.right; bottom: parent.bottom }
            spacing: 10
            WellenKnopf { visible: fenster.st.fertig && fenster.st.ordner; text: "📂  Ordner zeigen"; grundfarbe: farbe.flaeche_hoch
                          onGeklickt: entpacken.ordnerZeigen() }
            WellenKnopf { visible: !fenster.st.fertig; enabled: fenster.st.abbrechen_an; text: "✕  Abbrechen"; grundfarbe: farbe.flaeche_hoch
                          onGeklickt: entpacken.abbrechen() }
            WellenKnopf { visible: fenster.st.fertig; text: "✓  Schließen"; onGeklickt: entpacken.schliessen() }
        }
    }
}
