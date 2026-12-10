import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import QtQuick.Layouts
import Nemi
import Steuer

// Seiten des NemiCLI-Fensters neben dem Chat (gui_quick.py): Galerie, Persönlichkeiten, Skills, Einstellungen.
// Durchsichtig über dem Fenster. Daten: gui.seite, gui.galerie, gui.personas, gui.skills, gui.einstellungen.
Item {
    id: seiten
    width: 1100
    height: 780
    readonly property real f: schrift.faktor
    readonly property int rand: Math.round(32 * f)

    // Kopf einer Seite: Titel, ein Satz, rechts Platz für einen Knopf
    component Kopf: Column {
        property string titel
        property string satz
        property string status
        width: parent ? parent.width : 600
        spacing: Math.round(4 * seiten.f)
        TX { text: parent.titel; gr: 24; font.bold: true }
        TX { width: parent.width; text: parent.satz; gr: 13; color: farbe.blass; wrapMode: Text.WordWrap
             visible: text !== "" }
        TX { width: parent.width; text: parent.status; gr: 12; color: farbe.dim; wrapMode: Text.WordWrap
             visible: text !== "" }
    }

    component Leiste: ScrollBar {
        id: sb
        policy: ScrollBar.AsNeeded
        contentItem: Rectangle { implicitWidth: 6; radius: 3; color: farbe.rand; opacity: sb.size < 1 ? 1 : 0 }
    }

    // Karte: Fläche mit Rand, hebt sich unter der Maus; `leuchten` = Verlaufsrand
    component Karte: Rectangle {
        id: ka
        property bool leuchten: false
        property bool klickbar: true
        readonly property bool ueber: kaMaus.containsMouse
        signal geklickt()
        radius: 16
        color: ueber && klickbar ? farbe.flaeche_hell : farbe.flaeche
        border.width: leuchten ? 1.5 : 1
        border.color: leuchten ? farbe.lila : (ueber && klickbar ? farbe.cyan : farbe.rand)
        transform: Translate { y: ka.ueber && ka.klickbar ? -2 : 0
                               Behavior on y { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } } }
        Behavior on color { ColorAnimation { duration: 150 } }
        Behavior on border.color { ColorAnimation { duration: 150 } }
        MouseArea { id: kaMaus; anchors.fill: parent; hoverEnabled: true; enabled: ka.klickbar
                    cursorShape: ka.klickbar ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: ka.geklickt() }
    }

    // Verlaufsring mit Anfangsbuchstaben
    component Ring: Rectangle {
        property string buchstabe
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
            TX { anchors.centerIn: parent; text: parent.parent.buchstabe; gr: 14; font.bold: true }
        }
    }

    StackLayout {
        id: stapel
        anchors { fill: parent; leftMargin: seiten.rand; rightMargin: seiten.rand; topMargin: 10; bottomMargin: 12 }
        currentIndex: ["galerie", "personas", "skills", "einstellungen"].indexOf(gui.seite)

        // -- Galerie ---------------------------------------------------------------------
        Item {
            Kopf { id: galKopf; titel: "Galerie"; satz: gui.galerie.info }
            GridView {
                id: raster
                anchors { left: parent.left; right: parent.right; top: galKopf.bottom; bottom: parent.bottom
                          topMargin: Math.round(16 * seiten.f) }
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                readonly property int spalten: Math.max(2, Math.floor(width / Math.round(232 * seiten.f)))
                cellWidth: Math.floor(width / spalten)
                cellHeight: cellWidth
                model: gui.galerie.bilder
                ScrollBar.vertical: Leiste {}
                delegate: Item {
                    id: zelle
                    required property var modelData
                    width: raster.cellWidth
                    height: raster.cellHeight
                    Item {
                        id: bildRahmen
                        anchors { fill: parent; margins: 6 }
                        scale: bildMaus.containsMouse ? 1.03 : 1
                        Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                        Rectangle { anchors.fill: parent; radius: 14; color: farbe.flaeche }
                        Image {
                            id: bild
                            anchors.fill: parent
                            source: zelle.modelData.url
                            asynchronous: true
                            autoTransform: true
                            fillMode: Image.PreserveAspectCrop
                            sourceSize.width: Math.round(raster.cellWidth * 1.3)
                            sourceSize.height: Math.round(raster.cellHeight * 1.3)
                            visible: false
                            layer.enabled: true
                        }
                        Rectangle { id: maske; anchors.fill: parent; radius: 14; visible: false; layer.enabled: true }
                        MultiEffect {
                            anchors.fill: parent
                            source: bild
                            maskEnabled: true
                            maskSource: maske
                            maskThresholdMin: 0.5
                            maskSpreadAtMin: 1.0
                            opacity: bild.status === Image.Ready ? 1 : 0
                            Behavior on opacity { NumberAnimation { duration: 260 } }
                        }
                        Rectangle {
                            anchors.fill: parent
                            radius: 14
                            color: "transparent"
                            border.width: bildMaus.containsMouse ? 2 : 1
                            border.color: bildMaus.containsMouse ? farbe.cyan : Qt.alpha(farbe.rand, 0.6)
                            Behavior on border.color { ColorAnimation { duration: 160 } }
                        }
                        MouseArea { id: bildMaus; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor; onClicked: gui.bild(zelle.modelData.pfad) }
                    }
                }
            }
        }

        // -- Persönlichkeiten ------------------------------------------------------------
        Item {
            Kopf { id: perKopf; titel: "Persönlichkeiten"
                   satz: "Wer dir antwortet. Ein Klick wechselt – für Terminal und Fenster." }
            Flickable {
                anchors { left: parent.left; right: parent.right; top: perKopf.bottom; bottom: parent.bottom
                          topMargin: Math.round(16 * seiten.f) }
                clip: true
                contentHeight: perFluss.height + 20
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: Leiste {}
                Flow {
                    id: perFluss
                    width: parent.width
                    spacing: Math.round(14 * seiten.f)
                    Repeater {
                        model: gui.personas
                        Karte {
                            id: per
                            required property var modelData
                            width: Math.round(264 * seiten.f)
                            height: Math.round(128 * seiten.f)
                            leuchten: modelData.aktiv
                            onGeklickt: gui.persona(modelData.key)
                            Ring {
                                id: perRing
                                x: Math.round(16 * seiten.f); y: Math.round(14 * seiten.f)
                                width: Math.round(40 * seiten.f); height: width
                                buchstabe: per.modelData.buchstabe
                            }
                            TX {
                                anchors { left: perRing.right; leftMargin: 12; right: aktivChip.left; rightMargin: 6
                                          verticalCenter: perRing.verticalCenter }
                                text: per.modelData.name; gr: 15; font.bold: true; elide: Text.ElideRight
                            }
                            Rectangle {
                                id: aktivChip
                                anchors { right: parent.right; rightMargin: 12; verticalCenter: perRing.verticalCenter }
                                visible: per.modelData.aktiv
                                width: visible ? aktivText.implicitWidth + 16 : 0
                                height: aktivText.implicitHeight + 6
                                radius: height / 2
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: farbe.blase_a }
                                    GradientStop { position: 1; color: farbe.blase_b }
                                }
                                TX { id: aktivText; anchors.centerIn: parent; text: "aktiv"; gr: 10.5; font.bold: true }
                            }
                            TX {
                                anchors { left: parent.left; right: parent.right; top: perRing.bottom; bottom: parent.bottom
                                          leftMargin: Math.round(16 * seiten.f); rightMargin: 14; topMargin: 8
                                          bottomMargin: 10 }
                                text: per.modelData.kurz; gr: 12; color: farbe.dim; wrapMode: Text.WordWrap
                                elide: Text.ElideRight; maximumLineCount: 3
                            }
                        }
                    }
                }
            }
        }

        // -- Skills ----------------------------------------------------------------------
        Item {
            Item {
                id: skKopf
                width: parent.width
                height: skKopfText.height
                Kopf {
                    id: skKopfText
                    width: parent.width - neuKnopf.width - 20
                    titel: "Skills"
                    satz: "Anleitungen, die NemiCLI bei Bedarf lädt. Neue entstehen im Gespräch – du siehst jeden "
                          + "Skill im Prüffenster und gibst ihn frei."
                    status: gui.skills.status
                }
                Knopf { id: neuKnopf; anchors.right: parent.right; y: 4; titel: "✎  Neuen Skill besprechen"
                        akzent: true; klein: false; onGeklickt: gui.skillNeu() }
            }
            Flickable {
                anchors { left: parent.left; right: parent.right; top: skKopf.bottom; bottom: parent.bottom
                          topMargin: Math.round(16 * seiten.f) }
                clip: true
                contentHeight: skFluss.height + 20
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: Leiste {}
                TX { visible: gui.skills.liste.length === 0; text: "Noch keine Skills."; gr: 13; color: farbe.dim }
                Flow {
                    id: skFluss
                    width: parent.width
                    spacing: Math.round(14 * seiten.f)
                    Repeater {
                        model: gui.skills.liste
                        Karte {
                            id: sk
                            required property var modelData
                            width: Math.round(372 * seiten.f)
                            height: skSpalte.height + Math.round(28 * seiten.f)
                            onGeklickt: gui.skill(modelData.kennung)
                            Column {
                                id: skSpalte
                                anchors { left: parent.left; right: parent.right; top: parent.top
                                          margins: Math.round(14 * seiten.f) }
                                spacing: 5
                                Row {
                                    spacing: 8
                                    TX { text: "🧩  " + sk.modelData.name; gr: 14.5; font.bold: true }
                                    Rectangle {
                                        visible: sk.modelData.fuer_alle
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: alleText.implicitWidth + 14
                                        height: alleText.implicitHeight + 4
                                        radius: height / 2
                                        color: farbe.flaeche_hoch
                                        TX { id: alleText; anchors.centerIn: parent; text: "für alle"; gr: 10.5
                                             color: farbe.cyan }
                                    }
                                }
                                TX { width: parent.width; text: sk.modelData.beschreibung; gr: 12; color: farbe.dim
                                     wrapMode: Text.WordWrap; visible: text !== "" }
                                TX { width: parent.width; text: "Wann: " + sk.modelData.wann; gr: 11; color: farbe.blass
                                     wrapMode: Text.WordWrap }
                            }
                        }
                    }
                }
            }
        }

        // -- Einstellungen ---------------------------------------------------------------
        Item {
            Kopf { id: einKopf; width: Math.min(parent.width, Math.round(820 * seiten.f)); titel: "Einstellungen"
                   satz: "Ein Klick genügt – die Wahl gilt sofort und bleibt gespeichert. Was hier fehlt, kannst du "
                         + "der KI sagen."
                   status: gui.einstellungen.status }
            Flickable {
                id: einRollen
                anchors { left: parent.left; right: parent.right; top: einKopf.bottom; bottom: parent.bottom
                          topMargin: Math.round(16 * seiten.f) }
                clip: true
                contentHeight: einSpalte.height + 30
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: Leiste {}
                Column {
                    id: einSpalte
                    width: Math.min(einRollen.width - 16, Math.round(820 * seiten.f))
                    spacing: Math.round(10 * seiten.f)
                    TX { visible: gui.einstellungen.leer; text: "Die Sitzung hat noch keine Einstellungen geschickt."
                         gr: 13; color: farbe.dim }
                    Repeater { model: gui.einstellungen.einfach; delegate: einKarte }
                    Rectangle {                        // Für Profis: klappt auf, der Pfeil dreht sich
                        visible: gui.einstellungen.profi.length > 0
                        width: profiText.implicitWidth + Math.round(54 * seiten.f)
                        height: Math.round(38 * seiten.f)
                        radius: 10
                        color: profiMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                        border.width: 1
                        border.color: profiMaus.containsMouse ? farbe.rand : "transparent"
                        Behavior on color { ColorAnimation { duration: 140 } }
                        TX {
                            id: profiPfeil
                            x: 14
                            anchors.verticalCenter: parent.verticalCenter
                            text: "›"
                            gr: 18
                            color: farbe.cyan
                            rotation: gui.einstellungen.profi_offen ? 90 : 0
                            Behavior on rotation { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
                        }
                        TX { id: profiText; anchors { left: profiPfeil.right; leftMargin: 12; verticalCenter: parent.verticalCenter }
                             text: "Für Profis (" + gui.einstellungen.profi.length + ")"; gr: 13.5; font.bold: true }
                        MouseArea { id: profiMaus; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor; onClicked: gui.profiUmschalten() }
                    }
                    Repeater { model: gui.einstellungen.profi_offen ? gui.einstellungen.profi : []; delegate: einKarte }
                }
            }
            Component {
                id: einKarte
                Karte {
                    id: ek
                    required property var modelData
                    width: einSpalte.width
                    height: ekSpalte.height + Math.round(26 * seiten.f)
                    klickbar: false
                    Column {
                        id: ekSpalte
                        anchors { left: parent.left; right: parent.right; top: parent.top
                                  margins: Math.round(14 * seiten.f) }
                        spacing: 6
                        TX { text: ek.modelData.titel; gr: 14.5; font.bold: true }
                        TX { width: parent.width; text: ek.modelData.erklaerung; gr: 12; color: farbe.blass
                             wrapMode: Text.WordWrap; visible: text !== "" }
                        Flow {
                            width: parent.width
                            spacing: 6
                            topPadding: 2
                            Repeater {
                                model: ek.modelData.optionen
                                Knopf {
                                    required property var modelData
                                    titel: modelData.text + (modelData.aktiv ? "  ✓" : "")
                                    tipp: modelData.tipp
                                    akzent: modelData.aktiv
                                    onGeklickt: gui.einstellung(ek.modelData.befehl, modelData.wert)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // Seitenwechsel: kurz einblenden und von unten hereingleiten
    Connections {
        target: gui
        function onSeiteGeaendert() { wechsel.restart() }
    }
    ParallelAnimation {
        id: wechsel
        NumberAnimation { target: stapel; property: "opacity"; from: 0; to: 1; duration: 240 }
        NumberAnimation { target: stapel; property: "anchors.topMargin"; from: 26; to: 10; duration: 300
                          easing.type: Easing.OutCubic }
    }
}
