import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Charakter-Fenster (charakter_quick.py): Übersicht, Zufall, Schnell-Weg mit Schritt-Leiste, freier Weg.
// Daten und Klicks über `charakter`; Eingabefelder melden jede Änderung, Python setzt sie über feldNeu.
Item {
    id: fenster
    width: 1220
    height: 940
    readonly property var st: charakter.stand
    readonly property var opt: charakter.optionenListe

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    // ------------------------------------------------------------------ Bausteine
    component Klein: T { color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor); wrapMode: Text.WordWrap }
    component Titel: T { font.pixelSize: Math.round(19 * schrift.faktor); font.bold: true; wrapMode: Text.WordWrap }
    component Abschnitt: T { font.pixelSize: Math.round(15 * schrift.faktor); font.bold: true }

    component Knopf: Rectangle {
        id: kn
        property string titel
        property string tipp
        property bool akzent: false
        property bool klein: false
        property int px: Math.round((klein ? 13 : 15) * schrift.faktor)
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
        implicitWidth: knText.implicitWidth + (klein ? 26 : 40)
        implicitHeight: klein ? 36 : 44
        radius: klein ? 10 : 12
        opacity: enabled ? 1 : 0.4
        color: knMaus.containsMouse && enabled ? farbe.flaeche_hell : farbe.flaeche
        border.width: 1
        border.color: knMaus.containsMouse && enabled ? farbe.cyan : farbe.rand
        scale: knMaus.pressed ? 0.95 : 1
        Behavior on color { ColorAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 110 } }
        Behavior on opacity { NumberAnimation { duration: 160 } }
        Rectangle {                                    // gewählt: kräftiger Verlauf, blendet weich ein
            anchors.fill: parent
            radius: parent.radius
            opacity: kn.akzent ? (knMaus.containsMouse ? 1 : 0.88) : 0
            border.width: 2
            border.color: farbe.lila
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: farbe.blase_a }
                GradientStop { position: 1; color: farbe.blase_b }
            }
            Behavior on opacity { NumberAnimation { duration: 200 } }
        }
        T { id: knText; anchors.centerIn: parent; text: kn.titel; font.pixelSize: kn.px; font.bold: kn.akzent }
        ToolTip.visible: knMaus.containsMouse && kn.tipp !== ""; ToolTip.delay: 500; ToolTip.text: kn.tipp
        MouseArea { id: knMaus; anchors.fill: parent; hoverEnabled: true
                    cursorShape: kn.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: if (kn.enabled) kn.geklickt() }
    }

    component Feld: TextField {
        id: fd
        property string feld
        objectName: "feld_" + feld
        implicitHeight: 40
        implicitWidth: 200
        color: farbe.text
        placeholderTextColor: farbe.blass
        font.family: schrift.familie
        font.pixelSize: Math.round(14 * schrift.faktor)
        selectByMouse: true
        background: Rectangle { radius: rund.klein; color: farbe.flaeche
                                border.width: fd.activeFocus ? 2 : 1; border.color: fd.activeFocus ? farbe.cyan : farbe.rand }
        onTextEdited: charakter.setzen(feld, text)
        Connections {
            target: charakter
            function onFeldNeu(name, wert) { if (name === fd.feld && fd.text !== wert) fd.text = wert }
            function onFokus(name) { if (name === fd.feld) fd.forceActiveFocus() }
        }
    }

    component Kasten: Rectangle {
        id: ka
        property string feld
        property alias platzhalter: bereich.placeholderText
        property alias text: bereich.text
        property bool setzt: false
        objectName: "feld_" + feld
        implicitHeight: 90
        radius: rund.klein
        color: farbe.flaeche
        border.width: bereich.activeFocus ? 2 : 1
        border.color: bereich.activeFocus ? farbe.cyan : farbe.rand
        ScrollView {
            anchors { fill: parent; margins: 2 }
            TextArea {
                id: bereich
                wrapMode: TextArea.Wrap
                color: farbe.text
                placeholderTextColor: farbe.blass
                font.family: schrift.familie
                font.pixelSize: Math.round(14 * schrift.faktor)
                selectByMouse: true
                background: null
                padding: 8
                onTextChanged: if (!ka.setzt) charakter.setzen(ka.feld, text)
            }
        }
        Connections {
            target: charakter
            function onFeldNeu(name, wert) {
                if (name === ka.feld && bereich.text !== wert) { ka.setzt = true; bereich.text = wert; ka.setzt = false }
            }
        }
    }

    component Auswahl: ComboBox {
        id: box
        implicitHeight: 36
        implicitWidth: 170
        contentItem: T { leftPadding: 10; text: box.displayText; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; font.pixelSize: Math.round(13 * schrift.faktor) }
        background: Rectangle { radius: rund.klein; color: farbe.flaeche; border.color: box.hovered ? farbe.cyan : farbe.rand }
    }

    // Auswahl fürs Aussehen: Liste fest, gewählter Eintrag aus dem Stand
    component Wahl: Auswahl {
        id: wahl
        property string feld
        model: fenster.opt.wahl[feld]
        currentIndex: fenster.st.wahl[feld]
        onActivated: (i) => { charakter.wahl(feld, i); currentIndex = Qt.binding(() => fenster.st.wahl[wahl.feld]) }
    }

    component Farbwahl: Column {
        id: fw
        property string feld
        readonly property var d: fenster.st.farben[feld]
        spacing: 8
        Grid {
            columns: 9
            spacing: 7
            Repeater {
                model: fenster.opt.farben[fw.feld]
                delegate: Rectangle {
                    id: tupfer
                    required property var modelData
                    readonly property bool gewaehlt: fw.d.hex === modelData.hex
                    width: 28; height: 28; radius: 14
                    color: modelData.hex
                    border.width: gewaehlt ? 3 : 1
                    border.color: gewaehlt ? farbe.cyan : farbe.rand
                    scale: tMaus.containsMouse ? 1.18 : (gewaehlt ? 1.08 : 1)
                    Behavior on scale { SpringAnimation { spring: 5; damping: 0.3 } }
                    ToolTip.visible: tMaus.containsMouse; ToolTip.delay: 300; ToolTip.text: modelData.name
                    MouseArea { id: tMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: charakter.tupfer(fw.feld, tupfer.modelData.hex) }
                }
            }
        }
        Row {
            spacing: 12
            Knopf { klein: true; titel: "🎨  Eigene Farbe"; onGeklickt: charakter.eigeneFarbe(fw.feld) }
            Rectangle { width: 18; height: 18; radius: 9; anchors.verticalCenter: parent.verticalCenter
                        visible: fw.d.hex !== ""; color: fw.d.hex || "transparent"; border.color: farbe.rand }
            T { anchors.verticalCenter: parent.verticalCenter; text: fw.d.anzeige; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }
        }
    }

    // Gespräch: die KI links, die Person rechts; neue Blasen gleiten herein
    component Gespraech: ListView {
        id: gl
        property int pxKi: fenster.opt.px_ki
        property int pxDu: fenster.opt.px_du
        clip: true
        spacing: 8
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        onCountChanged: Qt.callLater(gl.positionViewAtEnd)
        delegate: Item {
            id: bl
            required property string inhalt
            required property bool ki
            required property string zusatz
            width: gl.width - 10
            height: blase.height
            opacity: 0
            Component.onCompleted: einflug.start()
            ParallelAnimation {
                id: einflug
                NumberAnimation { target: bl; property: "opacity"; from: 0; to: 1; duration: 260 }
                NumberAnimation { target: blase; property: "y"; from: 14; to: 0; duration: 320; easing.type: Easing.OutCubic }
            }
            Rectangle {
                id: blase
                x: bl.ki ? 0 : bl.width - width
                width: Math.min(bl.width * 0.86, blText.implicitWidth + 20)
                height: blText.height + 16
                radius: 12
                color: bl.ki ? farbe.flaeche_hell : farbe.blase_a
                T {
                    id: blText
                    x: 10; y: 8
                    width: Math.min(implicitWidth, bl.width * 0.86 - 20)
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    font.pixelSize: bl.ki ? gl.pxKi : gl.pxDu
                    text: bl.inhalt + (bl.zusatz !== "" ? "\n" + bl.zusatz : "")
                }
            }
        }
    }

    component Bild: Rectangle {
        id: bi
        property string url
        property string leer: "🖼"
        property int leerPx: 30
        radius: 10
        color: farbe.flaeche_hell
        clip: true
        Image {
            anchors.fill: parent
            source: bi.url
            fillMode: Image.PreserveAspectCrop
            verticalAlignment: Image.AlignTop          // oberer Teil: dort ist das Gesicht
            sourceSize.width: bi.width * 2
            asynchronous: true
            opacity: status === Image.Ready ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 420 } }
        }
        T { anchors.centerIn: parent; visible: bi.url === ""; horizontalAlignment: Text.AlignHCenter
            text: bi.leer; color: farbe.dim; font.pixelSize: bi.leerPx }
    }

    // ------------------------------------------------------------------ Kopf, Schritte, Status
    ColumnLayout {
        anchors { fill: parent; leftMargin: 22; rightMargin: 22; topMargin: 18; bottomMargin: 18 }
        spacing: 10

        T { text: fenster.st.kopf; font.pixelSize: Math.round(23 * schrift.faktor); font.bold: true }

        Row {
            id: schrittLeiste
            visible: fenster.st.leiste_an
            spacing: 8
            Repeater {
                model: fenster.opt.schritte
                delegate: Row {
                    id: sl
                    required property string modelData
                    required property int index
                    readonly property var d: fenster.st.schritte[index]
                    spacing: 8
                    T { visible: sl.index > 0; text: "›"; color: farbe.blass; font.pixelSize: Math.round(18 * schrift.faktor); anchors.verticalCenter: parent.verticalCenter }
                    Knopf { klein: true; titel: sl.d.symbol + "  " + sl.modelData; akzent: sl.d.akzent; enabled: sl.d.offen
                            onGeklickt: charakter.schritt(sl.index) }
                }
            }
        }

        T {
            Layout.fillWidth: true
            visible: text !== ""
            text: fenster.st.status
            color: fenster.f(fenster.st.status_farbe)
            wrapMode: Text.WordWrap
            font.pixelSize: Math.round(14 * schrift.faktor)
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 18

            // ---------------------------------------------------------- Seiten
            Item {
                id: seiten
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true

                // 0 – Übersicht
                Seite {
                    nummer: 0; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        Titel { text: "Deine Charaktere" }
                        Klein { Layout.fillWidth: true
                                text: "Ein Klick macht einen Charakter aktiv – er spricht ab der nächsten Nachricht. ➕ Neu: von der KI erfinden lassen oder selbst erschaffen. 💬 Im Chat: ohne Charakter anfangen, er entsteht beim Reden." }
                        GridView {
                            id: figurRaster
                            readonly property int spalten: Math.max(1, Math.floor(width / cellWidth))
                            Layout.fillWidth: true
                            Layout.preferredHeight: Math.min(2, Math.max(1, Math.ceil(count / spalten))) * cellHeight
                            cellWidth: 158
                            cellHeight: 240
                            clip: true
                            interactive: contentHeight > height
                            boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            model: charakter.figurenListe
                            delegate: Item {
                                id: fk
                                required property var modelData
                                required property int index
                                width: 158; height: 240
                                Rectangle {
                                    x: 5; y: 5; width: 146; height: 228
                                    radius: 12
                                    color: farbe.flaeche
                                    border.width: fk.modelData.aktiv ? 2 : 1
                                    border.color: fk.modelData.aktiv ? farbe.cyan : (fkMaus.containsMouse ? farbe.lila : farbe.rand)
                                    scale: fkMaus.containsMouse && !fk.modelData.aktiv ? 1.03 : 1
                                    Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                                    Behavior on border.color { ColorAnimation { duration: 160 } }
                                    Bild { x: 13; y: 10; width: 120; height: 120; url: fk.modelData.url; leer: fk.modelData.leer
                                           leerPx: fk.modelData.neu ? 40 : 30 }
                                    T { x: 13; y: 138; width: 120; elide: Text.ElideRight; text: fk.modelData.titel; font.bold: true
                                        font.pixelSize: Math.round(14 * schrift.faktor); color: fk.modelData.aktiv ? farbe.cyan : farbe.text }
                                    T { x: 13; y: 160; width: 120; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
                                        text: fk.modelData.kurz; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor) }
                                }
                                ToolTip.visible: fkMaus.containsMouse; ToolTip.delay: 500; ToolTip.text: fk.modelData.tipp
                                MouseArea { id: fkMaus; anchors.fill: parent; hoverEnabled: true
                                            cursorShape: fk.modelData.aktiv ? Qt.ArrowCursor : Qt.PointingHandCursor
                                            onClicked: charakter.figurKlick(fk.index) }
                            }
                        }
                        Karte {
                            Layout.fillWidth: true
                            Layout.preferredHeight: tafel.implicitHeight + 28
                            hebtSich: false
                            ColumnLayout {
                                id: tafel
                                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
                                spacing: 8
                                Titel { text: fenster.st.fuer_titel }
                                Repeater {
                                    model: fenster.opt.zentrale
                                    delegate: ColumnLayout {
                                        id: gruppe
                                        required property var modelData
                                        required property int index
                                        Layout.fillWidth: true
                                        Layout.topMargin: index ? 6 : 0
                                        spacing: 8
                                        Abschnitt { text: gruppe.modelData.titel }
                                        TextEdit {                           // nur unter „Kern“: der Kern selbst
                                            Layout.fillWidth: true
                                            visible: gruppe.index === 0
                                            readOnly: true
                                            selectByMouse: true
                                            wrapMode: Text.WordWrap
                                            text: fenster.st.kern_text
                                            color: farbe.dim
                                            selectionColor: farbe.lila
                                            font.family: schrift.familie
                                            font.pixelSize: Math.round(13 * schrift.faktor)
                                            HoverHandler { id: kernMaus }
                                            ToolTip.visible: kernMaus.hovered && fenster.st.kern_tipp !== ""
                                            ToolTip.delay: 500
                                            ToolTip.text: fenster.st.kern_tipp
                                        }
                                        Klein { Layout.fillWidth: true; visible: gruppe.index === 0; text: fenster.st.kern_info; font.pixelSize: Math.round(12 * schrift.faktor) }
                                        Flow {
                                            Layout.fillWidth: true
                                            spacing: 8
                                            Repeater {
                                                model: gruppe.modelData.knoepfe
                                                delegate: Knopf {
                                                    required property string modelData
                                                    readonly property var d: fenster.st.knoepfe[modelData]
                                                    klein: true
                                                    titel: d.titel
                                                    tipp: d.tipp
                                                    enabled: d.an
                                                    onGeklickt: charakter.knopf(modelData)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        Item { Layout.fillHeight: true }
                    }
                }

                // 1 – Start: 🎲 Zufall, ⚡ Schnell, 💬 Frei
                Seite {
                    nummer: 1; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                        Klein { Layout.fillWidth: true
                                text: "🎲 Die KI erfindet Charaktere für dich – jeder mit eigenem Namen, Wesen, eigener Geschichte und eigenem Aussehen. Oder erschaffe deinen eigenen." }
                        Titel { Layout.topMargin: 6; text: "Wen soll die KI erfinden?" }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: fenster.opt.wer
                                delegate: Knopf { required property var modelData; Layout.fillWidth: true; implicitHeight: 60
                                                  titel: modelData.titel; akzent: fenster.st.wer === modelData.key
                                                  onGeklickt: charakter.zufallWer(modelData.key) }
                            }
                        }
                        Titel { Layout.topMargin: 10; text: "Wie viele?" }
                        Row {
                            spacing: 10
                            Repeater {
                                model: fenster.opt.anzahlen
                                delegate: Knopf { required property int modelData; titel: modelData + " Charaktere"
                                                  akzent: fenster.st.anzahl === modelData; onGeklickt: charakter.zufallAnzahl(modelData) }
                            }
                        }
                        Titel { Layout.topMargin: 10; text: "Alter (freiwillig)" }
                        Klein { Layout.fillWidth: true; text: fenster.opt.zufall_hinweis }
                        Row {
                            spacing: 10
                            Feld { feld: "zufall_von"; width: 110; placeholderText: "von"; validator: IntValidator { bottom: 0; top: 999 } }
                            Feld { feld: "zufall_bis"; width: 110; placeholderText: "bis"; validator: IntValidator { bottom: 0; top: 999 } }
                        }
                        Titel { Layout.topMargin: 10; text: "Wünsche (freiwillig, gelten für alle)" }
                        Feld { Layout.fillWidth: true; feld: "wuensche"; maximumLength: fenster.opt.max_wuensche
                               placeholderText: "z. B. lange Haare, lächelt viel, liebt Musik"; onAccepted: charakter.zufallSenden() }
                        Item { Layout.fillHeight: true }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Item { Layout.fillWidth: true }
                            Knopf { titel: "⚡  Selbst zusammenklicken"; tipp: "Aussehen und Eigenschaften selbst wählen"
                                    onGeklickt: charakter.erschaffen() }
                            Knopf { titel: "💬  Frei mit der KI"; tipp: "Erzählen, wie du ihn dir vorstellst – ganz in deinen Worten, ohne Auswahllisten"
                                    onGeklickt: charakter.freiStarten() }
                            Knopf { titel: "🎲  Erfinden"; akzent: true; enabled: !fenster.st.laeuft; onGeklickt: charakter.zufallSenden() }
                        }
                    }
                }

                // 2 – Person
                Seite {
                    nummer: 2; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        Titel { text: "Was suchst du?" }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: fenster.opt.geschlecht
                                delegate: Knopf { required property var modelData; Layout.fillWidth: true; implicitHeight: 60
                                                  titel: modelData.titel; akzent: fenster.st.geschlecht === modelData.key
                                                  onGeklickt: charakter.geschlecht(modelData.key) }
                            }
                        }
                        Titel { Layout.topMargin: 18; text: fenster.st.alter_titel }
                        Klein { text: "Charaktere sind immer erwachsen – ab 18 Jahren." }
                        Feld { feld: "alter"; implicitWidth: 160; placeholderText: "z. B. 25"
                               validator: IntValidator { bottom: 0; top: 999 }
                               onAccepted: charakter.personWeiter() }
                        Item { Layout.fillHeight: true }
                        RowLayout {
                            Layout.fillWidth: true
                            Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                            Item { Layout.fillWidth: true }
                            Knopf { titel: "→  Weiter"; akzent: true; onGeklickt: charakter.personWeiter() }
                        }
                    }
                }

                // 3 – Aussehen
                Seite {
                    nummer: 3; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 8
                        Titel { text: fenster.st.aussehen_titel }
                        Klein { text: "Alles ist freiwillig – was auf „egal“ bleibt, entscheidet die KI." }
                        Flickable {
                            id: aussehenRolle
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            contentHeight: aussehenSpalte.implicitHeight
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            ColumnLayout {
                                id: aussehenSpalte
                                width: aussehenRolle.width - 14
                                spacing: 10
                                Abschnitt { text: "💇 Haare" }
                                RowLayout {
                                    spacing: 10
                                    Klein { text: "Länge"; Layout.preferredWidth: 70 }
                                    Wahl { feld: "haar_laenge" }
                                    Klein { text: "Art" }
                                    Wahl { feld: "haar_art" }
                                }
                                RowLayout {
                                    spacing: 10
                                    Klein { text: "Farbe"; Layout.preferredWidth: 70; Layout.alignment: Qt.AlignTop; Layout.topMargin: 4 }
                                    Farbwahl { feld: "haar_farbe" }
                                }
                                Abschnitt { Layout.topMargin: 6; text: "👁 Augen" }
                                RowLayout {
                                    spacing: 10
                                    Klein { text: "Farbe"; Layout.preferredWidth: 70; Layout.alignment: Qt.AlignTop; Layout.topMargin: 4 }
                                    Farbwahl { feld: "augen_farbe" }
                                }
                                Abschnitt { Layout.topMargin: 6; text: "🧍 Körper" }
                                RowLayout {
                                    visible: fenster.st.busen_an
                                    spacing: 10
                                    Klein { text: "Busen"; Layout.preferredWidth: 70 }
                                    Klein { text: "Größe" }
                                    Wahl { feld: "busen_groesse" }
                                    Klein { text: "Form" }
                                    Wahl { feld: "busen_form" }
                                }
                                RowLayout {
                                    visible: fenster.st.brust_an
                                    spacing: 10
                                    Klein { text: "Brust"; Layout.preferredWidth: 70 }
                                    Wahl { feld: "brust" }
                                }
                                RowLayout {
                                    spacing: 10
                                    Klein { text: "Taille"; Layout.preferredWidth: 70 }
                                    Wahl { feld: "taille" }
                                }
                                RowLayout {
                                    spacing: 10
                                    Klein { text: "Po"; Layout.preferredWidth: 70 }
                                    Klein { text: "Größe" }
                                    Wahl { feld: "po_groesse"; implicitWidth: 130 }
                                    Klein { text: "Form" }
                                    Wahl { feld: "po_form"; implicitWidth: 130 }
                                    Klein { text: "Spannung" }
                                    Wahl { feld: "po_spannung"; implicitWidth: 150 }
                                }
                                Abschnitt { Layout.topMargin: 6; text: "Körperform" }
                                Klein { Layout.fillWidth: true; text: fenster.st.form_info }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    Repeater {
                                        model: fenster.opt.formen
                                        delegate: Knopf { required property string modelData; klein: true; titel: modelData
                                                          akzent: fenster.st.form === modelData; onGeklickt: charakter.form(modelData) }
                                    }
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                            Item { Layout.fillWidth: true }
                            Knopf { titel: fenster.st.aussehen_weiter; akzent: true; onGeklickt: charakter.aussehenWeiter() }
                        }
                    }
                }

                // 4 – Wesen
                Seite {
                    nummer: 4; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 8
                        Titel { text: "Was macht den Charakter aus?" }
                        Klein { text: fenster.st.eig_zaehler }
                        Feld { Layout.fillWidth: true; feld: "idee"; maximumLength: fenster.opt.max_idee
                               placeholderText: "💭 Eigene Wünsche, ganz frei (z. B. „spricht gern in Reimen“, „liebt Regenwetter“)" }
                        Flickable {
                            id: eigRolle
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            contentHeight: eigSpalte.implicitHeight
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            Column {
                                id: eigSpalte
                                width: eigRolle.width - 14
                                spacing: 8
                                Repeater {
                                    model: charakter.kategorienListe
                                    delegate: Column {
                                        id: kat
                                        required property var modelData
                                        width: eigSpalte.width
                                        spacing: 8
                                        Abschnitt { topPadding: 6; text: kat.modelData.titel }
                                        Flow {
                                            width: parent.width
                                            spacing: 8
                                            Repeater {
                                                model: kat.modelData.chips
                                                delegate: Knopf { required property string modelData; klein: true; titel: modelData
                                                                  akzent: fenster.st.eig.indexOf(modelData) >= 0
                                                                  onGeklickt: charakter.chip(modelData) }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                            Item { Layout.fillWidth: true }
                            Knopf { titel: fenster.opt.varianten; akzent: true; enabled: fenster.st.eig_weiter_an
                                    onGeklickt: charakter.vorschlaegeHolen() }
                        }
                    }
                }

                // 5 – Varianten
                Seite {
                    nummer: 5; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 8
                        Klein { text: "Varianten – klick eine an, um sie anzusehen und zu verbessern." }
                        GridView {
                            id: kartenRaster
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            cellWidth: 232
                            cellHeight: 336
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            model: charakter.kartenModell             // ein neues Bild ändert nur seine Zeile
                            delegate: Item {
                                id: vk
                                required property string titel
                                required property string kurz
                                required property string url
                                required property string leer
                                required property int index
                                width: 232; height: 336
                                opacity: 0
                                Component.onCompleted: vkEin.start()
                                SequentialAnimation {
                                    id: vkEin
                                    PauseAnimation { duration: vk.index * 70 }
                                    NumberAnimation { target: vk; property: "opacity"; to: 1; duration: 300 }
                                }
                                Karte {
                                    id: vkKarte
                                    x: 6; y: 6; width: 220; height: 324
                                    Bild { x: 15; y: 12; width: 190; height: 190; url: vk.url; leer: vk.leer; leerPx: 15 }
                                    T { x: 15; y: 210; width: 190; elide: Text.ElideRight; text: vk.titel; font.bold: true; font.pixelSize: Math.round(15 * schrift.faktor) }
                                    T { x: 15; y: 232; width: 190; height: 44; wrapMode: Text.WordWrap; elide: Text.ElideRight; maximumLineCount: 3
                                        text: vk.kurz; color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor) }
                                    Knopf { x: 15; y: 280; klein: true; titel: "👁  Ansehen"; onGeklickt: charakter.vorschlagAnsehen(vk.index) }
                                    MouseArea { anchors.fill: parent; z: -1; cursorShape: Qt.PointingHandCursor
                                                onClicked: charakter.vorschlagAnsehen(vk.index) }
                                }
                            }
                        }
                        T { Layout.alignment: Qt.AlignHCenter; visible: kartenRaster.count === 0; color: farbe.blass; font.pixelSize: Math.round(15 * schrift.faktor)
                            text: "✨ Die KI denkt sich Varianten aus …" }
                        RowLayout {
                            Layout.fillWidth: true
                            Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                            Item { Layout.fillWidth: true }
                            Knopf { titel: "🔄  Neue Varianten"; onGeklickt: charakter.vorschlaegeHolen() }
                        }
                    }
                }

                // 6 – Ansehen & Verbessern
                Seite {
                    nummer: 6; aktuell: fenster.st.seite
                    RowLayout {
                        anchors.fill: parent
                        spacing: 18
                        ColumnLayout {
                            Layout.fillWidth: false                 // Layouts in Layouts füllen sonst die Breite
                            Layout.preferredWidth: 340
                            Layout.maximumWidth: 340
                            Layout.fillHeight: true
                            spacing: 8
                            Bild { Layout.preferredWidth: 340; Layout.preferredHeight: 340; radius: 14
                                   url: fenster.st.bild; leer: "🖼"; leerPx: 40 }
                            Klein { Layout.preferredWidth: 340; font.pixelSize: Math.round(12 * schrift.faktor)
                                    text: "Seed – gleiches Aussehen + gleicher Seed = gleiches Gesicht" }
                            RowLayout {
                                Layout.preferredWidth: 340
                                spacing: 6
                                Feld { Layout.fillWidth: true; feld: "seed"; placeholderText: "Zahl, z. B. 123456"
                                       validator: IntValidator { bottom: 1; top: fenster.opt.seed_max }
                                       onAccepted: charakter.neuMalen(false)
                                       ToolTip.visible: hovered; ToolTip.delay: 500
                                       ToolTip.text: "Eigenen Seed eintippen, dann „Vorschau“ – gespeichert wird er erst mit 💾" }
                                Knopf { klein: true; titel: "🎲"; tipp: "Neuen Zufalls-Seed eintragen (malt noch nicht)"; onGeklickt: charakter.seedWuerfeln() }
                            }
                            Knopf { Layout.preferredWidth: 340; klein: true; titel: "🎨  Vorschau mit diesem Seed"; enabled: !fenster.st.laeuft
                                    onGeklickt: charakter.neuMalen(false) }
                            Knopf { Layout.preferredWidth: 340; klein: true; titel: "🎲  Neues Gesicht (Zufall)"; enabled: !fenster.st.laeuft
                                    onGeklickt: charakter.neuMalen(true) }
                            Knopf { Layout.preferredWidth: 340; klein: true; titel: "👗  Aussehen ändern"; visible: fenster.st.aussehen_k_an
                                    onGeklickt: charakter.aussehenAendern() }
                            Item { Layout.fillHeight: true }
                            Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: 8
                            Feld { Layout.fillWidth: true; feld: "wunsch"
                                   placeholderText: "✨ Was soll die KI ändern? (optional, z. B. „mehr Humor“, „Sommersprossen“)" }
                            Flickable {
                                id: ansehenRolle
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                contentHeight: ansehenSpalte.implicitHeight
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                                ColumnLayout {
                                    id: ansehenSpalte
                                    width: ansehenRolle.width - 14
                                    spacing: 8
                                    Repeater {
                                        model: fenster.opt.ansehen
                                        delegate: ColumnLayout {
                                            id: af
                                            required property var modelData
                                            Layout.fillWidth: true
                                            visible: fenster.st.sichtbar.indexOf(modelData.feld) >= 0
                                            spacing: 4
                                            RowLayout {
                                                Layout.fillWidth: true
                                                Klein { text: af.modelData.titel }
                                                Item { Layout.fillWidth: true }
                                                Knopf { visible: af.modelData.funke; klein: true; implicitHeight: 30; titel: "✨"
                                                        enabled: fenster.st.funken_aus.indexOf(af.modelData.feld) < 0
                                                        tipp: "Die KI hilft, dieses Feld zu verbessern (oben dein Wunsch, optional)"
                                                        onGeklickt: charakter.verbessern(af.modelData.feld) }
                                            }
                                            Feld { Layout.fillWidth: true; visible: !af.modelData.mehrzeilig; feld: "f_" + af.modelData.feld
                                                   placeholderText: af.modelData.hinweis }
                                            Kasten { Layout.fillWidth: true; visible: af.modelData.mehrzeilig; feld: "f_" + af.modelData.feld
                                                     platzhalter: af.modelData.hinweis }
                                        }
                                    }
                                }
                            }
                            Knopf { Layout.alignment: Qt.AlignRight; titel: fenster.st.uebernehmen; akzent: true; enabled: !fenster.st.laeuft
                                    onGeklickt: charakter.fertig() }
                        }
                    }
                }

                // 7 – Name
                Seite {
                    nummer: 7; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        Titel { text: fenster.st.namen_titel }
                        Klein { text: "✨ passt zum Charakter · 🌈 frei erfunden – anklicken oder selbst tippen." }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 3
                            columnSpacing: 12
                            rowSpacing: 12
                            Repeater {
                                model: fenster.opt.anzahl_namen
                                delegate: Knopf {
                                    required property int index
                                    readonly property var d: fenster.st.namen[index]
                                    Layout.fillWidth: true
                                    implicitHeight: 48
                                    titel: d.titel
                                    tipp: d.tipp
                                    enabled: d.an
                                    akzent: d.gewaehlt
                                    onGeklickt: charakter.nameWahl(index)
                                }
                            }
                        }
                        Feld { Layout.topMargin: 10; implicitWidth: 320; feld: "eigener_name"; placeholderText: "Eigener Name"
                               onAccepted: charakter.namenFertig() }
                        Item { Layout.fillHeight: true }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                            Item { Layout.fillWidth: true }
                            Knopf { titel: "🎲  Neue Namen"; enabled: !fenster.st.laeuft; onGeklickt: charakter.namenHolen() }
                            Knopf { titel: "✅  Übernehmen"; akzent: true; enabled: !fenster.st.laeuft; onGeklickt: charakter.namenFertig() }
                        }
                    }
                }

                // 8 – Frei mit der KI
                Seite {
                    nummer: 8; aktuell: fenster.st.seite
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: 18
                            Karte {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                hebtSich: false
                                ColumnLayout {
                                    anchors { fill: parent; margins: 14 }
                                    spacing: 8
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Abschnitt { text: "💬 Erzähl mir von deinem Charakter"; font.pixelSize: Math.round(17 * schrift.faktor) }
                                        Item { Layout.fillWidth: true }
                                        Knopf { klein: true; px: 19; titel: "↺"; enabled: fenster.st.frei_rueck_an
                                                tipp: "Letzte Änderung der KI am Steckbrief zurücknehmen"; onGeklickt: charakter.freiZurueck() }
                                    }
                                    Klein { Layout.fillWidth: true
                                            text: "Alles ist erlaubt – beschreib sie, wie du willst. Die KI fragt nach, denkt mit und schreibt rechts mit. Du kannst dort jederzeit selbst ändern." }
                                    Gespraech { Layout.fillWidth: true; Layout.fillHeight: true; model: charakter.freiGespraech }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 6
                                        Feld { Layout.fillWidth: true; feld: "frei_eingabe"; onAccepted: charakter.freiSenden()
                                               placeholderText: "z. B. „Sie hat pinke Locken mit einer silbernen Strähne und summt beim Nachdenken …“" }
                                        Knopf { klein: true; titel: "➤"; onGeklickt: charakter.freiSenden() }
                                    }
                                }
                            }
                            Karte {
                                Layout.preferredWidth: 390
                                Layout.fillHeight: true
                                hebtSich: false
                                ColumnLayout {
                                    anchors { fill: parent; margins: 14 }
                                    spacing: 6
                                    Abschnitt { text: "📋 Steckbrief – frei änderbar" }
                                    RowLayout {
                                        spacing: 8
                                        Auswahl { id: freiWer; model: fenster.opt.frei_geschlecht; currentIndex: fenster.st.frei_geschlecht
                                                  onActivated: (i) => { charakter.freiGeschlecht(i)
                                                                        currentIndex = Qt.binding(() => fenster.st.frei_geschlecht) } }
                                        Feld { feld: "frei_alter"; implicitWidth: 120; placeholderText: "Alter (ab 18)"
                                               validator: IntValidator { bottom: 0; top: 999 } }
                                    }
                                    Repeater {
                                        model: fenster.opt.steckbrief
                                        delegate: ColumnLayout {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            Layout.fillHeight: true
                                            spacing: 4
                                            Klein { text: modelData.titel }
                                            Kasten { Layout.fillWidth: true; Layout.fillHeight: true; feld: "frei_" + modelData.key
                                                     platzhalter: modelData.hinweis }
                                        }
                                    }
                                    Knopf { Layout.fillWidth: true; titel: fenster.opt.varianten; akzent: true
                                            onGeklickt: charakter.vorschlaegeHolen() }
                                }
                            }
                        }
                        Knopf { klein: true; titel: "←  Zurück"; onGeklickt: charakter.zurueck() }
                    }
                }
            }

            // ---------------------------------------------------------- rechts: Steckbrief und Gespräch
            ColumnLayout {
                Layout.preferredWidth: 330
                Layout.maximumWidth: 330
                Layout.fillHeight: true
                visible: fenster.st.rechts_an
                spacing: 12
                Karte {
                    Layout.fillWidth: true
                    Layout.preferredHeight: brief.implicitHeight + 28
                    hebtSich: false
                    ColumnLayout {
                        id: brief
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
                        spacing: 8
                        Abschnitt { text: "📋 Steckbrief" }
                        T { Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.RichText; lineHeight: 1.3
                            font.pixelSize: Math.round(14 * schrift.faktor); text: fenster.st.steckbrief }
                        Knopf { klein: true; titel: fenster.st.chat_offen ? "💬  Gespräch schließen" : "💬  Mit der KI reden"
                                tipp: "Erzähl, wie du dir den Charakter vorstellst – die KI stellt die Felder ein"
                                onGeklickt: charakter.chatUmschalten() }
                    }
                }
                Karte {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: fenster.st.chat_offen
                    hebtSich: false
                    ColumnLayout {
                        anchors { fill: parent; margins: 14 }
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Abschnitt { text: "💬 Gespräch" }
                            Item { Layout.fillWidth: true }
                            Knopf { klein: true; px: 19; titel: "↺"; enabled: fenster.st.rueck_an; tipp: "Letzte Änderung der KI zurücknehmen"
                                    onGeklickt: charakter.kiZurueck() }
                        }
                        Gespraech { Layout.fillWidth: true; Layout.fillHeight: true; model: charakter.gespraech }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Feld { Layout.fillWidth: true; implicitWidth: 120; feld: "chat"; placeholderText: "Erzähl, wie du sie dir vorstellst …"
                                   onAccepted: charakter.chatSenden() }
                            Knopf { klein: true; titel: "➤"; onGeklickt: charakter.chatSenden() }
                        }
                    }
                }
                Item { Layout.fillHeight: true; visible: !fenster.st.chat_offen }
            }
        }
    }
}
