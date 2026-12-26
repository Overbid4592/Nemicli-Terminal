import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// LoRA-Bilder der Bild-Werkstatt (serie_quick.py): frei beschreiben, malen, aussuchen, trainieren. Daten über `serie`.
Item {
    id: fenster
    width: 1400
    height: 900
    readonly property var st: serie.stand

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Klein: T { color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
    component KleinKnopf: WellenKnopf { grundfarbe: farbe.flaeche_hoch; implicitHeight: 38 }

    component Kasten: Rectangle {
        id: kasten
        property alias text: bereich.text
        property alias platzhalter: bereich.placeholderText
        Layout.fillWidth: true
        implicitHeight: 76
        radius: rund.klein
        color: farbe.flaeche
        border.width: bereich.activeFocus ? 2 : 1
        border.color: bereich.activeFocus ? farbe.cyan : farbe.rand
        ScrollView {
            anchors { fill: parent; margins: 2 }
            TextArea {
                id: bereich
                wrapMode: TextArea.Wrap
                color: farbe.text; placeholderTextColor: farbe.blass
                font.family: schrift.familie; font.pixelSize: Math.round(14 * schrift.faktor)
                selectByMouse: true
                background: null; padding: 10
                KeyNavigation.priority: KeyNavigation.BeforeItem
                KeyNavigation.tab: bereich.nextItemInFocusChain()
            }
        }
    }

    component Auswahl: ComboBox {
        id: box
        implicitHeight: 38
        contentItem: T { leftPadding: 12; text: box.displayText; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; font.pixelSize: Math.round(14 * schrift.faktor) }
        background: Rectangle { radius: rund.klein; color: farbe.flaeche; border.color: box.hovered ? farbe.cyan : farbe.rand }
    }

    ColumnLayout {
        anchors { fill: parent; margins: 20 }
        spacing: 10

        T { text: "📸 LoRA-Bilder"; font.pixelSize: Math.round(22 * schrift.faktor); font.bold: true }
        Klein { Layout.fillWidth: true; wrapMode: Text.WordWrap
                text: "Beschreib frei, was die LoRA lernen soll. Die KI plant dazu wechselnde Ansichten, ohne Charakter." }

        RowLayout {
            Layout.fillWidth: true
            spacing: 14
            ColumnLayout {
                Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                Klein { text: "Was soll die LoRA lernen?" }
                Kasten { id: was; platzhalter: "In deinen Worten" }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                Klein { text: "Wie soll es aussehen?" }
                Kasten { id: aussehen; platzhalter: "Farbe, Form, Stil, Material … (freiwillig)" }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Klein { text: "Bilder" }
            Row {
                spacing: 2
                Repeater {
                    model: ["−", "+"]
                    delegate: Rectangle {
                        required property string modelData
                        required property int index
                        width: 34; height: 38; radius: rund.klein
                        color: zMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche
                        border.color: farbe.rand
                        T { anchors.centerIn: parent; text: parent.modelData; font.pixelSize: Math.round(18 * schrift.faktor); color: farbe.dim }
                        MouseArea { id: zMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: serie.anzahlSetzen(fenster.st.anzahl + (parent.index ? 1 : -1)) }
                    }
                }
                Rectangle { width: 54; height: 38; radius: rund.klein; color: farbe.flaeche; border.color: farbe.rand
                    T { anchors.centerIn: parent; text: fenster.st.anzahl; font.bold: true } }
            }
            Klein { text: "Format"; leftPadding: 8 }
            Auswahl { implicitWidth: 100; model: fenster.st.formate.map(x => x.name)
                      currentIndex: fenster.st.formate.findIndex(x => x.name === fenster.st.format)
                      onActivated: (i) => serie.formatSetzen(fenster.st.formate[i].name) }
            Klein { text: "Modell"; leftPadding: 8 }
            Auswahl { Layout.fillWidth: true; Layout.maximumWidth: 420; model: fenster.st.modelle
                      currentIndex: fenster.st.modelle.indexOf(fenster.st.modell)
                      onActivated: (i) => serie.modellSetzen(fenster.st.modelle[i]) }
            Item { Layout.fillWidth: true }
            KleinKnopf { text: "⏹  Stopp"; enabled: fenster.st.laeuft; onGeklickt: serie.stoppen() }
            WellenKnopf { text: "🎨  Bilder malen"; enabled: !fenster.st.laeuft; onGeklickt: serie.malen(was.text, aussehen.text) }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 8; radius: 4
            color: farbe.flaeche
            visible: fenster.st.laeuft
            Rectangle { height: parent.height; radius: 4; color: farbe.cyan
                        width: fenster.st.von > 0 ? parent.width * fenster.st.fertig / fenster.st.von : 0
                        Behavior on width { NumberAnimation { duration: 300 } } }
        }
        Klein { Layout.fillWidth: true; visible: text !== ""; wrapMode: Text.WordWrap; text: fenster.st.status; color: fenster.f(fenster.st.farbe) }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: rund.gross
            color: farbe.flaeche
            border.color: farbe.rand
            GridView {
                id: raster
                anchors { fill: parent; margins: 10 }
                clip: true
                readonly property int spalten: Math.max(2, Math.floor(width / 210))
                cellWidth: Math.floor(width / spalten); cellHeight: cellWidth
                model: serie.bilderModell
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Item {
                    id: kachel
                    required property string url
                    required property bool an
                    required property int index
                    width: raster.cellWidth; height: raster.cellHeight
                    Rectangle {
                        anchors { fill: parent; margins: 5 }
                        radius: 10
                        color: farbe.grund
                        border.color: kachel.an ? farbe.cyan : farbe.rand
                        border.width: kachel.an ? 2.5 : 1
                        Image {
                            anchors { fill: parent; margins: 5 }
                            source: kachel.url
                            fillMode: Image.PreserveAspectFit
                            sourceSize.width: 420
                            asynchronous: true
                            opacity: kachel.an ? 1 : 0.35
                            Behavior on opacity { NumberAnimation { duration: 160 } }
                        }
                        Rectangle {
                            anchors { right: parent.right; top: parent.top; margins: 10 }
                            width: 26; height: 26; radius: 13
                            color: kachel.an ? farbe.cyan : Qt.rgba(0, 0, 0, 0.55)
                            border.color: "white"; border.width: kachel.an ? 0 : 1.5
                            T { anchors.centerIn: parent; text: kachel.an ? "✓" : ""; color: farbe.grund; font.bold: true }
                        }
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                onClicked: serie.umschalten(kachel.index); onDoubleClicked: serie.oeffnen(kachel.index) }
                }
            }
            Klein { anchors.centerIn: parent; visible: raster.count === 0; text: "Hier erscheinen deine Bilder."; font.pixelSize: Math.round(15 * schrift.faktor) }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Klein { text: fenster.st.bilder > 0 ? fenster.st.gewaehlt + " von " + fenster.st.bilder + " gewählt" : "" }
            Item { Layout.fillWidth: true }
            KleinKnopf { text: "Alle an"; enabled: fenster.st.bilder > 0; onGeklickt: serie.alle(true) }
            KleinKnopf { text: "Alle aus"; enabled: fenster.st.bilder > 0; onGeklickt: serie.alle(false) }
            KleinKnopf { text: "Ansicht leeren"; enabled: fenster.st.bilder > 0 && !fenster.st.laeuft; onGeklickt: serie.leeren()
                         ToolTip.visible: leerMaus.hovered; ToolTip.delay: 500
                         ToolTip.text: "Die Bilder bleiben in der Galerie unter LoRA-Serien"; HoverHandler { id: leerMaus } }
            WellenKnopf { text: "🧬  Damit trainieren"; enabled: fenster.st.gewaehlt > 0 && !fenster.st.laeuft; onGeklickt: serie.trainieren() }
        }
    }
}
