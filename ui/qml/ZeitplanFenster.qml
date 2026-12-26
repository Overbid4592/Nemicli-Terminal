import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Zeitplan (zeitplan_quick.py): Kalender, Aufträge, Editor. Daten und Klicks über `zeitplan`.
Item {
    id: fenster
    width: 1140
    height: 760
    readonly property var st: zeitplan.stand
    property bool radBereit: false

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Connections {
        target: zeitplan
        function onFelderNeu(n, a) { name.text = n; auftrag.text = a }
        function onZeitNeu(h, m) {
            fenster.radBereit = false
            stunde.currentIndex = h
            minute.currentIndex = m
            fenster.radBereit = true
        }
    }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Beschriftung: T { color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }

    component Chip: Rectangle {
        id: chip
        property string text
        property bool an: false
        signal geklickt()
        implicitWidth: chipText.implicitWidth + 26
        implicitHeight: 36
        radius: 18
        color: an ? Qt.alpha(farbe.cyan, 0.2) : (chipMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
        border.color: an ? farbe.cyan : farbe.rand
        Behavior on color { ColorAnimation { duration: 160 } }
        T { id: chipText; anchors.centerIn: parent; text: chip.text; font.bold: chip.an; color: chip.an ? farbe.text : farbe.dim; font.pixelSize: Math.round(14 * schrift.faktor) }
        MouseArea { id: chipMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: chip.geklickt() }
    }

    component Rad: Tumbler {
        id: rad
        property int anzahl: 24
        model: anzahl
        visibleItemCount: 3
        implicitWidth: 60
        implicitHeight: 96
        wrap: true
        delegate: T {
            required property int index
            text: (index < 10 ? "0" : "") + index
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: Math.round(22 * schrift.faktor)
            font.bold: Math.abs(Tumbler.displacement) < 0.5
            color: Math.abs(Tumbler.displacement) < 0.5 ? farbe.text : farbe.blass
            opacity: 1.0 - Math.abs(Tumbler.displacement) / (rad.visibleItemCount / 2)
        }
    }

    RowLayout {
        anchors { fill: parent; margins: 22 }
        spacing: 22

        // ===================== links: Kalender und Aufträge
        ColumnLayout {
            Layout.preferredWidth: 400
            Layout.maximumWidth: 400
            Layout.fillHeight: true
            spacing: 10

            T { text: "📅 Zeitplan"; font.pixelSize: Math.round(26 * schrift.faktor); font.bold: true }
            T { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor)
                text: "Aufträge, die NemiCLI zu festen Zeiten von selbst erledigt. Der Bericht landet danach im Ordner Berichte." }

            Karte {
                hebtSich: false
                Layout.fillWidth: true
                Layout.preferredHeight: 300
                Item {
                    id: monatKopf
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                    height: 34
                    Repeater {
                        model: [["‹", -1], ["›", 1]]
                        delegate: Rectangle {
                            required property var modelData
                            required property int index
                            x: index ? monatKopf.width - width : 0
                            width: 34; height: 34; radius: 17
                            color: pfeilMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                            T { anchors.centerIn: parent; text: modelData[0]; font.pixelSize: Math.round(20 * schrift.faktor); color: farbe.dim }
                            MouseArea { id: pfeilMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: zeitplan.monatWechseln(modelData[1]) }
                        }
                    }
                    T { anchors.centerIn: parent; text: fenster.st.monat.titel; font.bold: true; font.pixelSize: Math.round(16 * schrift.faktor) }
                }
                Grid {
                    id: wochentage
                    anchors { left: parent.left; right: parent.right; top: monatKopf.bottom; margins: 12; topMargin: 6 }
                    columns: 7
                    Repeater {
                        model: fenster.st.tage_namen
                        delegate: T { required property string modelData; width: wochentage.width / 7
                            horizontalAlignment: Text.AlignHCenter; text: modelData; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }
                    }
                }
                Grid {
                    id: tage
                    anchors { left: parent.left; right: parent.right; top: wochentage.bottom; bottom: parent.bottom; margins: 12; topMargin: 4 }
                    columns: 7
                    Repeater {
                        model: fenster.st.monat.zellen
                        delegate: Item {
                            id: zelle
                            required property var modelData
                            width: tage.width / 7; height: tage.height / 6
                            Rectangle {
                                anchors.centerIn: parent
                                width: Math.min(parent.width, parent.height) - 4; height: width; radius: width / 2
                                color: zelle.modelData.gewaehlt ? farbe.cyan
                                     : zelle.modelData.markiert ? Qt.alpha(farbe.lila, 0.35)
                                     : (zellMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                                border.color: zelle.modelData.heute ? farbe.cyan : "transparent"
                                border.width: 2
                                scale: zelle.modelData.gewaehlt ? 1.0 : (zellMaus.pressed ? 0.9 : 1.0)
                                Behavior on color { ColorAnimation { duration: 180 } }
                                Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutBack } }
                                T {
                                    anchors.centerIn: parent
                                    text: zelle.modelData.tag
                                    font.pixelSize: Math.round(13 * schrift.faktor)
                                    font.bold: zelle.modelData.markiert || zelle.modelData.gewaehlt
                                    color: zelle.modelData.gewaehlt ? farbe.grund : (zelle.modelData.im_monat ? farbe.text : farbe.blass)
                                    opacity: zelle.modelData.im_monat ? 1 : 0.45
                                }
                            }
                            MouseArea { id: zellMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: zeitplan.tagKlick(zelle.modelData.iso) }
                        }
                    }
                }
            }
            T { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: fenster.st.tag_text; font.pixelSize: Math.round(13 * schrift.faktor) }

            Beschriftung { text: "Aufträge" }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: rund.mittel
                color: farbe.flaeche
                border.color: farbe.rand
                ListView {
                    id: liste
                    anchors { fill: parent; margins: 6 }
                    clip: true
                    spacing: 4
                    model: fenster.st.liste
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        id: eintrag
                        required property var modelData
                        readonly property bool gewaehlt: fenster.st.geladen === modelData.name
                        width: liste.width - 8; height: eintragSpalte.implicitHeight + 14; radius: 8
                        color: gewaehlt ? farbe.flaeche_hoch : (eintragMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                        border.color: gewaehlt ? farbe.cyan : "transparent"
                        Behavior on color { ColorAnimation { duration: 140 } }
                        Column {
                            id: eintragSpalte
                            x: 10; y: 7; width: parent.width - 20
                            T { width: parent.width; text: eintrag.modelData.name; font.bold: true; elide: Text.ElideRight }
                            T { width: parent.width; text: eintrag.modelData.zeile; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor); wrapMode: Text.WordWrap }
                        }
                        MouseArea { id: eintragMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: zeitplan.waehlen(eintrag.modelData.name) }
                    }
                }
                T { anchors.centerIn: parent; visible: liste.count === 0; text: "Noch keine Aufträge."; color: farbe.blass }
            }
            WellenKnopf { Layout.fillWidth: true; text: "＋  Neuer Auftrag"; grundfarbe: farbe.flaeche_hoch; onGeklickt: zeitplan.neu() }
        }

        // ===================== rechts: Editor
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            Karte {
                visible: fenster.st.banner !== ""
                hebtSich: false
                Layout.fillWidth: true
                Layout.preferredHeight: bannerText.implicitHeight + 24
                border.color: farbe.lila
                color: Qt.alpha(farbe.lila, 0.1)
                T { id: bannerText; x: 14; y: 12; width: parent.width - 28; wrapMode: Text.WordWrap; text: fenster.st.banner }
                SequentialAnimation on opacity {
                    running: fenster.st.banner !== ""; loops: 2
                    NumberAnimation { from: 1; to: 0.55; duration: 500 }
                    NumberAnimation { from: 0.55; to: 1; duration: 500 }
                }
            }

            Beschriftung { text: "Name" }
            TextField {
                id: name
                Layout.fillWidth: true
                implicitHeight: 44
                maximumLength: 60
                placeholderText: "z. B. Morgenbericht"
                color: farbe.text; placeholderTextColor: farbe.blass
                font.family: schrift.familie; font.pixelSize: Math.round(16 * schrift.faktor)
                selectByMouse: true
                background: Rectangle { radius: rund.mittel; color: farbe.flaeche; border.width: name.activeFocus ? 2 : 1
                                        border.color: name.activeFocus ? farbe.cyan : farbe.rand }
            }

            Beschriftung { text: "Was soll NemiCLI tun?" }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 110
                radius: rund.mittel
                color: farbe.flaeche
                border.width: auftrag.activeFocus ? 2 : 1
                border.color: auftrag.activeFocus ? farbe.cyan : farbe.rand
                ScrollView {
                    anchors { fill: parent; margins: 2 }
                    TextArea {
                        id: auftrag
                        wrapMode: TextArea.Wrap
                        color: farbe.text; placeholderTextColor: farbe.blass
                        font.family: schrift.familie; font.pixelSize: Math.round(15 * schrift.faktor)
                        placeholderText: "z. B. Schau dir das System an und schreib mir einen kurzen Bericht."
                        background: null; padding: 12; selectByMouse: true
                    }
                }
            }

            Beschriftung { text: "Wann?" }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: fenster.st.arten
                    delegate: Chip { required property var modelData
                        text: modelData.symbol + "  " + modelData.text; an: fenster.st.art === modelData.schluessel
                        onGeklickt: zeitplan.artSetzen(modelData.schluessel) }
                }
            }
            Row {
                visible: fenster.st.art === "woechentlich"
                spacing: 6
                Repeater {
                    model: fenster.st.tage_namen
                    delegate: Chip { required property string modelData; required property int index
                        implicitWidth: 52; text: modelData; an: fenster.st.tage[index]
                        onGeklickt: zeitplan.tagUmschalten(index) }
                }
            }
            RowLayout {
                spacing: 14
                Karte {
                    visible: ["taeglich", "woechentlich", "einmal"].indexOf(fenster.st.art) >= 0
                    hebtSich: false
                    Layout.preferredWidth: 170
                    Layout.preferredHeight: 108
                    Row {
                        anchors.centerIn: parent
                        spacing: 2
                        Rad { id: stunde; anzahl: 24; onCurrentIndexChanged: if (fenster.radBereit) zeitplan.zeitSetzen(currentIndex, minute.currentIndex) }
                        T { text: ":"; font.pixelSize: Math.round(22 * schrift.faktor); font.bold: true; anchors.verticalCenter: parent.verticalCenter }
                        Rad { id: minute; anzahl: 60; onCurrentIndexChanged: if (fenster.radBereit) zeitplan.zeitSetzen(stunde.currentIndex, currentIndex) }
                    }
                }
                Column {
                    visible: fenster.st.art === "einmal"
                    spacing: 4
                    Beschriftung { text: "Datum" }
                    T { text: "📌 " + fenster.st.datum; font.bold: true; font.pixelSize: Math.round(18 * schrift.faktor) }
                    T { text: "Tag im Kalender anklicken"; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }
                }
                Row {
                    visible: fenster.st.art === "intervall"
                    spacing: 6
                    Repeater {
                        model: ["−", "+"]
                        delegate: Rectangle {
                            required property string modelData
                            required property int index
                            width: 38; height: 42; radius: rund.klein
                            color: abMaus.pressed ? farbe.flaeche_hoch : (abMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
                            border.color: farbe.rand
                            T { anchors.centerIn: parent; text: modelData; font.pixelSize: Math.round(18 * schrift.faktor); color: farbe.dim }
                            MouseArea { id: abMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: zeitplan.abstandSetzen(fenster.st.abstand + (index ? 1 : -1)) }
                        }
                    }
                    Rectangle { width: 70; height: 42; radius: rund.klein; color: farbe.flaeche; border.color: farbe.rand
                        T { anchors.centerIn: parent; text: fenster.st.abstand; font.bold: true; font.pixelSize: Math.round(16 * schrift.faktor) } }
                    Chip { text: fenster.st.in_stunden ? "Stunden" : "Minuten"; an: true; onGeklickt: zeitplan.stundenUmschalten() }
                }
            }

            T { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: fenster.st.vorschau; color: fenster.f(fenster.st.vorschau_farbe); font.pixelSize: Math.round(15 * schrift.faktor) }
            T { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: fenster.st.stand_text; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
            RowLayout {
                Layout.fillWidth: true
                T { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: fenster.st.bericht; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
                WellenKnopf { visible: fenster.st.bericht_da; text: "📄  Letzten Bericht öffnen"; grundfarbe: farbe.flaeche_hoch
                              onGeklickt: zeitplan.berichtOeffnen() }
            }
            T { Layout.fillWidth: true; visible: text !== ""; wrapMode: Text.WordWrap; text: fenster.st.status; color: fenster.f(fenster.st.status_farbe) }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                WellenKnopf { text: "🗑  Löschen"; grundfarbe: farbe.flaeche_hoch; enabled: fenster.st.loeschen_an; onGeklickt: zeitplan.loeschen() }
                Item { Layout.fillWidth: true }
                WellenKnopf { text: "Schließen"; grundfarbe: farbe.flaeche_hoch; onGeklickt: zeitplan.schliessen() }
                WellenKnopf { text: "💾  Speichern"; onGeklickt: zeitplan.speichern(name.text, auftrag.text) }
            }
        }
    }
}
