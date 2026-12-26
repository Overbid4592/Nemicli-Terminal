import QtQuick
import QtQuick.Controls.Basic
import Nemi

// Kopf-Editor (kopf_quick.py): Gesichter erschaffen und übernehmen; Daten und Klicks über `kopf`.
Item {
    id: fenster
    width: 880
    height: 940
    readonly property var st: kopf.stand

    function f(name) { return farbe[name] !== undefined ? farbe[name] : farbe.dim }

    Rectangle { anchors.fill: parent; color: farbe.grund }

    // Rollen aus kopf.kartenModell; die Karte bleibt beim Aktualisieren bestehen, ihr Vorher/Nachher auch.
    component GesichtsKarte: Karte {
        id: gk
        required property int nr
        required property string titel
        required property string kern
        required property string zustand
        required property string pfad
        required property string besser
        required property bool gewaehlt
        property bool nachher: true
        readonly property bool fertig: gk.zustand === "fertig"
        readonly property bool mitBesser: gk.besser !== ""
        visible: gk.zustand !== "leer"
        hebtSich: fertig
        border.color: gk.gewaehlt ? farbe.lila : (schwebt && fertig ? farbe.cyan : farbe.rand)
        border.width: gk.gewaehlt ? 3 : 1
        onBesserChanged: if (!mitBesser) nachher = true

        Rectangle {
            id: bildRahmen
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10 }
            height: width
            radius: rund.mittel
            color: farbe.grund
            clip: true

            Image {
                id: vorher
                anchors.fill: parent
                source: gk.pfad
                fillMode: Image.PreserveAspectCrop
                sourceSize.width: 400
                asynchronous: true
                opacity: status === Image.Ready && !(gk.mitBesser && gk.nachher) ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 450 } }
            }
            Image {
                anchors.fill: parent
                source: gk.besser
                fillMode: Image.PreserveAspectCrop
                sourceSize.width: 400
                asynchronous: true
                opacity: status === Image.Ready && gk.nachher ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 450 } }
            }
            // Schimmer, solange gemalt wird
            Rectangle {
                visible: !gk.fertig
                width: parent.width * 0.6; height: parent.height * 2
                rotation: 20
                y: -parent.height / 2
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: 0.5; color: Qt.alpha(farbe.lila, gk.zustand === "malt" ? 0.28 : 0.1) }
                    GradientStop { position: 1; color: "transparent" }
                }
                NumberAnimation on x { from: -bildRahmen.width; to: bildRahmen.width * 1.4; duration: 1600; loops: Animation.Infinite; running: !gk.fertig }
            }
            T {
                anchors.centerIn: parent
                visible: !gk.fertig
                text: gk.zustand === "malt" ? "🎨 malt …" : "🎨 wartet …"
                color: farbe.dim
            }
            MouseArea {
                anchors.fill: parent
                enabled: gk.fertig
                cursorShape: gk.fertig ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: kopf.waehlen(gk.nr)
            }
        }
        T {
            id: titelText
            anchors { left: parent.left; right: parent.right; top: bildRahmen.bottom; margins: 10 }
            horizontalAlignment: Text.AlignHCenter
            text: gk.titel; font.bold: true; elide: Text.ElideRight
        }
        Rectangle {
            visible: gk.mitBesser
            anchors { horizontalCenter: parent.horizontalCenter; top: titelText.bottom; topMargin: 8 }
            width: umText.implicitWidth + 24; height: 30; radius: 15
            color: umMaus.containsMouse ? farbe.flaeche_hoch : farbe.flaeche_hell
            T { id: umText; anchors.centerIn: parent; font.pixelSize: Math.round(12 * schrift.faktor)
                text: gk.nachher ? "✨ nachher – vorher zeigen" : "👁 vorher – nachher zeigen" }
            MouseArea { id: umMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: gk.nachher = !gk.nachher }
        }
        HoverHandler { id: kernTipp }
        ToolTip.visible: kernTipp.hovered && gk.kern !== ""
        ToolTip.delay: 600
        ToolTip.text: gk.kern
    }

    Flickable {
        anchors { fill: parent; margins: 22 }
        contentHeight: spalte.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        Column {
            id: spalte
            width: parent.width
            spacing: 10

            T { text: fenster.st.kopf; font.pixelSize: Math.round(26 * schrift.faktor); font.bold: true }
            T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor)
                text: "Beschreib auf Deutsch, wie das Gesicht sein soll. Die KI macht daraus Varianten – Haare und Körper bleiben, wie sie sind. Gefällt dir ein Gesicht, klick es an: Kern und Seed werden übernommen, der alte Kern bleibt gemerkt (/kern zurueck)." }
            T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.blass; font.pixelSize: Math.round(12 * schrift.faktor); text: fenster.st.kern }
            T { width: parent.width; wrapMode: Text.WordWrap; color: farbe.warn; font.pixelSize: Math.round(13 * schrift.faktor)
                visible: text !== ""; text: fenster.st.hinweis }

            Rectangle {
                width: parent.width; height: 84
                radius: rund.mittel
                color: farbe.flaeche
                border.width: wunsch.activeFocus ? 2 : 1
                border.color: wunsch.activeFocus ? farbe.cyan : farbe.rand
                Behavior on border.color { ColorAnimation { duration: 180 } }
                ScrollView {
                    anchors { fill: parent; margins: 2 }
                    TextArea {
                        id: wunsch
                        wrapMode: TextArea.Wrap
                        color: farbe.text
                        font.family: schrift.familie
                        font.pixelSize: Math.round(15 * schrift.faktor)
                        placeholderText: "z. B. rundes Gesicht, Stupsnase, volle Lippen, große Augen, ein paar Sommersprossen – oder leer lassen für Überraschungen"
                        placeholderTextColor: farbe.blass
                        background: null
                        padding: 12
                    }
                }
            }

            Item {
                width: parent.width; height: 50
                T { anchors { left: parent.left; right: zeile.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    text: fenster.st.status; color: fenster.f(fenster.st.status_farbe); wrapMode: Text.WordWrap; font.pixelSize: Math.round(13 * schrift.faktor) }
                Row {
                    id: zeile
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    spacing: 14
                    Schalter {
                        id: korrektur
                        implicitWidth: 250
                        text: "✨ Gesichts-Korrektur"
                        an: fenster.st.korrektur
                        anchors.verticalCenter: parent.verticalCenter
                        ToolTip.visible: korrekturMaus.hovered; ToolTip.delay: 500
                        ToolTip.text: "Jedes Gesicht nach dem Malen vergrößert nachmalen – je Karte vorher/nachher. Gilt nur hier; für alle Bilder: /bild gesicht"
                        HoverHandler { id: korrekturMaus }
                    }
                    WellenKnopf {
                        text: fenster.st.laeuft ? "⏳  läuft …" : "✨  Gesichter erschaffen"
                        enabled: fenster.st.erschaffen_an
                        onGeklickt: kopf.erschaffen(wunsch.text, korrektur.an)
                    }
                }
            }

            Grid {
                id: raster
                width: parent.width
                columns: 3
                spacing: 14
                readonly property real breite: (width - 2 * spacing) / 3
                readonly property bool umschalter: !!fenster.st.umschalter
                Repeater {
                    model: kopf.kartenModell
                    delegate: GesichtsKarte {
                        width: raster.breite
                        height: raster.breite + 64 + (raster.umschalter ? 38 : 0)
                    }
                }
            }
        }
    }
}
