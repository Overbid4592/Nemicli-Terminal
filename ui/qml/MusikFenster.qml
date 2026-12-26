import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Musik (musik_quick.py): Wunsch → Ausarbeiten → Komponieren → Songs. Daten und Klicks über `musik`.
Item {
    id: fenster
    width: 800
    height: 900
    readonly property var st: musik.stand

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }
    function felder() {
        return { wunsch: wunsch.text, sekunden: laenge.wert, gesang: gesang.an, planer: planer.an,
                 titel: titel.text, stil: stil.text, text: liedtext.text, sprache: sprache.text,
                 bpm: bpm.text, tonart: tonart.text, seed: seed.text, naehe: naehe.wert }
    }

    Connections {
        target: musik
        function onEntwurfNeu(w) {
            titel.text = w.titel; stil.text = w.stil; liedtext.text = w.text
            sprache.text = w.sprache; bpm.text = w.bpm; tonart.text = w.tonart
            if (w.sekunden !== undefined) laenge.wert = Math.max(laenge.von, Math.min(laenge.bis, w.sekunden))
        }
    }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    component Feld: TextField {
        id: feld
        implicitHeight: 40
        color: farbe.text
        placeholderTextColor: farbe.blass
        font.family: schrift.familie
        font.pixelSize: Math.round(14 * schrift.faktor)
        selectByMouse: true
        background: Rectangle {
            radius: rund.klein
            color: farbe.flaeche
            border.width: feld.activeFocus ? 2 : 1
            border.color: feld.activeFocus ? farbe.cyan : farbe.rand
            Behavior on border.color { ColorAnimation { duration: 160 } }
        }
    }

    component TextKasten: Rectangle {
        id: kasten
        property alias text: bereich.text
        property alias platzhalter: bereich.placeholderText
        property bool mono: false
        radius: rund.klein
        color: farbe.flaeche
        border.width: bereich.activeFocus ? 2 : 1
        border.color: bereich.activeFocus ? farbe.cyan : farbe.rand
        Behavior on border.color { ColorAnimation { duration: 160 } }
        ScrollView {
            anchors { fill: parent; margins: 2 }
            TextArea {
                id: bereich
                wrapMode: TextArea.Wrap
                color: farbe.text
                placeholderTextColor: farbe.blass
                font.family: kasten.mono ? "Cascadia Mono" : schrift.familie
                font.pixelSize: Math.round(14 * schrift.faktor)
                selectByMouse: true
                background: null
                padding: 10
            }
        }
    }

    component Zahl: Row {
        id: zahl
        property int wert: 0
        property int von: 0
        property int bis: 100
        property int schritt: 10
        property string einheit: ""
        spacing: 2
        Repeater {
            model: ["−", "+"]
            delegate: Rectangle {
                required property string modelData
                required property int index
                x: 0
                width: 34; height: 40; radius: rund.klein
                color: zMaus.pressed ? farbe.flaeche_hoch : (zMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
                border.color: farbe.rand
                T { anchors.centerIn: parent; text: modelData; font.pixelSize: Math.round(18 * schrift.faktor); color: farbe.dim }
                MouseArea {
                    id: zMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: zahl.wert = Math.max(zahl.von, Math.min(zahl.bis, zahl.wert + (index ? zahl.schritt : -zahl.schritt)))
                }
            }
        }
        Rectangle {
            width: 76; height: 40; radius: rund.klein
            color: farbe.flaeche; border.color: farbe.rand
            T { anchors.centerIn: parent; text: zahl.wert + zahl.einheit; font.bold: true }
        }
    }

    component Beschriftung: T { color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor) }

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

            T { text: fenster.st.kopf; font.pixelSize: Math.round(26 * schrift.faktor); font.bold: true }
            T { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor)
                text: "Beschreib, was du hören möchtest. Die KI macht daraus Stil und Liedtext – beides kannst du danach ändern." }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: fenster.st.modelle
                    delegate: Rectangle {
                        id: pille
                        required property var modelData
                        readonly property bool an: fenster.st.modell === modelData.id
                        implicitWidth: pillenText.implicitWidth + 28; implicitHeight: 34; radius: 17
                        color: an ? farbe.flaeche_hell : (pillenMaus.containsMouse ? farbe.flaeche_hell : farbe.flaeche)
                        border.width: an ? 2 : 1
                        border.color: an ? farbe.cyan : farbe.rand
                        opacity: fenster.st.laeuft && !an ? 0.5 : 1
                        T { id: pillenText; anchors.centerIn: parent; font.bold: pille.an; color: pille.an ? farbe.text : farbe.dim
                            text: pille.modelData.name + "  ·  bis " + Math.round(pille.modelData.max / 60) + " min" }
                        MouseArea { id: pillenMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: musik.modellWaehlen(pille.modelData.id) }
                    }
                }
                Item { Layout.fillWidth: true }
                T { text: "Musikmodelle von <u>" + fenster.st.hinweis_text + "</u>"; textFormat: Text.StyledText; color: farbe.cyan; font.pixelSize: Math.round(13 * schrift.faktor)
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: musik.hinweisOeffnen() } }
            }

            Beschriftung { text: "Dein Wunsch"; topPadding: 4 }
            TextKasten { id: wunsch; Layout.fillWidth: true; Layout.preferredHeight: 84
                         platzhalter: "z. B. ein fröhlicher Sommer-Song über einen Roadtrip ans Meer, mit Frauenstimme" }
            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Beschriftung { text: "Länge" }
                Zahl { id: laenge; wert: 60; von: 10; bis: fenster.st.laenge_max; schritt: 10; einheit: " s"
                       onBisChanged: wert = Math.min(wert, bis) }
                Schalter { id: gesang; implicitWidth: 150; text: "mit Gesang"; an: true }
                Schalter { id: planer; visible: fenster.st.planer_da; implicitWidth: 160; text: "Song-Planer"; an: true
                           ToolTip.visible: planerMaus.hovered; ToolTip.delay: 500
                           ToolTip.text: "Plant zuerst Aufbau und Melodie (dauert etwas länger, klingt runder)"
                           HoverHandler { id: planerMaus } }
                Item { Layout.fillWidth: true }
                WellenKnopf { text: "✨  Ausarbeiten"; enabled: !fenster.st.laeuft; onGeklickt: musik.ausarbeiten(fenster.felder()) }
            }

            Rectangle { Layout.fillWidth: true; Layout.topMargin: 8; Layout.bottomMargin: 6; height: 1; color: farbe.rand }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Beschriftung { text: "Titel" }
                Feld { id: titel; Layout.fillWidth: true; placeholderText: "Titel" }
            }
            Beschriftung { text: "Stil (englisch – Genre, Instrumente, Stimmung, Stimme)" }
            TextKasten { id: stil; Layout.fillWidth: true; Layout.preferredHeight: 64
                         platzhalter: "upbeat pop, acoustic guitar, warm synth pads, female vocals, summer vibe" }
            Beschriftung { text: "Liedtext  ([Verse] [Chorus] [Bridge] … · ohne Gesang: [Instrumental])" }
            TextKasten { id: liedtext; Layout.fillWidth: true; Layout.preferredHeight: 230; mono: true
                         platzhalter: "[Verse]\n…\n\n[Chorus]\n…" }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Beschriftung { text: "Tempo" }
                Feld { id: bpm; Layout.preferredWidth: 70; placeholderText: "auto" }
                Beschriftung { text: "Tonart" }
                Feld { id: tonart; Layout.preferredWidth: 110; placeholderText: "auto" }
                Beschriftung { text: "Sprache" }
                Feld { id: sprache; Layout.preferredWidth: 56; placeholderText: "de" }
                Beschriftung { text: "Seed" }
                Feld { id: seed; Layout.preferredWidth: 100; placeholderText: "zufällig" }
                Item { Layout.fillWidth: true }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Item { Layout.fillWidth: true }
                WellenKnopf { text: "⏹  Stopp"; grundfarbe: farbe.flaeche_hoch; enabled: fenster.st.stopp_an; onGeklickt: musik.stoppen()
                              ToolTip.visible: stoppMaus.hovered; ToolTip.delay: 500
                              ToolTip.text: "Hält Ausarbeiten, Komponieren oder Cover an – gespeichert wird dann nichts"
                              HoverHandler { id: stoppMaus } }
                WellenKnopf { text: "🎵  Komponieren"; enabled: !fenster.st.laeuft; onGeklickt: musik.komponieren(fenster.felder()) }
            }

            // Status mit tanzendem Equalizer, solange gearbeitet wird
            RowLayout {
                Layout.fillWidth: true
                Layout.minimumHeight: 28
                spacing: 10
                Row {
                    visible: fenster.st.laeuft
                    spacing: 3
                    Layout.preferredHeight: 22
                    Repeater {
                        model: 5
                        delegate: Rectangle {
                            required property int index
                            width: 4; radius: 2
                            anchors.bottom: parent ? parent.bottom : undefined
                            height: 6
                            color: index % 2 ? farbe.lila : farbe.cyan
                            SequentialAnimation on height {
                                running: fenster.st.laeuft; loops: Animation.Infinite
                                NumberAnimation { to: 22; duration: 260 + index * 70; easing.type: Easing.InOutSine }
                                NumberAnimation { to: 5; duration: 300 + index * 50; easing.type: Easing.InOutSine }
                            }
                        }
                    }
                }
                T { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: fenster.st.status; color: fenster.f(fenster.st.status_farbe) }
            }

            Beschriftung { text: "Songs" }
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 160
                radius: rund.klein
                color: farbe.flaeche
                border.color: farbe.rand
                ListView {
                    id: songs
                    anchors { fill: parent; margins: 6 }
                    clip: true
                    spacing: 2
                    model: fenster.st.songs
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        id: song
                        required property var modelData
                        required property int index
                        width: songs.width - 8; height: 34; radius: 6
                        color: fenster.st.gewaehlt === index ? farbe.flaeche_hell : (songMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                        border.color: fenster.st.gewaehlt === index ? farbe.cyan : "transparent"
                        Behavior on color { ColorAnimation { duration: 140 } }
                        T { x: 10; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 60; elide: Text.ElideRight
                            text: "🎵  " + song.modelData.name }
                        T { anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            text: "▶"; color: farbe.cyan; visible: songMaus.containsMouse }
                        MouseArea { id: songMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: musik.waehlen(song.index)
                            onDoubleClicked: musik.oeffnen(song.index) }
                    }
                }
                T { anchors.centerIn: parent; visible: songs.count === 0; text: "Noch keine Songs."; color: farbe.blass }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                WellenKnopf { text: "▶  Abspielen"; grundfarbe: farbe.flaeche_hoch; onGeklickt: musik.abspielen() }
                WellenKnopf { text: "📂  Ordner"; grundfarbe: farbe.flaeche_hoch; onGeklickt: musik.ordner() }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                WellenKnopf { text: "🎙  Als Cover"; enabled: !fenster.st.laeuft; grundfarbe: farbe.flaeche_hoch
                              onGeklickt: musik.covern(fenster.felder(), "")
                              ToolTip.visible: coverMaus.hovered; ToolTip.delay: 500
                              ToolTip.text: "Den markierten Song im Stil oben neu einspielen – Melodie und Aufbau bleiben"
                              HoverHandler { id: coverMaus } }
                WellenKnopf { text: "📁  Cover aus Datei …"; enabled: !fenster.st.laeuft; grundfarbe: farbe.flaeche_hoch
                              onGeklickt: musik.coverDatei(fenster.felder()) }
                Item { Layout.fillWidth: true }
                Beschriftung { text: "Nähe" }
                Zahl { id: naehe; wert: 0; von: 0; bis: 90; schritt: 10; einheit: " %"
                       ToolTip.visible: naeheMaus.hovered; ToolTip.delay: 500
                       ToolTip.text: "Nähe zum Original: 0 = nur Melodie und Aufbau, höher = auch Klang und Instrumente"
                       HoverHandler { id: naeheMaus } }
            }
        }
    }
}
