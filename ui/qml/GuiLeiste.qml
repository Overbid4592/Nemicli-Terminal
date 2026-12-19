import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import Nemi
import Steuer

// Seitenleiste des NemiCLI-Fensters (gui_quick.py): Marke, neuer Chat, Suche, Bereiche, die Chats nach Tagen und
// unten die Karte zu Einstellungen und „Über dich“. Daten: gui.leiste, gui.seite, gui.chats.
Rectangle {
    id: leiste
    width: 280
    height: 800
    color: farbe.leiste
    readonly property real f: schrift.faktor
    readonly property color akzent: farbe.cyan
    readonly property color akzentFlaeche: Qt.rgba(akzent.r, akzent.g, akzent.b, 0.13)
    readonly property color schein: Qt.rgba(1, 1, 1, 0.055)
    readonly property var seiten: [
        { id: "galerie", ikon: "image", text: "Galerie", tipp: "Strg+2" },
        { id: "personas", ikon: "wand", text: "Persönlichkeiten", tipp: "Strg+3" },
        { id: "skills", ikon: "grid", text: "Skills", tipp: "Strg+4" }
    ]
    readonly property var fenster: [
        { id: "musik", zeichen: "🎵", text: "Musik" },
        { id: "charaktere", zeichen: "🎭", text: "Charaktere" },
        { id: "apps", zeichen: "🛍", text: "Apps" }
    ]

    Rectangle { anchors { top: parent.top; bottom: parent.bottom; right: parent.right } width: 1; color: farbe.rand }

    // Tastenkürzel als kleine Kappe
    component Taste: Rectangle {
        property alias text: tasteText.text
        width: tasteText.implicitWidth + 10
        height: tasteText.implicitHeight + 4
        radius: 5
        color: "transparent"
        border.width: 1
        border.color: farbe.rand
        TX { id: tasteText; anchors.centerIn: parent; gr: 10.5; color: farbe.blass }
    }

    // Zeile mit Auswahl: Fläche unter der Maus, gewählt mit Akzentfläche und Verlaufsstrich links
    component Zeile: Item {
        id: zeile
        property bool aktiv: false
        property string tipp
        readonly property bool ueber: zeileMaus.containsMouse
        signal geklickt()
        width: parent ? parent.width : 200
        height: Math.round(36 * leiste.f)
        Rectangle {
            anchors { fill: parent; topMargin: 1; bottomMargin: 1 }
            radius: 10
            color: zeile.aktiv ? leiste.akzentFlaeche : (zeile.ueber ? leiste.schein : "transparent")
            Behavior on color { ColorAnimation { duration: 120 } }
            Rectangle {
                visible: zeile.aktiv
                x: 0; width: 3; radius: 1.5
                anchors { top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8 }
                gradient: Gradient {
                    GradientStop { position: 0; color: farbe.cyan }
                    GradientStop { position: 1; color: farbe.lila }
                }
            }
        }
        ToolTip.visible: zeileMaus.containsMouse && zeile.tipp !== ""
        ToolTip.delay: 700
        ToolTip.text: zeile.tipp
        MouseArea {
            id: zeileMaus
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: zeile.geklickt()
        }
    }

    // Kleiner Knopf nur mit Symbol
    component SymbolKnopf: Rectangle {
        id: sk
        property string ikon
        property string tipp
        signal geklickt()
        width: Math.round(32 * leiste.f)
        height: width
        radius: 8
        color: skMaus.containsMouse ? leiste.schein : "transparent"
        Ikon { anchors.centerIn: parent; name: sk.ikon; width: Math.round(18 * leiste.f); height: width
               ton: skMaus.containsMouse ? farbe.text : farbe.blass }
        ToolTip.visible: skMaus.containsMouse && sk.tipp !== ""
        ToolTip.delay: 500
        ToolTip.text: sk.tipp
        MouseArea { id: skMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: sk.geklickt() }
    }

    Column {
        id: oben
        anchors { left: parent.left; right: parent.right; top: parent.top
                  leftMargin: 12; rightMargin: 12; topMargin: Math.round(12 * leiste.f) }
        spacing: Math.round(6 * leiste.f)

        Item {                                         // Marke, daneben einklappen
            width: parent.width
            height: Math.round(40 * leiste.f)
            Item {
                id: marke
                anchors { left: parent.left; leftMargin: 4; verticalCenter: parent.verticalCenter }
                width: Math.round(30 * leiste.f)
                height: width
                Rectangle {
                    id: markeFlaeche
                    anchors.fill: parent
                    radius: Math.round(9 * leiste.f)
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: farbe.cyan }
                        GradientStop { position: 1; color: farbe.lila }
                    }
                    layer.enabled: true
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: Qt.rgba(leiste.akzent.r, leiste.akzent.g, leiste.akzent.b, 0.55)
                        shadowBlur: 0.8
                        shadowVerticalOffset: 3
                    }
                }
                Ikon { anchors.centerIn: parent; name: "spark"; ton: "white"
                       width: Math.round(16 * leiste.f); height: width }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: gui.waehlen("chat") }
            }
            TX {
                anchors { left: marke.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
                text: "NemiCLI"
                gr: 17
                font.bold: true
            }
            SymbolKnopf {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                ikon: "sidebar"
                tipp: "Seitenleiste schließen"
                onGeklickt: gui.leisteOffen(false)
            }
        }

        Rectangle {                                    // Neuer Chat
            id: neu
            width: parent.width
            height: Math.round(42 * leiste.f)
            radius: 12
            color: farbe.flaeche
            border.width: 1
            border.color: neuMaus.containsMouse ? Qt.rgba(leiste.akzent.r, leiste.akzent.g, leiste.akzent.b, 0.4)
                                                : farbe.rand
            scale: neuMaus.pressed ? 0.98 : 1
            Behavior on border.color { ColorAnimation { duration: 150 } }
            Behavior on scale { NumberAnimation { duration: 110 } }
            Rectangle {                                // weicher Ring unter der Maus
                anchors { fill: parent; margins: -3 }
                radius: parent.radius + 3
                color: "transparent"
                border.width: 3
                border.color: leiste.akzentFlaeche
                opacity: neuMaus.containsMouse ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 150 } }
            }
            Ikon { id: neuIkon; anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                   name: "plus"; ton: farbe.cyan; width: Math.round(18 * leiste.f); height: width }
            TX { anchors { left: neuIkon.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
                 text: "Neuer Chat"; gr: 14; font.weight: Font.DemiBold }
            Taste { anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    text: "Strg N" }
            MouseArea { id: neuMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: gui.neuerChat() }
        }

        Rectangle {                                    // Chats durchsuchen
            id: suche
            width: parent.width
            height: Math.round(38 * leiste.f)
            radius: 10
            color: suchMaus.containsMouse || suchFeld.activeFocus ? leiste.schein : "transparent"
            Behavior on color { ColorAnimation { duration: 120 } }
            Ikon { id: suchIkon; anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                   name: "search"; ton: farbe.blass; width: Math.round(17 * leiste.f); height: width }
            TextField {
                id: suchFeld
                anchors { left: suchIkon.right; leftMargin: 6; right: suchTaste.left; rightMargin: 6
                          verticalCenter: parent.verticalCenter }
                placeholderText: "Chats durchsuchen …"
                placeholderTextColor: farbe.blass
                color: farbe.text
                selectionColor: farbe.cyan
                font.family: schrift.familie
                font.pixelSize: Math.round(14 * leiste.f)
                background: Item {}
                leftPadding: 2
                rightPadding: 2
                onTextChanged: gui.chatSuche(text)
                Keys.onEscapePressed: text = ""
            }
            Taste { id: suchTaste; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    text: "Strg K"; visible: suchFeld.text === "" }
            MouseArea { id: suchMaus; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton
                        cursorShape: Qt.IBeamCursor }
            Connections { target: gui; function onSucheFokus() { suchFeld.forceActiveFocus(); suchFeld.selectAll() } }
        }

        Column {                                       // Bereiche
            width: parent.width
            Repeater {
                model: leiste.seiten
                Zeile {
                    id: bereich
                    required property var modelData
                    aktiv: modelData.id === gui.seite
                    tipp: modelData.tipp
                    onGeklickt: gui.waehlen(modelData.id)
                    Ikon { id: bereichIkon; anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                           name: bereich.modelData.ikon; width: Math.round(17 * leiste.f); height: width
                           ton: bereich.aktiv ? farbe.cyan : (bereich.ueber ? farbe.text : farbe.dim) }
                    TX { anchors { left: bereichIkon.right; leftMargin: 10; right: parent.right; rightMargin: 8
                                   verticalCenter: parent.verticalCenter }
                         text: bereich.modelData.text; gr: 14; elide: Text.ElideRight
                         color: bereich.aktiv || bereich.ueber ? farbe.text : farbe.dim }
                }
            }
        }

        Flow {                                         // Fenster öffnen
            width: parent.width
            spacing: 6
            Repeater {
                model: leiste.fenster
                Rectangle {
                    id: chip
                    required property var modelData
                    width: chipText.implicitWidth + 18
                    height: Math.round(28 * leiste.f)
                    radius: height / 2
                    color: chipMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                    border.width: 1
                    border.color: farbe.rand
                    Behavior on color { ColorAnimation { duration: 120 } }
                    TX { id: chipText; anchors.centerIn: parent; text: chip.modelData.zeichen + "  " + chip.modelData.text
                         gr: 12; color: chipMaus.containsMouse ? farbe.text : farbe.dim }
                    ToolTip.visible: chipMaus.containsMouse
                    ToolTip.delay: 600
                    ToolTip.text: chip.modelData.text + "-Fenster öffnen"
                    MouseArea { id: chipMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: gui.oeffnen(chip.modelData.id) }
                }
            }
        }
    }

    ListView {                                         // Chats nach Tagen
        id: liste
        anchors { left: parent.left; right: parent.right; top: oben.bottom; bottom: fuss.top
                  leftMargin: 8; rightMargin: 8; topMargin: Math.round(4 * leiste.f) }
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: gui.chats.zeilen
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded; width: 6 }
        delegate: Item {
            id: eintrag
            required property var modelData
            width: liste.width
            height: modelData.art === "gruppe" ? Math.round(34 * leiste.f) : Math.round(36 * leiste.f)
            TX {
                visible: eintrag.modelData.art === "gruppe"
                anchors { left: parent.left; leftMargin: 10; bottom: parent.bottom; bottomMargin: 6 }
                text: eintrag.modelData.text.toUpperCase()
                gr: 11.5
                font.weight: Font.DemiBold
                font.letterSpacing: 0.7
                color: farbe.blass
            }
            Zeile {
                visible: eintrag.modelData.art === "chat"
                id: chatZeile
                aktiv: eintrag.modelData.aktiv && gui.seite === "chat"
                tipp: eintrag.modelData.text.length > 34 ? eintrag.modelData.text : ""
                onGeklickt: gui.chatOeffnen(eintrag.modelData.id)
                TX { anchors { left: parent.left; leftMargin: 10; right: parent.right; rightMargin: 8
                               verticalCenter: parent.verticalCenter }
                     text: eintrag.modelData.text; gr: 14; elide: Text.ElideRight
                     color: chatZeile.aktiv || chatZeile.ueber ? farbe.text : farbe.dim }
            }
        }
        TX {
            anchors { top: parent.top; topMargin: 18; horizontalCenter: parent.horizontalCenter }
            visible: gui.chats.leer !== ""
            text: gui.chats.leer
            gr: 13.5
            color: farbe.blass
        }
    }

    Item {                                             // Einstellungen und „Über dich“
        id: fuss
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: karte.height + 22
        Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top } height: 1; color: farbe.rand }
        Rectangle {
            id: karte
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                      leftMargin: 10; rightMargin: 10 }
            height: Math.round(52 * leiste.f)
            radius: 12
            color: gui.seite === "einstellungen" ? leiste.akzentFlaeche
                                                 : (karteMaus.containsMouse ? leiste.schein : "transparent")
            Behavior on color { ColorAnimation { duration: 120 } }
            MouseArea { id: karteMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: gui.waehlen("einstellungen") }
            Rectangle {
                id: avatar
                anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
                width: Math.round(32 * leiste.f)
                height: width
                radius: Math.round(10 * leiste.f)
                color: farbe.flaeche_hell
                border.width: 1
                border.color: farbe.flaeche_hoch
                TX { anchors.centerIn: parent; text: gui.leiste.nutzer_buchstabe; gr: 14; font.bold: true }
            }
            Column {
                anchors { left: avatar.right; leftMargin: 10; right: ueber.left; rightMargin: 4
                          verticalCenter: parent.verticalCenter }
                TX { width: parent.width; text: gui.leiste.nutzer; gr: 14; font.weight: Font.DemiBold
                     elide: Text.ElideRight }
                TX { width: parent.width; text: "Einstellungen"; gr: 12; color: farbe.blass; elide: Text.ElideRight }
            }
            SymbolKnopf {
                id: ueber
                anchors { right: regler.left; verticalCenter: parent.verticalCenter }
                ikon: "user"
                tipp: "Über dich – Name, Anrede und was die KI wissen soll"
                onGeklickt: gui.profil()
            }
            SymbolKnopf {
                id: regler
                anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                ikon: "sliders"
                tipp: "Einstellungen (Strg+,)"
                onGeklickt: gui.waehlen("einstellungen")
            }
        }
    }
}
