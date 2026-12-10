import QtQuick

// Ein/Aus mit federndem Knopf. Leertaste schaltet, wenn er den Fokus hat.
Item {
    id: schalter
    property bool an: false
    property string text
    signal umgeschaltet(bool an)
    implicitWidth: 380
    implicitHeight: 46
    activeFocusOnTab: true

    function umschalten() {
        an = !an
        umgeschaltet(an)
    }

    T { text: schalter.text; anchors.verticalCenter: parent.verticalCenter; width: parent.width - bahn.width - 16; elide: Text.ElideRight }
    Rectangle {
        id: bahn
        width: 58; height: 32; radius: 16
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        color: schalter.an ? farbe.cyan : farbe.flaeche_hoch
        border.width: schalter.activeFocus ? 2 : 0
        border.color: farbe.text
        Behavior on color { ColorAnimation { duration: 220 } }
        Rectangle {
            width: 26; height: 26; radius: 13; y: 3
            x: schalter.an ? bahn.width - width - 3 : 3
            color: "white"
            Behavior on x { SpringAnimation { spring: 4; damping: 0.28 } }
        }
    }
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: schalter.umschalten()
    }
    Keys.onSpacePressed: umschalten()
}
