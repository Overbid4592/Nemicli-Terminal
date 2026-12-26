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
                                // Bild der Persönlichkeit über dem Buchstaben; ohne Bild bleibt der Buchstabe
                                Portraet { anchors.fill: parent; url: per.modelData.bild; ring: 2 }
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

        // -- Einstellungen: Bereiche und Suche links, Zeilen in Karten rechts -------------------------
        Item {
            id: einSeite
            Rectangle {
                id: einNav
                width: Math.round(250 * seiten.f)
                height: parent.height
                radius: 18
                color: farbe.flaeche
                border.width: 1
                border.color: farbe.rand
                Column {
                    id: navKopf
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Math.round(12 * seiten.f) }
                    spacing: Math.round(10 * seiten.f)
                    TX { leftPadding: 6; topPadding: 4; text: "Einstellungen"; gr: 17; font.bold: true }
                    Rectangle {
                        width: parent.width
                        height: Math.round(38 * seiten.f)
                        radius: 11
                        color: farbe.flaeche_hell
                        border.width: 1
                        border.color: navSuche.activeFocus ? farbe.cyan : "transparent"
                        Ikon { id: navLupe; anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter }
                               name: "search"; ton: farbe.blass; width: Math.round(16 * seiten.f); height: width }
                        TextField {
                            id: navSuche
                            anchors { left: navLupe.right; leftMargin: 6; right: parent.right; rightMargin: 8
                                      verticalCenter: parent.verticalCenter }
                            placeholderText: "Einstellung suchen …"
                            placeholderTextColor: farbe.blass
                            color: farbe.text
                            selectionColor: farbe.cyan
                            font.family: schrift.familie
                            font.pixelSize: Math.round(13.5 * seiten.f)
                            background: Item {}
                            text: gui.einstellungen.suche
                            onTextEdited: gui.einstellSuche(text)
                            Keys.onEscapePressed: gui.einstellSuche("")
                        }
                    }
                }
                ListView {
                    id: navListe
                    anchors { left: parent.left; right: parent.right; top: navKopf.bottom; bottom: parent.bottom
                              margins: Math.round(8 * seiten.f); topMargin: Math.round(10 * seiten.f) }
                    clip: true
                    spacing: 2
                    boundsBehavior: Flickable.StopAtBounds
                    model: gui.einstellungen.bereiche
                    delegate: Rectangle {
                        id: nv
                        required property var modelData
                        readonly property bool an: modelData.id === gui.einstellungen.aktiv && gui.einstellungen.suche === ""
                        width: navListe.width
                        height: Math.round(42 * seiten.f)
                        radius: 11
                        color: an ? farbe.flaeche_hoch : (nvMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                        Behavior on color { ColorAnimation { duration: 120 } }
                        Rectangle {
                            id: nvIkon
                            x: 6
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.round(30 * seiten.f)
                            height: width
                            radius: 9
                            color: farbe.flaeche_hell
                            Rectangle {
                                anchors.fill: parent
                                radius: parent.radius
                                opacity: nv.an ? 1 : 0
                                Behavior on opacity { NumberAnimation { duration: 200 } }
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: farbe.cyan }
                                    GradientStop { position: 1; color: farbe.lila }
                                }
                            }
                            Ikon { anchors.centerIn: parent; name: nv.modelData.ikon; ton: nv.an ? "white" : farbe.blass
                                   width: Math.round(16 * seiten.f); height: width }
                        }
                        TX { anchors { left: nvIkon.right; leftMargin: 12; right: parent.right; rightMargin: 8
                                       verticalCenter: parent.verticalCenter }
                             text: nv.modelData.titel; gr: 14; elide: Text.ElideRight
                             color: nv.an ? farbe.text : farbe.blass; font.bold: nv.an }
                        MouseArea { id: nvMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: gui.einstellBereich(nv.modelData.id) }
                    }
                }
            }

            Flickable {
                id: einRollen
                anchors { left: einNav.right; right: parent.right; top: parent.top; bottom: parent.bottom
                          leftMargin: Math.round(12 * seiten.f) }
                clip: true
                contentHeight: einSpalte.height + Math.round(60 * seiten.f)
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: Leiste {}
                Connections { target: gui; function onEinstellungenGeaendert() {
                    if (gui.einstellungen.kopf.titel !== einSpalte.zuletzt) { einRollen.contentY = 0
                                                                              einSpalte.zuletzt = gui.einstellungen.kopf.titel } } }
                Column {
                    id: einSpalte
                    property string zuletzt
                    width: Math.min(einRollen.width - Math.round(40 * seiten.f), Math.round(780 * seiten.f))
                    x: Math.round((einRollen.width - width) / 2)
                    topPadding: Math.round(26 * seiten.f)
                    spacing: Math.round(26 * seiten.f)
                    Row {                                  // Kopf: Symbol im Glut-Verlauf, Titel, Satz
                        spacing: Math.round(16 * seiten.f)
                        Item {
                            width: Math.round(54 * seiten.f)
                            height: width
                            Rectangle {
                                anchors.fill: parent
                                radius: 17
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: farbe.cyan }
                                    GradientStop { position: 1; color: farbe.lila }
                                }
                                layer.enabled: true
                                layer.effect: MultiEffect {
                                    shadowEnabled: true
                                    shadowColor: farbe.cyan
                                    shadowOpacity: 0.45
                                    shadowBlur: 1.0
                                    shadowVerticalOffset: Math.round(8 * seiten.f)
                                }
                            }
                            Ikon { anchors.centerIn: parent; name: gui.einstellungen.kopf.ikon; ton: "white"
                                   width: Math.round(24 * seiten.f); height: width }
                        }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            width: einSpalte.width - Math.round(70 * seiten.f)
                            spacing: 3
                            TX { text: gui.einstellungen.kopf.titel; gr: 27; font.bold: true }
                            TX { width: parent.width; text: gui.einstellungen.kopf.satz; gr: 13.5; color: farbe.blass
                                 wrapMode: Text.WordWrap; visible: text !== "" }
                            TX { width: parent.width; text: gui.einstellungen.status; gr: 12; color: farbe.dim
                                 wrapMode: Text.WordWrap; visible: text !== "" }
                        }
                    }
                    TX { visible: gui.einstellungen.leer; text: "Die Sitzung hat noch keine Einstellungen geschickt."
                         gr: 13; color: farbe.dim }
                    Repeater {
                        model: gui.einstellungen.abschnitte
                        delegate: Column {
                            id: ab
                            required property var modelData
                            width: einSpalte.width
                            spacing: Math.round(9 * seiten.f)
                            TX { leftPadding: 4; text: ab.modelData.titel.toUpperCase(); gr: 11.5; font.bold: true
                                 font.letterSpacing: 0.7; color: farbe.dim }
                            Rectangle {
                                width: parent.width
                                height: abZeilen.height
                                radius: 18
                                color: farbe.flaeche
                                border.width: 1
                                border.color: farbe.rand
                                Column {
                                    id: abZeilen
                                    width: parent.width
                                    Repeater { model: ab.modelData.zeilen; delegate: einZeile }
                                }
                            }
                        }
                    }
                }
            }

            // Eine Zeile: Titel und Erklärung links, rechts der Schalter; Info-Text steht darunter
            Component {
                id: einZeile
                Item {
                    id: ze
                    required property var modelData
                    required property int index
                    readonly property var zl: modelData
                    readonly property bool stapel: zl.art === "info"
                    readonly property int innen: Math.round(20 * seiten.f)
                    width: parent ? parent.width : 600
                    height: Math.max(Math.round(66 * seiten.f),
                                     (stapel ? zeText.height + zeSteuer.height + Math.round(10 * seiten.f)
                                             : Math.max(zeText.height, zeSteuer.height)) + Math.round(30 * seiten.f))
                    Rectangle {                            // unter der Maus leicht heller
                        anchors { fill: parent; margins: 1 }
                        radius: 17
                        color: farbe.flaeche_hell
                        opacity: zeMaus.containsMouse ? 0.6 : 0
                        Behavior on opacity { NumberAnimation { duration: 150 } }
                    }
                    Rectangle { visible: ze.index > 0; width: parent.width; height: 1; color: farbe.rand }
                    MouseArea { id: zeMaus; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                    Column {
                        id: zeText
                        x: ze.innen
                        y: ze.stapel ? Math.round(15 * seiten.f) : Math.round((ze.height - height) / 2)
                        width: ze.width - 2 * ze.innen - (ze.stapel ? 0 : zeSteuer.width + Math.round(24 * seiten.f))
                        spacing: 2
                        TX { width: parent.width; text: ze.zl.titel; gr: 14.5; font.bold: true; wrapMode: Text.WordWrap }
                        TX { width: parent.width; text: ze.zl.hilfe; gr: 12.5; color: farbe.blass; wrapMode: Text.WordWrap
                             visible: text !== "" }
                    }
                    Loader {
                        id: zeSteuer
                        x: ze.stapel ? ze.innen : ze.width - ze.innen - width
                        y: ze.stapel ? zeText.y + zeText.height + Math.round(10 * seiten.f) : Math.round((ze.height - height) / 2)
                        sourceComponent: ({ kipp: kippK, wahl: wahlK, liste: listeK, zahl: zahlK, text: textK, info: infoK,
                                            knopf: knopfK })[ze.zl.art] || null
                    }
                    Component {
                        id: kippK
                        Kipp { an: ze.zl.an; tipp: ze.zl.optionen.length ? ze.zl.optionen[0].tipp.split(" ")[0] : ""
                               onUmschalten: gui.einstellWahl(ze.zl.id, ze.zl.an ? "aus" : "an") }
                    }
                    Component {
                        id: wahlK
                        Rectangle {                        // Segmente: die aktive Wahl hebt sich ab
                            width: wahlReihe.width + 8
                            height: Math.round(36 * seiten.f)
                            radius: 11
                            color: farbe.flaeche_hell
                            Row {
                                id: wahlReihe
                                x: 4
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 2
                                Repeater {
                                    model: ze.zl.optionen
                                    Rectangle {
                                        id: sg
                                        required property var modelData
                                        width: sgText.implicitWidth + Math.round(22 * seiten.f)
                                        height: Math.round(28 * seiten.f)
                                        radius: 8
                                        color: modelData.aktiv ? farbe.flaeche_hoch : (sgMaus.containsMouse ? farbe.flaeche : "transparent")
                                        border.width: modelData.aktiv ? 1 : 0
                                        border.color: farbe.rand
                                        Behavior on color { ColorAnimation { duration: 120 } }
                                        TX { id: sgText; anchors.centerIn: parent; text: sg.modelData.text; gr: 12.5
                                             font.bold: sg.modelData.aktiv; color: sg.modelData.aktiv ? farbe.text : farbe.blass }
                                        MouseArea { id: sgMaus; anchors.fill: parent; hoverEnabled: true
                                                    cursorShape: Qt.PointingHandCursor
                                                    onClicked: if (!sg.modelData.aktiv) gui.einstellWahl(ze.zl.id, sg.modelData.wert) }
                                        ToolTip.visible: sgMaus.containsMouse
                                        ToolTip.delay: 600
                                        ToolTip.text: sg.modelData.tipp
                                    }
                                }
                            }
                        }
                    }
                    Component {
                        id: listeK
                        Rectangle {                        // Aufklappliste
                            id: li
                            width: Math.min(Math.round(260 * seiten.f), liText.implicitWidth + Math.round(46 * seiten.f))
                            height: Math.round(36 * seiten.f)
                            radius: 10
                            color: liMaus.containsMouse || liPop.opened ? farbe.flaeche_hoch : farbe.flaeche_hell
                            border.width: 1
                            border.color: liPop.opened ? farbe.cyan : farbe.rand
                            TX { id: liText; anchors { left: parent.left; leftMargin: 12; right: liPfeil.left; rightMargin: 6
                                                       verticalCenter: parent.verticalCenter }
                                 text: ze.zl.wert_text; gr: 13; elide: Text.ElideRight }
                            Ikon { id: liPfeil; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                                   name: "chevronDown"; ton: farbe.blass; width: Math.round(15 * seiten.f); height: width }
                            MouseArea { id: liMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: liPop.opened ? liPop.close() : liPop.open() }
                            Popup {
                                id: liPop
                                objectName: "einAufklapp"
                                margins: 8
                                y: li.height + 4
                                x: li.width - width
                                width: Math.max(li.width, Math.round(240 * seiten.f))
                                height: Math.min(liListe.contentHeight + 12, Math.round(320 * seiten.f))
                                padding: 6
                                background: Rectangle { radius: 12; color: farbe.flaeche_hoch; border.width: 1; border.color: farbe.rand }
                                ListView {
                                    id: liListe
                                    anchors.fill: parent
                                    clip: true
                                    boundsBehavior: Flickable.StopAtBounds
                                    model: ze.zl.optionen
                                    ScrollBar.vertical: Leiste {}
                                    delegate: Rectangle {
                                        id: lo
                                        required property var modelData
                                        width: liListe.width
                                        height: Math.round(34 * seiten.f)
                                        radius: 8
                                        color: loMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                                        TX { anchors { left: parent.left; leftMargin: 10; right: loHaken.left; rightMargin: 6
                                                       verticalCenter: parent.verticalCenter }
                                             text: lo.modelData.text; gr: 13; elide: Text.ElideRight; font.bold: lo.modelData.aktiv }
                                        Ikon { id: loHaken; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                                               name: "check"; ton: farbe.cyan; visible: lo.modelData.aktiv
                                               width: Math.round(15 * seiten.f); height: width }
                                        MouseArea { id: loMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                    onClicked: { liPop.close(); if (!lo.modelData.aktiv) gui.einstellWahl(ze.zl.id, lo.modelData.wert) } }
                                    }
                                }
                            }
                        }
                    }
                    Component {
                        id: zahlK
                        Row {                              // Zahl: Enter übernimmt, leer = Vorgabe
                            spacing: 8
                            TX { anchors.verticalCenter: parent.verticalCenter; visible: ze.zl.geaendert; text: "Vorgabe"
                                 gr: 12.5; color: vgMaus.containsMouse ? farbe.text : farbe.cyan
                                 MouseArea { id: vgMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                             onClicked: gui.einstellWahl(ze.zl.id, "") } }
                            Rectangle {
                                width: Math.round(118 * seiten.f)
                                height: Math.round(36 * seiten.f)
                                radius: 10
                                color: farbe.flaeche_hell
                                border.width: 1
                                border.color: zf.activeFocus ? farbe.cyan : farbe.rand
                                TextField {
                                    id: zf
                                    anchors { fill: parent; leftMargin: 10; rightMargin: 8 }
                                    text: ze.zl.wert_feld
                                    placeholderText: ze.zl.vorgabe_text
                                    placeholderTextColor: farbe.blass
                                    color: farbe.text
                                    selectionColor: farbe.cyan
                                    font.family: schrift.familie
                                    font.pixelSize: Math.round(13 * seiten.f)
                                    horizontalAlignment: Text.AlignRight
                                    verticalAlignment: Text.AlignVCenter
                                    background: Item {}
                                    validator: RegularExpressionValidator { regularExpression: /^[0-9]*([.,][0-9]*)?$/ }
                                    onAccepted: if (text !== ze.zl.wert_feld) gui.einstellWahl(ze.zl.id, text)
                                    Keys.onEscapePressed: { text = ze.zl.wert_feld; focus = false }
                                }
                            }
                            TX { anchors.verticalCenter: parent.verticalCenter; text: ze.zl.einheit; gr: 12.5; color: farbe.blass
                                 visible: text !== "" }
                        }
                    }
                    Component {
                        id: textK
                        Rectangle {                        // Freier Text: Enter übernimmt, leer = Vorgabe
                            width: Math.round(240 * seiten.f)
                            height: Math.round(36 * seiten.f)
                            radius: 10
                            color: farbe.flaeche_hell
                            border.width: 1
                            border.color: tf.activeFocus ? farbe.cyan : farbe.rand
                            TextField {
                                id: tf
                                anchors { fill: parent; leftMargin: 10; rightMargin: 8 }
                                text: ze.zl.wert_feld
                                maximumLength: ze.zl.hi || 200
                                placeholderText: ze.zl.vorgabe_text
                                placeholderTextColor: farbe.blass
                                color: farbe.text
                                selectionColor: farbe.cyan
                                font.family: schrift.familie
                                font.pixelSize: Math.round(13 * seiten.f)
                                verticalAlignment: Text.AlignVCenter
                                background: Item {}
                                onAccepted: if (text !== ze.zl.wert_feld) gui.einstellWahl(ze.zl.id, text)
                                Keys.onEscapePressed: { text = ze.zl.wert_feld; focus = false }
                            }
                        }
                    }
                    Component {
                        id: infoK
                        TX { width: ze.width - 2 * ze.innen; text: ze.zl.wert_text; gr: 12.5; color: farbe.text
                             wrapMode: Text.WordWrap; visible: text !== ""; textFormat: Text.PlainText }
                    }
                    Component {
                        id: knopfK
                        Knopf { titel: ze.zl.knopf_text; onGeklickt: gui.einstellWahl(ze.zl.id, "") }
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
