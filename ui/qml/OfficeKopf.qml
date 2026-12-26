import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Nemi

// Kopfleiste von Nemi Office (office_quick.py): Logo, Reiter, Hell/Dunkel/System, OfficeAI. Daten über `office`.
Rectangle {
    id: kopf
    width: 1400
    height: 50
    color: farbe.leiste
    readonly property var k: office.kopf

    component KopfKnopf: Rectangle {
        id: kk
        property string titel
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
        implicitWidth: kkText.implicitWidth + 20
        implicitHeight: 32
        radius: 8
        color: an ? farbe.flaeche_hoch : (kkMaus.containsMouse ? farbe.flaeche_hell : "transparent")
        scale: kkMaus.pressed ? 0.94 : 1
        Behavior on color { ColorAnimation { duration: 150 } }
        Behavior on scale { NumberAnimation { duration: 110 } }
        T { id: kkText; anchors.centerIn: parent; text: kk.titel; font.pixelSize: Math.round(13 * schrift.faktor); color: kk.an ? farbe.cyan : farbe.text }
        ToolTip.visible: kkMaus.containsMouse && kk.tipp !== ""; ToolTip.delay: 500; ToolTip.text: kk.tipp
        MouseArea { id: kkMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: kk.geklickt() }
    }

    Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: farbe.rand }

    RowLayout {
        anchors { fill: parent; leftMargin: 14; rightMargin: 10 }
        spacing: 8

        Canvas {                                       // „NemiCLI“ im Verlauf Cyan → Lila, folgt dem Farbschema
            id: logo
            property color von: farbe.cyan
            property color bis: farbe.lila
            Layout.preferredWidth: 84
            Layout.preferredHeight: 30
            onVonChanged: requestPaint()
            onBisChanged: requestPaint()
            onPaint: {
                const c = getContext("2d")
                c.reset()
                const g = c.createLinearGradient(0, 0, width, height)
                g.addColorStop(0, von)
                g.addColorStop(1, bis)
                c.fillStyle = g
                c.font = "bold 20px \"" + (schrift.familie || "Segoe UI") + "\""
                c.textBaseline = "middle"
                c.fillText("NemiCLI", 1, height / 2 + 1)
            }
        }
        T { text: "Nemi Office"; font.bold: true; font.pixelSize: Math.round(16 * schrift.faktor) }
        Item { Layout.preferredWidth: 10 }

        ListView {
            id: reiter
            Layout.fillWidth: true
            Layout.fillHeight: true
            orientation: ListView.Horizontal
            spacing: 4
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: kopf.k.reiter
            currentIndex: kopf.k.aktuell
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: Item {
                id: rt
                required property var modelData
                required property int index
                readonly property bool aktiv: index === kopf.k.aktuell
                width: tab.width
                height: reiter.height
                Rectangle {
                    id: tab
                    anchors.verticalCenter: parent.verticalCenter
                    height: 34
                    width: inhalt.implicitWidth + 24
                    radius: 9
                    color: rt.aktiv ? farbe.flaeche_hoch : (rtMaus.containsMouse ? farbe.flaeche_hell : "transparent")
                    Behavior on color { ColorAnimation { duration: 160 } }
                    MouseArea {
                        id: rtMaus
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
                        cursorShape: Qt.PointingHandCursor
                        onClicked: (m) => {
                            if (m.button === Qt.MiddleButton) { if (rt.modelData.schliessbar) office.reiterSchliessen(rt.index) }
                            else office.reiterWaehlen(rt.index)
                        }
                    }
                    Row {
                        id: inhalt
                        x: 12
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 6
                        Image { visible: rt.modelData.bild; source: rt.modelData.bild ? kopf.k.mal : ""
                                width: 18; height: 18; anchors.verticalCenter: parent.verticalCenter }
                        T {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, 210)
                            elide: Text.ElideMiddle
                            text: rt.modelData.titel
                            font.pixelSize: Math.round(13 * schrift.faktor)
                            color: rt.aktiv ? farbe.text : farbe.dim
                        }
                        Rectangle {
                            visible: rt.modelData.schliessbar
                            width: 20; height: 20; radius: 10
                            anchors.verticalCenter: parent.verticalCenter
                            color: zuMaus.containsMouse ? farbe.flaeche_hell : "transparent"
                            T { anchors.centerIn: parent; text: "✕"; font.pixelSize: Math.round(11 * schrift.faktor); color: zuMaus.containsMouse ? farbe.fehler : farbe.blass }
                            MouseArea { id: zuMaus; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: office.reiterSchliessen(rt.index) }
                        }
                    }
                    Rectangle {                        // Akzentstrich unter dem gewählten Reiter
                        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                        height: 2; radius: 1
                        width: rt.aktiv ? parent.width - 18 : 0
                        color: farbe.cyan
                        Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                    }
                }
                ToolTip.visible: rtMaus.containsMouse && rt.modelData.tipp !== ""
                ToolTip.delay: 600
                ToolTip.text: rt.modelData.tipp
            }
        }

        Repeater {
            model: kopf.k.modi
            delegate: KopfKnopf { required property var modelData; titel: modelData.titel; an: kopf.k.modus === modelData.key
                                  tipp: "Office hell, dunkel oder wie Windows (System)"; onGeklickt: office.modusSetzen(modelData.key) }
        }
        Item { Layout.preferredWidth: 6 }
        KopfKnopf { titel: "🔮 OfficeAI"; an: kopf.k.kugel; tipp: "Die OfficeAI-Kugel ein- oder ausblenden"
                    onGeklickt: office.kugelUmschalten() }
    }
}
