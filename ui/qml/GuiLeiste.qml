import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import Nemi
import Steuer

// Seitenleiste des NemiCLI-Fensters (gui_quick.py): Logo, neuer Chat, Seiten (die Auswahl gleitet als Fläche mit
// Strich), Fenster öffnen, unten die Persönlichkeit und „Über dich“. Daten: gui.leiste, gui.seite.
Rectangle {
    id: leiste
    width: 264
    height: 800
    color: farbe.leiste
    readonly property real f: schrift.faktor
    readonly property var seiten: [
        { id: "chat", zeichen: "💬", text: "Chat", tipp: "Strg+1" },
        { id: "galerie", zeichen: "🖼", text: "Galerie", tipp: "Strg+2" },
        { id: "personas", zeichen: "✦", text: "Persönlichkeiten", tipp: "Strg+3" },
        { id: "skills", zeichen: "🧩", text: "Skills", tipp: "Strg+4" },
        { id: "einstellungen", zeichen: "⚙", text: "Einstellungen", tipp: "Strg+," }
    ]
    readonly property var fenster: [
        { id: "musik", zeichen: "🎵", text: "Musik" },
        { id: "charaktere", zeichen: "🎭", text: "Charaktere" },
        { id: "apps", zeichen: "🛍", text: "Apps" }
    ]
    readonly property int gewaehlt: {
        for (let i = 0; i < seiten.length; i++)
            if (seiten[i].id === gui.seite) return i
        return -1
    }

    Rectangle { anchors { top: parent.top; bottom: parent.bottom; right: parent.right } width: 1; color: farbe.rand }

    // Eintrag: Zeichen, Text, Schein unter der Maus
    component Eintrag: Item {
        id: ein
        property string zeichen
        property string text
        property string tipp
        property bool aktiv: false
        signal geklickt()
        width: parent ? parent.width : 200
        height: Math.round(38 * leiste.f)
        Rectangle {
            anchors { fill: parent; topMargin: 2; bottomMargin: 2 }
            radius: 10
            color: farbe.flaeche_hell
            opacity: einMaus.containsMouse && !ein.aktiv ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 140 } }
        }
        TX {
            id: einZeichen
            anchors { left: parent.left; leftMargin: einMaus.containsMouse && !ein.aktiv ? 17 : 14
                      verticalCenter: parent.verticalCenter }
            Behavior on anchors.leftMargin { NumberAnimation { duration: 140 } }
            width: Math.round(22 * leiste.f)
            horizontalAlignment: Text.AlignHCenter
            text: ein.zeichen
            gr: 14
        }
        TX {
            anchors { left: einZeichen.right; leftMargin: 10; right: parent.right; rightMargin: 8
                      verticalCenter: parent.verticalCenter }
            text: ein.text
            gr: 13.5
            font.bold: ein.aktiv
            elide: Text.ElideRight
            color: ein.aktiv || einMaus.containsMouse ? farbe.text : farbe.dim
            Behavior on color { ColorAnimation { duration: 140 } }
        }
        ToolTip.visible: einMaus.containsMouse && ein.tipp !== ""
        ToolTip.delay: 600
        ToolTip.text: ein.tipp
        MouseArea {
            id: einMaus
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: ein.geklickt()
        }
    }

    Column {
        id: oben
        anchors { left: parent.left; right: parent.right; top: parent.top
                  leftMargin: 12; rightMargin: 12; topMargin: Math.round(14 * leiste.f) }
        spacing: 2

        Item {                                         // Logo „NemiCLI“ im Verlauf, daneben einklappen
            width: parent.width
            height: Math.round(44 * leiste.f)
            Item {
                id: logo
                anchors { left: parent.left; leftMargin: 6; verticalCenter: parent.verticalCenter }
                width: logoText.implicitWidth
                height: logoText.implicitHeight
                TX { id: logoText; text: "NemiCLI"; gr: 22; font.bold: true; visible: false; layer.enabled: true }
                Rectangle {
                    id: logoVerlauf
                    anchors.fill: parent
                    visible: false
                    layer.enabled: true
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: farbe.cyan }
                        GradientStop { position: 1; color: farbe.lila }
                    }
                }
                MultiEffect {
                    anchors.fill: parent
                    source: logoVerlauf
                    maskEnabled: true
                    maskSource: logoText
                    maskThresholdMin: 0.5               // weiche Kanten: Deckkraft folgt der Schrift
                    maskSpreadAtMin: 1.0
                }
            }
            Knopf {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                titel: "‹"
                gr: 16
                tipp: "Seitenleiste einklappen"
                implicitWidth: Math.round(32 * leiste.f)
                onGeklickt: gui.leisteOffen(false)
            }
        }
        Item { width: 1; height: Math.round(6 * leiste.f) }

        Rectangle {                                    // Neuer Chat: Verlaufsrand, leuchtet unter der Maus
            id: neu
            width: parent.width
            height: Math.round(42 * leiste.f)
            radius: 12
            color: neuMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche
            border.width: 1.5
            border.color: neuMaus.containsMouse ? farbe.cyan : farbe.lila
            scale: neuMaus.pressed ? 0.97 : 1
            Behavior on color { ColorAnimation { duration: 140 } }
            Behavior on border.color { ColorAnimation { duration: 160 } }
            Behavior on scale { NumberAnimation { duration: 110 } }
            TX { anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
                 text: "✎    Neuer Chat"; gr: 13.5; font.bold: true }
            Rectangle {
                anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                width: neuTaste.implicitWidth + 12
                height: neuTaste.implicitHeight + 4
                radius: 6
                color: farbe.flaeche_hell
                TX { id: neuTaste; anchors.centerIn: parent; text: "Strg+N"; gr: 10; color: farbe.blass }
            }
            MouseArea { id: neuMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: gui.neuerChat() }
        }
        Item { width: 1; height: Math.round(10 * leiste.f) }

        Item {                                         // Seiten mit gleitender Auswahl
            width: parent.width
            height: seitenSpalte.height
            Rectangle {
                id: auswahl
                visible: leiste.gewaehlt >= 0
                width: parent.width
                height: Math.round(38 * leiste.f) - 4
                y: Math.max(0, leiste.gewaehlt) * Math.round(38 * leiste.f) + 2
                radius: 10
                color: farbe.flaeche_hoch
                Behavior on y { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                Rectangle {
                    x: 3; width: 3.5; radius: 1.75
                    anchors { top: parent.top; bottom: parent.bottom; topMargin: 9; bottomMargin: 9 }
                    gradient: Gradient {
                        GradientStop { position: 0; color: farbe.lila }
                        GradientStop { position: 1; color: farbe.cyan }
                    }
                }
            }
            Column {
                id: seitenSpalte
                width: parent.width
                Repeater {
                    model: leiste.seiten
                    Eintrag {
                        required property var modelData
                        zeichen: modelData.zeichen
                        text: modelData.text
                        tipp: modelData.tipp
                        aktiv: modelData.id === gui.seite
                        onGeklickt: gui.waehlen(modelData.id)
                    }
                }
            }
        }
        Item { width: 1; height: Math.round(14 * leiste.f) }
        TX { leftPadding: 8; text: "ÖFFNEN"; gr: 10.5; font.bold: true; font.letterSpacing: 1.2; color: farbe.blass }
        Item { width: 1; height: 4 }
        Repeater {
            model: leiste.fenster
            Eintrag {
                required property var modelData
                zeichen: modelData.zeichen
                text: modelData.text
                tipp: modelData.text + "-Fenster öffnen"
                onGeklickt: gui.oeffnen(modelData.id)
            }
        }
    }

    Column {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom
                  leftMargin: 10; rightMargin: 10; bottomMargin: 10 }
        spacing: 6
        TX {
            width: parent.width
            leftPadding: 10
            wrapMode: Text.WordWrap
            text: "Strg+N neu · Strg+1–4 Seiten · Strg+, ⚙"
            gr: 10.5
            color: farbe.blass
        }
        Rectangle {                                    // Persönlichkeit, Modell und „Über dich“
            id: profil
            width: parent.width
            height: Math.round(58 * leiste.f)
            radius: 12
            color: profilMaus.containsMouse ? farbe.flaeche : "transparent"
            border.width: 1
            border.color: profilMaus.containsMouse ? farbe.rand : "transparent"
            Behavior on color { ColorAnimation { duration: 140 } }
            Rectangle {
                id: avatar
                anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
                width: Math.round(36 * leiste.f)
                height: width
                radius: width / 2
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: farbe.cyan }
                    GradientStop { position: 1; color: farbe.lila }
                }
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: Math.max(2, parent.width / 14)
                    radius: width / 2
                    color: farbe.flaeche_hoch
                    TX { anchors.centerIn: parent; text: gui.leiste.buchstabe; gr: 14; font.bold: true }
                }
            }
            Column {
                anchors { left: avatar.right; leftMargin: 10; right: ueber.left; rightMargin: 6
                          verticalCenter: parent.verticalCenter }
                TX { width: parent.width; text: gui.leiste.name; gr: 13.5; font.bold: true; elide: Text.ElideRight }
                TX { width: parent.width; text: gui.leiste.modell; gr: 11; color: farbe.blass; elide: Text.ElideRight
                     visible: text !== "" }
            }
            TX {
                id: ueber
                anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                text: "👤 Über dich"
                gr: 11
                color: profilMaus.containsMouse ? farbe.cyan : farbe.blass
                Behavior on color { ColorAnimation { duration: 140 } }
            }
            ToolTip.visible: profilMaus.containsMouse
            ToolTip.delay: 600
            ToolTip.text: "Über dich – Name, Anrede und was die KI wissen soll"
            MouseArea { id: profilMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: gui.profil() }
        }
    }
}
