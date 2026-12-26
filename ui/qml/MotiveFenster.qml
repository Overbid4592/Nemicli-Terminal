import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Kugel-Motive der Bild-Werkstatt (motive_quick.py): Bereiche und Suche links, rechts die Motive als Kacheln –
// ein Klick schaltet an oder aus. Daten und Klicks über `motive`.
Item {
    id: fenster
    width: 1400
    height: 900
    readonly property var st: motive.stand
    focus: true

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Klein: T { color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }

    component KleinKnopf: WellenKnopf { grundfarbe: farbe.flaeche_hoch; implicitHeight: 38 }

    // Ein Teil des Outfit-Wunschs: leer = sie wählt es selbst
    component WunschFeld: Rectangle {
        property alias text: eingabe.text
        property string titel: ""
        property string teil: ""
        property string gespeichert: ""                    // nur ein wirklich neuer Wert ersetzt Getipptes
        readonly property string figurName: fenster.st.name || ""
        onGespeichertChanged: eingabe.text = gespeichert
        onFigurNameChanged: eingabe.text = gespeichert
        Layout.fillWidth: true
        implicitHeight: 40
        radius: 11
        color: farbe.flaeche_hell
        border.width: 1
        border.color: eingabe.activeFocus ? farbe.cyan : "transparent"
        T { id: wunschTitel; anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
            text: parent.titel; font.pixelSize: Math.round(13 * schrift.faktor); color: farbe.dim }
        TextField {
            id: eingabe
            objectName: "wunsch_" + parent.teil
            anchors { left: wunschTitel.right; leftMargin: 8; right: parent.right; rightMargin: 8
                      verticalCenter: parent.verticalCenter }
            placeholderText: "sie wählt selbst"
            placeholderTextColor: farbe.blass
            color: farbe.text
            selectionColor: farbe.cyan
            font.family: schrift.familie
            font.pixelSize: Math.round(14 * schrift.faktor)
            maximumLength: 120
            background: Item {}
            Keys.onEscapePressed: { focus = false; motive.anhalten() }
        }
    }

    RowLayout {
        anchors { fill: parent; margins: 16 }
        spacing: 16

        // ---------------------------------------------------------------- Bereiche und Suche
        Rectangle {
            Layout.preferredWidth: 290
            Layout.fillHeight: true
            radius: rund.gross
            color: farbe.flaeche
            border.color: farbe.rand

            ColumnLayout {
                anchors { fill: parent; margins: 10 }
                spacing: 10
                T { leftPadding: 6; topPadding: 4; text: "🔮 Motive" + (fenster.st.name ? "  ·  " + fenster.st.name : "")
                    font.bold: true; font.pixelSize: Math.round(18 * schrift.faktor); Layout.fillWidth: true; elide: Text.ElideRight }
                Klein { leftPadding: 6; text: fenster.st.gesamt_an + " von " + fenster.st.gesamt + " an" }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 38
                    radius: 11
                    color: farbe.flaeche_hell
                    border.width: 1
                    border.color: suchFeld.activeFocus ? farbe.cyan : "transparent"
                    Ikon { id: lupe; anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter }
                           name: "search"; ton: farbe.blass; width: 16; height: 16 }
                    TextField {
                        id: suchFeld
                        objectName: "suche"
                        anchors { left: lupe.right; leftMargin: 6; right: parent.right; rightMargin: 8
                                  verticalCenter: parent.verticalCenter }
                        placeholderText: "Motiv suchen …"
                        placeholderTextColor: farbe.blass
                        color: farbe.text
                        selectionColor: farbe.cyan
                        font.family: schrift.familie
                        font.pixelSize: Math.round(14 * schrift.faktor)
                        background: Item {}
                        text: fenster.st.suche
                        onTextEdited: motive.suchen(text)
                        Keys.onEscapePressed: { motive.suchen(""); motive.anhalten() }
                    }
                }
                ListView {
                    id: leiste
                    objectName: "leiste"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 2
                    boundsBehavior: Flickable.StopAtBounds
                    model: fenster.st.leiste
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        id: zeile
                        required property var modelData
                        readonly property bool gewaehlt: modelData.id === fenster.st.aktiv && !fenster.st.suche
                        width: leiste.width
                        height: 40
                        radius: 10
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: zeile.gewaehlt ? farbe.blase_a
                                                         : (zeileMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche) }
                            GradientStop { position: 1; color: zeile.gewaehlt ? farbe.blase_b
                                                         : (zeileMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche) }
                        }
                        T { anchors { left: parent.left; leftMargin: 12; right: zahl.left; rightMargin: 8
                                      verticalCenter: parent.verticalCenter }
                            text: (zeile.modelData.id === "eigene" ? "✨ " : "") + zeile.modelData.titel
                            elide: Text.ElideRight; font.pixelSize: Math.round(14 * schrift.faktor); font.bold: zeile.gewaehlt
                            color: zeile.gewaehlt ? "white" : farbe.text }
                        T { id: zahl; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                            text: zeile.modelData.an + "/" + zeile.modelData.gesamt; font.pixelSize: Math.round(12 * schrift.faktor)
                            color: zeile.gewaehlt ? "white" : farbe.dim }
                        MouseArea { id: zeileMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: motive.bereichWaehlen(zeile.modelData.id) }
                    }
                }
            }
        }

        // ---------------------------------------------------------------- Motive
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                T { text: fenster.st.titel; font.bold: true; font.pixelSize: Math.round(20 * schrift.faktor) }
                Klein { text: fenster.st.an + " von " + fenster.st.anzahl + " an"
                              + (fenster.st.fehlend ? "  ·  " + fenster.st.fehlend + " noch nicht gemalt" : "") }
                Item { Layout.fillWidth: true }
                KleinKnopf { text: "✅  Alle an"; enabled: fenster.st.an < fenster.st.anzahl; onGeklickt: motive.alleSchalten(true) }
                KleinKnopf { text: "⭕  Alle aus"; enabled: fenster.st.an > 0; onGeklickt: motive.alleSchalten(false) }
                KleinKnopf { objectName: "malen"; text: fenster.st.malt ? "🎨  Malt …" : "🎨  Fehlende malen"
                             grundfarbe: farbe.blase_a; enabled: fenster.st.malbar && fenster.st.fehlend > 0
                             onGeklickt: motive.fehlendeMalen() }
                KleinKnopf { objectName: "anhalten"; text: "⏹  Anhalten"; visible: fenster.st.malt; onGeklickt: motive.anhalten() }
                KleinKnopf { text: "↻"; implicitWidth: 46; onGeklickt: motive.neuLaden() }
            }

            // ------------------------------------------------------------ Outfit-Wunsch
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: wunschSpalte.implicitHeight + 20
                radius: rund.gross
                color: farbe.flaeche
                border.color: fenster.st.wunsch_an ? farbe.cyan : farbe.rand
                ColumnLayout {
                    id: wunschSpalte
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10 }
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        T { text: "👗 Dein Outfit-Wunsch"; font.bold: true; font.pixelSize: Math.round(15 * schrift.faktor) }
                        Klein { text: fenster.st.wunsch_an ? "· trägt sie gerade" : "· leer = "
                                      + (fenster.st.name || "sie") + " wählt selbst, den Rest auch" }
                        Item { Layout.fillWidth: true }
                        KleinKnopf { objectName: "einkleiden"; text: fenster.st.malt ? "👗  Malt …" : "👗  Einkleiden & malen"
                                     grundfarbe: farbe.blase_a; enabled: fenster.st.figur && !fenster.st.malt
                                     onGeklickt: motive.einkleiden(oberteil.text, unten.text, schuhe.text) }
                        KleinKnopf { text: "↩  Grundkleidung"; enabled: fenster.st.wunsch_an && !fenster.st.malt
                                     onGeklickt: motive.grundkleidung() }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        WunschFeld { id: oberteil; titel: "👕 Oberteil"; teil: "oberteil"; gespeichert: fenster.st.wunsch.oberteil || "" }
                        WunschFeld { id: unten; titel: "👖 Hose / Rock"; teil: "unten"; gespeichert: fenster.st.wunsch.unten || "" }
                        WunschFeld { id: schuhe; titel: "👠 Schuhe"; teil: "schuhe"; gespeichert: fenster.st.wunsch.schuhe || "" }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 44
                radius: rund.gross
                color: farbe.flaeche
                border.color: farbe.rand
                Klein {
                    anchors { fill: parent; leftMargin: 16; rightMargin: 16 }
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: fenster.st.hinweis ? fenster.st.hinweis
                          : !fenster.st.figur ? "Noch keine Figur – zuerst /kugel malen (Grundbilder), dann zeigen alle Motive dieselbe Figur."
                          : "Klick schaltet ein Motiv an oder aus. Ausgeschaltete malt niemand, die Kugel zeigt sie nicht – gemalte Bilder bleiben liegen. Eigene Motive legt "
                            + (fenster.st.name || "deine Persönlichkeit") + " im Chat mit dir an."
                }
            }

            GridView {
                id: raster
                objectName: "raster"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                readonly property int spalten: Math.max(2, Math.floor(width / 190))
                cellWidth: Math.floor(width / spalten)
                cellHeight: cellWidth + 34
                model: motive.motive_modell
                boundsBehavior: Flickable.StopAtBounds
                cacheBuffer: 1200
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                Klein { anchors.centerIn: parent; width: Math.min(parent.width - 40, 520); visible: raster.count === 0
                        text: fenster.st.leer; font.pixelSize: Math.round(15 * schrift.faktor); wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter }

                delegate: Item {
                    id: kachel
                    required property string key
                    required property string name
                    required property string url
                    required property bool an
                    required property bool eigen
                    required property string tipp
                    required property int index
                    width: raster.cellWidth; height: raster.cellHeight
                    readonly property bool ueber: kachelHover.hovered
                    HoverHandler { id: kachelHover }

                    Rectangle {
                        anchors { fill: parent; margins: 6 }
                        radius: rund.gross
                        color: kachel.ueber ? farbe.flaeche_hell : farbe.flaeche
                        border.color: kachel.an ? farbe.cyan : farbe.rand
                        border.width: kachel.an ? 2 : 1
                        opacity: kachel.an ? 1 : 0.5
                        Behavior on opacity { NumberAnimation { duration: 160 } }
                        Behavior on border.color { ColorAnimation { duration: 160 } }

                        Item {
                            id: bildplatz
                            x: 8; y: 8; width: parent.width - 16; height: parent.height - 42
                            clip: true
                            Image {
                                anchors.fill: parent
                                source: kachel.url
                                fillMode: Image.PreserveAspectFit
                                sourceSize.width: 320
                                asynchronous: true
                                cache: true
                                opacity: status === Image.Ready ? 1 : 0
                                Behavior on opacity { NumberAnimation { duration: 260 } }
                            }
                            T { anchors.centerIn: parent; visible: !kachel.url; text: "🖼"; font.pixelSize: Math.round(34 * schrift.faktor); opacity: 0.35 }
                            Klein { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 6 }
                                    visible: !kachel.url; text: "noch nicht gemalt"; font.pixelSize: Math.round(11 * schrift.faktor) }
                        }
                        Rectangle {                        // an/aus
                            anchors { left: bildplatz.left; top: bildplatz.top; margins: 6 }
                            width: 28; height: 28; radius: 14
                            color: kachel.an ? farbe.cyan : Qt.rgba(0, 0, 0, 0.55)
                            border.color: "white"; border.width: kachel.an ? 0 : 1.5
                            T { anchors.centerIn: parent; text: kachel.an ? "✓" : ""; color: farbe.grund; font.bold: true }
                        }
                        Rectangle {                        // eigenes Motiv
                            anchors { right: bildplatz.right; top: bildplatz.top; margins: 6 }
                            visible: kachel.eigen
                            width: 28; height: 28; radius: 14
                            color: Qt.rgba(0, 0, 0, 0.6)
                            T { anchors.centerIn: parent; text: "✨"; font.pixelSize: Math.round(14 * schrift.faktor) }
                        }
                        T { x: 10; y: parent.height - 30; width: parent.width - 20; text: kachel.name; font.pixelSize: Math.round(13 * schrift.faktor)
                            elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter; font.bold: kachel.an }
                    }
                    ToolTip.visible: kachel.ueber; ToolTip.delay: 600; ToolTip.text: kachel.tipp
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { fenster.forceActiveFocus(); motive.umschalten(kachel.index) }
                    }
                }
            }
        }
    }
}
