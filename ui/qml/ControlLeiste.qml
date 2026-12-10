import QtQuick
import QtQuick.Controls.Basic
import Nemi
import Steuer

// Leiste links im Controllcenter (control_quick.py): Bereiche in Gruppen, die Auswahl gleitet als Fläche mit
// lila Strich zum gewählten Eintrag. Daten: control.leiste, control.auswahl.
Rectangle {
    id: leiste
    width: 290
    height: 800
    color: farbe.leiste
    readonly property real f: schrift.faktor
    readonly property int gewaehlt: {
        const z = control.leiste
        for (let i = 0; i < z.length; i++)
            if (z[i].id === control.auswahl) return i
        return -1
    }

    // Lage eines Eintrags (für den Geist-Zeiger); Breite 0 = nicht da.
    function zielRahmen(kennung) {
        const z = control.leiste
        for (let i = 0; i < z.length; i++) {
            if (z[i].id !== kennung) continue
            liste.positionViewAtIndex(i, ListView.Contain)
            const it = liste.itemAtIndex(i)
            if (!it) break
            const p = it.mapToItem(leiste, 0, 0)
            return Qt.rect(p.x, p.y, it.width, it.height)
        }
        return Qt.rect(0, 0, 0, 0)
    }

    Rectangle { anchors { top: parent.top; bottom: parent.bottom; right: parent.right } width: 1; color: farbe.rand }

    ListView {
        id: liste
        anchors { fill: parent; leftMargin: 10; rightMargin: 8; topMargin: 8; bottomMargin: 10 }
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: control.leiste
        currentIndex: leiste.gewaehlt
        highlightFollowsCurrentItem: true
        highlightMoveDuration: 260
        highlightResizeDuration: 0
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        ScrollBar.vertical: ScrollBar {
            policy: ScrollBar.AsNeeded
            contentItem: Rectangle { implicitWidth: 6; radius: 3; color: farbe.rand; opacity: liste.contentHeight > liste.height ? 1 : 0 }
        }
        highlight: Item {
            visible: leiste.gewaehlt >= 0
            Rectangle {
                anchors { fill: parent; topMargin: 2; bottomMargin: 2; rightMargin: 6 }
                radius: 10
                color: farbe.flaeche_hoch
                Rectangle {
                    x: 3; width: 3.5; radius: 1.75
                    anchors { top: parent.top; bottom: parent.bottom; topMargin: 9; bottomMargin: 9 }
                    gradient: Gradient {
                        GradientStop { position: 0; color: farbe.lila }
                        GradientStop { position: 1; color: farbe.cyan }
                    }
                }
            }
        }
        delegate: Item {
            id: zeile
            required property var modelData
            required property int index
            readonly property bool gruppe: modelData.art === "gruppe"
            readonly property bool aktiv: index === leiste.gewaehlt
            width: ListView.view.width
            height: Math.round((gruppe ? (index === 0 ? 30 : 40) : 38) * leiste.f)

            Rectangle {                                // Schein unter der Maus
                anchors { fill: parent; topMargin: 2; bottomMargin: 2; rightMargin: 6 }
                radius: 10
                visible: !zeile.gruppe
                color: farbe.flaeche_hell
                opacity: maus.containsMouse && !zeile.aktiv ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 140 } }
            }
            TX {
                visible: zeile.gruppe
                anchors { left: parent.left; leftMargin: 6; bottom: parent.bottom; bottomMargin: Math.round(6 * leiste.f) }
                text: zeile.modelData.text.toUpperCase()
                gr: 10.5
                font.bold: true
                font.letterSpacing: 1.2
                color: farbe.blass
            }
            TX {
                id: name
                visible: !zeile.gruppe
                anchors { left: parent.left; right: zahl.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                anchors.leftMargin: maus.containsMouse && !zeile.aktiv ? 19 : 16
                Behavior on anchors.leftMargin { NumberAnimation { duration: 140 } }
                text: zeile.modelData.text
                gr: 13.5
                font.bold: true
                elide: Text.ElideRight
                color: zeile.aktiv ? farbe.text : (maus.containsMouse ? farbe.text : farbe.dim)
                Behavior on color { ColorAnimation { duration: 140 } }
            }
            Rectangle {
                id: zahl
                visible: !zeile.gruppe && zeile.modelData.zahl > 0
                anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                width: visible ? zahlText.implicitWidth + 16 : 0
                height: zahlText.implicitHeight + 4
                radius: height / 2
                color: zeile.aktiv ? farbe.flaeche : farbe.flaeche_hell
                TX { id: zahlText; anchors.centerIn: parent; text: zeile.modelData.zahl; gr: 11; color: farbe.blass }
            }
            MouseArea {
                id: maus
                anchors.fill: parent
                enabled: !zeile.gruppe
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: control.waehlen(zeile.modelData.id)
            }
        }
    }
}
