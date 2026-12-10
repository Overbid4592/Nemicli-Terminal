import QtQuick

// Knopf, der beim Drücken eine Welle vom Klickpunkt aus schickt. Enter/Leertaste lösen ihn aus.
Rectangle {
    id: knopf
    property string text
    property color grundfarbe: farbe.blase_a
    signal geklickt()
    implicitWidth: Math.max(140, beschriftung.implicitWidth + 44)
    implicitHeight: 46
    radius: rund.mittel
    clip: true
    activeFocusOnTab: true
    opacity: enabled ? 1 : 0.45
    color: maus.containsMouse && enabled ? Qt.lighter(grundfarbe, 1.25) : grundfarbe
    border.width: activeFocus ? 2 : 0
    border.color: farbe.text
    Behavior on color { ColorAnimation { duration: 160 } }

    T { id: beschriftung; anchors.centerIn: parent; text: knopf.text; font.bold: true }
    Rectangle {
        id: welle
        width: 20; height: 20; radius: 10
        color: "white"; opacity: 0
    }
    ParallelAnimation {
        id: wellenLauf
        NumberAnimation { target: welle; property: "scale"; from: 0.2; to: 24; duration: 550; easing.type: Easing.OutCubic }
        NumberAnimation { target: welle; property: "opacity"; from: 0.35; to: 0; duration: 550 }
    }
    function ausloesen(x, y) {
        welle.x = x - 10
        welle.y = y - 10
        wellenLauf.restart()
        geklickt()
    }
    MouseArea {
        id: maus
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: (m) => knopf.ausloesen(m.x, m.y)
    }
    Keys.onReturnPressed: ausloesen(width / 2, height / 2)
    Keys.onEnterPressed: ausloesen(width / 2, height / 2)
    Keys.onSpacePressed: ausloesen(width / 2, height / 2)
}
