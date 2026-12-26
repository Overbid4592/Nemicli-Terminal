import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Zeitplan für den Auto-Vollscan (termin_quick.py). Daten und Klicks über `termin`.
Item {
    id: fenster
    width: 640
    height: 600
    readonly property var st: termin.stand
    // Erst nach dem Setzen der gespeicherten Uhrzeit melden die Räder Änderungen – sonst überschreibt das
    // Aufbauen (Rad für Rad) die gespeicherte Zeit.
    property bool radBereit: false

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component TagKnopf: Rectangle {
        id: tk
        property string text
        property bool an: false
        signal geklickt()
        implicitWidth: 64
        implicitHeight: 52
        radius: 14
        color: an ? Qt.alpha(farbe.cyan, 0.22) : (tkMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
        border.color: an ? farbe.cyan : farbe.rand
        border.width: an ? 2 : 1
        scale: tkMaus.pressed ? 0.92 : 1
        Behavior on color { ColorAnimation { duration: 180 } }
        Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutBack } }
        activeFocusOnTab: true
        T { anchors.centerIn: parent; text: tk.text; font.bold: tk.an; color: tk.an ? farbe.text : farbe.dim; font.pixelSize: Math.round(16 * schrift.faktor) }
        Rectangle {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 7 }
            width: tk.an ? 18 : 0; height: 3; radius: 2; color: farbe.cyan
            Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutBack } }
        }
        MouseArea { id: tkMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: tk.geklickt() }
        Keys.onSpacePressed: geklickt()
    }

    component Rad: Tumbler {
        id: rad
        property int anzahl: 24
        model: anzahl
        visibleItemCount: 3
        implicitWidth: 76
        implicitHeight: 150
        wrap: true
        delegate: T {
            required property int index
            text: (index < 10 ? "0" : "") + index
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: Math.round(30 * schrift.faktor)
            font.bold: Math.abs(Tumbler.displacement) < 0.5
            color: Math.abs(Tumbler.displacement) < 0.5 ? farbe.text : farbe.blass
            opacity: 1.0 - Math.abs(Tumbler.displacement) / (rad.visibleItemCount / 2)
            scale: 1.0 - Math.abs(Tumbler.displacement) * 0.15
        }
    }

    Flickable {
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: unten.top; margins: 26; bottomMargin: 10 }
        contentHeight: spalte.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: spalte
            width: parent.width
            spacing: 14

            T { text: "🛡️ Auto-Vollscan"; font.pixelSize: Math.round(26 * schrift.faktor); font.bold: true }
            T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.dim
                text: "An welchen Tagen und um wie viel Uhr soll die Wache alle Laufwerke prüfen? Den Plan stellst nur du ein – die KI kommt an ihn nicht heran." }

            T { text: "Tage"; color: farbe.dim; topPadding: 4 }
            Row {
                spacing: 8
                Repeater {
                    model: fenster.st.namen
                    delegate: TagKnopf {
                        required property string modelData
                        required property int index
                        text: modelData
                        an: fenster.st.tage[index]
                        onGeklickt: termin.tagUmschalten(index)
                    }
                }
            }
            Row {
                spacing: 8
                Repeater {
                    model: fenster.st.schnell
                    delegate: Rectangle {
                        id: sk
                        required property string modelData
                        required property int index
                        width: skText.implicitWidth + 26; height: 34; radius: 17
                        color: skMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                        border.color: farbe.rand
                        Behavior on color { ColorAnimation { duration: 150 } }
                        T { id: skText; anchors.centerIn: parent; text: sk.modelData; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
                        MouseArea { id: skMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: termin.schnell(sk.index) }
                    }
                }
            }

            RowLayout {
                width: parent.width
                spacing: 16
                Karte {
                    hebtSich: false
                    Layout.preferredWidth: 230
                    Layout.preferredHeight: 200
                    T { x: 18; y: 14; text: "Uhrzeit"; color: farbe.dim }
                    Row {
                        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 10 }
                        spacing: 4
                        Rad {
                            id: stunde
                            anzahl: 24
                            onCurrentIndexChanged: if (fenster.radBereit) termin.uhrzeitSetzen(currentIndex, minute.currentIndex)
                        }
                        T { text: ":"; font.pixelSize: Math.round(30 * schrift.faktor); font.bold: true; anchors.verticalCenter: parent.verticalCenter }
                        Rad {
                            id: minute
                            anzahl: 60
                            onCurrentIndexChanged: if (fenster.radBereit) termin.uhrzeitSetzen(stunde.currentIndex, currentIndex)
                        }
                        Component.onCompleted: {
                            const h = fenster.st.stunde, m = fenster.st.minute
                            stunde.currentIndex = h
                            minute.currentIndex = m
                            fenster.radBereit = true
                        }
                    }
                    Rectangle {                               // Markierung der gewählten Zeile
                        anchors { left: parent.left; right: parent.right; leftMargin: 26; rightMargin: 26 }
                        y: parent.height - 10 - 100; height: 50; radius: 10
                        color: "transparent"; border.color: Qt.alpha(farbe.cyan, 0.45)
                    }
                }
                Karte {
                    hebtSich: false
                    Layout.fillWidth: true
                    Layout.preferredHeight: 200
                    Column {
                        anchors { fill: parent; margins: 18 }
                        spacing: 10
                        T { text: "Außerdem"; color: farbe.dim }
                        Schalter {
                            width: parent.width
                            text: "⚡ Bei Systemstart"
                            an: fenster.st.systemstart
                            onUmgeschaltet: termin.systemstartUmschalten()
                        }
                        T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor)
                            text: "Einmal nach jedem Hochfahren (wenn die Wache mit Windows startet). War der Rechner zur Uhrzeit aus, holt die Wache den Scan beim nächsten Mal nach." }
                    }
                }
            }

            Karte {
                hebtSich: false
                width: parent.width
                height: vorschau.implicitHeight + 28
                border.color: Qt.alpha(farbe.cyan, 0.6)
                color: Qt.alpha(farbe.cyan, 0.06)
                T { id: vorschau; x: 18; y: 14; width: parent.width - 36; wrapMode: Text.WordWrap; text: fenster.st.vorschau; font.pixelSize: Math.round(15 * schrift.faktor) }
            }

        }
    }

    Item {
        id: unten
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 26; topMargin: 0 }
        height: knoepfe.height + (statusText.visible ? statusText.height + 10 : 0)
        T { id: statusText; width: parent.width; visible: text !== ""; wrapMode: Text.WordWrap
            text: fenster.st.status; color: fenster.f(fenster.st.status_farbe) }
        Row {
            id: knoepfe
            anchors { right: parent.right; bottom: parent.bottom }
            spacing: 10
            WellenKnopf { text: "Schließen"; grundfarbe: farbe.flaeche_hoch; onGeklickt: termin.schliessen() }
            WellenKnopf { text: "💾  Speichern"; onGeklickt: termin.speichern() }
        }
    }
}
