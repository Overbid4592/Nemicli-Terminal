import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// LoRA-Werkstatt (lora_quick.py): Bilder, Prüfung, Training, Bibliothek. Daten und Klicks über `lora`.
Item {
    id: fenster
    width: 960
    height: 980
    readonly property var st: lora.stand

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Beschriftung: T { color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }

    component KleinKnopf: WellenKnopf { grundfarbe: farbe.flaeche_hoch; implicitHeight: 38 }

    component Auswahl: ComboBox {
        id: box
        implicitHeight: 38
        contentItem: T { leftPadding: 12; text: box.displayText; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; font.pixelSize: Math.round(14 * schrift.faktor) }
        background: Rectangle { radius: rund.klein; color: farbe.flaeche; border.color: box.hovered ? farbe.cyan : farbe.rand }
    }

    component Bildfeld: Column {
        id: bf
        property string titel
        property var bild: ({ url: "", text: "" })
        spacing: 4
        Beschriftung { text: bf.titel; font.pixelSize: Math.round(12 * schrift.faktor) }
        Rectangle {
            width: 150; height: 210; radius: 10
            color: farbe.flaeche
            clip: true
            Image {
                anchors.fill: parent
                source: bf.bild.url || ""
                fillMode: Image.PreserveAspectFit
                sourceSize.width: 300
                asynchronous: true
                opacity: status === Image.Ready ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 450 } }
            }
        }
        T { text: bf.bild.text || ""; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }
    }

    Flickable {
        id: blatt
        anchors { fill: parent; margins: 22 }
        contentHeight: spalte.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            id: spalte
            width: blatt.width
            spacing: 8

            T { text: "🧬 LoRA-Werkstatt"; font.pixelSize: Math.round(26 * schrift.faktor); font.bold: true }
            T { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor)
                text: "Bilder aus „LoRA-Bilder“, aus der Galerie (🧬 Daraus LoRA) oder hier hineinziehen, prüfen, trainieren – eine Figur oder nur ein Bereich, mit oder ohne Charakter." }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Beschriftung { text: "Name" }
                TextField {
                    id: name
                    Layout.fillWidth: true
                    implicitWidth: 200
                    implicitHeight: 40
                    color: farbe.text; placeholderTextColor: farbe.blass
                    font.family: schrift.familie; font.pixelSize: Math.round(14 * schrift.faktor)
                    placeholderText: "z. B. beispiel  →  im Prompt: [beispiel] sitzt im Café"
                    selectByMouse: true
                    onTextChanged: lora.nameGeaendert(text)
                    background: Rectangle { radius: rund.klein; color: farbe.flaeche; border.width: name.activeFocus ? 2 : 1
                                            border.color: name.activeFocus ? farbe.cyan : farbe.rand }
                }
                T { text: fenster.st.name_hinweis; color: farbe.blass; font.pixelSize: Math.round(13 * schrift.faktor) }
                T { text: "🎨 Bild (Krea 2)"; color: farbe.cyan; font.pixelSize: Math.round(13 * schrift.faktor) }
            }

            Beschriftung { text: "Bilder  ⬇ hier hineinziehen (Dateien oder Ordner)" }
            Rectangle {
                id: ablage
                Layout.fillWidth: true
                Layout.preferredHeight: 300
                radius: rund.mittel
                color: zieher.containsDrag ? Qt.alpha(farbe.cyan, 0.08) : farbe.flaeche
                border.width: zieher.containsDrag ? 2 : 1
                border.color: zieher.containsDrag ? farbe.cyan : farbe.rand
                Behavior on color { ColorAnimation { duration: 180 } }

                DropArea {
                    id: zieher
                    anchors.fill: parent
                    onDropped: (drop) => {
                        if (drop.hasUrls) {
                            lora.dazu(drop.urls.map(u => u.toString()))
                            drop.acceptProposedAction()
                        }
                    }
                }
                T { anchors.centerIn: parent; visible: raster.count === 0; color: farbe.blass; font.pixelSize: Math.round(15 * schrift.faktor)
                    text: zieher.containsDrag ? "Loslassen – die Bilder kommen dazu" : "⬇  Bilder oder Ordner hier hineinziehen" }

                GridView {
                    id: raster
                    anchors { fill: parent; margins: 8 }
                    clip: true
                    cellWidth: 134; cellHeight: 156
                    model: lora.bilderModell                 // ListenModell: Umschalten meldet nur die Zeile
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Item {
                        id: kachel
                        required property string name
                        required property bool an
                        required property string zeichen
                        required property string tipp
                        required property string url
                        required property int index
                        width: 134; height: 156
                        Rectangle {
                            anchors { fill: parent; margins: 4 }
                            radius: 10
                            color: kachelMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                            border.color: kachel.an ? farbe.cyan : farbe.rand
                            border.width: kachel.an ? 2 : 1
                            Behavior on border.color { ColorAnimation { duration: 150 } }
                            Image {
                                id: bild
                                x: 8; y: 8; width: parent.width - 16; height: 110
                                source: kachel.url
                                fillMode: Image.PreserveAspectCrop
                                sourceSize.width: 220
                                asynchronous: true
                                opacity: status === Image.Ready ? (kachel.an ? 1 : 0.4) : 0
                                Behavior on opacity { NumberAnimation { duration: 350 } }
                            }
                            Rectangle {                              // Häkchen
                                anchors { right: bild.right; top: bild.top; margins: 4 }
                                width: 24; height: 24; radius: 12
                                color: kachel.an ? farbe.cyan : Qt.rgba(0, 0, 0, 0.5)
                                border.color: "white"; border.width: kachel.an ? 0 : 1
                                scale: kachel.an ? 1 : 0.85
                                Behavior on scale { SpringAnimation { spring: 5; damping: 0.3 } }
                                T { anchors.centerIn: parent; text: kachel.an ? "✓" : ""; color: farbe.grund; font.bold: true }
                            }
                            T { x: 8; y: 122; width: parent.width - 16; elide: Text.ElideRight; font.pixelSize: Math.round(12 * schrift.faktor)
                                text: (kachel.zeichen ? kachel.zeichen + " " : "") + kachel.name
                                color: kachel.an ? farbe.text : farbe.dim }
                        }
                        ToolTip.visible: kachelMaus.containsMouse; ToolTip.delay: 500; ToolTip.text: kachel.tipp
                        MouseArea { id: kachelMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: lora.bildUmschalten(kachel.index)
                            onDoubleClicked: lora.bildOeffnen(kachel.index) }
                    }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                KleinKnopf { text: "📁  Bilder wählen …"; onGeklickt: lora.waehlen() }
                KleinKnopf { text: "🔍  Prüfen"; enabled: !fenster.st.laeuft; onGeklickt: lora.pruefen() }
                KleinKnopf { text: "✔️  Alle an"; onGeklickt: lora.alleSetzen(true) }
                KleinKnopf { text: "🛑  Alle aus"; onGeklickt: lora.alleSetzen(false) }
                KleinKnopf { text: "🧹  Leeren"; onGeklickt: lora.leeren() }
            }
            T { Layout.fillWidth: true; text: fenster.st.zaehler; color: fenster.f(fenster.st.zaehler_farbe); font.pixelSize: Math.round(13 * schrift.faktor) }
            T { Layout.fillWidth: true; visible: text !== ""; wrapMode: Text.WordWrap; text: fenster.st.pruef; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }

            Rectangle { Layout.fillWidth: true; Layout.topMargin: 6; Layout.bottomMargin: 4; height: 1; color: farbe.rand }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Beschriftung { text: "Schritte" }
                Row {
                    spacing: 2
                    Repeater {
                        model: ["−", "+"]
                        delegate: Rectangle {
                            required property string modelData
                            required property int index
                            width: 34; height: 38; radius: rund.klein
                            color: sMaus.pressed ? farbe.flaeche_hoch : (sMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
                            border.color: farbe.rand
                            T { anchors.centerIn: parent; text: modelData; font.pixelSize: Math.round(18 * schrift.faktor); color: farbe.dim }
                            MouseArea { id: sMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: lora.schritteSetzen(fenster.st.schritte + (index ? 100 : -100)) }
                        }
                    }
                    Rectangle { width: 76; height: 38; radius: rund.klein; color: farbe.flaeche; border.color: farbe.rand
                        T { anchors.centerIn: parent; text: fenster.st.schritte; font.bold: true }
                        ToolTip.visible: schrittMaus.hovered; ToolTip.delay: 500
                        ToolTip.text: "Mehr Schritte lernen genauer, dauern länger (Krea 2: etwa 5 s je Schritt)"
                        HoverHandler { id: schrittMaus } }
                }
                Item { Layout.fillWidth: true }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 24
                Schalter { implicitWidth: 300; text: "🖼 Testbild alle 200 Schritte"; an: fenster.st.vorschau_an
                           onUmgeschaltet: (an) => lora.vorschauSetzen(an) }
                Schalter { implicitWidth: 360; text: "🎨 Probebilder danach (0,6 · 0,8 · 1,0)"; an: fenster.st.proben_an
                           onUmgeschaltet: (an) => lora.probenSetzen(an) }
                Item { Layout.fillWidth: true }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Beschriftung { text: "Trainieren auf 🧠" }
                Auswahl { id: grundmodell; Layout.preferredWidth: 380; model: fenster.st.modelle
                          currentIndex: fenster.st.modelle.indexOf(fenster.st.modell)
                          onActivated: (i) => lora.modellSetzen(fenster.st.modelle[i]) }
                T { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor)
                    text: "Zum Weitergeben am besten das offizielle Krea 2: Mischungen können eigene Regeln haben." }
            }
            RowLayout {
                spacing: 10
                Beschriftung { text: "Binden an 👤" }
                Auswahl { id: binden; Layout.preferredWidth: 240; model: fenster.st.binden }
                T { text: "🔒 mit SHA-256"; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }
            }
            RowLayout {
                spacing: 10
                WellenKnopf { text: "🧬  Training starten"; enabled: fenster.st.start_an; onGeklickt: lora.starten(binden.currentIndex) }
                KleinKnopf { text: "⏸  Pause"; enabled: fenster.st.laeuft; onGeklickt: lora.pause()
                             ToolTip.visible: pauseMaus.hovered; ToolTip.delay: 500
                             ToolTip.text: "Hält an und sichert den Stand – ▶ Weiter macht genau dort weiter"
                             HoverHandler { id: pauseMaus } }
                KleinKnopf { text: "▶  Weiter"; enabled: !fenster.st.laeuft; onGeklickt: lora.weiter() }
            }

            // Fortschritt mit Schimmer
            Rectangle {
                id: bahn
                Layout.fillWidth: true
                height: 22; radius: 11
                color: farbe.flaeche; border.color: farbe.rand
                clip: true
                Rectangle {
                    id: fuellung
                    height: parent.height; radius: 11
                    width: Math.max(fenster.st.prozent > 0 ? height : 0, parent.width * fenster.st.prozent / 100)
                    Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
                    gradient: Gradient { orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: farbe.cyan } GradientStop { position: 1; color: farbe.lila } }
                    Rectangle {
                        width: 80; height: parent.height; visible: fenster.st.laeuft
                        gradient: Gradient { orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: "transparent" }
                            GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.35) }
                            GradientStop { position: 1; color: "transparent" } }
                        NumberAnimation on x { from: -80; to: fuellung.width; duration: 1300; loops: Animation.Infinite; running: fenster.st.laeuft }
                    }
                }
                T { anchors.centerIn: parent; text: Math.round(fenster.st.prozent) + " %"; font.bold: true; font.pixelSize: Math.round(12 * schrift.faktor) }
            }
            T { Layout.fillWidth: true; visible: text !== ""; text: fenster.st.schritt; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
            T { Layout.fillWidth: true; visible: text !== ""; wrapMode: Text.WordWrap; text: fenster.st.status; color: fenster.f(fenster.st.status_farbe) }

            Row {
                spacing: 12
                Bildfeld { titel: "Testbild"; bild: fenster.st.vorschau }
                Repeater {
                    model: fenster.st.proben
                    delegate: Bildfeld { required property var modelData; titel: "Probe"; bild: modelData }
                }
            }

            Rectangle { Layout.fillWidth: true; Layout.topMargin: 6; Layout.bottomMargin: 4; height: 1; color: farbe.rand }
            Beschriftung { text: "Fertige LoRAs" }
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 120
                radius: rund.klein
                color: farbe.flaeche; border.color: farbe.rand
                ListView {
                    id: bibliothek
                    anchors { fill: parent; margins: 6 }
                    clip: true
                    spacing: 2
                    model: fenster.st.bibliothek
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        id: lz
                        required property var modelData
                        required property int index
                        width: bibliothek.width - 8; height: 32; radius: 6
                        color: fenster.st.bib === index ? farbe.flaeche_hell : (lzMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                        border.color: fenster.st.bib === index ? farbe.cyan : "transparent"
                        T { x: 10; width: parent.width - 20; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight
                            text: lz.modelData.text; font.pixelSize: Math.round(13 * schrift.faktor) }
                        MouseArea { id: lzMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: lora.bibWaehlen(lz.index) }
                    }
                }
                T { anchors.centerIn: parent; visible: bibliothek.count === 0; text: "Noch keine fertigen LoRAs."; color: farbe.blass }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Beschriftung { text: "an" }
                Auswahl { id: ziel; Layout.preferredWidth: 220; model: fenster.st.ziele }
                KleinKnopf { text: "🔗  Binden"; onGeklickt: lora.binden(ziel.currentIndex) }
                KleinKnopf { text: "✂  Bindung lösen"; onGeklickt: lora.loesen(ziel.currentIndex) }
                Item { Layout.fillWidth: true }
                KleinKnopf { text: "📂  Ordner"; onGeklickt: lora.ordner() }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                KleinKnopf { text: "🧩  In die Auswahl"; onGeklickt: lora.bibAktion("auswahl")
                             ToolTip.visible: auswahlMaus.hovered; ToolTip.delay: 500
                             ToolTip.text: "Steht dann beim Malen unter ＋ LoRA"; HoverHandler { id: auswahlMaus } }
                KleinKnopf { text: "🟡  Testwoche starten"; visible: fenster.st.phase !== "test" && fenster.st.phase !== "bereit"
                             enabled: fenster.st.phase !== ""; onGeklickt: lora.bibAktion("testwoche") }
                KleinKnopf { text: "🟢  Bestanden"; enabled: fenster.st.phase === "bereit"; onGeklickt: lora.bibUrteil(true, notiz.text) }
                KleinKnopf { text: "🔴  Nicht bestanden"; enabled: fenster.st.phase === "test" || fenster.st.phase === "bereit"
                             onGeklickt: lora.bibUrteil(false, notiz.text) }
                KleinKnopf { text: "📦  Für Civitai packen"; onGeklickt: lora.bibAktion("packen")
                             ToolTip.visible: packMaus.hovered; ToolTip.delay: 500
                             ToolTip.text: "Legt LoRA, Lizenz, Hinweise und Beispielbilder in einen Ordner – hochgeladen wird nichts"
                             HoverHandler { id: packMaus } }
            }
            TextField {
                id: notiz
                Layout.fillWidth: true
                visible: fenster.st.phase === "test" || fenster.st.phase === "bereit"
                implicitHeight: 38
                placeholderText: "Notiz zum Test (freiwillig), z. B. bei Seitenansicht etwas unscharf"
                color: farbe.text; placeholderTextColor: farbe.blass; font.family: schrift.familie; font.pixelSize: Math.round(14 * schrift.faktor); selectByMouse: true
                background: Rectangle { radius: rund.klein; color: farbe.flaeche; border.color: notiz.activeFocus ? farbe.cyan : farbe.rand }
            }
        }
    }
}
