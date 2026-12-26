import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import QtQuick.Layouts
import Nemi

// Gruppenrunde (gruppe_quick.py): erst Persönlichkeiten wählen, dann Gruppenchat. Daten und Klicks über `gruppe`.
Item {
    id: fenster
    width: 1100
    height: 900
    readonly property var st: gruppe.stand

    Rectangle { anchors.fill: parent; color: farbe.grund }

    Shortcut { sequence: "Escape"; onActivated: gruppe.stoppen() }

    // ------------------------------------------------------------------ Bausteine
    component Klein: T { color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor) }

    component KleinKnopf: Rectangle {
        id: kk
        property string text
        property string tipp
        property bool an: false
        signal geklickt()
        implicitWidth: kkText.implicitWidth + 24
        implicitHeight: 36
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

    // Rundes Porträt mit farbigem Ring; ohne Bild der erste Buchstabe.
    component Avatar: Item {
        id: av
        property string url
        property string name
        property color ring: farbe.lila
        property color zeichen: ring          // Farbe des Buchstabens ohne Bild
        property real groesse: 40
        property bool leuchtet: false
        width: groesse; height: groesse
        Rectangle {
            anchors.centerIn: parent
            width: parent.width + 10; height: width; radius: width / 2
            color: "transparent"; border.width: 2; border.color: av.ring
            opacity: av.leuchtet ? 1 : 0
            scale: av.leuchtet ? 1 : 0.85
            Behavior on opacity { NumberAnimation { duration: 260 } }
            SequentialAnimation on scale {
                running: av.leuchtet; loops: Animation.Infinite
                NumberAnimation { to: 1.08; duration: 700; easing.type: Easing.InOutSine }
                NumberAnimation { to: 0.96; duration: 700; easing.type: Easing.InOutSine }
            }
        }
        Rectangle {
            anchors.fill: parent; radius: width / 2
            color: farbe.flaeche_hoch; border.width: 2; border.color: av.ring
            T { anchors.centerIn: parent; visible: bildAv.status !== Image.Ready; text: av.name.charAt(0).toUpperCase()
                font.bold: true; font.pixelSize: av.groesse * 0.42; color: av.zeichen }
        }
        Image {
            id: bildAv
            anchors { fill: parent; margins: 2 }
            source: av.url
            fillMode: Image.PreserveAspectCrop
            asynchronous: true; smooth: true; mipmap: true
            sourceSize: Qt.size(av.groesse * 2, av.groesse * 2)
            visible: false
        }
        Item {
            id: maske
            anchors.fill: bildAv
            layer.enabled: true
            visible: false
            Rectangle { anchors.fill: parent; radius: width / 2; color: "black" }
        }
        MultiEffect {
            anchors.fill: bildAv
            source: bildAv
            visible: bildAv.status === Image.Ready
            maskEnabled: true
            maskSource: maske
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }
    }

    // Drei hüpfende Punkte (jemand schreibt).
    component Punkte: Row {
        spacing: 5
        Repeater {
            model: 3
            delegate: Rectangle {
                id: punkt
                required property int index
                width: 7; height: 7; radius: 4; color: farbe.blass
                SequentialAnimation on y {
                    loops: Animation.Infinite
                    PauseAnimation { duration: punkt.index * 150 }
                    NumberAnimation { from: 0; to: -6; duration: 260; easing.type: Easing.OutQuad }
                    NumberAnimation { from: -6; to: 0; duration: 260; easing.type: Easing.InQuad }
                    PauseAnimation { duration: 450 - punkt.index * 150 }
                }
            }
        }
    }

    // ================================================================== Wahl der Runde
    Item {
        id: wahl
        anchors.fill: parent
        visible: fenster.st.phase === "auswahl"
        opacity: visible ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 250 } }

        ColumnLayout {
            anchors { fill: parent; margins: 28 }
            spacing: 14

            T { text: "👥 Gruppenrunde"; font.pixelSize: Math.round(30 * schrift.faktor); font.bold: true }
            Klein { text: "Wähle " + 2 + " bis " + fenster.st.max + " Persönlichkeiten – sie reden mit dir und miteinander. "
                          + "Einfach quatschen, zusammen planen oder ein Bild malen lassen."
                    font.pixelSize: Math.round(14 * schrift.faktor); Layout.fillWidth: true; wrapMode: Text.WordWrap }

            GridView {
                id: karten
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                cellWidth: Math.max(170, Math.floor(width / Math.max(1, Math.floor(width / 190))))
                cellHeight: 222
                model: fenster.st.liste
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Item {
                    id: kz
                    required property var modelData
                    readonly property bool gewaehlt: modelData.platz > 0
                    readonly property bool voll: fenster.st.anzahl >= fenster.st.max && !gewaehlt
                    width: karten.cellWidth; height: karten.cellHeight
                    Karte {
                        anchors { fill: parent; margins: 7 }
                        border.width: kz.gewaehlt ? 2 : 1
                        border.color: kz.gewaehlt ? farbe.lila : (schwebt ? farbe.cyan : farbe.rand)
                        color: kz.gewaehlt ? farbe.flaeche_hoch : farbe.flaeche
                        opacity: kz.voll ? 0.45 : 1
                        Behavior on color { ColorAnimation { duration: 160 } }
                        Column {
                            anchors { top: parent.top; topMargin: 18; horizontalCenter: parent.horizontalCenter }
                            width: parent.width - 20
                            spacing: 8
                            Avatar { anchors.horizontalCenter: parent.horizontalCenter; groesse: 96
                                     url: kz.modelData.url; name: kz.modelData.name
                                     ring: kz.gewaehlt ? farbe.lila : farbe.rand
                                     zeichen: kz.gewaehlt ? farbe.lila : farbe.blass }
                            T { width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                                text: kz.modelData.name; font.bold: true; font.pixelSize: Math.round(16 * schrift.faktor) }
                            Klein { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                                    maximumLineCount: 2; elide: Text.ElideRight; text: kz.modelData.kurz }
                        }
                        Rectangle {
                            visible: kz.gewaehlt
                            anchors { right: parent.right; top: parent.top; margins: 10 }
                            width: 28; height: 28; radius: 14; color: farbe.lila
                            T { anchors.centerIn: parent; text: kz.modelData.platz; font.bold: true; font.pixelSize: Math.round(14 * schrift.faktor) }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: kz.voll ? Qt.ArrowCursor : Qt.PointingHandCursor
                                    onClicked: if (!kz.voll) gruppe.waehlen(kz.modelData.key) }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 52; radius: 12
                color: farbe.flaeche
                border.color: themaFeld.activeFocus ? farbe.cyan : farbe.rand
                TextField {
                    id: themaFeld
                    anchors { fill: parent; leftMargin: 8; rightMargin: 8 }
                    background: null
                    color: farbe.text; placeholderTextColor: farbe.blass
                    font.family: schrift.familie; font.pixelSize: Math.round(15 * schrift.faktor)
                    placeholderText: "Worüber redet ihr? (leer lassen: Sie begrüßen sich erst mal)"
                    maximumLength: 300
                    onAccepted: gruppe.beginnen(text)
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 14
                Klein { Layout.fillWidth: true; font.pixelSize: Math.round(13 * schrift.faktor)
                        color: fenster.st.status ? farbe.warn : farbe.blass
                        text: fenster.st.status || (fenster.st.anzahl < 2 ? "Noch " + (2 - fenster.st.anzahl) + " wählen …"
                                                    : fenster.st.anzahl + " in der Runde – bereit!") }
                WellenKnopf {
                    text: "👥  Runde starten"
                    enabled: fenster.st.anzahl >= 2 && fenster.st.modell
                    grundfarbe: farbe.blase_a
                    onGeklickt: gruppe.beginnen(themaFeld.text)
                }
            }
        }
    }

    // ================================================================== Gruppenchat
    ListModel { id: beitraege; objectName: "beitraege" }
    Connections {
        target: gruppe
        function onBeitragNeu(b) { beitraege.append(b); if (verlauf.amEnde) Qt.callLater(verlauf.positionViewAtEnd) }
        function onVerlaufLeeren() { beitraege.clear(); verlauf.amEnde = true }
    }

    Item {
        id: runde
        anchors.fill: parent
        visible: fenster.st.phase === "runde"
        opacity: visible ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 250 } }

        // -------------------------------------------------------------- Kopf: wer ist dabei
        Rectangle {
            id: kopf
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: 92
            color: farbe.leiste
            Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: farbe.rand }
            Row {
                anchors { left: parent.left; leftMargin: 22; verticalCenter: parent.verticalCenter }
                spacing: 22
                Repeater {
                    model: fenster.st.teilnehmer
                    delegate: Row {
                        id: tn
                        required property var modelData
                        spacing: 10
                        Avatar { groesse: 52; url: tn.modelData.url; name: tn.modelData.name; ring: tn.modelData.farbe
                                 leuchtet: fenster.st.schreibt === tn.modelData.name || fenster.st.malt === tn.modelData.name
                                 anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 4
                            T { text: tn.modelData.name; font.bold: true; font.pixelSize: Math.round(15 * schrift.faktor); color: tn.modelData.farbe }
                            Rectangle {
                                width: rolleText.implicitWidth + 16; height: 22; radius: 11
                                color: rolleMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche
                                border.color: tn.modelData.rolle ? tn.modelData.farbe : farbe.rand
                                T { id: rolleText; anchors.centerIn: parent; font.pixelSize: Math.round(11 * schrift.faktor)
                                    text: tn.modelData.rolle || "＋ Rolle"; color: tn.modelData.rolle ? farbe.text : farbe.blass }
                                MouseArea { id: rolleMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                            onClicked: rollenWahl.oeffnen(tn.modelData.name, parent) }
                            }
                        }
                    }
                }
            }
            KleinKnopf {
                anchors { right: parent.right; rightMargin: 22; verticalCenter: parent.verticalCenter }
                text: "↺  Neue Runde"; tipp: "Andere Persönlichkeiten wählen"
                onGeklickt: gruppe.neu()
            }
        }

        // -------------------------------------------------------------- Verlauf
        ListView {
            id: verlauf
            objectName: "verlauf"
            anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: tippt.top
                      leftMargin: 18; rightMargin: 18; topMargin: 6 }
            clip: true
            spacing: 4
            model: beitraege
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            readonly property real blasenMax: Math.min(620, width * 0.72)
            // Unten dabei? Dann bleibt der Verlauf unten, auch wenn ein Bild nachlädt; wer hochrollt, wird nicht gestört.
            property bool amEnde: true
            onMovementEnded: amEnde = atYEnd
            onContentHeightChanged: if (amEnde) Qt.callLater(positionViewAtEnd)

            Klein {
                anchors.centerIn: parent
                visible: verlauf.count === 0
                font.pixelSize: Math.round(15 * schrift.faktor)
                text: fenster.st.laeuft ? "Die Runde wärmt sich auf …" : "Noch ist es still."
            }

            delegate: Item {
                id: zeile
                required property int index
                required property string wer
                required property string text
                required property string zeit
                required property bool nutzer
                required property bool hinweis
                required property string pfad
                required property string bild
                required property string mit
                required property string portraet
                required property string namensfarbe
                readonly property bool gleicherSprecher: index > 0 && beitraege.get(index - 1).wer === wer
                                                         && !beitraege.get(index - 1).hinweis && !hinweis
                width: verlauf.width
                height: hinweis ? hinweisPille.height + 14 : inhalt.height + (gleicherSprecher ? 4 : 14)
                opacity: 0
                Component.onCompleted: opacity = 1
                Behavior on opacity { NumberAnimation { duration: 280 } }

                // Hinweis der Runde (Bildsperre, Stopp …)
                Rectangle {
                    id: hinweisPille
                    visible: zeile.hinweis
                    anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: parent.verticalCenter }
                    width: Math.min(hinweisText.implicitWidth + 28, zeile.width - 40)
                    height: hinweisText.implicitHeight + 12; radius: height / 2
                    color: farbe.flaeche; border.color: farbe.rand
                    Klein { id: hinweisText; anchors.centerIn: parent; width: parent.width - 28
                            horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: zeile.text }
                }

                Item {
                    id: inhalt
                    visible: !zeile.hinweis
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: (zeile.nutzer || zeile.gleicherSprecher ? 0 : 22) + blase.height

                    Avatar {
                        visible: !zeile.nutzer && !zeile.gleicherSprecher
                        x: 0; y: 18
                        groesse: 42; url: zeile.portraet; name: zeile.wer; ring: zeile.namensfarbe || farbe.lila
                    }
                    Row {
                        visible: !zeile.nutzer && !zeile.gleicherSprecher
                        x: 56; spacing: 8
                        T { text: zeile.wer; font.bold: true; font.pixelSize: Math.round(14 * schrift.faktor); color: zeile.namensfarbe || farbe.lila }
                        Klein { text: zeile.zeit; topPadding: 2 }
                    }

                    Rectangle {
                        id: blase
                        y: zeile.nutzer || zeile.gleicherSprecher ? 0 : 22
                        x: zeile.nutzer ? parent.width - width : 56
                        readonly property real innenMax: verlauf.blasenMax - 28
                        width: Math.max(bildTeil.visible ? bildTeil.width + 20 : 0,
                                        textTeil.visible ? Math.min(textTeil.implicitWidth, innenMax) + 28 : 0, 60)
                        height: spalte.height + 20
                        radius: 16
                        color: zeile.nutzer ? farbe.blase_a : farbe.flaeche
                        border.color: zeile.nutzer ? "transparent" : Qt.rgba(1, 1, 1, 0.06)
                        Column {
                            id: spalte
                            x: 14; y: 10
                            width: blase.width - 28
                            spacing: 8
                            T {
                                id: textTeil
                                visible: zeile.text !== ""
                                width: Math.min(implicitWidth, blase.innenMax)
                                text: zeile.text
                                textFormat: Text.PlainText
                                wrapMode: Text.Wrap
                                font.pixelSize: Math.round(15 * schrift.faktor)
                                lineHeight: 1.15
                            }
                            Item {
                                id: bildTeil
                                visible: zeile.bild !== ""
                                x: -4
                                width: Math.min(360, blase.innenMax)
                                height: bildA.status === Image.Ready && bildA.implicitWidth > 0
                                        ? width * bildA.implicitHeight / bildA.implicitWidth : 220
                                Rectangle { anchors.fill: parent; radius: 10; color: farbe.flaeche_hell
                                            visible: bildA.status !== Image.Ready
                                            Klein { anchors.centerIn: parent; text: "🎨 …" } }
                                Image {
                                    id: bildA
                                    anchors.fill: parent
                                    source: zeile.bild
                                    fillMode: Image.PreserveAspectFit
                                    asynchronous: true; smooth: true; mipmap: true
                                    sourceSize.width: 720
                                }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                            onClicked: gruppe.oeffnen(zeile.pfad)
                                            ToolTip.visible: containsMouse; ToolTip.delay: 600; ToolTip.text: "Groß öffnen"
                                            hoverEnabled: true }
                            }
                            Klein {
                                visible: zeile.bild !== ""
                                text: zeile.mit ? "🎨 gemalt – zusammen mit " + zeile.mit : "🎨 gemalt"
                            }
                        }
                    }
                }
            }
        }

        // -------------------------------------------------------------- Wer schreibt gerade
        Item {
            id: tippt
            anchors { left: parent.left; right: parent.right; bottom: eingabe.top; leftMargin: 24 }
            height: 30
            Row {
                visible: fenster.st.schreibt !== "" || fenster.st.malt !== ""
                anchors.verticalCenter: parent.verticalCenter
                spacing: 10
                T { font.pixelSize: Math.round(13 * schrift.faktor); color: farbe.blass
                    text: fenster.st.malt ? "🎨 " + fenster.st.malt + " malt …" : fenster.st.schreibt + " schreibt" }
                Punkte { anchors.verticalCenter: parent.verticalCenter; visible: fenster.st.malt === "" }
            }
            Klein {
                visible: fenster.st.schreibt === "" && fenster.st.malt === "" && fenster.st.status !== ""
                anchors.verticalCenter: parent.verticalCenter
                color: farbe.warn; text: fenster.st.status
            }
        }

        // -------------------------------------------------------------- Eingabe
        Rectangle {
            id: eingabe
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 }
            height: Math.min(170, Math.max(64, feld.implicitHeight + 20))
            radius: 16
            color: farbe.flaeche
            border.color: feld.activeFocus ? farbe.cyan : farbe.rand
            Behavior on border.color { ColorAnimation { duration: 160 } }
            RowLayout {
                anchors { fill: parent; margins: 8 }
                spacing: 8
                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    TextArea {
                        id: feld
                        objectName: "feld"
                        wrapMode: TextArea.Wrap
                        color: farbe.text; placeholderTextColor: farbe.blass
                        placeholderText: fenster.st.laeuft ? "Die Runde redet gerade …" : "Schreib in die Runde – @Name spricht jemanden direkt an"
                        font.family: schrift.familie; font.pixelSize: Math.round(15 * schrift.faktor)
                        background: null
                        Keys.onReturnPressed: (e) => {
                            if (e.modifiers & Qt.ShiftModifier) { e.accepted = false; return }
                            fenster.abschicken()
                        }
                        Keys.onEnterPressed: fenster.abschicken()
                    }
                }
                KleinKnopf {
                    Layout.alignment: Qt.AlignVCenter
                    text: "🍿  Passen"
                    tipp: "Du hörst nur zu – die Runde redet ohne dich weiter"
                    enabled: !fenster.st.laeuft
                    onGeklickt: gruppe.passen()
                }
                WellenKnopf {
                    Layout.alignment: Qt.AlignVCenter
                    implicitWidth: 120
                    text: fenster.st.laeuft ? "⏹  Stopp" : "Senden"
                    grundfarbe: fenster.st.laeuft ? farbe.flaeche_hoch : farbe.blase_a
                    onGeklickt: fenster.st.laeuft ? gruppe.stoppen() : fenster.abschicken()
                }
            }
        }
    }

    function abschicken() {
        if (fenster.st.laeuft || feld.text.trim() === "")
            return
        gruppe.schreiben(feld.text)
        feld.text = ""
    }

    // ------------------------------------------------------------------ Rolle wählen
    Popup {
        id: rollenWahl
        objectName: "rollenWahl"
        property string name: ""
        padding: 8
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        function oeffnen(n, teil) {
            name = n
            const p = teil.mapToItem(fenster, 0, teil.height + 6)
            x = Math.max(8, Math.min(p.x, fenster.width - 200))
            y = p.y
            open()
        }
        background: Rectangle { radius: 12; color: farbe.leiste; border.color: farbe.lila }
        contentItem: Column {
            spacing: 4
            Klein { text: "Rolle für " + rollenWahl.name; leftPadding: 6 }
            Repeater {
                model: fenster.st.rollen
                delegate: Rectangle {
                    id: rw
                    required property var modelData
                    width: 180; height: 32; radius: 8
                    color: rwMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                    T { anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                        text: rw.modelData.text; font.pixelSize: Math.round(14 * schrift.faktor) }
                    MouseArea { id: rwMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: { gruppe.rolle(rollenWahl.name, rw.modelData.key); rollenWahl.close() } }
                }
            }
        }
    }
}
