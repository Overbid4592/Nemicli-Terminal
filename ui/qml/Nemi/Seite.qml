import QtQuick

// Eine von mehreren Seiten an derselben Stelle: die aktive gleitet herein, die anderen blenden aus.
Item {
    id: seite
    property int nummer
    property int aktuell
    readonly property bool aktiv: aktuell === nummer
    property real versatz: aktiv ? 0 : (aktuell > nummer ? -50 : 50)
    anchors.fill: parent
    opacity: aktiv ? 1 : 0
    visible: opacity > 0.01
    enabled: aktiv
    transform: Translate { x: seite.versatz }
    Behavior on opacity { NumberAnimation { duration: 320 } }
    Behavior on versatz { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
}
