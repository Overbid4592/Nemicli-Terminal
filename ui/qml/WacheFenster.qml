import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Effects
import Nemi

// Wache-Fenster (wache_quick.py). Daten und Klicks laufen über `wache` (Bruecke); Farben kommen als Namen.
Item {
    id: fenster
    width: 1400
    height: 880

    readonly property var lage: wache.lage
    readonly property var sb: wache.steckbrief
    readonly property var vp: wache.vorpruefer
    readonly property var zs: wache.zustand
    readonly property bool hatSteckbrief: sb && sb.id !== undefined && sb.id !== ""
    property int reiter: 0

    // Farbe zum Namen; „orange“ liegt zwischen warn und fehler.
    function f(name) {
        if (name === "orange")
            return Qt.tint(farbe.warn, Qt.alpha(farbe.fehler, 0.5))
        return farbe[name] !== undefined ? farbe[name] : farbe.dim
    }
    function hauch(name, a) {
        const c = Qt.color(f(name))
        return Qt.rgba(c.r, c.g, c.b, a)
    }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    // ------------------------------------------------------------------ Bausteine dieses Fensters

    component Avatar: Rectangle {
        id: av
        property string zeichen: "?"
        property string farbname: "lila"
        width: 40; height: 40; radius: width / 2
        color: fenster.hauch(farbname, 0.22)
        border.color: fenster.hauch(farbname, 0.6)
        T { anchors.centerIn: parent; text: av.zeichen; color: fenster.f(av.farbname); font.bold: true; font.pixelSize: av.width * 0.42 }
    }

    // Wählbarer Text: markieren und Strg+C wie gewohnt, Rechtsklick kopiert.
    component WertText: TextEdit {
        id: wt
        property string farbname: "text"
        readOnly: true
        selectByMouse: true
        wrapMode: TextEdit.Wrap
        color: fenster.f(farbname)
        selectionColor: fenster.hauch("cyan", 0.45)
        selectedTextColor: farbe.text
        font.family: schrift.familie
        font.pixelSize: schrift.px
        TapHandler {
            acceptedButtons: Qt.RightButton
            onTapped: kopierMenue.popup()
        }
        Menu {
            id: kopierMenue
            MenuItem { text: "Kopieren"; enabled: wt.selectedText.length > 0; onTriggered: wache.kopieren(wt.selectedText) }
            MenuItem { text: "Alles kopieren"; onTriggered: wache.kopieren(wt.text) }
        }
    }

    component RandKnopf: Rectangle {
        id: rk
        property string text
        property string farbname: "dim"
        property bool voll: false
        signal geklickt()
        implicitWidth: rkText.implicitWidth + 28
        implicitHeight: 40
        radius: 12
        opacity: enabled ? 1 : 0.4
        activeFocusOnTab: true
        color: voll ? fenster.hauch(farbname, rkMaus.containsMouse ? 0.55 : 0.4)
                    : (rkMaus.containsMouse ? fenster.hauch(farbname, 0.2) : farbe.flaeche)
        border.color: fenster.hauch(farbname, rkMaus.containsMouse || activeFocus ? 1 : 0.6)
        border.width: activeFocus ? 2 : 1.5
        scale: rkMaus.pressed ? 0.95 : 1
        Behavior on color { ColorAnimation { duration: 160 } }
        Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutBack } }
        T { id: rkText; anchors.centerIn: parent; text: rk.text }
        MouseArea { id: rkMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: rk.geklickt() }
        Keys.onReturnPressed: geklickt()
        Keys.onSpacePressed: geklickt()
    }

    component Feld: TextField {
        id: feld
        implicitHeight: 44
        color: farbe.text
        placeholderTextColor: farbe.blass
        font.family: schrift.familie
        font.pixelSize: schrift.px
        leftPadding: 16
        selectByMouse: true
        background: Rectangle {
            radius: rund.mittel
            color: farbe.flaeche
            border.width: feld.activeFocus ? 2 : 1
            border.color: feld.activeFocus ? farbe.cyan : farbe.rand
            Behavior on border.color { ColorAnimation { duration: 180 } }
        }
    }

    // Klickbare Zeile (Verlauf, Ähnliche Alarme)
    component AlarmZeile: Rectangle {
        id: az
        property var zeile: ({})
        width: parent ? parent.width : 300
        height: 34; radius: 8
        color: azMaus.containsMouse ? farbe.flaeche_hell : "transparent"
        Behavior on color { ColorAnimation { duration: 140 } }
        T { x: 10; anchors.verticalCenter: parent.verticalCenter; text: az.zeile.symbol || ""; font.pixelSize: 13 }
        T { x: 36; anchors.verticalCenter: parent.verticalCenter; text: az.zeile.zeit || ""; color: farbe.dim; font.pixelSize: 13 }
        T { x: 150; width: parent.width - 150 - azStand.width - 20; anchors.verticalCenter: parent.verticalCenter
            text: az.zeile.titel || ""; font.pixelSize: 13; elide: Text.ElideRight }
        T { id: azStand; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
            text: az.zeile.stand || ""; color: farbe.blass; font.pixelSize: 12 }
        MouseArea { id: azMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
            onClicked: wache.auswaehlen(az.zeile.id) }
    }

    // ------------------------------------------------------------------ Leiste

    Leiste {
        id: leiste
        objectName: "leiste"
        anchors { top: parent.top; bottom: statuszeile.top; left: parent.left }
        eintraege: [{ zeichen: "🛡️", titel: "Alarme" }, { zeichen: "🕓", titel: "Verlauf – alle Alarme" },
                    { zeichen: "🧠", titel: "Vorprüfer einrichten und lernen" },
                    { zeichen: "♻️", titel: "Wache zurücksetzen und neu anlernen" }]
        aktuell: fenster.zs.leiste
        onGewechselt: (i) => wache.leisteWahl(i)
        Rectangle { anchors { right: parent.right; top: parent.top; bottom: parent.bottom } width: 1; color: farbe.rand }
        Rectangle {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 18 }
            width: 50; height: 50; radius: 15
            color: neuMaus.containsMouse ? farbe.flaeche : "transparent"
            Text { id: neuZeichen; anchors.centerIn: parent; text: "⟳"; font.pixelSize: 22; color: farbe.dim
                   rotation: neuDreh.running ? neuZeichen.winkel : 0
                   property real winkel: 0
                   NumberAnimation on winkel { id: neuDreh; running: false; from: 0; to: 360; duration: 600; easing.type: Easing.OutCubic } }
            ToolTip.visible: neuMaus.containsMouse; ToolTip.delay: 350; ToolTip.text: "Alarme neu laden"
            MouseArea { id: neuMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: { neuDreh.restart(); wache.neuLaden() } }
        }
    }

    Item {
        id: inhalt
        anchors { left: leiste.right; right: parent.right; top: parent.top; bottom: statuszeile.top }

        // ============================================================== Seite: Alarme
        Seite {
            nummer: 0
            aktuell: fenster.zs.seite

            Item {
                id: links
                width: 560
                anchors { top: parent.top; bottom: parent.bottom; left: parent.left; margins: 20 }

                Karte {
                    id: lageKarte
                    width: parent.width
                    height: lageSpalte.implicitHeight + 40
                    hebtSich: false

                    Item {
                        id: schild
                        width: 110; height: 120
                        anchors { left: parent.left; leftMargin: 18; top: parent.top; topMargin: 22 }
                        Rectangle { id: schildGlut; anchors.centerIn: parent; width: 84; height: 84; radius: 42
                                    color: fenster.f(fenster.lage.schild_farbe); visible: false }
                        MultiEffect {
                            source: schildGlut; anchors.fill: schildGlut
                            blurEnabled: true; blur: 1.0; blurMax: 48
                            SequentialAnimation on opacity {
                                loops: Animation.Infinite
                                NumberAnimation { from: 0.2; to: 0.6; duration: 1900; easing.type: Easing.InOutSine }
                                NumberAnimation { from: 0.6; to: 0.2; duration: 1900; easing.type: Easing.InOutSine }
                            }
                        }
                        Canvas {
                            id: schildForm
                            anchors.centerIn: parent
                            width: 84; height: 96
                            property color fuellung: fenster.f(fenster.lage.schild_farbe)
                            onFuellungChanged: requestPaint()
                            onPaint: {
                                const c = getContext("2d"), w = width, h = height
                                c.reset()
                                c.beginPath()
                                c.moveTo(w / 2, 4); c.lineTo(w - 6, 18)
                                c.bezierCurveTo(w - 6, 60, w / 2 + 12, 84, w / 2, h - 4)
                                c.bezierCurveTo(w / 2 - 12, 84, 6, 60, 6, 18)
                                c.closePath()
                                const g = c.createLinearGradient(0, 0, 0, h)
                                g.addColorStop(0, Qt.lighter(fuellung, 1.15))
                                g.addColorStop(1, Qt.darker(fuellung, 2.6))
                                c.fillStyle = g; c.fill()
                                c.lineWidth = 2; c.strokeStyle = Qt.lighter(fuellung, 1.3); c.stroke()
                            }
                        }
                        T {
                            anchors { horizontalCenter: schildForm.horizontalCenter; verticalCenter: schildForm.verticalCenter; verticalCenterOffset: -4 }
                            text: fenster.lage.schild_zeichen; color: farbe.grund; font.bold: true
                            font.pixelSize: text.length < 3 ? 34 : 24
                        }
                    }
                    Column {
                        id: lageSpalte
                        anchors { left: schild.right; leftMargin: 14; right: parent.right; rightMargin: 18; top: parent.top; topMargin: 20 }
                        spacing: 4
                        T { width: parent.width; text: fenster.lage.titel; font.pixelSize: 24; font.bold: true; wrapMode: Text.WordWrap }
                        T { width: parent.width; text: fenster.lage.text; color: farbe.dim; font.pixelSize: 13; wrapMode: Text.WordWrap }
                        Item { width: 1; height: 10 }
                        Item {
                            id: verlauf
                            width: parent.width; height: 66
                            readonly property var tage: fenster.lage.verlauf || []
                            readonly property int hoechst: Math.max(1, ...tage.map(t => t.alle), 1)
                            Row {
                                anchors { left: parent.left; right: parent.right; top: parent.top }
                                height: 50
                                spacing: 0
                                Repeater {
                                    model: verlauf.tage
                                    delegate: Item {
                                        id: tag
                                        required property var modelData
                                        required property int index
                                        width: verlauf.width / Math.max(1, verlauf.tage.length); height: 50
                                        Rectangle {
                                            id: balken
                                            x: 3; width: Math.max(2, parent.width - 6); radius: 3
                                            property real ziel: Math.max(3, tag.modelData.alle / verlauf.hoechst * 50)
                                            height: ziel
                                            y: 50 - height
                                            color: fenster.hauch("cyan", tag.modelData.alle ? 0.65 : 0.22)
                                            Behavior on height { NumberAnimation { duration: 500; easing.type: Easing.OutBack } }
                                            Rectangle {
                                                width: parent.width; radius: 3
                                                visible: tag.modelData.offen > 0
                                                height: Math.min(parent.height, Math.max(4, parent.height * tag.modelData.offen / Math.max(1, tag.modelData.alle)))
                                                color: fenster.f("orange")
                                            }
                                        }
                                        HoverHandler { id: tagMaus }
                                        ToolTip.visible: tagMaus.hovered
                                        ToolTip.text: tag.modelData.tag + ": " + tag.modelData.alle + " Alarm(e), davon " + tag.modelData.offen + " wartend"
                                    }
                                }
                            }
                            T { anchors.bottom: parent.bottom; visible: verlauf.tage.length > 0
                                text: "vor " + verlauf.tage.length + " Tagen"; color: farbe.blass; font.pixelSize: 11 }
                            T { anchors { bottom: parent.bottom; right: parent.right } visible: verlauf.tage.length > 0
                                text: "heute"; color: farbe.blass; font.pixelSize: 11 }
                        }
                        Rectangle {
                            visible: fenster.lage.vp_hinweis !== ""
                            width: parent.width; height: visible ? hinweisZeile.implicitHeight + 14 : 0
                            radius: 10
                            color: fenster.hauch("lila", 0.14)
                            border.color: fenster.hauch("lila", 0.55)
                            RowLayout {
                                id: hinweisZeile
                                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 10; rightMargin: 10 }
                                T { Layout.fillWidth: true; text: fenster.lage.vp_hinweis; font.pixelSize: 12; wrapMode: Text.WordWrap }
                                T { text: "Einrichten ›"; color: farbe.lila; font.bold: true; font.pixelSize: 12 }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: wache.leisteWahl(2) }
                        }
                    }
                }

                Flow {
                    id: chips
                    anchors { top: lageKarte.bottom; topMargin: 16; left: parent.left; right: parent.right }
                    spacing: 6
                    Repeater {
                        model: fenster.lage.chips
                        delegate: Rectangle {
                            id: chip
                            required property var modelData
                            readonly property bool an: fenster.zs.filter === modelData.schluessel
                            implicitWidth: chipText.implicitWidth + 24
                            implicitHeight: 34
                            radius: 17
                            color: an ? fenster.hauch(modelData.farbe, 0.22) : (chipMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                            border.color: fenster.hauch(modelData.farbe, an ? 0.95 : 0.45)
                            Behavior on color { ColorAnimation { duration: 180 } }
                            T { id: chipText; anchors.centerIn: parent; text: chip.modelData.text
                                color: chip.an ? farbe.text : farbe.dim; font.bold: chip.an }
                            MouseArea { id: chipMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: wache.filterSetzen(chip.modelData.schluessel) }
                        }
                    }
                }

                Feld {
                    id: suche
                    anchors { top: chips.bottom; topMargin: 14; left: parent.left; right: parent.right }
                    placeholderText: "🔍  Programm, Pfad oder Regel …"
                    onAccepted: wache.suchen(text)
                }

                T {
                    id: listenTitel
                    anchors { top: suche.bottom; topMargin: 18; left: parent.left }
                    text: fenster.zs.liste_titel; color: farbe.blass; font.pixelSize: 12; font.bold: true; font.letterSpacing: 1
                }
                T {
                    anchors { top: listenTitel.bottom; topMargin: 14; left: parent.left }
                    visible: fenster.zs.liste_leer !== ""
                    text: fenster.zs.liste_leer; color: farbe.dim
                }

                ListView {
                    id: gruppenListe
                    anchors { top: listenTitel.bottom; topMargin: 10; left: parent.left; right: parent.right; bottom: parent.bottom }
                    clip: true
                    spacing: 10
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    model: wache.gruppenModell
                    delegate: Karte {
                        id: gruppe
                        required property string name
                        required property string schluessel
                        required property bool offen
                        required property bool aktiv
                        required property string unter
                        required property string anzahl
                        required property string stufe
                        required property string avatar
                        required property string zeichen
                        required property string tipp
                        required property var zeilen
                        required property int mehr
                        required property int index
                        width: ListView.view.width - 6
                        height: kopf.height + (offen ? gruppenZeilen.implicitHeight + 12 : 0)
                        clip: true
                        hebtSich: false
                        color: aktiv ? farbe.flaeche_hell : farbe.flaeche
                        border.color: aktiv ? farbe.cyan : (schwebt ? Qt.lighter(farbe.rand, 1.6) : farbe.rand)
                        border.width: aktiv ? 2 : 1
                        Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }

                        // Hereingleiten beim Entstehen (versetzt je Zeile); verschiebt nichts im Layout
                        opacity: 0
                        transform: Translate { id: rein; x: 40 }
                        Component.onCompleted: einflug.start()
                        ParallelAnimation {
                            id: einflug
                            SequentialAnimation { PauseAnimation { duration: Math.min(gruppe.index, 8) * 70 }
                                NumberAnimation { target: gruppe; property: "opacity"; to: 1; duration: 300 } }
                            SequentialAnimation { PauseAnimation { duration: Math.min(gruppe.index, 8) * 70 }
                                NumberAnimation { target: rein; property: "x"; to: 0; duration: 420; easing.type: Easing.OutCubic } }
                        }

                        Item {
                            id: kopf
                            width: parent.width; height: 74
                            T { x: 16; anchors.verticalCenter: parent.verticalCenter; text: gruppe.offen ? "▾" : "▸"; color: farbe.blass }
                            Avatar { x: 38; anchors.verticalCenter: parent.verticalCenter; zeichen: gruppe.zeichen; farbname: gruppe.avatar }
                            Column {
                                x: 92; anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 170
                                spacing: 3
                                T { text: gruppe.name; font.bold: true; font.pixelSize: 17; elide: Text.ElideRight; width: parent.width }
                                T { text: gruppe.unter; color: farbe.dim; font.pixelSize: 13; elide: Text.ElideRight; width: parent.width }
                            }
                            Rectangle {
                                anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                                width: Math.max(42, zahlText.implicitWidth + 18); height: 42; radius: 12
                                color: fenster.hauch(gruppe.stufe, 0.3)
                                border.color: fenster.hauch(gruppe.stufe, 0.6)
                                T { id: zahlText; anchors.centerIn: parent; text: gruppe.anzahl; font.bold: true }
                                HoverHandler { id: zahlMaus }
                                ToolTip.visible: zahlMaus.hovered; ToolTip.text: gruppe.tipp
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; z: -1
                                onClicked: wache.gruppeKlick(gruppe.schluessel) }
                        }
                        Column {
                            id: gruppenZeilen
                            anchors { top: kopf.bottom; left: parent.left; right: parent.right; leftMargin: 14; rightMargin: 14 }
                            spacing: 4
                            Repeater {
                                model: gruppe.offen ? gruppe.zeilen : []
                                delegate: Rectangle {
                                    id: gz
                                    required property var modelData
                                    width: gruppenZeilen.width; height: 34; radius: 8
                                    color: modelData.aktiv ? fenster.hauch("cyan", 0.18) : (gzMaus.containsMouse ? farbe.flaeche_hoch : farbe.flaeche_hell)
                                    Behavior on color { ColorAnimation { duration: 140 } }
                                    Rectangle { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: fenster.f(gz.modelData.farbe) }
                                    T { x: 30; width: parent.width - 30 - gzRegel.width - 24; anchors.verticalCenter: parent.verticalCenter
                                        text: gz.modelData.zeit + "   " + gz.modelData.titel; font.pixelSize: 13; elide: Text.ElideRight }
                                    T { id: gzRegel; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                                        text: gz.modelData.regel; color: farbe.blass; font.pixelSize: 12 }
                                    ToolTip.visible: gzMaus.containsMouse; ToolTip.delay: 500; ToolTip.text: gz.modelData.tipp
                                    MouseArea { id: gzMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: wache.waehlen(gz.modelData.id) }
                                }
                            }
                            T { visible: gruppe.mehr > 0; leftPadding: 30; text: "… und " + gruppe.mehr + " weitere – Suche eingrenzen"; color: farbe.blass; font.pixelSize: 12 }
                        }
                    }
                }
            }

            // ======================= rechts: Steckbrief
            Flickable {
                id: rechts
                anchors { left: links.right; leftMargin: 24; right: parent.right; rightMargin: 24; top: parent.top; topMargin: 20; bottom: parent.bottom }
                contentHeight: steckbrief.implicitHeight + 130          // unten Platz für die Kugel
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                acceptedButtons: Qt.NoButton                              // Maus markiert Text; Rad und Leiste rollen
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                T {
                    visible: !fenster.hatSteckbrief
                    width: rechts.width
                    text: fenster.zs.leer; color: farbe.dim; font.pixelSize: 16; wrapMode: Text.WordWrap
                }

                Column {
                    id: steckbrief
                    visible: fenster.hatSteckbrief
                    width: rechts.width
                    spacing: 14
                    opacity: 0
                    readonly property string alarmId: fenster.hatSteckbrief ? fenster.sb.id : ""
                    onAlarmIdChanged: { if (alarmId !== "") { opacity = 0; reinblenden.restart() } }
                    NumberAnimation { id: reinblenden; target: steckbrief; property: "opacity"; from: 0; to: 1; duration: 260 }

                    WertText { width: parent.width; text: fenster.sb.pfad_zeile || ""; farbname: "blass"; font.pixelSize: 13 }

                    Item {
                        width: parent.width; height: Math.max(72, kopfSpalte.implicitHeight)
                        Avatar { id: grossAvatar; width: 64; height: 64; zeichen: fenster.sb.zeichen || "?"; farbname: fenster.sb.avatar || "lila" }
                        Column {
                            id: kopfSpalte
                            anchors { left: grossAvatar.right; leftMargin: 16; right: pille.left; rightMargin: 16 }
                            spacing: 3
                            WertText { width: parent.width; text: fenster.sb.name || ""; font.pixelSize: 28; font.bold: true }
                            WertText { width: parent.width; text: fenster.sb.pfad || ""; farbname: "dim" }
                            T { text: fenster.sb.stand || ""; color: farbe.blass; font.pixelSize: 12 }
                        }
                        Rectangle {
                            id: pille
                            anchors { right: parent.right; top: parent.top }
                            width: pilleText.implicitWidth + 32; height: 40; radius: 20
                            color: fenster.hauch(fenster.sb.pille_farbe || "dim", 0.2)
                            border.color: fenster.hauch(fenster.sb.pille_farbe || "dim", 0.7)
                            T { id: pilleText; anchors.centerIn: parent; text: fenster.sb.pille || ""; font.bold: true }
                        }
                    }

                    Karte {
                        visible: (fenster.sb.satz || "") !== ""
                        width: parent.width
                        height: satzSpalte.implicitHeight + 30
                        hebtSich: false
                        border.color: farbe.cyan
                        color: fenster.hauch("cyan", 0.06)
                        Column {
                            id: satzSpalte
                            x: 18; y: 15; width: parent.width - 36
                            spacing: 6
                            T { text: "IN EINEM SATZ"; color: farbe.cyan; font.bold: true; font.pixelSize: 12; font.letterSpacing: 1 }
                            WertText { width: parent.width; text: fenster.sb.satz || ""; font.pixelSize: 17 }
                        }
                    }

                    RowLayout {
                        visible: (fenster.sb.kacheln || []).length > 0
                        width: parent.width
                        spacing: 10
                        Repeater {
                            model: fenster.sb.kacheln || []
                            delegate: Karte {
                                id: kachel
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                height: 66
                                color: farbe.flaeche_hell
                                radius: rund.mittel
                                Column {
                                    x: 14; width: parent.width - 28; anchors.verticalCenter: parent.verticalCenter
                                    spacing: 3
                                    T { text: kachel.modelData.titel; color: farbe.blass; font.pixelSize: 12 }
                                    T { width: parent.width; text: kachel.modelData.wert; font.bold: true; color: fenster.f(kachel.modelData.farbe); elide: Text.ElideRight }
                                }
                                HoverHandler { id: kachelMaus }
                                ToolTip.visible: kachelMaus.hovered; ToolTip.delay: 400; ToolTip.text: kachel.modelData.wert
                            }
                        }
                    }

                    Column {
                        visible: !!fenster.sb.aufgabe
                        width: parent.width
                        spacing: 8
                        T { width: parent.width; wrapMode: Text.WordWrap; text: fenster.sb.aufgabe ? fenster.sb.aufgabe.text : ""
                            color: fenster.f(fenster.sb.aufgabe ? fenster.sb.aufgabe.farbe : "dim") }
                        Row {
                            spacing: 8
                            Repeater {
                                model: fenster.sb.aufgabe ? fenster.sb.aufgabe.knoepfe : []
                                delegate: RandKnopf {
                                    required property var modelData
                                    text: modelData.text; farbname: "warn"
                                    onGeklickt: wache.aufgabe(modelData.art)
                                }
                            }
                        }
                    }

                    Karte {
                        visible: !!fenster.sb.vorschlag
                        width: parent.width
                        height: vorschlagSpalte.implicitHeight + 30
                        hebtSich: false
                        border.color: farbe.lila
                        color: fenster.hauch("lila", 0.07)
                        Column {
                            id: vorschlagSpalte
                            readonly property var vs: fenster.sb.vorschlag || ({})
                            x: 18; y: 15; width: parent.width - 36
                            spacing: 8
                            Item {
                                width: parent.width; height: 24
                                T { text: vorschlagSpalte.vs.titel || ""; font.bold: true; font.pixelSize: 16 }
                                T { anchors.right: parent.right; visible: (vorschlagSpalte.vs.sicherheit || "") !== ""
                                    text: "sicher: " + (vorschlagSpalte.vs.sicherheit || ""); color: farbe.blass; font.pixelSize: 12 }
                            }
                            WertText { width: parent.width; visible: text !== ""; text: vorschlagSpalte.vs.grund || ""; farbname: "dim" }
                            WertText { width: parent.width; visible: text !== ""; text: vorschlagSpalte.vs.bezeichnung || ""; farbname: "blass"; font.pixelSize: 13 }
                            Row {
                                spacing: 10
                                RandKnopf { text: vorschlagSpalte.vs.ja || ""; farbname: vorschlagSpalte.vs.ja_farbe || "cyan"; voll: true
                                            onGeklickt: wache.vorschlagUebernehmen() }
                                RandKnopf { text: "✕  Nein"; farbname: "blass"; onGeklickt: wache.vorschlagWeg() }
                            }
                        }
                    }

                    Flow {
                        width: parent.width
                        spacing: 8
                        T { text: "Dein Urteil:"; color: farbe.dim; height: 40; verticalAlignment: Text.AlignVCenter }
                        Repeater {
                            model: fenster.sb.urteile || []
                            delegate: RandKnopf {
                                required property var modelData
                                text: modelData.zeichen + "  " + modelData.text
                                farbname: modelData.farbe
                                onGeklickt: wache.urteilen(modelData.wert, grund.text, bezeichnung.text)
                            }
                        }
                        RandKnopf { text: "🔍"; onGeklickt: wache.steckbriefNeu() }
                        RandKnopf { visible: !!fenster.sb.exe; text: "📂"; onGeklickt: wache.ordnerZeigen() }
                        RandKnopf { text: "🗑  Löschen"; onGeklickt: wache.loeschen() }
                    }

                    RowLayout {
                        width: parent.width
                        spacing: 10
                        Feld { id: grund; Layout.fillWidth: true; Layout.preferredWidth: 3; placeholderText: "Warum? (freiwillig)" }
                        Feld { id: bezeichnung; Layout.fillWidth: true; Layout.preferredWidth: 2; placeholderText: "Was ist das? (bei Harmlos, freiwillig)" }
                    }
                    Connections {
                        target: steckbrief
                        function onAlarmIdChanged() { grund.text = ""; bezeichnung.text = "" }
                    }

                    T {
                        visible: fenster.zs.meldung !== ""
                        width: parent.width; wrapMode: Text.WordWrap
                        text: fenster.zs.meldung; color: fenster.f(fenster.zs.meldung_farbe)
                    }

                    // Reiter mit federndem Strich
                    Item {
                        width: parent.width; height: 46
                        Row {
                            spacing: 6
                            Repeater {
                                id: reiterKnoepfe
                                model: fenster.sb.reiter || []
                                delegate: Item {
                                    required property string modelData
                                    required property int index
                                    width: reiterText.implicitWidth + 32; height: 40
                                    T { id: reiterText; anchors.centerIn: parent; text: modelData
                                        color: fenster.reiter === index ? farbe.text : farbe.dim; font.bold: fenster.reiter === index }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: fenster.reiter = index }
                                }
                            }
                        }
                        Rectangle {
                            readonly property Item ziel: reiterKnoepfe.count > fenster.reiter ? reiterKnoepfe.itemAt(fenster.reiter) : null
                            y: 40; height: 3; radius: 2
                            x: ziel ? ziel.x + 12 : 0
                            width: ziel ? ziel.width - 24 : 0
                            color: farbe.cyan
                            Behavior on x { SpringAnimation { spring: 3; damping: 0.25 } }
                            Behavior on width { SpringAnimation { spring: 3; damping: 0.25 } }
                        }
                        Rectangle { y: 45; width: parent.width; height: 1; color: farbe.rand }
                    }

                    // Reiter 0: Belege
                    Karte {
                        visible: fenster.reiter === 0
                        width: parent.width
                        height: belege.implicitHeight + 32
                        hebtSich: false
                        Column {
                            id: belege
                            x: 18; y: 16; width: parent.width - 36
                            spacing: 10
                            Repeater {
                                model: fenster.sb.belege || []
                                delegate: Row {
                                    required property var modelData
                                    spacing: 16
                                    T { width: 150; text: modelData[0]; color: farbe.blass; wrapMode: Text.WordWrap }
                                    WertText { width: belege.width - 166; text: modelData[1]; font.pixelSize: 14 }
                                }
                            }
                            WertText { width: parent.width; visible: !!fenster.sb.signatur
                                text: fenster.sb.signatur ? fenster.sb.signatur.text : ""
                                farbname: fenster.sb.signatur ? fenster.sb.signatur.farbe : "dim" }
                            Repeater {
                                model: fenster.sb.bekannt || []
                                delegate: WertText { required property string modelData; width: belege.width; text: modelData; farbname: "ok" }
                            }
                            T { width: parent.width; visible: text !== ""; text: fenster.sb.einordnung || ""; color: farbe.dim; wrapMode: Text.WordWrap }
                            WertText { width: parent.width; visible: text !== ""; text: fenster.sb.urteil_von || ""; farbname: "dim" }
                            T { visible: !!fenster.sb.belege_leer; text: "Keine weiteren Messwerte zu diesem Alarm."; color: farbe.dim }
                        }
                    }

                    // Reiter 1 und 2: Verlauf, Ähnliche
                    Karte {
                        visible: fenster.reiter === 1 || fenster.reiter === 2
                        width: parent.width
                        height: listeSpalte.implicitHeight + 20
                        hebtSich: false
                        Column {
                            id: listeSpalte
                            readonly property var zeilen: fenster.reiter === 1 ? (fenster.sb.verlauf || []) : (fenster.sb.aehnlich || [])
                            x: 10; y: 10; width: parent.width - 20
                            spacing: 2
                            Repeater {
                                model: listeSpalte.zeilen
                                delegate: AlarmZeile { required property var modelData; zeile: modelData; width: listeSpalte.width }
                            }
                            T { visible: listeSpalte.zeilen.length === 0; leftPadding: 8; topPadding: 4; bottomPadding: 4
                                text: fenster.reiter === 1 ? "Zu diesem Programm gab es noch keinen anderen Alarm."
                                                           : "Diese Regel hat sonst noch nichts gemeldet."
                                color: farbe.dim }
                        }
                    }

                    // Reiter 3: Aufträge an die Wache-KI
                    Karte {
                        visible: fenster.reiter === 3
                        width: parent.width
                        height: kiSpalte.implicitHeight + 32
                        hebtSich: false
                        Column {
                            id: kiSpalte
                            x: 18; y: 16; width: parent.width - 36
                            spacing: 12
                            T { text: "Die Wache-KI prüft mit Belegen und schlägt vor – entscheiden tust du."; color: farbe.dim }
                            Flow {
                                width: parent.width
                                spacing: 8
                                Repeater {
                                    model: [["🔎", "Diesen prüfen"], ["📋", "Alle offenen"], ["🌐", "Recherchieren"], ["🔐", "Signatur prüfen"], ["🧭", "Was ist neu?"]]
                                    delegate: RandKnopf {
                                        required property var modelData
                                        required property int index
                                        text: modelData[0] + "  " + modelData[1]
                                        farbname: "cyan"
                                        onGeklickt: wache.auftrag(index)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // ============================================================== Seite: Vorprüfer
        Seite {
            nummer: 1
            aktuell: fenster.zs.seite
            Flickable {
                anchors { fill: parent; leftMargin: 28; rightMargin: 28; topMargin: 24 }
                contentHeight: vpSpalte.implicitHeight + 130
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                acceptedButtons: Qt.NoButton
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                Column {
                    id: vpSpalte
                    width: parent.width
                    spacing: 16
                    T { text: "🧠 Vorprüfer – lernt deine Fehlalarme kennen"; font.pixelSize: 24; font.bold: true }
                    T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.dim
                        text: "Ein kleines Modell (IBM Granite 4.0 H 350M, Apache 2.0) sieht einfache Alarme vor dem Weckruf und schließt Fehlalarme selbst – nur mit gültiger Signatur und ohne Fernwartung. Es lernt aus den Urteilen auf diesem PC; die gelernte Anpassung bleibt hier und wird nie weitergegeben. Alles andere geht wie bisher an die Cloud-KI." }
                    Karte {
                        width: parent.width; height: 96
                        hebtSich: false
                        RowLayout {
                            anchors { fill: parent; leftMargin: 20; rightMargin: 20 }
                            spacing: 10
                            Repeater {
                                model: fenster.vp.schritte || []
                                delegate: RowLayout {
                                    id: schritt
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    spacing: 12
                                    Rectangle {
                                        width: 40; height: 40; radius: 20
                                        color: schritt.modelData.stand === "fertig" ? fenster.hauch("ok", 0.25)
                                             : schritt.modelData.stand === "jetzt" ? fenster.hauch("cyan", 0.25) : farbe.flaeche_hell
                                        border.color: schritt.modelData.stand === "fertig" ? farbe.ok
                                                    : schritt.modelData.stand === "jetzt" ? farbe.cyan : farbe.rand
                                        border.width: 2
                                        T { anchors.centerIn: parent; text: schritt.modelData.nr; font.bold: true
                                            color: schritt.modelData.stand === "spaeter" ? farbe.blass : farbe.text }
                                        SequentialAnimation on scale {
                                            running: schritt.modelData.stand === "jetzt"; loops: Animation.Infinite
                                            NumberAnimation { to: 1.08; duration: 900; easing.type: Easing.InOutSine }
                                            NumberAnimation { to: 1.0; duration: 900; easing.type: Easing.InOutSine }
                                        }
                                    }
                                    T { Layout.fillWidth: true; text: schritt.modelData.text; elide: Text.ElideRight
                                        color: schritt.modelData.stand === "spaeter" ? farbe.dim : farbe.text }
                                }
                            }
                        }
                    }
                    T { width: parent.width; wrapMode: Text.WordWrap; text: fenster.vp.text || ""; font.pixelSize: 15 }
                    Row {
                        spacing: 10
                        RandKnopf { visible: !!fenster.vp.knopf_sichtbar; enabled: !!fenster.vp.knopf_an
                                    text: "✨  " + (fenster.vp.knopf || ""); farbname: "cyan"; voll: true
                                    onGeklickt: wache.einrichten() }
                        RandKnopf { visible: !!fenster.zs.vp_laedt; text: "⏸  Anhalten"; farbname: "warn"; onGeklickt: wache.einrichtenStopp() }
                    }
                    ProgressBar {
                        id: vpBalken
                        visible: !!fenster.zs.vp_balken
                        width: parent.width; height: 8
                        from: 0; to: 100; value: Math.max(0, fenster.zs.vp_prozent)
                        Behavior on value { NumberAnimation { duration: 300 } }
                        background: Rectangle { radius: 4; color: farbe.flaeche }
                        contentItem: Item {
                            Rectangle { width: vpBalken.visualPosition * parent.width; height: parent.height; radius: 4
                                gradient: Gradient { orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: farbe.cyan } GradientStop { position: 1; color: farbe.lila } } }
                        }
                    }
                    T { width: parent.width; visible: text !== ""; wrapMode: Text.WordWrap; text: fenster.zs.vp_meldung; color: fenster.f(fenster.zs.vp_farbe) }
                    Karte {
                        visible: (fenster.vp.zeilen || []).length > 0
                        width: parent.width
                        height: vpZeilen.implicitHeight + 26
                        hebtSich: false
                        Column {
                            id: vpZeilen
                            x: 18; y: 13; width: parent.width - 36
                            spacing: 6
                            Repeater {
                                model: fenster.vp.zeilen || []
                                delegate: Row {
                                    required property var modelData
                                    spacing: 10
                                    T { text: modelData[0] + ":"; font.bold: true; color: farbe.dim; font.pixelSize: 13 }
                                    WertText { width: vpZeilen.width - 200; text: modelData[1]; farbname: "dim"; font.pixelSize: 13 }
                                }
                            }
                        }
                    }
                }
            }
        }

        // ============================================================== Seite: Zurücksetzen
        Seite {
            nummer: 2
            aktuell: fenster.zs.seite
            Flickable {
                anchors { fill: parent; leftMargin: 28; rightMargin: 28; topMargin: 24 }
                contentHeight: rsSpalte.implicitHeight + 130
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                acceptedButtons: Qt.NoButton
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                Column {
                    id: rsSpalte
                    width: parent.width
                    spacing: 16
                    T { text: "♻️ Wache zurücksetzen und neu anlernen"; font.pixelSize: 24; font.bold: true }
                    T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.dim
                        text: "Liegt die Wache daneben, kannst du sie hier zurücksetzen. Das geht nur mit einer getippten Bestätigung – so kann es keine KI und kein Programm für dich auslösen." }
                    Repeater {
                        model: [{ art: "teil", zeichen: "🧠", titel: "Teil: nur ML zurücksetzen", farbe: "warn" },
                                { art: "voll", zeichen: "🔄", titel: "Voll: Wache komplett auf null", farbe: "fehler" }]
                        delegate: Karte {
                            id: rsKarte
                            required property var modelData
                            width: rsSpalte.width
                            height: rsInnen.implicitHeight + 32
                            border.color: fenster.hauch(modelData.farbe, schwebt ? 1 : 0.6)
                            color: fenster.hauch(modelData.farbe, 0.05)
                            Column {
                                id: rsInnen
                                x: 20; y: 16; width: parent.width - 40
                                spacing: 10
                                T { text: rsKarte.modelData.zeichen + " " + rsKarte.modelData.titel; font.pixelSize: 18; font.bold: true }
                                T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.dim
                                    text: (fenster.zs.rs_texte || {})[rsKarte.modelData.art] || "" }
                                RandKnopf { text: rsKarte.modelData.zeichen + "  Zurücksetzen …"; farbname: rsKarte.modelData.farbe
                                            voll: rsKarte.modelData.art === "voll"; enabled: !!fenster.zs.rs_an
                                            onGeklickt: wache.zuruecksetzen(rsKarte.modelData.art) }
                            }
                        }
                    }
                    T { width: parent.width; visible: text !== ""; wrapMode: Text.WordWrap; text: fenster.zs.rs_meldung; color: fenster.f(fenster.zs.rs_farbe) }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Statuszeile (rechts frei für die Kugel)

    Statuszeile {
        id: statuszeile
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        implicitHeight: 40
        T { text: fenster.lage.wache_text; color: fenster.f(fenster.lage.wache_farbe); font.pixelSize: 13 }
        T { text: fenster.lage.zahlen; color: farbe.dim; font.pixelSize: 13 }
        T { text: fenster.lage.vp_text; color: farbe.dim; font.pixelSize: 13 }
    }
    Row {
        anchors { right: parent.right; rightMargin: 130; verticalCenter: statuszeile.verticalCenter }
        spacing: 10
        T { text: "Wache-KI:"; color: farbe.blass; font.pixelSize: 13; anchors.verticalCenter: parent.verticalCenter }
        ComboBox {
            id: modellWahl
            width: 300; height: 30
            model: (fenster.zs.modelle || []).map(m => m.text)
            currentIndex: fenster.zs.modell_index
            onActivated: (i) => wache.modellWaehlen(i)
            ToolTip.visible: hovered; ToolTip.delay: 500; ToolTip.text: "Eigenes Cloud-Modell für die Wache-KI – läuft neben dem Chat"
            contentItem: T { leftPadding: 12; text: modellWahl.displayText; verticalAlignment: Text.AlignVCenter; font.pixelSize: 13; elide: Text.ElideRight }
            background: Rectangle { radius: 8; color: farbe.flaeche; border.color: modellWahl.hovered ? farbe.cyan : farbe.rand }
        }
    }
}
