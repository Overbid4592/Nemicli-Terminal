import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Krea-Atelier (atelier_quick.py): Regler, Bild, Prompt, Galerie. Daten und Klicks über `atelier`.
Item {
    id: fenster
    width: 1600
    height: 980
    readonly property var st: atelier.stand
    readonly property var ein: atelier.einstellungen
    property var ziele: ({})                       // Feldname -> Bedienteil (für den Geist-Zeiger)

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }
    function merken(name, teil) { ziele[name] = teil }
    // Mitte eines Feldes in Fenster-Koordinaten; (-1, -1), wenn es nicht zu sehen ist.
    function zielPunkt(name) {
        const t = ziele[name]
        if (!t || !t.visible || t.width <= 0)
            return Qt.point(-1, -1)
        return t.mapToItem(fenster, Math.min(40, t.width / 2), t.height / 2)
    }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    // ------------------------------------------------------------------ Bausteine
    component Klein: T { color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }

    component KleinKnopf: Rectangle {
        id: kk
        property string text
        property string tipp
        property bool an: false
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
        implicitWidth: kkText.implicitWidth + 22
        implicitHeight: 34
        radius: 10
        opacity: enabled ? 1 : 0.4
        color: an ? farbe.flaeche_hoch : (kkMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
        border.color: an ? farbe.lila : (kkMaus.containsMouse ? farbe.cyan : farbe.rand)
        scale: kkMaus.pressed ? 0.95 : 1
        Behavior on color { ColorAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 110 } }
        T { id: kkText; anchors.centerIn: parent; text: kk.text; font.pixelSize: Math.round(13 * schrift.faktor) }
        ToolTip.visible: kkMaus.containsMouse && kk.tipp !== ""; ToolTip.delay: 500; ToolTip.text: kk.tipp
        MouseArea { id: kkMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
            onClicked: kk.geklickt() }
    }

    component Klapp: Karte {
        id: klapp
        property string schluessel
        property string titel
        property string zusatz
        readonly property bool offen: !!fenster.st.klapp[schluessel]
        default property alias inhalt: innen.data
        hebtSich: false
        radius: 12
        width: parent ? parent.width : 360
        height: kopf.height + (offen ? innen.implicitHeight + 12 : 0) + 8
        clip: true
        Behavior on height { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
        Item {
            id: kopf
            width: parent.width; height: 40
            T { x: 14; anchors.verticalCenter: parent.verticalCenter; text: (klapp.offen ? "▾   " : "▸   ") + klapp.titel
                font.bold: true; font.pixelSize: Math.round(15 * schrift.faktor) }
            Klein { anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } text: klapp.zusatz }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: atelier.klappen(klapp.schluessel, !klapp.offen) }
        }
        Column {
            id: innen
            x: 14; y: kopf.height
            width: parent.width - 28
            spacing: 8
            opacity: klapp.offen ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 200 } }
        }
    }

    component Auswahl: ComboBox {
        id: box
        property string feld
        readonly property var liste: fenster.st.wahl[feld] || []
        model: liste
        currentIndex: liste.indexOf(String(fenster.ein[feld] || ""))
        implicitHeight: 36
        onActivated: (i) => atelier.setzen(feld, liste[i])
        Component.onCompleted: fenster.merken(feld, box)
        contentItem: T { leftPadding: 10; text: box.displayText; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; font.pixelSize: Math.round(13 * schrift.faktor) }
        background: Rectangle { radius: 8; color: farbe.flaeche; border.color: box.hovered ? farbe.cyan : farbe.rand }
    }

    // Zahl mit Feld zum Tippen und −/+
    component ZahlFeld: RowLayout {
        id: zf
        property string feld
        property real schritt: 1
        property int nachkomma: 0
        property real von: 0
        property real bis: 100
        property string leerText: ""
        readonly property real wert: Number(fenster.ein[feld])
        spacing: 2
        Component.onCompleted: { fenster.merken(feld, eingabe); anzeigen() }
        function text_von(w) { return (leerText !== "" && w < 0) ? leerText : (nachkomma ? w.toFixed(nachkomma).replace(".", ",") : String(Math.round(w))) }
        function anzeigen() { if (!eingabe.activeFocus) eingabe.text = text_von(wert) }
        onWertChanged: anzeigen()
        function setzen(w) { atelier.setzen(feld, Math.max(von, Math.min(bis, w))) }
        TextField {
            id: eingabe
            Layout.fillWidth: true
            implicitHeight: 36
            color: farbe.text
            font.pixelSize: Math.round(13 * schrift.faktor)
            selectByMouse: true
            background: Rectangle { radius: 8; color: farbe.flaeche; border.color: eingabe.activeFocus ? farbe.cyan : farbe.rand }
            onEditingFinished: {
                const w = Number(text.replace(",", "."))
                if (!isNaN(w)) zf.setzen(w)
                else if (zf.leerText !== "" && text.trim() === zf.leerText) zf.setzen(-1)
                zf.anzeigen()
            }
            onActiveFocusChanged: if (!activeFocus) zf.anzeigen()
        }
        Repeater {
            model: ["−", "+"]
            delegate: Rectangle {
                required property string modelData
                required property int index
                width: 28; height: 36; radius: 8
                color: zMaus.pressed ? farbe.flaeche_hoch : (zMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
                border.color: farbe.rand
                T { anchors.centerIn: parent; text: modelData; color: farbe.dim; font.pixelSize: Math.round(16 * schrift.faktor) }
                MouseArea { id: zMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: zf.setzen((zf.wert < 0 && zf.leerText !== "" ? 0 : zf.wert) + (index ? zf.schritt : -zf.schritt)) }
            }
        }
    }

    component Beschrieben: Column {
        property string titel
        default property alias teil: halter.data
        spacing: 3
        Klein { text: parent.titel }
        Item { id: halter; width: parent.width; height: childrenRect.height }
    }

    component TextKasten: Rectangle {
        id: kasten
        property string feld
        property alias platzhalter: bereich.placeholderText
        property bool setzt: false
        implicitHeight: 64
        radius: 8
        color: farbe.flaeche
        border.width: bereich.activeFocus ? 2 : 1
        border.color: bereich.activeFocus ? farbe.cyan : farbe.rand
        opacity: enabled ? 1 : 0.5
        Component.onCompleted: fenster.merken(feld, kasten)
        ScrollView {
            anchors { fill: parent; margins: 2 }
            TextArea {
                id: bereich
                wrapMode: TextArea.Wrap
                color: farbe.text; placeholderTextColor: farbe.blass
                font.family: schrift.familie; font.pixelSize: Math.round(14 * schrift.faktor)
                selectByMouse: true
                background: null; padding: 8
                onTextChanged: if (!kasten.setzt) atelier.setzen(kasten.feld, text)
            }
        }
        Connections {
            target: atelier
            function onFeldNeu(feld, wert) {
                if (feld === kasten.feld && bereich.text !== wert) {
                    kasten.setzt = true; bereich.text = wert; kasten.setzt = false
                }
            }
        }
    }

    component Chip: Rectangle {
        id: chip
        property string feld
        property string text
        property string tipp
        readonly property bool an: !!fenster.ein[feld]
        implicitWidth: chipText.implicitWidth + 24
        implicitHeight: 30
        radius: 15
        color: an ? farbe.flaeche_hoch : farbe.flaeche_hell
        border.color: an ? farbe.lila : farbe.rand
        Behavior on color { ColorAnimation { duration: 150 } }
        Component.onCompleted: fenster.merken(feld, chip)
        T { id: chipText; anchors.centerIn: parent; text: chip.text; font.pixelSize: Math.round(13 * schrift.faktor); font.bold: chip.an }
        ToolTip.visible: chipMaus.containsMouse; ToolTip.delay: 500; ToolTip.text: chip.tipp
        MouseArea { id: chipMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
            onClicked: atelier.setzen(chip.feld, !chip.an) }
    }

    // Großes Bild mit Zoom: Mausrad zoomt zur Mausstelle, Ziehen verschiebt, Doppelklick: ganzes Bild ↔ 100 %.
    component Bildflaeche: Rectangle {
        id: bf
        property var bild: ({})
        readonly property string url: bild.url || ""
        property real zoom: 1                           // 1 = ganzes Bild sichtbar
        property real dx: 0                             // Verschiebung des vergrößerten Bildes
        property real dy: 0
        // Zoom, bei dem ein Bildpunkt ein Bildschirmpunkt ist (100 %)
        readonly property real passt: bildA.status === Image.Ready && flaeche.width > 0 && flaeche.height > 0
            ? Math.max(bildA.implicitWidth / flaeche.width, bildA.implicitHeight / flaeche.height) : 2
        readonly property real hundert: Math.max(1, passt)
        radius: 14
        color: farbe.flaeche
        clip: true
        onUrlChanged: { zoom = 1; dx = 0; dy = 0 }
        onWidthChanged: begrenzen()
        onHeightChanged: begrenzen()

        function begrenzen() {
            dx = Math.max(flaeche.width * (1 - zoom), Math.min(0, dx))
            dy = Math.max(flaeche.height * (1 - zoom), Math.min(0, dy))
        }
        // Zoom `neu`, die Stelle unter (mx, my) – in Koordinaten der Bildfläche – bleibt unter der Maus
        function zoomAuf(neu, mx, my) {
            neu = Math.max(1, Math.min(8, neu))
            const x = (mx - dx) / zoom, y = (my - dy) / zoom
            zoom = neu
            dx = mx - x * neu
            dy = my - y * neu
            begrenzen()
        }

        Item {
            id: flaeche
            anchors { fill: parent; margins: 6 }
            clip: true
            Image {
                id: bildA
                x: bf.dx; y: bf.dy
                width: flaeche.width * bf.zoom; height: flaeche.height * bf.zoom
                source: bf.url
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                smooth: true; mipmap: true
                opacity: status === Image.Ready ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 400 } }
            }
        }
        WheelHandler {
            target: null
            enabled: bf.url !== ""
            onWheel: (ev) => bf.zoomAuf(bf.zoom * (ev.angleDelta.y > 0 ? 1.25 : 0.8),
                                        point.position.x - flaeche.x, point.position.y - flaeche.y)
        }
        TapHandler {
            enabled: bf.url !== ""
            onDoubleTapped: (ep) => bf.zoomAuf(bf.zoom > 1.01 ? 1 : bf.hundert, ep.position.x - flaeche.x,
                                               ep.position.y - flaeche.y)
        }
        DragHandler {
            id: schieben
            target: null
            enabled: bf.zoom > 1.01
            cursorShape: active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            property real startX: 0
            property real startY: 0
            onActiveChanged: if (active) { startX = bf.dx; startY = bf.dy }
            onTranslationChanged: { bf.dx = startX + translation.x; bf.dy = startY + translation.y; bf.begrenzen() }
        }
        Rectangle {
            visible: bf.url !== "" && (bf.zoom > 1.01 || zoomHover.hovered)
            anchors { left: parent.left; bottom: parent.bottom; margins: 12 }
            width: zoomText.implicitWidth + 16; height: 26; radius: 13; color: Qt.rgba(0, 0, 0, 0.6)
            T { id: zoomText; anchors.centerIn: parent; font.pixelSize: Math.round(12 * schrift.faktor)
                text: bf.zoom > 1.01 ? "🔍 " + Math.round(bf.zoom / bf.passt * 100) + " %  ·  Ziehen verschiebt · Doppelklick: ganzes Bild"
                                     : "🔍 Mausrad: zoomen · Doppelklick: 100 %" }
        }
        HoverHandler { id: zoomHover }
        T { anchors.centerIn: parent; visible: !bf.url; text: bf.bild.leer || ""; color: farbe.blass; font.pixelSize: Math.round(16 * schrift.faktor) }
    }

    // ------------------------------------------------------------------ Kopf
    Rectangle {
        id: kopf
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 54
        color: farbe.leiste
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: farbe.rand }
        RowLayout {
            anchors { fill: parent; leftMargin: 18; rightMargin: 18 }
            spacing: 8
            T { text: "🎨 Atelier"; font.pixelSize: Math.round(20 * schrift.faktor); font.bold: true }
            KleinKnopf { text: fenster.st.modell_chip; an: true; tipp: "Bildmodell, Text-Encoder und VAE – klappt „Modelle“ auf"
                         onGeklickt: atelier.klappen("modelle", true) }
            Item { width: 10 }
            Klein { text: "Vorlagen:"; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
            Repeater {
                model: fenster.st.vorlagen_chips
                delegate: KleinKnopf { required property string modelData; text: modelData; an: fenster.st.vorlage === modelData
                                       tipp: "Vorlage „" + modelData + "“ übernehmen (Prompt und Seed bleiben)"
                                       onGeklickt: atelier.vorlage(modelData) }
            }
            Klein { visible: fenster.st.vorlagen_chips.length === 0; text: "noch keine" }
            ComboBox {
                id: vorlagenBox
                visible: fenster.st.vorlagen_liste
                implicitHeight: 34; implicitWidth: 160
                model: ["📋 alle …"].concat(fenster.st.vorlagen_alle)
                onActivated: (i) => { if (i > 0) atelier.vorlage(fenster.st.vorlagen_alle[i - 1]) }
                contentItem: T { leftPadding: 10; text: vorlagenBox.displayText; verticalAlignment: Text.AlignVCenter; font.pixelSize: Math.round(13 * schrift.faktor) }
                background: Rectangle { radius: 8; color: farbe.flaeche; border.color: farbe.rand }
            }
            KleinKnopf { text: "＋ merken"; tipp: "Die Einstellungen unter einem Namen merken"; onGeklickt: atelier.vorlageMerken() }
            KleinKnopf { text: "🗑"; tipp: "Die zuletzt gewählte Vorlage löschen"; onGeklickt: atelier.vorlageLoeschen() }
            T { Layout.fillWidth: true; text: fenster.st.fehlt ? "⚠ " + fenster.st.fehlt : ""; color: farbe.warn; elide: Text.ElideRight }
            KleinKnopf { text: "⭐ Als Standard"; tipp: "Für alle Bilder mit diesem Motor übernehmen (auch für die KI im Chat)"
                         onGeklickt: atelier.alsStandard() }
        }
    }

    RowLayout {
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: parent.bottom; margins: 14 }
        spacing: 12

        // ============================================================== links: Regler
        Flickable {
            Layout.preferredWidth: 384
            Layout.fillHeight: true
            contentHeight: regler.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            Column {
                id: regler
                width: parent.width - 8
                spacing: 10

                Klapp {
                    schluessel: "format"; titel: "📐  Format & Seed"
                    Row {
                        spacing: 4
                        Repeater {
                            model: fenster.st.formate
                            delegate: Rectangle {
                                id: fmt
                                required property var modelData
                                readonly property bool an: fenster.ein.breite === modelData.breite && fenster.ein.hoehe === modelData.hoehe
                                width: 44; height: 56; radius: 9
                                color: an ? farbe.flaeche_hoch : (fmtMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
                                border.color: an ? farbe.lila : farbe.rand
                                Behavior on color { ColorAnimation { duration: 140 } }
                                readonly property real s: 26 / Math.max(modelData.breite, modelData.hoehe)
                                Rectangle {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    y: 6 + (26 - height) / 2
                                    width: fmt.modelData.breite * fmt.s; height: fmt.modelData.hoehe * fmt.s; radius: 3
                                    color: "transparent"; border.width: 1.8; border.color: fmt.an ? farbe.lila : farbe.dim
                                }
                                T { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 3 }
                                    text: fmt.modelData.name; font.pixelSize: Math.round(11 * schrift.faktor); color: fmt.an ? farbe.text : farbe.dim }
                                ToolTip.visible: fmtMaus.containsMouse; ToolTip.delay: 400; ToolTip.text: modelData.breite + " × " + modelData.hoehe
                                MouseArea { id: fmtMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: atelier.format(fmt.modelData.breite, fmt.modelData.hoehe) }
                            }
                        }
                    }
                    RowLayout {
                        width: parent.width
                        spacing: 8
                        ColumnLayout { spacing: 3; Klein { text: "Breite" } ZahlFeld { Layout.fillWidth: true; feld: "breite"; schritt: 16; von: 256; bis: 2048 } }
                        ColumnLayout { spacing: 3; Klein { text: "Höhe" } ZahlFeld { Layout.fillWidth: true; feld: "hoehe"; schritt: 16; von: 256; bis: 2048 } }
                    }
                    RowLayout {
                        width: parent.width
                        spacing: 6
                        ColumnLayout { Layout.fillWidth: true; spacing: 3; Klein { text: "Seed" }
                            ZahlFeld { Layout.fillWidth: true; feld: "seed"; schritt: 1; von: -1; bis: 2147483647; leerText: "🎲 zufällig" } }
                        KleinKnopf { Layout.alignment: Qt.AlignBottom; text: "🎲"; tipp: "Zufälliger Seed für jedes Bild"; onGeklickt: atelier.seedZufall() }
                        KleinKnopf { Layout.alignment: Qt.AlignBottom; text: "📌"; tipp: "Den Seed des letzten Bildes festhalten"; onGeklickt: atelier.seedHalten() }
                    }
                    Row {
                        spacing: 6
                        Chip { feld: "detail"; text: "✨ Detail"; tipp: "Detail-Satz: Schärfe und Haut bei Bildern mit Person" }
                        Chip { feld: "gesicht"; text: "😊 Gesicht"; tipp: "Gesichter danach vergrößert nachmalen" }
                        Chip { feld: "figur"; text: "🧍 Figur"; tipp: "Der Kern der Persönlichkeit kommt vor den Prompt" }
                    }
                }

                Klapp {
                    schluessel: "rechnen"; titel: "⚙  Rechnen"; zusatz: fenster.st.motor === "zimage" ? "Z-Image-Werte" : "Krea-Werte"
                    RowLayout {
                        width: parent.width
                        spacing: 8
                        ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 3; Klein { text: "Sampler" } Auswahl { Layout.fillWidth: true; feld: "sampler" } }
                        ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 3; Klein { text: "Zeitplan" } Auswahl { Layout.fillWidth: true; feld: "zeitplan" } }
                    }
                    RowLayout {
                        width: parent.width
                        spacing: 6
                        ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 3; Klein { text: "Schritte" }
                            ZahlFeld { Layout.fillWidth: true; feld: "schritte"; schritt: 1; von: fenster.st.bereich.schritte[0]; bis: fenster.st.bereich.schritte[1] } }
                        ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 3; Klein { text: "CFG (1 = aus)" }
                            ZahlFeld { Layout.fillWidth: true; feld: "cfg"; schritt: 0.1; nachkomma: 1; von: fenster.st.bereich.cfg[0]; bis: fenster.st.bereich.cfg[1] } }
                        ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 3; Klein { text: "Verschiebung" }
                            ZahlFeld { Layout.fillWidth: true; feld: "shift"; schritt: 0.05; nachkomma: 2; von: fenster.st.bereich.shift[0]; bis: fenster.st.bereich.shift[1] } }
                    }
                }

                Klapp {
                    schluessel: "modelle"; titel: "🧠  Modelle"; zusatz: "Text-Encoder · VAE"
                    Klein { text: "Bildmodell" }
                    Auswahl { width: parent.width; feld: "modell" }
                    Klein { text: "Text-Encoder"; visible: fenster.st.motor === "krea" }
                    Auswahl { width: parent.width; feld: "text"; visible: fenster.st.motor === "krea" }
                    Klein { text: "VAE"; visible: fenster.st.motor === "krea" }
                    Auswahl { width: parent.width; feld: "vae"; visible: fenster.st.motor === "krea" }
                }

                Klapp {
                    schluessel: "ab"; titel: "⚖  A/B-Vergleich"; zusatz: "gleicher Seed"
                    T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor)
                        text: "Gleicher Seed, eine Einstellung anders – beide Bilder nebeneinander." }
                    RowLayout {
                        width: parent.width
                        spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 3
                            Klein { text: "Was anders?" }
                            ComboBox {
                                id: abFeld
                                Layout.fillWidth: true; implicitHeight: 36
                                model: fenster.st.ab_felder.map(x => x.name)
                                currentIndex: fenster.st.ab_felder.findIndex(x => x.feld === fenster.st.ab_feld)
                                onActivated: (i) => atelier.abFeld(fenster.st.ab_felder[i].feld)
                                contentItem: T { leftPadding: 10; text: abFeld.displayText; verticalAlignment: Text.AlignVCenter; font.pixelSize: Math.round(13 * schrift.faktor) }
                                background: Rectangle { radius: 8; color: farbe.flaeche; border.color: farbe.rand }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 3
                            Klein { text: "B-Wert" }
                            ComboBox {
                                id: abWert
                                Layout.fillWidth: true; implicitHeight: 36
                                editable: true
                                model: fenster.st.ab_werte
                                editText: fenster.st.ab_wert
                                onEditTextChanged: atelier.abWert(editText)
                                onActivated: (i) => atelier.abWert(fenster.st.ab_werte[i])
                                contentItem: TextField { text: abWert.editText; color: farbe.text; font.pixelSize: Math.round(13 * schrift.faktor); leftPadding: 10
                                    background: null; onTextEdited: atelier.abWert(text) }   // keine Zuweisung: die Bindung an ab_wert bleibt
                                background: Rectangle { radius: 8; color: farbe.flaeche; border.color: farbe.rand }
                            }
                        }
                    }
                    KleinKnopf { id: abMalen; text: "⚖️  A/B malen"; enabled: !fenster.st.malt; onGeklickt: atelier.abMalen()
                                 Component.onCompleted: fenster.merken("ab_malen", abMalen) }
                }

                Klapp {
                    schluessel: "gegen"; titel: "🚫  Gegen-Prompt & Detail-Satz"; zusatz: "ab CFG > 1"
                    Klein { text: "Gegen-Prompt" }
                    TextKasten { width: parent.width; feld: "negativ"; platzhalter: "Gegen-Prompt – wirkt erst ab CFG über 1" }
                    Klein { width: parent.width; wrapMode: Text.WordWrap; visible: fenster.st.gegen_ruht; color: farbe.warn
                            text: "⚠ Wirkt gerade nicht: oben bei ⚙ Rechnen CFG über 1 stellen (dann dauert es doppelt so lange)." }
                    Klein { text: "✨ Detail-Satz (mit „Detail“ an)" }
                    TextKasten { width: parent.width; height: 52; feld: "detail_satz"; enabled: !!fenster.ein.detail }
                }

                Klein { width: parent.width; wrapMode: Text.WordWrap
                        text: "Erweiterte Werte bleiben zugeklappt – ein Klick auf die Überschrift öffnet sie." }
            }
        }

        // ============================================================== Mitte: Bild und Prompt
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                spacing: 4
                KleinKnopf { id: knopfGut; text: "👍"; tipp: "Gefällt mir – auf Wunsch mit Grund; der Prompt-Schmied lernt daraus"
                             onGeklickt: bewerten.oeffnen("gut", knopfGut) }
                KleinKnopf { id: knopfSchlecht; objectName: "knopfSchlecht"; text: "👎"; tipp: "Gefällt mir nicht – auf Wunsch mit Grund"
                             onGeklickt: bewerten.oeffnen("schlecht", knopfSchlecht) }
                KleinKnopf { text: "↩ Werte übernehmen"; tipp: "Prompt und Einstellungen dieses Bildes eintragen"; onGeklickt: atelier.uebernehmen() }
                KleinKnopf { text: "🧬 Seed für " + (fenster.st.figur_name || "die Figur")
                             tipp: "Den Seed dieses Bildes als Referenz-Seed der Figur übernehmen – „--figur“ malt dann damit"
                             onGeklickt: atelier.seedFuerFigur() }
                KleinKnopf { text: "🔐 SeedKern"
                             tipp: "Den Seed dieses Bildes als Seedkern von " + (fenster.st.figur_name || "der Figur")
                                   + " eintragen – vorher fragt NemiCLI: alter Seed durch neuen überschreiben?"
                             onGeklickt: atelier.seedKern() }
                KleinKnopf { text: "🔍 Öffnen"; tipp: "Im Bildbetrachter öffnen"; onGeklickt: atelier.oeffnen() }
                KleinKnopf { text: "📂 Ordner"; tipp: "Den Ordner des Bildes öffnen"; onGeklickt: atelier.ordner() }
                Item { Layout.fillWidth: true }
                Klein { text: fenster.st.bild_a.titel || ""; font.pixelSize: Math.round(13 * schrift.faktor) }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: 16
                color: farbe.flaeche
                border.color: farbe.rand
                RowLayout {
                    anchors { fill: parent; margins: 10 }
                    spacing: 10
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        T { visible: fenster.st.vergleich; text: fenster.st.titel_ab; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
                        Bildflaeche { objectName: "bildA"; Layout.fillWidth: true; Layout.fillHeight: true; bild: fenster.st.bild_a }
                    }
                    ColumnLayout {
                        visible: fenster.st.vergleich
                        Layout.fillWidth: true; Layout.fillHeight: true
                        T { text: fenster.st.bild_b.titel || ""; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
                        Bildflaeche { Layout.fillWidth: true; Layout.fillHeight: true; bild: fenster.st.bild_b }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Klein { text: "Gerade gemalt:" }
                Repeater {
                    model: fenster.st.streifen
                    delegate: Rectangle {
                        id: sb
                        required property var modelData
                        width: 46; height: 60; radius: 6
                        color: farbe.flaeche
                        border.color: sbMaus.containsMouse ? farbe.lila : farbe.rand
                        clip: true
                        Image { anchors { fill: parent; margins: 2 } source: sb.modelData.url; fillMode: Image.PreserveAspectCrop
                                sourceSize.width: 92; asynchronous: true }
                        ToolTip.visible: sbMaus.containsMouse; ToolTip.delay: 500; ToolTip.text: sb.modelData.pfad
                        MouseArea { id: sbMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: atelier.streifenZeigen(sb.modelData.pfad) }
                    }
                }
                Item { Layout.fillWidth: true }
            }

            Karte {
                Layout.fillWidth: true
                Layout.preferredHeight: promptSpalte.implicitHeight + 26
                hebtSich: false
                radius: 16
                RowLayout {
                    anchors { fill: parent; margins: 14 }
                    spacing: 12
                    ColumnLayout {
                        id: promptSpalte
                        Layout.fillWidth: true
                        spacing: 6
                        RowLayout {
                            Layout.fillWidth: true
                            T { text: "✍️ Prompt"; font.bold: true; font.pixelSize: Math.round(15 * schrift.faktor) }
                            KleinKnopf {
                                id: paketKnopf
                                objectName: "paketKnopf"
                                readonly property int anzahl: fenster.st.bausteine_an.length
                                implicitHeight: 28
                                text: "✨ Prompt-Pakete" + (anzahl ? "  " + anzahl : ""); an: anzahl > 0
                                tipp: "Licht, Atmosphäre, Kamera, Farben … zum Anklicken"
                                onGeklickt: paketFenster.oeffnen(paketKnopf)
                            }
                            Item { Layout.fillWidth: true }
                            Klein { text: fenster.st.token; color: farbe.dim }
                        }
                        TextKasten { Layout.fillWidth: true; Layout.preferredHeight: 96; feld: "prompt"
                                     platzhalter: "Beschreib dein Bild in ganzen Sätzen (englisch) – Motiv, Details, Licht, Kamera …" }
                        T { Layout.fillWidth: true; visible: fenster.st.funde.length > 0; wrapMode: Text.WordWrap; color: farbe.warn
                            font.pixelSize: Math.round(13 * schrift.faktor); text: fenster.st.funde.map(x => "🔨 " + x).join("\n") }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 6
                            T { text: "🧩"; height: 30; verticalAlignment: Text.AlignVCenter }
                            Repeater {
                                model: fenster.st.loras_chips
                                delegate: Row {
                                    required property var modelData
                                    spacing: 2
                                    KleinKnopf { text: modelData.name + (modelData.staerke ? "  " + modelData.staerke : ""); an: true
                                                 tipp: "Klick: Stärke ändern"; onGeklickt: atelier.loraStaerke(modelData.name) }
                                    KleinKnopf { text: "✕"; tipp: modelData.name + " aus dem Prompt nehmen"; onGeklickt: atelier.loraWeg(modelData.name) }
                                }
                            }
                            KleinKnopf {
                                id: loraKnopf
                                text: "＋ LoRA"; tipp: "Eine freigegebene LoRA in den Prompt setzen (<lora:name:stärke>)"
                                onGeklickt: loraMenue.popup(loraKnopf, 0, loraKnopf.height)
                                Menu {
                                    id: loraMenue
                                    Instantiator {
                                        model: fenster.st.loras_menue
                                        delegate: MenuItem { required property var modelData; text: modelData.text; enabled: modelData.an
                                                             onTriggered: atelier.loraDazu(modelData.name) }
                                        onObjectAdded: (i, o) => loraMenue.insertItem(i, o)
                                        onObjectRemoved: (i, o) => loraMenue.removeItem(o)
                                    }
                                    MenuItem { visible: fenster.st.loras_menue.length === 0; height: visible ? implicitHeight : 0; enabled: false
                                               text: "Keine freigegebene LoRA für dieses Modell – im Controllcenter 🧩 LoRAs freigeben" }
                                }
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.preferredWidth: 220
                        Layout.alignment: Qt.AlignTop
                        spacing: 8
                        WellenKnopf {
                            id: malenKnopf
                            Layout.fillWidth: true
                            implicitHeight: 56
                            text: "🎨  Malen"
                            enabled: !fenster.st.malt && !fenster.st.fehlt
                            onGeklickt: atelier.malen()
                            Component.onCompleted: fenster.merken("malen", malenKnopf)
                        }
                        Rectangle {
                            id: bahn
                            Layout.fillWidth: true
                            height: 6; radius: 3
                            color: farbe.flaeche_hell
                            clip: true
                            readonly property bool unbestimmt: fenster.st.malt && fenster.st.balken.von === 0
                            Rectangle {
                                height: parent.height; radius: 3
                                visible: !bahn.unbestimmt
                                width: parent.width * Math.min(1, fenster.st.balken.schritt / Math.max(1, fenster.st.balken.von))
                                Behavior on width { NumberAnimation { duration: 250 } }
                                gradient: Gradient { orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: farbe.cyan } GradientStop { position: 1; color: farbe.lila } }
                            }
                            Rectangle {
                                visible: bahn.unbestimmt
                                width: 60; height: parent.height; radius: 3; color: farbe.lila
                                NumberAnimation on x { from: -60; to: bahn.width; duration: 1100; loops: Animation.Infinite; running: bahn.unbestimmt }
                            }
                        }
                        T { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: fenster.st.status; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
                        RowLayout {
                            Layout.fillWidth: true
                            KleinKnopf { Layout.fillWidth: true; text: "⚖️ A/B"; tipp: "A/B-Vergleich aufklappen: gleicher Seed, eine Einstellung anders"
                                         onGeklickt: atelier.klappen("ab", true) }
                            KleinKnopf { Layout.fillWidth: true; text: "⏹"; tipp: "Nach dem laufenden Schritt anhalten (ESC)"; enabled: fenster.st.malt
                                         onGeklickt: atelier.stoppen() }
                        }
                    }
                }
            }
        }

        // ============================================================== rechts: Galerie
        Karte {
            Layout.preferredWidth: 2 * 118 + 84
            Layout.fillHeight: true
            hebtSich: false
            ColumnLayout {
                anchors { fill: parent; margins: 12 }
                spacing: 6
                T { text: "🖼 Galerie"; font.bold: true; font.pixelSize: Math.round(16 * schrift.faktor) }
                Klein { text: fenster.st.auswahl_text }
                KleinKnopf {
                    Layout.fillWidth: true
                    text: fenster.st.raster_an ? "🔲 Als Raster (" + fenster.st.auswahl_pfade.length + ")" : "🔲 Als Raster"
                    an: fenster.st.raster_an; enabled: fenster.st.raster_an
                    tipp: "Die gewählten Bilder (2–16) zu einem Rasterbild zusammensetzen"
                    onGeklickt: atelier.raster()
                }
                ListModel { id: galerieModell; objectName: "galerieModell" }
                Connections {
                    target: atelier
                    function onGalerieNeu(liste) { galerieModell.clear(); for (const b of liste) galerieModell.append(b) }
                    function onGalerieDazu(liste) { for (const b of liste) galerieModell.append(b) }
                    function onGalerieZeichen(i, zeichen) { if (i < galerieModell.count) galerieModell.setProperty(i, "zeichen", zeichen) }
                }
                GridView {
                    id: galerie
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    cellWidth: width / 2; cellHeight: cellWidth + 22
                    model: galerieModell
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    // Unten angekommen (oder die Bilder füllen die Spalte nicht): die nächsten nachladen
                    function weiter() { if (count > 0 && fenster.st.galerie_mehr && contentY + height >= contentHeight - cellHeight) atelier.galerieMehr() }
                    onContentYChanged: weiter()
                    onCountChanged: Qt.callLater(weiter)
                    footer: Klein { width: galerie.width; height: fenster.st.galerie_mehr ? 26 : 0; visible: fenster.st.galerie_mehr
                                    horizontalAlignment: Text.AlignHCenter; text: "⬇ weitere Bilder …" }
                    delegate: Item {
                        id: gb
                        required property string pfad
                        required property string url
                        required property string zeit
                        required property string zeichen
                        required property int index
                        readonly property bool gewaehlt: fenster.st.auswahl_pfade.indexOf(pfad) >= 0
                        readonly property bool aktuell: pfad === fenster.st.bild_a.pfad
                        width: galerie.cellWidth; height: galerie.cellHeight
                        Rectangle {
                            anchors { fill: parent; margins: 3 }
                            radius: 10
                            color: gb.gewaehlt ? farbe.flaeche_hoch : (gbMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                            border.width: gb.gewaehlt || gb.aktuell ? 2 : 0
                            border.color: gb.gewaehlt ? farbe.lila : farbe.cyan
                            Image {
                                id: vb
                                x: 4; y: 4; width: parent.width - 8; height: width
                                source: gb.url
                                fillMode: Image.PreserveAspectCrop
                                sourceSize.width: 236
                                asynchronous: true
                                opacity: status === Image.Ready ? 1 : 0
                                Behavior on opacity { NumberAnimation { duration: 350 } }
                            }
                            Rectangle {
                                visible: gb.zeichen !== ""
                                anchors { right: vb.right; bottom: vb.bottom; margins: 4 }
                                width: 26; height: 26; radius: 13; color: Qt.rgba(0, 0, 0, 0.6)
                                Text { anchors.centerIn: parent; text: gb.zeichen; font.pixelSize: Math.round(14 * schrift.faktor) }
                            }
                            Klein { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 2 }
                                    text: gb.zeit; font.pixelSize: Math.round(11 * schrift.faktor) }
                        }
                        ToolTip.visible: gbMaus.containsMouse; ToolTip.delay: 700; ToolTip.text: "Klick zeigt das Bild · Strg+Klick wählt mehrere (für ein Raster)"
                        MouseArea { id: gbMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: (m) => atelier.galerieKlick(gb.index, (m.modifiers & Qt.ControlModifier) !== 0) }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Prompt-Pakete
    Popup {
        id: paketFenster
        objectName: "paketFenster"
        property int nr: 0
        readonly property string suche: paketSuche.text.trim().toLowerCase()
        readonly property var gezeigt: {
            if (!suche) return atelier.pakete[nr].bausteine
            let l = []
            for (const p of atelier.pakete)
                l = l.concat(p.titel.toLowerCase().indexOf(suche) >= 0 ? p.bausteine
                             : p.bausteine.filter(b => b.name.toLowerCase().indexOf(suche) >= 0))
            return l
        }
        function oeffnen(knopf) {
            const p = knopf.mapToItem(fenster, 0, 0)
            x = Math.max(10, Math.min(p.x, fenster.width - width - 10))
            y = Math.max(10, p.y - height - 6)
            open()
        }
        width: Math.min(760, fenster.width - 20)
        height: Math.min(460, fenster.height - 20)
        padding: 14
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: Rectangle { radius: 14; color: farbe.leiste; border.width: 2; border.color: farbe.lila }
        contentItem: ColumnLayout {
            spacing: 10
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                T { text: "✨ Prompt-Pakete"; font.bold: true; font.pixelSize: Math.round(15 * schrift.faktor) }
                TextField {
                    id: paketSuche
                    objectName: "paketSuche"
                    Layout.fillWidth: true
                    placeholderText: "Suchen, z. B. Nebel"
                    color: farbe.text; placeholderTextColor: farbe.blass
                    font.family: schrift.familie; font.pixelSize: Math.round(13 * schrift.faktor)
                    background: Rectangle { radius: 8; color: farbe.flaeche; border.color: paketSuche.activeFocus ? farbe.cyan : farbe.rand }
                }
                KleinKnopf { text: "Fertig"; an: true; onGeklickt: paketFenster.close() }
            }
            RowLayout {
                Layout.fillWidth: true; Layout.fillHeight: true
                spacing: 12
                ListView {
                    objectName: "paketListe"
                    Layout.preferredWidth: 230; Layout.fillHeight: true
                    clip: true; spacing: 4
                    boundsBehavior: Flickable.StopAtBounds
                    model: atelier.pakete
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        id: paketZeile
                        required property int index
                        required property var modelData
                        readonly property bool an: !paketFenster.suche && paketFenster.nr === index
                        width: ListView.view.width - 12; height: 32; radius: 8
                        color: an ? farbe.flaeche_hoch : (paketMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                        border.color: an ? farbe.lila : "transparent"
                        T { anchors { left: parent.left; right: parent.right; margins: 10; verticalCenter: parent.verticalCenter }
                            text: paketZeile.modelData.titel; elide: Text.ElideRight; font.bold: paketZeile.an
                            font.pixelSize: Math.round(13 * schrift.faktor) }
                        MouseArea { id: paketMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: { paketSuche.text = ""; paketFenster.nr = paketZeile.index } }
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    spacing: 8
                    Klein { Layout.fillWidth: true; wrapMode: Text.WordWrap
                            text: paketFenster.suche ? (paketFenster.gezeigt.length ? "Treffer aus allen Paketen" : "Nichts gefunden.")
                                                     : atelier.pakete[paketFenster.nr].wofuer }
                    ScrollView {
                        id: paketRolle
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        contentWidth: availableWidth
                        Flow {
                            width: paketRolle.availableWidth - 12
                            spacing: 6
                            Repeater {
                                model: paketFenster.gezeigt
                                delegate: KleinKnopf {
                                    required property var modelData
                                    implicitHeight: 30
                                    text: modelData.name; tipp: modelData.satz
                                    an: fenster.st.bausteine_an.indexOf(modelData.name) >= 0
                                    onGeklickt: atelier.baustein(modelData.name)
                                }
                            }
                        }
                    }
                    Klein { Layout.fillWidth: true; wrapMode: Text.WordWrap
                            text: "Klick setzt den Satz in den Prompt, noch ein Klick nimmt ihn heraus. Was sich widerspricht, wird ersetzt." }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Bewerten mit Grund
    Popup {
        id: bewerten
        objectName: "bewerten"
        property string wertung: "gut"
        property var gewaehlt: []
        width: 440
        padding: 16
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        function oeffnen(w, knopf) {
            wertung = w
            gewaehlt = []
            grundText.text = ""
            const p = knopf.mapToItem(fenster, 0, knopf.height + 6)
            x = Math.max(10, Math.min(p.x, fenster.width - width - 10))
            y = p.y
            open()
            grundText.forceActiveFocus()
        }
        function umschalten(g) {
            const l = gewaehlt.slice()
            const i = l.indexOf(g)
            if (i >= 0) l.splice(i, 1); else l.push(g)
            gewaehlt = l
        }
        function fertig(mitGrund) {
            atelier.urteilMit(wertung, mitGrund ? gewaehlt : [], mitGrund ? grundText.text : "")
            close()
        }
        background: Rectangle { radius: 14; color: farbe.leiste; border.width: 2
                                border.color: bewerten.wertung === "gut" ? farbe.cyan : farbe.lila }
        contentItem: Column {
            spacing: 10
            T { text: bewerten.wertung === "gut" ? "👍  Was gefällt dir?" : "👎  Was gefällt dir nicht?"; font.bold: true; font.pixelSize: Math.round(15 * schrift.faktor) }
            Klein { width: bewerten.width - 2 * bewerten.padding; wrapMode: Text.WordWrap
                    text: "Anklicken, schreiben oder beides – alles freiwillig. Die KI sieht es vor dem nächsten Malen." }
            Flow {
                width: bewerten.width - 2 * bewerten.padding
                spacing: 6
                Repeater {
                    model: fenster.st.urteil_gruende
                    delegate: Rectangle {
                        id: grund
                        required property string modelData
                        readonly property bool an: bewerten.gewaehlt.indexOf(modelData) >= 0
                        implicitWidth: grundName.implicitWidth + 22; implicitHeight: 30; radius: 15
                        color: an ? farbe.flaeche_hoch : farbe.flaeche_hell
                        border.color: an ? farbe.lila : farbe.rand
                        Behavior on color { ColorAnimation { duration: 120 } }
                        T { id: grundName; anchors.centerIn: parent; text: grund.modelData; font.pixelSize: Math.round(13 * schrift.faktor); font.bold: grund.an }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: bewerten.umschalten(grund.modelData) }
                    }
                }
            }
            Rectangle {
                width: bewerten.width - 2 * bewerten.padding; height: 80; radius: 8
                color: farbe.flaeche
                border.color: grundText.activeFocus ? farbe.cyan : farbe.rand
                ScrollView {
                    anchors { fill: parent; margins: 2 }
                    TextArea {
                        id: grundText
                        wrapMode: TextArea.Wrap
                        color: farbe.text; placeholderTextColor: farbe.blass
                        placeholderText: bewerten.wertung === "gut" ? "Was genau? (z. B. das Licht auf der Haut)"
                                                                    : "Was stört dich? (z. B. die Finger sind verbogen)"
                        font.family: schrift.familie; font.pixelSize: Math.round(14 * schrift.faktor)
                        background: null; padding: 8
                        Keys.onReturnPressed: (e) => { if (e.modifiers & Qt.ControlModifier) bewerten.fertig(true); else e.accepted = false }
                    }
                }
            }
            Row {
                spacing: 8
                KleinKnopf { text: "💾 Speichern"; an: true; tipp: "Urteil mit Grund merken (Strg+Enter)"; onGeklickt: bewerten.fertig(true) }
                KleinKnopf { text: "Nur " + (bewerten.wertung === "gut" ? "👍" : "👎"); tipp: "Ohne Grund bewerten"; onGeklickt: bewerten.fertig(false) }
                KleinKnopf { text: "Abbrechen"; onGeklickt: bewerten.close() }
            }
        }
    }
}
