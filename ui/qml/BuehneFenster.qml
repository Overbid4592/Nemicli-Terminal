import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Effects
import Nemi

// Bühne (buehne_quick.py): die aktive Persönlichkeit groß in der Mitte, Untertitel darunter, Eingabe als Pille.
// Daten und Klicks über `bruecke`; Farben aus `farbe`, der Himmel aus bruecke.stand.szene (Tageszeit).
Item {
    id: fenster
    width: 1100
    height: 880
    readonly property var st: bruecke.stand
    readonly property bool hell: st.hell === true
    property bool lehntSich: false                      // tippt der Nutzer, beugt sie sich ein wenig vor

    Shortcut { sequence: "Escape"; onActivated: bruecke.stoppen() }

    // ------------------------------------------------------------------ Himmel und Funken
    Rectangle { anchors.fill: parent; color: farbe.grund }
    Rectangle {
        anchors.fill: parent
        opacity: fenster.hell ? 0.18 : 0.6
        gradient: Gradient {
            GradientStop { position: 0.0; color: st.szene.oben }
            GradientStop { position: 1.0; color: st.szene.unten }
        }
        Behavior on opacity { NumberAnimation { duration: 600 } }
    }
    Rectangle {                                          // unten ruhiger Grund für Untertitel und Eingabe
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: parent.height * 0.45
        gradient: Gradient {
            GradientStop { position: 0.0; color: "transparent" }
            GradientStop { position: 1.0; color: farbe.grund }
        }
    }
    Repeater {
        model: 28
        Rectangle {
            id: funke
            readonly property real groesse: 2 + (index * 7 % 5)
            width: groesse; height: groesse; radius: groesse / 2
            color: index % 3 === 0 ? farbe.cyan : farbe.lila
            x: (index * 137 % 100) / 100 * fenster.width
            y: fenster.height
            opacity: 0
            SequentialAnimation on y {
                loops: Animation.Infinite
                PauseAnimation { duration: index * 450 % 7000 }
                NumberAnimation { from: fenster.height + 10; to: -10; duration: 11000 + (index * 997 % 9000) }
            }
            SequentialAnimation on opacity {
                loops: Animation.Infinite
                PauseAnimation { duration: index * 450 % 7000 }
                NumberAnimation { from: 0; to: fenster.hell ? 0.45 : 0.75; duration: 2500 }
                NumberAnimation { to: 0.2; duration: 6000 + (index * 997 % 6000) }
                NumberAnimation { to: 0; duration: 2500 }
            }
        }
    }

    // ------------------------------------------------------------------ Kopf: Name, Lage, Stimme
    Item {
        id: kopf
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 22 }
        height: 52
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            T { text: st.name || "…"; font.pixelSize: Math.round(24 * schrift.faktor); font.bold: true }
            Row {
                spacing: 7
                Rectangle {
                    width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter
                    color: !st.verbunden ? farbe.fehler : (st.denkt ? farbe.lila : (st.spricht ? farbe.cyan : farbe.ok))
                    SequentialAnimation on opacity {
                        running: st.denkt || st.spricht; loops: Animation.Infinite
                        NumberAnimation { to: 0.3; duration: 500 }
                        NumberAnimation { to: 1; duration: 500 }
                    }
                }
                T {
                    id: lage
                    property int punkte: 1
                    color: farbe.dim; font.pixelSize: Math.round(13 * schrift.faktor)
                    text: !st.verbunden ? "nicht verbunden"
                          : !st.modell ? "kein Modell – im Terminal /model"
                          : st.denkt ? (st.aktion ? "⚙ " + st.aktion : "denkt nach" + ".".repeat(punkte))
                          : st.spricht ? "spricht mit dir 🔊"
                          : "ist für dich da"
                    elide: Text.ElideRight
                    width: Math.min(implicitWidth, fenster.width * 0.55)
                    Timer { running: st.denkt; repeat: true; interval: 420; onTriggered: lage.punkte = lage.punkte % 3 + 1 }
                }
            }
        }
        Row {
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            spacing: 10
            Rectangle {
                id: selbstKnopf
                width: selbstText.implicitWidth + 28; height: 38; radius: 19
                color: selbstMaus.containsMouse ? farbe.flaeche_hoch : farbe.flaeche
                border.color: st.vonSichAus ? farbe.lila : farbe.rand
                Behavior on border.color { ColorAnimation { duration: 200 } }
                Row {
                    id: selbstText
                    anchors.centerIn: parent
                    spacing: 7
                    Ikon { name: "spark"; ton: st.vonSichAus ? farbe.lila : farbe.blass; width: 15; height: 15
                           anchors.verticalCenter: parent.verticalCenter; opacity: st.vonSichAus ? 1 : 0.6 }
                    T { font.pixelSize: Math.round(13 * schrift.faktor); text: "Von sich aus"; color: st.vonSichAus ? farbe.text : farbe.blass }
                }
                ToolTip.visible: selbstMaus.containsMouse; ToolTip.delay: 500
                ToolTip.text: st.vonSichAus ? "Ist es eine Weile still, darf sie von sich aus etwas sagen – an"
                                            : "Sie spricht nur, wenn du ihr schreibst – aus"
                MouseArea { id: selbstMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: bruecke.vonSichAusUmschalten() }
            }
            Rectangle {
                id: stimmeKnopf
                visible: st.stimme.da
                width: stimmeText.implicitWidth + 28; height: 38; radius: 19
                color: stimmeMaus.containsMouse ? farbe.flaeche_hoch : farbe.flaeche
                border.color: st.stimme.an ? farbe.cyan : farbe.rand
                Behavior on border.color { ColorAnimation { duration: 200 } }
                Row {
                    id: stimmeText
                    anchors.centerIn: parent
                    spacing: 7
                    Ikon { name: "speaker"; ton: st.stimme.an ? farbe.cyan : farbe.blass; width: 17; height: 17
                           anchors.verticalCenter: parent.verticalCenter; opacity: st.stimme.an ? 1 : 0.6 }
                    T { font.pixelSize: Math.round(13 * schrift.faktor); text: st.stimme.an ? "Stimme an" : "Stimme aus"
                        color: st.stimme.an ? farbe.text : farbe.blass }
                }
                ToolTip.visible: stimmeMaus.containsMouse; ToolTip.delay: 500
                ToolTip.text: "Liest ihre Antworten auf der Bühne mit ihrer Stimme vor"
                MouseArea { id: stimmeMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: bruecke.stimmeUmschalten() }
            }
        }
    }

    // ------------------------------------------------------------------ Bühne: sie selbst
    Item {
        id: buehne
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: untertitel.top
                  topMargin: 6; bottomMargin: 14 }

        Item {
            id: figur
            readonly property real d: Math.max(160, Math.min(buehne.height - 30, buehne.width * 0.5, 470))
            width: d; height: d
            anchors.centerIn: parent
            property real atem: 1
            property real wiegen: 0
            scale: atem * (fenster.lehntSich ? 1.035 : 1)
            transform: Translate { y: figur.wiegen }
            Behavior on scale { NumberAnimation { duration: 380; easing.type: Easing.OutCubic } }
            SequentialAnimation on atem {
                loops: Animation.Infinite
                NumberAnimation { to: 1.014; duration: 2300; easing.type: Easing.InOutSine }
                NumberAnimation { to: 0.994; duration: 2300; easing.type: Easing.InOutSine }
            }
            SequentialAnimation on wiegen {
                running: st.spricht; loops: Animation.Infinite
                NumberAnimation { to: -5; duration: 340; easing.type: Easing.InOutSine }
                NumberAnimation { to: 2; duration: 380; easing.type: Easing.InOutSine }
                onRunningChanged: if (!running) figur.wiegen = 0
            }

            Rectangle {                                    // Schein hinter ihr
                anchors.centerIn: parent
                width: parent.width * 1.18; height: width; radius: width / 2
                color: st.spricht ? farbe.cyan : farbe.lila
                opacity: fenster.hell ? 0.22 : (st.spricht ? 0.5 : 0.32)
                Behavior on opacity { NumberAnimation { duration: 400 } }
                Behavior on color { ColorAnimation { duration: 400 } }
                layer.enabled: true
                layer.effect: MultiEffect { blurEnabled: true; blur: 1.0; blurMax: 64 }
            }
            Canvas {                                       // Glut-Ring, dreht sich, schneller beim Nachdenken
                id: ring
                anchors.fill: parent
                property color a: farbe.cyan
                property color b: farbe.lila
                onAChanged: requestPaint()
                onBChanged: requestPaint()
                onPaint: {
                    var c = getContext("2d")
                    c.reset()
                    var r = width / 2
                    var g = c.createConicalGradient(r, r, 0)
                    g.addColorStop(0.0, a); g.addColorStop(0.33, b); g.addColorStop(0.66, a); g.addColorStop(1.0, b)
                    c.lineWidth = 5
                    c.strokeStyle = g
                    c.beginPath(); c.arc(r, r, r - 3, 0, 2 * Math.PI); c.stroke()
                }
                FrameAnimation {                           // Tempo folgt der Lage ohne Ruck
                    running: true
                    property real tempo: 14
                    onTriggered: {
                        tempo += ((st.denkt ? 165 : 14) - tempo) * Math.min(1, frameTime * 2.5)
                        ring.rotation = (ring.rotation + tempo * frameTime) % 360
                    }
                }
            }

            Item {                                         // Gesicht: Stimmungen blenden weich über, Film beim Sprechen
                id: lagen
                anchors { fill: parent; margins: 9 }
                layer.enabled: true
                visible: false
                property bool obenA: true
                property string zeigt: ""
                Image {
                    id: bildA
                    anchors.fill: parent; fillMode: Image.PreserveAspectCrop
                    asynchronous: true; smooth: true; mipmap: true
                    sourceSize: Qt.size(900, 900)
                    opacity: st.gefuehl ? 0 : lagen.obenA ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 520; easing.type: Easing.InOutQuad } }
                }
                Image {
                    id: bildB
                    anchors.fill: parent; fillMode: Image.PreserveAspectCrop
                    asynchronous: true; smooth: true; mipmap: true
                    sourceSize: Qt.size(900, 900)
                    opacity: st.gefuehl ? 0 : lagen.obenA ? 0 : 1
                    Behavior on opacity { NumberAnimation { duration: 520; easing.type: Easing.InOutQuad } }
                }
                AnimatedImage {
                    id: film
                    anchors.fill: parent; fillMode: Image.PreserveAspectCrop
                    source: st.film
                    playing: st.spricht && st.film !== ""
                    opacity: playing && status === AnimatedImage.Ready ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 400 } }
                }
                AnimatedImage {                            // bewegtes Gefühl: durchsichtige Schleife statt des Bildes
                    anchors.fill: parent; fillMode: Image.PreserveAspectFit
                    source: st.gefuehl || ""
                    scale: 1.28; transformOrigin: Item.Bottom      // gleicht den Bewegungsrand der Schleife aus (gefuehle.FIGUR)
                    playing: source != ""
                    opacity: status === AnimatedImage.Ready && source != "" ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 260 } }
                }
                function zeigen(url) {
                    if (url === zeigt)
                        return
                    zeigt = url
                    if (obenA) bildB.source = url; else bildA.source = url
                    obenA = !obenA
                }
                Connections { target: bruecke; function onGeaendert() { lagen.zeigen(bruecke.stand.bild) } }
                Component.onCompleted: zeigen(st.bild)
            }
            Item {
                id: maske
                anchors.fill: lagen
                layer.enabled: true
                visible: false
                Rectangle { anchors.fill: parent; radius: width / 2; color: "black" }
            }
            Rectangle {                                    // ohne Bild: Anfangsbuchstabe auf dem Glut-Verlauf
                anchors.fill: lagen
                radius: width / 2
                visible: st.bild === ""
                gradient: Gradient {
                    GradientStop { position: 0; color: farbe.cyan }
                    GradientStop { position: 1; color: farbe.lila }
                }
                T { anchors.centerIn: parent; text: (st.name || "?").charAt(0).toUpperCase(); color: "white"
                    font.pixelSize: Math.round(parent.width * 0.42); font.bold: true }
            }
            MultiEffect {
                anchors.fill: lagen
                source: lagen
                visible: st.bild !== ""
                maskEnabled: true
                maskSource: maske
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1.0
            }

            Repeater {                                     // Lichtwellen, wenn eine Antwort kommt
                id: wellen
                model: 3
                Rectangle {
                    id: welle
                    anchors.centerIn: parent
                    width: figur.d; height: width; radius: width / 2
                    color: "transparent"
                    border.width: 3
                    border.color: index === 1 ? farbe.lila : farbe.cyan
                    opacity: 0
                    ParallelAnimation {
                        id: lauf
                        NumberAnimation { target: welle; property: "width"; from: figur.d; to: figur.d * 1.7
                                          duration: 1300; easing.type: Easing.OutCubic }
                        NumberAnimation { target: welle; property: "opacity"; from: 0.85; to: 0; duration: 1300 }
                    }
                    Timer { id: verzoegert; interval: index * 220; onTriggered: lauf.restart() }
                    Connections { target: bruecke; function onWelleKommt() { verzoegert.restart() } }
                }
            }
        }

        Column {                                           // was sie in diesem Zug gemalt hat
            anchors { right: parent.right; rightMargin: 26; verticalCenter: parent.verticalCenter }
            spacing: 12
            Repeater {
                model: st.bilder
                Rectangle {
                    id: karte
                    width: 150; height: 150; radius: 16
                    color: farbe.flaeche
                    border.color: kMaus.containsMouse ? farbe.cyan : farbe.rand
                    border.width: 1.5
                    scale: kMaus.containsMouse ? 1.04 : 1
                    Behavior on scale { NumberAnimation { duration: 160 } }
                    Image {
                        anchors { fill: parent; margins: 6 }
                        source: modelData.url
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true; smooth: true; mipmap: true
                        sourceSize: Qt.size(300, 300)
                    }
                    NumberAnimation on opacity { from: 0; to: 1; duration: 450 }
                    ToolTip.visible: kMaus.containsMouse; ToolTip.delay: 400; ToolTip.text: "Klick öffnet das Bild"
                    MouseArea { id: kMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: bruecke.oeffnen(modelData.pfad) }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Untertitel
    Column {
        id: untertitel
        anchors { horizontalCenter: parent.horizontalCenter; bottom: frage.visible ? frage.top : eingabe.top
                  bottomMargin: 16 }
        width: Math.min(fenster.width - 80, 860)
        spacing: 8
        T {
            width: parent.width
            visible: st.du !== ""
            text: (st.duVon || st.nutzer || "Du") + ": " + st.du
            color: farbe.blass; font.pixelSize: Math.round(14 * schrift.faktor)
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            maximumLineCount: 2
            wrapMode: Text.Wrap
        }
        Rectangle {
            width: parent.width
            height: Math.min(sprechText.implicitHeight + 32, fenster.height * 0.3)
            visible: st.untertitel !== "" || st.denkt
            radius: 20
            color: "transparent"
            Rectangle { anchors.fill: parent; radius: parent.radius; color: farbe.flaeche; opacity: 0.86
                        border.color: farbe.rand }
            Flickable {
                id: blatt
                anchors { fill: parent; margins: 16 }
                contentHeight: sprechText.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                onContentHeightChanged: if (st.denkt) contentY = Math.max(0, contentHeight - height)
                T {
                    id: sprechText
                    width: blatt.width
                    text: st.untertitel !== "" ? st.untertitel : ["●", "●  ●", "●  ●  ●"][lage.punkte - 1]
                    color: st.untertitel !== "" ? farbe.text : farbe.lila
                    textFormat: Text.MarkdownText
                    wrapMode: Text.Wrap
                    font.pixelSize: Math.round(19 * schrift.faktor)
                    lineHeight: 1.15
                    horizontalAlignment: implicitHeight > 60 ? Text.AlignLeft : Text.AlignHCenter
                    onLinkActivated: (l) => { if (l.startsWith("https://")) Qt.openUrlExternally(l) }
                }
                ScrollBar.vertical: ScrollBar { policy: blatt.contentHeight > blatt.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
            }
        }
    }

    // ------------------------------------------------------------------ Nachfrage (Freigabe eines Werkzeugs)
    Rectangle {
        id: frage
        visible: st.frage !== null && st.frage !== undefined
        anchors { horizontalCenter: parent.horizontalCenter; bottom: eingabe.top; bottomMargin: 14 }
        width: Math.min(fenster.width - 80, 760)
        height: frageSpalte.implicitHeight + 32
        radius: 18
        color: farbe.flaeche
        border.color: farbe.lila
        border.width: 1.5
        Column {
            id: frageSpalte
            anchors { fill: parent; margins: 16 }
            spacing: 10
            T { width: parent.width; text: "❓ " + (frage.visible ? st.frage.text : ""); wrapMode: Text.Wrap; font.bold: true }
            T {
                width: parent.width
                visible: frage.visible && st.frage.vorschau !== ""
                text: frage.visible ? st.frage.vorschau : ""
                color: farbe.dim; font.pixelSize: Math.round(12 * schrift.faktor); font.family: "Consolas"
                wrapMode: Text.WrapAnywhere; maximumLineCount: 8; elide: Text.ElideRight
            }
            Flow {
                width: parent.width
                spacing: 8
                Repeater {
                    model: frage.visible ? st.frage.optionen : []
                    Rectangle {
                        width: oText.implicitWidth + 28; height: 36; radius: 18
                        color: oMaus.containsMouse ? farbe.flaeche_hoch : farbe.flaeche_hell
                        border.color: index === 0 ? farbe.cyan : farbe.rand
                        T { id: oText; anchors.centerIn: parent; text: modelData.text; font.pixelSize: Math.round(13 * schrift.faktor) }
                        MouseArea { id: oMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: bruecke.antworten(st.frage.id, modelData.wert) }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Eingabe als Pille
    Rectangle {
        id: eingabe
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 22 }
        width: Math.min(fenster.width - 80, 760)
        height: 58
        radius: 29
        color: farbe.flaeche_hell
        border.width: feld.activeFocus ? 2 : 1
        border.color: feld.activeFocus ? farbe.cyan : farbe.rand
        Behavior on border.color { ColorAnimation { duration: 200 } }
        TextField {
            id: feld
            anchors { left: parent.left; right: los.left; verticalCenter: parent.verticalCenter
                      leftMargin: 24; rightMargin: 10 }
            placeholderText: st.name ? "Sag " + st.name + " etwas …" : "Sag etwas …"
            placeholderTextColor: farbe.blass
            color: farbe.text
            font.family: schrift.familie
            font.pixelSize: Math.round(16 * schrift.faktor)
            background: null
            enabled: st.verbunden
            focus: true
            onTextEdited: { fenster.lehntSich = true; ruhe.restart(); bruecke.tippt() }
            onAccepted: fenster.schicken()
        }
        Timer { id: ruhe; interval: 1400; onTriggered: fenster.lehntSich = false }
        Rectangle {
            id: los
            anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
            width: 42; height: 42; radius: 21
            readonly property bool stopp: st.denkt || st.spricht
            color: losMaus.containsMouse ? Qt.lighter(farbe.cyan, 1.12) : farbe.cyan
            scale: losMaus.pressed ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: 110 } }
            Ikon { anchors.centerIn: parent; name: los.stopp ? "stop" : "arrowUp"; ton: "white"; width: 20; height: 20 }
            ToolTip.visible: losMaus.containsMouse; ToolTip.delay: 500
            ToolTip.text: los.stopp ? "Anhalten (Esc)" : "Senden (Enter)"
            MouseArea { id: losMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: los.stopp ? bruecke.stoppen() : fenster.schicken() }
        }
    }

    function schicken() {
        if (feld.text.trim() === "" || st.denkt)
            return
        bruecke.sagen(feld.text)
        feld.text = ""
        fenster.lehntSich = false
    }

    // ------------------------------------------------------------------ Hinweise oben
    Rectangle {
        id: toast
        property string art: "info"
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 18 }
        width: Math.min(toastText.implicitWidth + 36, fenster.width - 260)
        height: toastText.implicitHeight + 20
        radius: 14
        color: farbe.flaeche
        border.color: art === "error" ? farbe.fehler : (art === "warn" ? farbe.warn : farbe.rand)
        opacity: 0
        visible: opacity > 0
        T { id: toastText; anchors.centerIn: parent; width: Math.min(implicitWidth, fenster.width - 296)
            wrapMode: Text.Wrap; font.pixelSize: Math.round(13 * schrift.faktor) }
        Behavior on opacity { NumberAnimation { duration: 250 } }
        Timer { id: toastWeg; interval: 6000; onTriggered: toast.opacity = 0 }
        Connections {
            target: bruecke
            function onHinweisKommt(text, art) {
                if (text === "") return
                toastText.text = (art === "error" ? "✗  " : art === "warn" ? "⚠  " : "") + text
                toast.art = art
                toast.opacity = 1
                toastWeg.restart()
            }
        }
    }
}
