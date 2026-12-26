import QtQuick
import QtQuick.Controls.Basic
import Nemi
import Steuer

// Kopf über dem Chat (gui_quick.py): links Seitenleiste aufklappen, Profilbild mit Name der Persönlichkeit und das
// Modellmenü, rechts Einlese-Speicher, Status und Hell/Dunkel. Durchsichtig – das Leuchten des
// Fensters scheint durch. Daten: gui.kopf, gui.leiste (offen, name, buchstabe, bild).
Item {
    id: kopf
    width: 1100
    height: 56
    readonly property real f: schrift.faktor
    readonly property var k: gui.kopf
    readonly property var sp: k.speicher
    readonly property var kx: k.kontext
    readonly property color tinte: farbe.text
    readonly property color schein: Qt.rgba(tinte.r, tinte.g, tinte.b, 0.06)

    component SymbolKnopf: Rectangle {
        id: sk
        property string ikon
        property string tipp
        signal geklickt()
        width: Math.round(34 * kopf.f)
        height: width
        radius: 9
        color: skMaus.containsMouse ? kopf.schein : "transparent"
        Ikon { anchors.centerIn: parent; name: sk.ikon; width: Math.round(18 * kopf.f); height: width
               ton: skMaus.containsMouse ? farbe.text : farbe.dim }
        ToolTip.visible: skMaus.containsMouse && sk.tipp !== ""
        ToolTip.delay: 500
        ToolTip.text: sk.tipp
        MouseArea { id: skMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: sk.geklickt() }
    }

    Row {
        id: links
        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
        spacing: 2
        SymbolKnopf {
            visible: !gui.leiste.offen
            ikon: "sidebar"
            tipp: "Seitenleiste öffnen"
            onGeklickt: gui.leisteOffen(true)
        }
        SymbolKnopf {
            visible: !gui.leiste.offen
            ikon: "plus"
            tipp: "Neuer Chat (Strg+N)"
            onGeklickt: gui.neuerChat()
        }
        Rectangle {                                    // Persönlichkeit: Profilbild und Name, öffnet die Übersicht
            id: wer
            anchors.verticalCenter: parent.verticalCenter
            readonly property real platz: kopf.width / 2 - pille.width / 2 - 260
            visible: platz > 40
            width: visible ? werZeile.width + 18 : 0
            height: Math.round(38 * kopf.f)
            radius: height / 2
            color: werMaus.containsMouse ? kopf.schein : "transparent"
            Behavior on color { ColorAnimation { duration: 120 } }
            Row {
                id: werZeile
                anchors { left: parent.left; leftMargin: 5; verticalCenter: parent.verticalCenter }
                spacing: 8
                Item {
                    width: Math.round(28 * kopf.f)
                    height: width
                    anchors.verticalCenter: parent.verticalCenter
                    Portraet { id: werBild; anchors.fill: parent; url: gui.leiste.bild; ring: 1.5 }
                    Rectangle {                        // ohne Bild: Buchstabe im Glut-Verlauf
                        anchors.fill: parent
                        visible: !werBild.bereit
                        radius: width / 2
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: farbe.cyan }
                            GradientStop { position: 1; color: farbe.lila }
                        }
                        TX { anchors.centerIn: parent; text: gui.leiste.buchstabe; gr: 13; font.bold: true
                             color: "white" }
                    }
                }
                TX {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, Math.max(0, wer.platz - 40))
                    elide: Text.ElideRight
                    text: gui.leiste.name
                    gr: 14
                    font.weight: Font.DemiBold
                }
            }
            ToolTip.visible: werMaus.containsMouse
            ToolTip.delay: 700
            ToolTip.text: "Persönlichkeiten"
            MouseArea { id: werMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: gui.waehlen("personas") }
        }
        Rectangle {                                    // Trennstrich zwischen Persönlichkeit und Modell
            visible: wer.visible
            anchors.verticalCenter: parent.verticalCenter
            width: 1
            height: Math.round(18 * kopf.f)
            color: farbe.rand
        }
        Rectangle {                                    // Modell: Name und Pfeil, öffnet das Menü
            id: modell
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(modellText.implicitWidth, kopf.width / 2 - pille.width / 2 - 120 - wer.width) + pfeil.width + 26
            height: Math.round(38 * kopf.f)
            radius: 10
            color: modellMaus.containsMouse ? kopf.schein : "transparent"
            Behavior on color { ColorAnimation { duration: 120 } }
            TX {
                id: modellText
                anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                width: Math.min(implicitWidth, kopf.width / 2 - pille.width / 2 - 120 - wer.width)
                elide: Text.ElideRight
                text: kopf.k.modell !== "" ? kopf.k.modell : "Modell wählen"
                gr: 15
                font.weight: Font.DemiBold
                color: kopf.k.modell !== "" ? farbe.text : farbe.blass
            }
            Ikon {
                id: pfeil
                anchors { left: modellText.right; leftMargin: 6; verticalCenter: parent.verticalCenter }
                name: "chevronDown"
                width: Math.round(16 * kopf.f)
                height: width
                ton: farbe.blass
                rotation: gui.modelle.laedt ? 180 : 0
                Behavior on rotation { NumberAnimation { duration: 200 } }
            }
            ToolTip.visible: modellMaus.containsMouse
            ToolTip.delay: 700
            ToolTip.text: "Modell wechseln – alle weiteren mit /model im Terminal"
            MouseArea {
                id: modellMaus
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    const p = modell.mapToItem(null, 0, modell.height + 4)
                    gui.modellMenue(p.x, p.y)
                }
            }
        }
    }

    Rectangle {                                        // Chat | Work: ausgeblendet, das Fenster hat immer alle Werkzeuge
        id: pille
        visible: false
        anchors.centerIn: parent
        width: Math.round(208 * kopf.f)
        height: Math.round(38 * kopf.f)
        radius: height / 2
        color: farbe.flaeche
        border.width: 1
        border.color: farbe.rand
        readonly property bool work: kopf.k.modus === "work"
        Rectangle {
            id: wahl
            width: parent.width / 2 - 6
            height: parent.height - 6
            y: 3
            x: pille.work ? parent.width / 2 + 3 : 3
            radius: height / 2
            color: farbe.flaeche_hoch
            Behavior on x { SpringAnimation { spring: 4; damping: 0.32; epsilon: 0.25 } }
            Rectangle {                                // Verlaufsrand
                anchors.fill: parent
                radius: height / 2
                color: "transparent"
                border.width: 1.5
                border.color: pille.work ? farbe.cyan : farbe.lila
                Behavior on border.color { ColorAnimation { duration: 220 } }
            }
        }
        Repeater {
            model: [{ id: "chat", text: "💬  Chat", tipp: "Gespräch mit Bildern und Gedächtnis" },
                    { id: "work", text: "🛠  Work", tipp: "Mit allen Werkzeugen arbeiten – Nachfragen erscheinen als Karte" }]
            Item {
                id: teil
                required property var modelData
                required property int index
                x: index * pille.width / 2
                width: pille.width / 2
                height: pille.height
                readonly property bool an: kopf.k.modus === modelData.id
                TX {
                    anchors.centerIn: parent
                    text: teil.modelData.text
                    gr: 13
                    font.bold: teil.an
                    color: teil.an || teilMaus.containsMouse ? farbe.text : farbe.dim
                    Behavior on color { ColorAnimation { duration: 160 } }
                }
                ToolTip.visible: teilMaus.containsMouse
                ToolTip.delay: 700
                ToolTip.text: modelData.tipp
                MouseArea { id: teilMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: gui.modus(teil.modelData.id) }
            }
        }
    }

    Row {
        anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
        spacing: 8
        Rectangle {                                    // Kontext: wie voll das Gedächtnis des Modells ist, Ampelfarbe
            id: kontext
            anchors.verticalCenter: parent.verticalCenter
            visible: kopf.kx.an
            width: Math.round(120 * kopf.f)
            height: Math.round(20 * kopf.f)
            radius: 6
            color: farbe.flaeche_hell
            clip: true
            Rectangle {
                width: Math.max(height, parent.width * kopf.kx.anteil)
                height: parent.height
                radius: 6
                color: kopf.kx.farbe !== "" ? kopf.kx.farbe : farbe.ok
                opacity: 0.85
                Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
            }
            TX { anchors.centerIn: parent; text: kopf.kx.text; gr: 10.5; font.bold: true; color: "#ffffff" }
            ToolTip.visible: kxMaus.containsMouse
            ToolTip.delay: 400
            ToolTip.text: kopf.kx.tipp
            MouseArea { id: kxMaus; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
        }
        Rectangle {                                    // Einlese-Speicher: Aufschrift mittig, Farbe nach Füllstand
            id: speicher
            anchors.verticalCenter: parent.verticalCenter
            visible: kopf.sp.an
            width: Math.round(110 * kopf.f)
            height: Math.round(20 * kopf.f)
            radius: 6
            color: farbe.flaeche_hell
            clip: true
            Rectangle {
                width: Math.max(height, parent.width * kopf.sp.anteil)
                height: parent.height
                radius: 6
                color: kopf.sp.farbe !== "" ? kopf.sp.farbe : farbe.ok
                visible: kopf.sp.anteil > 0
                Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
            }
            TX { anchors.centerIn: parent; text: kopf.sp.text; gr: 10.5; font.bold: true; color: "#ffffff" }
            ToolTip.visible: spMaus.containsMouse
            ToolTip.delay: 400
            ToolTip.text: kopf.sp.tipp
            MouseArea { id: spMaus; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
        }
        Rectangle {                                    // Status: Punkt und kurzer Text
            id: status
            anchors.verticalCenter: parent.verticalCenter
            readonly property color ton: kopf.k.art === "aus" ? farbe.fehler
                                       : kopf.k.art === "arbeitet" ? farbe.lila : farbe.ok
            width: Math.min(statusZeile.implicitWidth + 24, Math.max(60, kopf.width / 2 - pille.width / 2 - 140))
            height: Math.round(30 * kopf.f)
            radius: height / 2
            border.width: 1
            border.color: farbe.rand
            Row {
                id: statusZeile
                anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 8
                Rectangle {
                    id: punkt
                    anchors.verticalCenter: parent.verticalCenter
                    width: 7; height: 7; radius: 3.5
                    color: status.ton
                    SequentialAnimation on opacity {
                        running: kopf.k.art === "arbeitet"
                        loops: Animation.Infinite
                        onRunningChanged: if (!running) punkt.opacity = 1
                        NumberAnimation { to: 0.25; duration: 600; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 1; duration: 600; easing.type: Easing.InOutSine }
                    }
                }
                TX {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, status.width - 36)
                    elide: Text.ElideRight
                    text: kopf.k.art === "aus" ? "NemiCLI beendet"
                        : kopf.k.art === "arbeitet" ? "arbeitet …"
                        : (kopf.k.modus_text !== "" ? kopf.k.modus_text : "Bereit")
                    gr: 12.5
                    color: farbe.dim
                }
            }
            color: statusMaus.containsMouse ? farbe.flaeche_hell : "transparent"
            ToolTip.visible: statusMaus.containsMouse
            ToolTip.delay: 500
            ToolTip.text: (kopf.k.status !== "" ? kopf.k.status + "\n" : "") + "Klick: Arbeitsmodus wählen"
            MouseArea {                                // Klick: Arbeitsmodus wählen (wie Shift+Tab im Terminal)
                id: statusMaus
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    const p = status.mapToItem(null, 0, status.height + 4)
                    gui.arbeitsmodusMenue(p.x, p.y)
                }
            }
        }
        SymbolKnopf {
            anchors.verticalCenter: parent.verticalCenter
            visible: kopf.k.hell_moeglich
            ikon: kopf.k.hell ? "sun" : "moon"
            tipp: "Hell/Dunkel umschalten"
            onGeklickt: gui.hellUmschalten()
        }
    }
}
