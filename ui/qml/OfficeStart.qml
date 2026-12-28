import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import QtQuick.Layouts
import Nemi

// Startseite von Nemi Office (office_quick.py): App-Kacheln, „zuletzt benutzt“, Suche, Rettung. Daten über `office`.
Item {
    id: seite
    width: 1400
    height: 850
    readonly property var st: office.start
    property bool alle: false                          // alle Aufgaben statt der letzten drei

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Knopf: Rectangle {
        id: kn
        property string titel
        property string tipp
        signal geklickt()
        activeFocusOnTab: true
        Keys.onReturnPressed: if (enabled) geklickt()
        Keys.onEnterPressed: if (enabled) geklickt()
        Keys.onSpacePressed: if (enabled) geklickt()
        Rectangle {                                    // Tastatur-Fokus sichtbar
            anchors.fill: parent; radius: parent.radius; z: 1
            color: "transparent"; border.width: 2; border.color: farbe.text
            visible: parent.activeFocus
        }
        implicitWidth: knText.implicitWidth + 22
        implicitHeight: 34
        radius: 8
        color: knMaus.containsMouse ? farbe.flaeche_hell : "transparent"
        border.color: knMaus.containsMouse ? farbe.rand : "transparent"
        scale: knMaus.pressed ? 0.95 : 1
        Behavior on color { ColorAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 110 } }
        T { id: knText; anchors.centerIn: parent; text: kn.titel; font.pixelSize: Math.round(14 * schrift.faktor) }
        ToolTip.visible: knMaus.containsMouse && kn.tipp !== ""; ToolTip.delay: 500; ToolTip.text: kn.tipp
        MouseArea { id: knMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: kn.geklickt() }
    }

    component Eintrag: MenuItem {
        id: me
        implicitWidth: 260
        contentItem: T { text: me.text; font.pixelSize: Math.round(13 * schrift.faktor); leftPadding: 6 }
        background: Rectangle { radius: 6; color: me.highlighted ? farbe.flaeche_hell : "transparent" }
    }

    // App-Kachel: Verlauf, Zeichen, Titel, Untertitel; hebt sich und leuchtet unter der Maus
    component Kachel: Item {
        id: ka
        required property var modelData
        width: Math.max(180, Math.min(212, Math.floor((seite.width - 160) / 6)))      // alle sechs in eine Reihe
        height: 150
        Rectangle {
            id: flaeche
            anchors.fill: parent
            anchors.margins: 3
            radius: 20
            opacity: kaMaus.containsMouse ? 1 : 0.9
            scale: kaMaus.pressed ? 0.97 : (kaMaus.containsMouse ? 1.04 : 1)
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: ka.modelData.von }
                GradientStop { position: 1; color: ka.modelData.bis }
            }
            Behavior on scale { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
            Behavior on opacity { NumberAnimation { duration: 200 } }
            layer.enabled: true
            layer.effect: MultiEffect {
                shadowEnabled: true
                shadowColor: ka.modelData.von
                shadowBlur: kaMaus.containsMouse ? 0.9 : 0.4
                shadowOpacity: kaMaus.containsMouse ? 0.55 : 0.2
                shadowVerticalOffset: 3
                Behavior on shadowBlur { NumberAnimation { duration: 220 } }
                Behavior on shadowOpacity { NumberAnimation { duration: 220 } }
            }
            Text { x: 18; y: 12; height: 56; verticalAlignment: Text.AlignVCenter; visible: ka.modelData.bild === ""
                   text: ka.modelData.zeichen; font.pixelSize: Math.round(38 * schrift.faktor); color: "white" }
            Image { x: 16; y: 12; width: 54; height: 54; visible: ka.modelData.bild !== ""; source: ka.modelData.bild
                    smooth: true; mipmap: true }
            Text { x: 20; y: 72; text: ka.modelData.titel; color: "white"; font.family: schrift.familie
                   font.pixelSize: Math.round(20 * schrift.faktor); font.bold: true }
            Text { x: 20; y: 102; width: parent.width - 30; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                   text: ka.modelData.unter; color: Qt.rgba(1, 1, 1, 0.85); font.family: schrift.familie; font.pixelSize: Math.round(12 * schrift.faktor) }
        }
        ToolTip.visible: kaMaus.containsMouse; ToolTip.delay: 600; ToolTip.text: ka.modelData.titel + " – " + ka.modelData.unter
        MouseArea { id: kaMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: office.kachel(ka.modelData.app) }
    }

    DropArea {
        id: ablage
        anchors.fill: parent
        onDropped: (d) => {
            if (d.hasUrls) {
                office.ablegen(d.urls)
                d.acceptProposedAction()
            }
        }
    }

    Flickable {
        id: rolle
        anchors.fill: parent
        contentHeight: inhalt.implicitHeight + 46
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

    ColumnLayout {
        id: inhalt
        x: 40
        y: 30
        width: rolle.width - 80
        spacing: 14

        T { Layout.fillWidth: true; text: seite.st.gruss; font.pixelSize: Math.round(26 * schrift.faktor); font.bold: true; elide: Text.ElideRight }
        T { Layout.fillWidth: true; color: farbe.dim; font.pixelSize: Math.round(14 * schrift.faktor); wrapMode: Text.WordWrap
            text: "Neues Dokument anlegen, eins öffnen – oder einfach eine Datei hier hineinziehen." }

        Rectangle {                                    // 🤝 Aufgabe an die Assistenz
            Layout.fillWidth: true
            implicitHeight: 96
            radius: 18
            color: farbe.flaeche_hell
            border.color: asMaus.containsMouse ? farbe.cyan : farbe.lila
            MouseArea { id: asMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: office.aufgabeGeben() }
            Image { id: asBild; x: 22; anchors.verticalCenter: parent.verticalCenter; width: 62; height: 62
                    source: office.assistenz.bild; smooth: true; mipmap: true }
            Column {
                anchors { left: asBild.right; leftMargin: 18; right: asKnopf.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                spacing: 4
                T { width: parent.width; elide: Text.ElideRight; text: office.assistenz.titel; font.bold: true
                    font.pixelSize: Math.round(20 * schrift.faktor) }
                T { width: parent.width; elide: Text.ElideRight; text: office.assistenz.text; color: farbe.dim
                    font.pixelSize: Math.round(14 * schrift.faktor) }
            }
            Rectangle {
                id: asKnopf
                anchors { right: parent.right; rightMargin: 22; verticalCenter: parent.verticalCenter }
                width: asText.implicitWidth + 38
                height: 42
                radius: 11
                color: farbe.lila
                activeFocusOnTab: true
                border.width: activeFocus ? 2 : 0
                border.color: farbe.text
                Keys.onReturnPressed: office.aufgabeGeben()
                Keys.onSpacePressed: office.aufgabeGeben()
                Text { id: asText; anchors.centerIn: parent; text: "Aufgabe geben"; color: farbe.grund; font.bold: true
                       font.family: schrift.familie; font.pixelSize: Math.round(15 * schrift.faktor) }
            }
        }

        Flow {
            Layout.fillWidth: true
            spacing: 16
            Repeater { model: office.kacheln; delegate: Kachel {} }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 8
            visible: office.aufgaben.length > 0
            T { text: "Bisherige Aufgaben"; font.pixelSize: Math.round(17 * schrift.faktor); font.bold: true }
            Item { Layout.fillWidth: true }
            Knopf { visible: office.aufgaben.length > 3
                    titel: seite.alle ? "Weniger" : "Alle " + office.aufgaben.length + " zeigen"
                    onGeklickt: seite.alle = !seite.alle }
        }
        Repeater {
            model: seite.alle ? office.aufgaben : office.aufgaben.slice(0, 3)
            delegate: Rectangle {
                id: af
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: 62
                radius: 14
                color: afMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche
                border.color: farbe.rand
                activeFocusOnTab: true
                border.width: activeFocus ? 2 : 1
                Keys.onReturnPressed: office.aufgabeOeffnen(af.modelData.id)
                Text { id: afZeichen; x: 20; anchors.verticalCenter: parent.verticalCenter; text: af.modelData.zeichen
                       color: farbe.text; font.pixelSize: Math.round(20 * schrift.faktor) }
                Column {
                    anchors { left: parent.left; leftMargin: 62; right: afWann.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 2
                    T { width: parent.width; elide: Text.ElideRight; text: af.modelData.titel; font.bold: true
                        font.pixelSize: Math.round(15 * schrift.faktor) }
                    T { width: parent.width; elide: Text.ElideRight; text: af.modelData.unter; color: farbe.dim
                        font.pixelSize: Math.round(13 * schrift.faktor) }
                }
                T { id: afWann; anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter }
                    text: af.modelData.wann; color: af.modelData.laeuft ? farbe.cyan : farbe.dim
                    font.pixelSize: Math.round(13 * schrift.faktor) }
                MouseArea {
                    id: afMaus
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    cursorShape: Qt.PointingHandCursor
                    onClicked: (m) => {
                        if (m.button === Qt.RightButton) afMenue.popup()
                        else office.aufgabeOeffnen(af.modelData.id)
                    }
                }
                Menu {
                    id: afMenue
                    background: Rectangle { implicitWidth: 260; radius: 8; color: farbe.flaeche; border.color: farbe.rand }
                    Eintrag { text: "Öffnen"; onTriggered: office.aufgabeOeffnen(af.modelData.id) }
                    Eintrag { text: "Aufgabe löschen (Ergebnisse bleiben)"; enabled: !af.modelData.laeuft
                              onTriggered: office.aufgabeLoeschen(af.modelData.id) }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 8
            spacing: 10
            T { text: "Zuletzt benutzt"; font.pixelSize: Math.round(17 * schrift.faktor); font.bold: true }
            Item { Layout.fillWidth: true }
            TextField {
                id: suche
                implicitWidth: 240
                implicitHeight: 36
                placeholderText: "🔍 Suchen …"
                color: farbe.text
                placeholderTextColor: farbe.blass
                font.family: schrift.familie
                font.pixelSize: Math.round(14 * schrift.faktor)
                selectByMouse: true
                leftPadding: 12
                background: Rectangle { radius: 9; color: farbe.flaeche
                                        border.color: suche.activeFocus ? farbe.cyan : farbe.rand }
                onTextChanged: office.suchen(text)
            }
            Knopf { titel: "📁 Ordner"; tipp: "Den Office-Ordner im Explorer öffnen"; onGeklickt: office.ordnerOeffnen() }
        }

        Rectangle {                                    // 🛟 übrig gebliebene Sicherungen (nach einem Absturz)
            Layout.fillWidth: true
            visible: seite.st.rettung !== ""
            implicitHeight: rettungZeile.implicitHeight + 16
            radius: 12
            color: farbe.flaeche_hell
            border.color: farbe.warn
            RowLayout {
                id: rettungZeile
                anchors { fill: parent; leftMargin: 14; rightMargin: 10; topMargin: 8; bottomMargin: 8 }
                spacing: 8
                T { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: seite.st.rettung; font.pixelSize: Math.round(14 * schrift.faktor) }
                Knopf { titel: "🛟 Wiederherstellen"; tipp: "Die gesicherten Fassungen als neue Reiter öffnen"
                        onGeklickt: office.wiederherstellen() }
                Knopf { titel: "Verwerfen"; tipp: "Die Sicherungen löschen (die Originale bleiben, wie sie sind)"
                        onGeklickt: office.verwerfen() }
            }
        }

        GridView {
            id: karten
            Layout.fillWidth: true
            Layout.preferredHeight: contentHeight           // gerollt wird die ganze Seite
            interactive: false
            cellWidth: 180
            cellHeight: 244
            model: office.zuletzt
            delegate: Item {
                id: kk
                required property var modelData
                required property int index
                width: 180
                height: 244
                opacity: 0
                Component.onCompleted: kkEin.start()
                SequentialAnimation {
                    id: kkEin
                    PauseAnimation { duration: Math.min(kk.index, 12) * 35 }
                    NumberAnimation { target: kk; property: "opacity"; to: 1; duration: 260 }
                }
                Rectangle {
                    x: 4; y: 4; width: 172; height: 236
                    radius: 14
                    color: kkMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                    Behavior on color { ColorAnimation { duration: 150 } }
                }
                Rectangle {                            // Mini-Seite
                    id: blatt
                    x: 32; y: 14; width: 116; height: 150
                    radius: 6
                    color: "#fdfdfb"
                    clip: true
                    scale: kkMaus.containsMouse ? 1.05 : 1
                    Behavior on scale { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
                    Image {
                        anchors.fill: parent
                        visible: kk.modelData.art === "bild"
                        source: kk.modelData.bild
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: 232
                        asynchronous: true
                    }
                    Text {
                        x: 8; y: 8; width: parent.width - 16; height: parent.height - 16
                        visible: kk.modelData.art === "text"
                        text: kk.modelData.text
                        textFormat: Text.PlainText
                        wrapMode: Text.WrapAnywhere
                        clip: true
                        color: "#6b6b78"
                        font.family: schrift.familie
                        font.pixelSize: Math.round(7 * schrift.faktor)
                    }
                    Column {
                        x: 6; y: 8
                        visible: kk.modelData.art === "tabelle"
                        Repeater {
                            model: kk.modelData.zeilen
                            delegate: Row {
                                id: zr
                                required property var modelData
                                Repeater {
                                    model: zr.modelData
                                    delegate: Rectangle {
                                        required property string modelData
                                        width: (blatt.width - 12) / Math.max(1, kk.modelData.spalten)
                                        height: 14
                                        color: "transparent"
                                        border.color: "#d6d6de"
                                        border.width: 1
                                        Text { anchors { fill: parent; leftMargin: 2 } verticalAlignment: Text.AlignVCenter
                                               elide: Text.ElideRight; text: parent.modelData; color: "#4a4a55"
                                               font.family: schrift.familie; font.pixelSize: Math.round(7 * schrift.faktor) }
                                    }
                                }
                            }
                        }
                    }
                    Column {
                        x: 14; y: 22
                        spacing: 13
                        visible: kk.modelData.art === "leer"
                        Repeater {
                            model: 7
                            delegate: Rectangle { required property int index; height: 2; radius: 1; color: "#d6d6de"
                                                  width: blatt.width - 28 - (index % 3 === 2 ? 30 : 0) }
                        }
                    }
                }
                Rectangle {                            // Abzeichen mit Endung
                    x: blatt.x - 6; y: blatt.y + blatt.height - 24
                    width: 46; height: 20; radius: 6
                    color: kk.modelData.abzeichen
                    Text { anchors.centerIn: parent; text: kk.modelData.endung; color: "white"; font.bold: true
                           font.family: schrift.familie; font.pixelSize: Math.round(10 * schrift.faktor) }
                }
                T { x: 12; y: 176; width: 156; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideMiddle
                    text: kk.modelData.name; font.bold: true; font.pixelSize: Math.round(13 * schrift.faktor) }
                T { x: 12; y: 198; width: 156; horizontalAlignment: Text.AlignHCenter; text: kk.modelData.wann
                    color: farbe.blass; font.pixelSize: Math.round(11 * schrift.faktor) }
                ToolTip.visible: kkMaus.containsMouse; ToolTip.delay: 700; ToolTip.text: kk.modelData.pfad
                MouseArea {
                    id: kkMaus
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    cursorShape: Qt.PointingHandCursor
                    onClicked: (m) => {
                        if (m.button === Qt.RightButton) menue.popup()
                        else office.karteOeffnen(kk.modelData.pfad)
                    }
                }
                Menu {
                    id: menue
                    background: Rectangle { implicitWidth: 260; radius: 8; color: farbe.flaeche; border.color: farbe.rand }
                    Eintrag { text: "Öffnen"; onTriggered: office.karteOeffnen(kk.modelData.pfad) }
                    Eintrag { text: "Im Ordner zeigen"; onTriggered: office.karteOrdner(kk.modelData.pfad) }
                    Eintrag { text: "Aus der Liste nehmen (Datei bleibt)"; onTriggered: office.karteVergessen(kk.modelData.pfad) }
                }
            }
        }
        T { visible: seite.st.leer; color: farbe.blass; font.pixelSize: Math.round(14 * schrift.faktor)
            text: "Hier erscheinen deine Dokumente, sobald du eins öffnest oder speicherst." }
    }
    }

    Rectangle {                                        // beim Hineinziehen: die Seite leuchtet
        anchors { fill: parent; margins: 10 }
        radius: 18
        color: "transparent"
        border.width: 3
        border.color: farbe.cyan
        opacity: ablage.containsDrag ? 1 : 0
        visible: opacity > 0.01
        Behavior on opacity { NumberAnimation { duration: 180 } }
        Rectangle { anchors.fill: parent; radius: parent.radius; color: farbe.cyan; opacity: 0.07 }
        T { anchors.centerIn: parent; text: "⬇  Loslassen – die Datei wird geöffnet"; font.pixelSize: Math.round(20 * schrift.faktor); color: farbe.cyan }
    }
}
