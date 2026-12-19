import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi
import Steuer

// Ein Bereich im Controllcenter (control_quick.py): Kopf mit Satz, dann die Befehle als Karten. Python liefert
// fertige Blöcke (control.bloeckeModell: abschnitt · karte · ueberschrift · raster · leer · sprung); ein Klick meldet
// nur Befehl und Zusatz zurück, ein Sprung nur die Seite.
Rectangle {
    id: seite
    width: 1150
    height: 830
    color: farbe.grund
    readonly property real f: schrift.faktor
    readonly property var kopf: control.bereich

    component Klein: TX { gr: 12.5; color: farbe.dim; wrapMode: Text.WordWrap }

    component Feld: TextField {
        id: fd
        implicitHeight: Math.round(34 * schrift.faktor)
        color: farbe.text
        placeholderTextColor: farbe.blass
        font.family: schrift.familie
        font.pixelSize: Math.round(13 * schrift.faktor)
        selectByMouse: true
        background: Rectangle {
            radius: 8
            color: farbe.grund
            border.width: fd.activeFocus ? 1.5 : 1
            border.color: fd.activeFocus ? farbe.cyan : farbe.rand
        }
    }

    // Wenige kurze Optionen nebeneinander, die aktive gefüllt; sonst eine Auswahlliste.
    component Optionen: Item {
        id: op
        property var o: ({ art: "", wahl: [] })
        property string name
        implicitWidth: o.art === "segment" ? segment.implicitWidth : liste.implicitWidth
        implicitHeight: o.art === "segment" ? segment.implicitHeight : liste.implicitHeight
        Rectangle {
            id: segment
            visible: op.o.art === "segment"
            implicitWidth: segReihe.implicitWidth + 6
            implicitHeight: segReihe.implicitHeight + 6
            radius: 10
            color: farbe.grund
            border.width: 1
            border.color: farbe.rand
            Row {
                id: segReihe
                anchors.centerIn: parent
                spacing: 2
                Repeater {
                    model: op.o.art === "segment" ? op.o.wahl : []
                    delegate: Rectangle {
                        id: sg
                        required property var modelData
                        implicitWidth: sgText.implicitWidth + Math.round(22 * schrift.faktor)
                        implicitHeight: Math.round(28 * schrift.faktor)
                        radius: 8
                        color: modelData.an ? farbe.flaeche_hoch : (sgMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                        border.width: modelData.an ? 1.5 : 0
                        border.color: farbe.lila
                        Behavior on color { ColorAnimation { duration: 150 } }
                        TX { id: sgText; anchors.centerIn: parent; text: sg.modelData.text; gr: 12.5
                             font.bold: sg.modelData.an; color: sg.modelData.an ? farbe.text : farbe.dim }
                        MouseArea { id: sgMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: if (!sg.modelData.an) control.los(op.name, sg.modelData.zusatz) }
                    }
                }
            }
        }
        ComboBox {
            id: liste
            objectName: "liste_" + op.name
            visible: op.o.art === "liste"
            model: op.o.art === "liste" ? op.o.wahl : []
            textRole: "text"
            implicitHeight: Math.round(32 * schrift.faktor)
            implicitWidth: Math.min(Math.round(340 * schrift.faktor), Math.max(Math.round(150 * schrift.faktor),
                                                                             breite.advanceWidth + 60))
            font.family: schrift.familie
            font.pixelSize: Math.round(13 * schrift.faktor)
            currentIndex: op.aktiv()
            TextMetrics {
                id: breite
                font: liste.font
                text: {
                    let l = ""
                    for (const w of op.o.wahl || []) if (w.text.length > l.length) l = w.text
                    return l
                }
            }
            onActivated: (i) => {
                const w = op.o.wahl[i]
                currentIndex = Qt.binding(() => op.aktiv())
                if (w && !w.an) control.los(op.name, w.zusatz)
            }
            background: Rectangle {
                radius: 8
                color: farbe.flaeche_hell
                border.width: 1
                border.color: liste.hovered || liste.popup.visible ? farbe.cyan : farbe.rand
            }
            contentItem: TX { leftPadding: 10; rightPadding: 28; text: liste.displayText; gr: 13
                              verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
            indicator: TX { x: liste.width - width - 10; anchors.verticalCenter: parent.verticalCenter; text: "›"; rotation: liste.popup.visible ? -90 : 90
                            gr: 13; color: farbe.dim }
            delegate: ItemDelegate {
                id: ld
                required property var modelData
                required property int index
                width: liste.width
                highlighted: liste.highlightedIndex === index
                contentItem: TX { text: (ld.modelData.an ? "✓  " : "") + ld.modelData.text; gr: 13
                                  color: ld.modelData.an ? farbe.cyan : farbe.text }
                background: Rectangle { color: ld.highlighted ? farbe.flaeche_hoch : farbe.flaeche }
            }
            popup.background: Rectangle { color: farbe.flaeche; border.width: 1; border.color: farbe.rand; radius: 8 }
        }
        function aktiv() {
            const w = o.wahl || []
            for (let i = 0; i < w.length; i++) if (w[i].an) return i
            return -1
        }
    }

    component SchalterZeile: RowLayout {
        id: sz
        property var s: ({})
        property string name
        spacing: 10
        TX { Layout.fillWidth: true; text: sz.s.text || ""; gr: 13.5; wrapMode: Text.WordWrap }
        TX { text: sz.s.an ? "An" : "Aus"; gr: 12.5; color: sz.s.an ? farbe.text : farbe.blass }
        Kipp { an: !!sz.s.an; tipp: sz.s.text || ""; onUmschalten: control.los(sz.name, sz.s.zusatz) }
    }

    component KarteTeil: Rectangle {
        id: ka
        property var k: ({})
        readonly property bool offen: !!k.offen
        implicitHeight: spalte.implicitHeight + Math.round(20 * schrift.faktor)
        radius: 12
        color: kaMaus.containsMouse && !offen ? farbe.flaeche_hell : farbe.flaeche
        border.width: k.leuchten ? 1.5 : 1
        border.color: k.leuchten ? farbe.lila : (offen ? Qt.alpha(farbe.lila, 0.45) : farbe.rand)
        Behavior on color { ColorAnimation { duration: 140 } }
        Behavior on border.color { ColorAnimation { duration: 400 } }
        Rectangle {                                    // Schein, wenn die Karte gesucht wurde
            anchors.fill: parent
            anchors.margins: -5
            radius: parent.radius + 5
            color: "transparent"
            border.width: 4
            border.color: Qt.alpha(farbe.lila, 0.25)
            opacity: ka.k.leuchten ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 500 } }
        }
        MouseArea {                                    // Klick auf den Kopf klappt auf
            id: kaMaus
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: kopfZeile.height + Math.round(14 * schrift.faktor)
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: control.umklappen(ka.k.name)
        }
        ColumnLayout {
            id: spalte
            anchors { left: parent.left; right: parent.right; top: parent.top
                      leftMargin: 16; rightMargin: 14; topMargin: Math.round(10 * schrift.faktor) }
            spacing: 8
            RowLayout {
                id: kopfZeile
                Layout.fillWidth: true
                spacing: 14
                TX { Layout.preferredWidth: Math.round(30 * schrift.faktor); Layout.alignment: Qt.AlignTop
                     text: ka.k.zeichen || ""; gr: 18; horizontalAlignment: Text.AlignHCenter }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Flow {
                        Layout.fillWidth: true
                        spacing: 8
                        TX { text: ka.k.titel || ""; gr: 14; font.bold: true }
                        Rectangle {
                            width: chip.implicitWidth + 12
                            height: chip.implicitHeight + 2
                            radius: 6
                            color: farbe.grund
                            border.width: 1
                            border.color: farbe.rand
                            TX { id: chip; anchors.centerIn: parent; text: ka.k.name || ""; gr: 11; color: farbe.blass
                                 font.family: "Cascadia Mono" }
                        }
                        TX { visible: !!ka.k.gesperrt; text: "🔒 nur du"; gr: 11; color: farbe.warn }
                        TX { visible: !!ka.k.favorit; text: "⭐"; gr: 12 }
                    }
                    Klein { Layout.fillWidth: true; visible: text !== ""; text: ka.k.text || "" }
                }
                TX { visible: ka.k.kopf === "terminal"; text: "⌨ nur im Terminal"; gr: 12; color: farbe.blass }
                TX { visible: ka.k.kopf === "schalter"; text: ka.k.kopf_schalter && ka.k.kopf_schalter.an ? "An" : "Aus"
                     gr: 12.5; color: ka.k.kopf_schalter && ka.k.kopf_schalter.an ? farbe.text : farbe.blass }
                Kipp { visible: ka.k.kopf === "schalter"; an: !!(ka.k.kopf_schalter && ka.k.kopf_schalter.an)
                       tipp: ka.k.kopf_schalter ? ka.k.kopf_schalter.text || "" : ""
                       onUmschalten: control.los(ka.k.name, ka.k.kopf_schalter.zusatz) }
                Optionen { visible: ka.k.kopf === "optionen"; o: ka.k.kopf === "optionen" ? ka.k.optionen : ({ art: "", wahl: [] })
                           name: ka.k.name || "" }
                Knopf { visible: ka.k.kopf === "knopf"; titel: "▶  Ausführen"; onGeklickt: control.los(ka.k.name, "") }
                TX { text: "›"; gr: 19; color: farbe.dim; rotation: ka.offen ? -90 : 90
                     Behavior on rotation { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } } }
            }

            ColumnLayout {                             // Einzelheiten
                id: koerper
                visible: ka.offen
                Layout.fillWidth: true
                Layout.leftMargin: Math.round(44 * schrift.faktor)
                Layout.bottomMargin: 4
                spacing: 8
                opacity: ka.offen ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 220 } }

                Repeater {
                    model: ka.offen ? ka.k.schalter : []
                    delegate: SchalterZeile { required property var modelData; Layout.fillWidth: true
                                              s: modelData; name: ka.k.name }
                }
                RowLayout {
                    visible: ka.k.kopf !== "optionen" && ka.k.optionen && ka.k.optionen.wahl.length > 0
                    Layout.fillWidth: true
                    TX { Layout.fillWidth: true; text: "Auswahl"; gr: 13.5 }
                    Optionen { o: ka.offen && ka.k.kopf !== "optionen" ? ka.k.optionen : ({ art: "", wahl: [] })
                               name: ka.k.name || "" }
                }
                Flow {
                    Layout.fillWidth: true
                    visible: (ka.k.aktionen || []).length + (ka.k.links || []).length > 0
                    spacing: 6
                    Repeater {
                        model: ka.offen ? ka.k.aktionen : []
                        delegate: Knopf { required property var modelData; titel: modelData.text; tipp: modelData.tipp
                                          onGeklickt: control.los(ka.k.name, modelData.zusatz) }
                    }
                    Repeater {
                        model: ka.offen ? ka.k.links : []
                        delegate: Knopf { required property var modelData; titel: modelData.text
                                          tipp: "Zu " + modelData.ziel; onGeklickt: control.link(ka.k.name, modelData.ziel) }
                    }
                }
                Repeater {
                    model: ka.offen ? ka.k.eingaben : []
                    delegate: RowLayout {
                        id: ez
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 8
                        TX { text: ez.modelData.text; gr: 13.5 }
                        Feld { id: ef; Layout.fillWidth: true; placeholderText: ez.modelData.frage
                               onAccepted: control.eingabe(ka.k.name, ez.modelData.nr, text) }
                        Knopf { titel: "▶"; onGeklickt: control.eingabe(ka.k.name, ez.modelData.nr, ef.text) }
                    }
                }
                RowLayout {
                    visible: (ka.k.selbst || "") !== ""
                    Layout.fillWidth: true
                    spacing: 8
                    Feld { id: selbst; objectName: "selbst_" + (ka.k.name || ""); Layout.fillWidth: true
                           placeholderText: ka.k.selbst || ""; onAccepted: control.los(ka.k.name, text.trim()) }
                    Knopf { titel: "▶  Ausführen"; onGeklickt: control.los(ka.k.name, selbst.text.trim()) }
                }
                TextEdit {
                    visible: text !== ""
                    Layout.fillWidth: true
                    text: ka.offen ? ka.k.lang || "" : ""
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    color: farbe.dim
                    selectionColor: farbe.lila
                    font.family: schrift.familie
                    font.pixelSize: Math.round(12.5 * schrift.faktor)
                }
                Row {
                    spacing: 6
                    Knopf { titel: ka.k.favorit ? "★  Favorit entfernen" : "⭐  Als Favorit ins Terminal"
                            onGeklickt: control.favorit(ka.k.name) }
                    Knopf { titel: "💬  Frag die KI dazu"; onGeklickt: control.karteFragen(ka.k.name) }
                }
                Rectangle {                            // Ergebnis: Ausgabe des Befehls, Strich in der Farbe des Ausgangs
                    visible: (ka.k.ergebnis || "") !== ""
                    Layout.fillWidth: true
                    implicitHeight: ergebnis.implicitHeight + 16
                    radius: 8
                    color: farbe.grund
                    border.width: 1
                    border.color: farbe.rand
                    Rectangle { width: 3; radius: 1.5; anchors { left: parent.left; top: parent.top; bottom: parent.bottom
                                                                  topMargin: 4; bottomMargin: 4 }
                                color: farbe[ka.k.ergebnis_farbe || "rand"] || farbe.rand }
                    TextEdit {
                        id: ergebnis
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                                  leftMargin: 13; rightMargin: 10 }
                        text: ka.k.ergebnis || ""
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        color: farbe.text
                        selectionColor: farbe.lila
                        font.family: "Cascadia Mono"
                        font.pixelSize: Math.round(12.5 * schrift.faktor)
                    }
                }
            }
        }
    }

    ListView {
        id: liste
        objectName: "bereich"
        anchors.fill: parent
        anchors.leftMargin: Math.round(40 * seite.f)
        anchors.rightMargin: Math.round(96 * seite.f)
        clip: true
        spacing: 10
        boundsBehavior: Flickable.StopAtBounds
        model: control.bloeckeModell
        reuseItems: false
        cacheBuffer: 2000
        ScrollBar.vertical: ScrollBar {
            parent: seite
            anchors { top: parent.top; bottom: parent.bottom; right: parent.right; rightMargin: 4 }
            policy: ScrollBar.AsNeeded
            contentItem: Rectangle { implicitWidth: 7; radius: 3.5; color: farbe.rand; opacity: liste.contentHeight > liste.height ? 1 : 0 }
        }
        footer: Item { width: 1; height: 110 }
        header: Column {
            width: liste.width
            spacing: 4
            bottomPadding: 14
            topPadding: Math.round(18 * seite.f)
            TX { text: seite.kopf.pfad || ""; gr: 11.5; color: farbe.blass }
            TX { width: parent.width; text: seite.kopf.titel || ""; gr: 26; font.bold: true; wrapMode: Text.WordWrap }
            Klein { width: parent.width; visible: text !== ""; text: seite.kopf.satz || ""; gr: 13.5 }
            Item { width: 1; height: 6 }
            Knopf { titel: "💬  " + (seite.kopf.frag || "Frag die KI dazu"); onGeklickt: control.bereichFragen() }
        }
        Connections {
            target: control
            function onKarteZeigen(i) { Qt.callLater(() => liste.positionViewAtIndex(i, ListView.Contain)) }
            function onBereichGeaendert() { liste.positionViewAtBeginning() }
        }

        delegate: Item {
            id: blk
            required property string schluessel
            required property string art
            required property string titel
            required property string satz
            required property var karte
            required property var karten
            required property int index
            width: ListView.view.width
            height: inhalt.height
            opacity: 0
            Component.onCompleted: einflug.start()
            ParallelAnimation {
                id: einflug
                NumberAnimation { target: blk; property: "opacity"; to: 1; duration: 260 }
                NumberAnimation { target: inhalt; property: "y"; from: 8; to: 0; duration: 260; easing.type: Easing.OutCubic }
            }
            Loader {
                id: inhalt
                width: parent.width
                sourceComponent: blk.art === "karte" ? einzeln : blk.art === "raster" ? paar
                               : blk.art === "leer" ? leer : blk.art === "sprung" ? sprung : ueberschrift
            }
            Component { id: einzeln; KarteTeil { width: blk.width; k: blk.karte } }
            Component {
                id: paar
                Row {
                    spacing: 10
                    Repeater {
                        model: blk.karten
                        delegate: KarteTeil { required property var modelData; width: (blk.width - 10) / 2; k: modelData }
                    }
                }
            }
            Component { id: leer; Klein { width: blk.width; text: blk.titel; topPadding: 6; gr: 13.5 } }
            Component {
                id: sprung
                Rectangle {                            // Treffer auf einer Einstellungsseite: Klick öffnet sie
                    width: blk.width
                    implicitHeight: Math.round(44 * seite.f)
                    radius: 12
                    color: sprungMaus.containsMouse ? farbe.flaeche_hoch : farbe.flaeche
                    border.width: 1
                    border.color: sprungMaus.containsMouse ? farbe.lila : farbe.rand
                    TX {
                        anchors { left: parent.left; leftMargin: 16; right: pfeil.left; rightMargin: 8
                                  verticalCenter: parent.verticalCenter }
                        text: blk.titel
                        gr: 13.5
                        font.bold: true
                        elide: Text.ElideRight
                    }
                    TX { id: pfeil; anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                         text: "›"; gr: 18; color: farbe.blass }
                    MouseArea {
                        id: sprungMaus
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: control.springen(blk.satz)
                    }
                }
            }
            Component {
                id: ueberschrift
                Column {
                    width: blk.width
                    topPadding: 10
                    spacing: 2
                    TX { width: parent.width; text: blk.titel; gr: 15.5; font.bold: true; wrapMode: Text.WordWrap }
                    Klein { width: parent.width; visible: blk.satz !== ""; text: blk.satz; gr: 12 }
                }
            }
        }
    }
}
