import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Galerie der Bild-Werkstatt (galerie_quick.py): Filter, Raster mit Markieren wie im Explorer, 👍/👎 für ein Bild
// oder alle markierten, Großansicht mit ← →. Daten und Klicks über `galerie`.
Item {
    id: fenster
    width: 1400
    height: 900
    readonly property var st: galerie.stand
    focus: true

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Klein: T { color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }

    component KleinKnopf: WellenKnopf { grundfarbe: farbe.flaeche_hoch; implicitHeight: 38 }

    // Wenige Optionen nebeneinander, die aktive gefüllt.
    component Segment: Rectangle {
        id: seg
        property var wahl: []
        property string aktiv
        signal gewaehlt(string id)
        implicitWidth: reihe.implicitWidth + 6
        implicitHeight: 38
        radius: rund.mittel
        color: farbe.flaeche
        border.color: farbe.rand
        Row {
            id: reihe
            anchors.centerIn: parent
            spacing: 2
            Repeater {
                model: seg.wahl
                delegate: Rectangle {
                    required property var modelData
                    readonly property bool an: modelData.id === seg.aktiv
                    width: wort.implicitWidth + 24; height: 32; radius: rund.klein
                    color: an ? farbe.lila : (segMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                    Behavior on color { ColorAnimation { duration: 140 } }
                    T { id: wort; anchors.centerIn: parent; text: parent.modelData.text; font.pixelSize: Math.round(13 * schrift.faktor)
                        font.bold: parent.an; color: parent.an ? "white" : farbe.text }
                    MouseArea { id: segMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: seg.gewaehlt(parent.modelData.id) }
                }
            }
        }
    }

    Keys.onPressed: (e) => {
        if (fenster.st.gross.url) {
            if (e.key === Qt.Key_Left) { galerie.weiter(-1); e.accepted = true }
            else if (e.key === Qt.Key_Right) { galerie.weiter(1); e.accepted = true }
            else if (e.key === Qt.Key_Escape) { galerie.schliessen(); e.accepted = true }
            return
        }
        if (e.key === Qt.Key_A && (e.modifiers & Qt.ControlModifier)) { galerie.alle(); e.accepted = true }
        else if (e.key === Qt.Key_Escape && fenster.st.markiert > 0) { galerie.keine(); e.accepted = true }
    }

    ColumnLayout {
        anchors { fill: parent; margins: 16 }
        spacing: 12

        // ---------------------------------------------------------------- Kopf und Filter
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            T { text: "🖼 Galerie" + (fenster.st.name ? "  ·  " + fenster.st.name : ""); font.bold: true; font.pixelSize: Math.round(20 * schrift.faktor) }
            Klein { text: fenster.st.anzahl + " Bilder" }
            Item { Layout.fillWidth: true }
            Segment { wahl: fenster.st.arten; aktiv: fenster.st.art; onGewaehlt: (id) => galerie.artSetzen(id) }
            Segment { wahl: fenster.st.urteile; aktiv: fenster.st.urteil; onGewaehlt: (id) => galerie.urteilSetzen(id) }
            KleinKnopf { text: fenster.st.neueste ? "⇅  Neueste zuerst" : "⇅  Älteste zuerst"; onGeklickt: galerie.umdrehen() }
            KleinKnopf { text: "↻"; implicitWidth: 46; onGeklickt: galerie.neuLaden() }
        }

        // ---------------------------------------------------------------- Auswahl und Bewerten
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 54
            radius: rund.gross
            color: fenster.st.markiert > 0 ? farbe.flaeche_hoch : farbe.flaeche
            border.color: fenster.st.markiert > 0 ? farbe.lila : farbe.rand
            Behavior on color { ColorAnimation { duration: 160 } }
            RowLayout {
                anchors { fill: parent; leftMargin: 16; rightMargin: 10 }
                spacing: 10
                T { text: fenster.st.markiert > 0 ? "☑  " + fenster.st.markiert + " markiert" : "Klick markiert · Strg+Klick mehrere · Umschalt+Klick bis hier · Doppelklick groß"
                    font.bold: fenster.st.markiert > 0; color: fenster.st.markiert > 0 ? farbe.text : farbe.dim; font.pixelSize: Math.round(14 * schrift.faktor) }
                Klein { Layout.fillWidth: true; text: fenster.st.hinweis; elide: Text.ElideRight; horizontalAlignment: Text.AlignRight }
                KleinKnopf { text: "☑  Alle markieren"; onGeklickt: galerie.alle() }
                KleinKnopf { text: "✖  Aufheben"; enabled: fenster.st.markiert > 0; onGeklickt: galerie.keine() }
                KleinKnopf { text: "🧬  Daraus LoRA"; enabled: fenster.st.markiert > 0; onGeklickt: galerie.loraDaraus() }
                KleinKnopf { text: "👍  Gut"; grundfarbe: farbe.ok; enabled: fenster.st.markiert > 0; onGeklickt: galerie.bewerten("gut") }
                KleinKnopf { text: "👎  Schlecht"; grundfarbe: farbe.fehler; enabled: fenster.st.markiert > 0; onGeklickt: galerie.bewerten("schlecht") }
            }
        }

        // ---------------------------------------------------------------- Raster
        GridView {
            id: raster
            objectName: "raster"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            readonly property int spalten: Math.max(2, Math.floor(width / 230))
            cellWidth: Math.floor(width / spalten)
            cellHeight: Math.round(cellWidth * 1.2) + 30
            model: galerie.karten_modell
            boundsBehavior: Flickable.StopAtBounds
            cacheBuffer: 1200
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Klein { anchors.centerIn: parent; visible: raster.count === 0; text: fenster.st.leer; font.pixelSize: Math.round(15 * schrift.faktor) }

            delegate: Item {
                id: kachel
                required property string pfad
                required property string url
                required property string zeit
                required property string zeichen
                required property bool gesicht
                required property bool markiert
                required property string tipp
                required property int index
                width: raster.cellWidth; height: raster.cellHeight
                readonly property bool ueber: kachelHover.hovered   // bleibt an, wenn die Maus auf 👍/👎 liegt
                HoverHandler { id: kachelHover }

                Rectangle {
                    id: rahmen
                    anchors { fill: parent; margins: 6 }
                    radius: rund.gross
                    color: kachel.markiert ? farbe.flaeche_hoch : (kachel.ueber ? farbe.flaeche_hell : farbe.flaeche)
                    border.color: kachel.markiert ? farbe.cyan : farbe.rand
                    border.width: kachel.markiert ? 2.5 : 1
                    scale: kachel.markiert ? 0.97 : 1
                    Behavior on scale { NumberAnimation { duration: 140 } }
                    Behavior on border.color { ColorAnimation { duration: 140 } }

                    Item {
                        id: bildplatz
                        x: 8; y: 8; width: parent.width - 16; height: parent.height - 40
                        clip: true
                        Image {
                            anchors.fill: parent
                            source: kachel.url
                            fillMode: Image.PreserveAspectCrop
                            sourceSize.width: 360
                            asynchronous: true
                            cache: true
                            opacity: status === Image.Ready ? 1 : 0
                            Behavior on opacity { NumberAnimation { duration: 300 } }
                        }
                    }
                    Rectangle {                            // Haken: markiert, ohne die anderen zu verlieren
                        anchors { left: bildplatz.left; top: bildplatz.top; margins: 8 }
                        width: 28; height: 28; radius: 14
                        visible: kachel.markiert || kachel.ueber || fenster.st.markiert > 0
                        color: kachel.markiert ? farbe.cyan : Qt.rgba(0, 0, 0, 0.55)
                        border.color: "white"; border.width: kachel.markiert ? 0 : 1.5
                        T { anchors.centerIn: parent; text: kachel.markiert ? "✓" : ""; color: farbe.grund; font.bold: true }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: galerie.haken(kachel.index) }
                    }
                    Rectangle {                            // Urteil
                        anchors { right: bildplatz.right; top: bildplatz.top; margins: 8 }
                        visible: kachel.zeichen !== ""
                        width: 32; height: 28; radius: 14
                        color: Qt.rgba(0, 0, 0, 0.6)
                        T { anchors.centerIn: parent; text: kachel.zeichen; font.pixelSize: Math.round(15 * schrift.faktor) }
                    }
                    Rectangle {                            // Gesicht nachgemalt
                        anchors { left: bildplatz.left; bottom: bildplatz.bottom; margins: 8 }
                        visible: kachel.gesicht
                        width: 28; height: 28; radius: 14
                        color: Qt.rgba(0, 0, 0, 0.6)
                        T { anchors.centerIn: parent; text: "✨"; font.pixelSize: Math.round(14 * schrift.faktor) }
                    }
                    Row {                                  // einzeln bewerten
                        anchors { right: bildplatz.right; bottom: bildplatz.bottom; margins: 8 }
                        spacing: 6
                        opacity: kachel.ueber ? 1 : 0
                        Behavior on opacity { NumberAnimation { duration: 140 } }
                        Repeater {
                            model: [{ w: "gut", z: "👍" }, { w: "schlecht", z: "👎" }]
                            delegate: Rectangle {
                                required property var modelData
                                width: 36; height: 32; radius: 16
                                color: knopfMaus.containsMouse ? farbe.lila : Qt.rgba(0, 0, 0, 0.6)
                                T { anchors.centerIn: parent; text: parent.modelData.z; font.pixelSize: Math.round(15 * schrift.faktor) }
                                MouseArea { id: knopfMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                            onClicked: galerie.bewertenEins(kachel.index, parent.modelData.w) }
                            }
                        }
                    }
                    Klein { x: 10; y: parent.height - 27; width: parent.width - 20; text: kachel.zeit; font.pixelSize: Math.round(12 * schrift.faktor)
                            elide: Text.ElideRight }
                }
                ToolTip.visible: kachel.ueber; ToolTip.delay: 700; ToolTip.text: kachel.tipp
                MouseArea {
                    id: kachelMaus
                    anchors.fill: parent
                    z: -1
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: (m) => { fenster.forceActiveFocus()
                        galerie.klick(kachel.index, (m.modifiers & Qt.ControlModifier) !== 0, (m.modifiers & Qt.ShiftModifier) !== 0) }
                    onDoubleClicked: galerie.oeffnen(kachel.index)
                }
            }
        }
    }

    // -------------------------------------------------------------------- Großansicht
    Rectangle {
        id: gross
        anchors.fill: parent
        visible: opacity > 0
        opacity: fenster.st.gross.url ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 180 } }
        color: Qt.rgba(0.02, 0.02, 0.04, 0.94)
        MouseArea { anchors.fill: parent; onClicked: galerie.schliessen() }
        Image {
            anchors { fill: parent; topMargin: 24; bottomMargin: 90; leftMargin: 90; rightMargin: 90 }
            source: fenster.st.gross.url || ""
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            mipmap: true
        }
        Repeater {
            model: [{ s: -1, z: "‹" }, { s: 1, z: "›" }]
            delegate: Rectangle {
                required property var modelData
                anchors.verticalCenter: parent.verticalCenter
                x: modelData.s < 0 ? 20 : gross.width - 76
                width: 56; height: 56; radius: 28
                color: pfeilMaus.containsMouse ? farbe.lila : Qt.rgba(1, 1, 1, 0.08)
                T { anchors.centerIn: parent; text: parent.modelData.z; font.pixelSize: Math.round(34 * schrift.faktor); color: "white" }
                MouseArea { id: pfeilMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: galerie.weiter(parent.modelData.s) }
            }
        }
        RowLayout {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 20 }
            spacing: 10
            T { text: (fenster.st.gross.zeichen ? fenster.st.gross.zeichen + "  " : "") + (fenster.st.gross.name || "")
                    + (fenster.st.gross.gesicht ? "  ·  ✨ Gesicht nachgemalt" : ""); color: "white"; font.pixelSize: Math.round(14 * schrift.faktor) }
            Klein { text: (fenster.st.gross.zeit || "") + "  ·  " + ((fenster.st.gross.index || 0) + 1) + " / " + (fenster.st.gross.von || 0) }
            Item { Layout.fillWidth: true }
            KleinKnopf { text: "👍  Gut"; grundfarbe: farbe.ok; onGeklickt: galerie.grossBewerten("gut") }
            KleinKnopf { text: "👎  Schlecht"; grundfarbe: farbe.fehler; onGeklickt: galerie.grossBewerten("schlecht") }
            KleinKnopf { text: "📁  Ordner"; onGeklickt: galerie.ordner() }
            KleinKnopf { text: "✕  Zu"; onGeklickt: galerie.schliessen() }
        }
    }
}
