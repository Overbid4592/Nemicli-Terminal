import QtQuick
import QtQuick.Effects

// Rundes Bild im Glut-Ring (Verlauf cyan → lila). `bereit` sagt, ob das Bild geladen ist – ohne Bild zeigt der
// Aufrufer sein eigenes Zeichen. Ein neues Bild blendet weich über.
Item {
    id: portraet
    property string url
    property real ring: 2
    readonly property bool bereit: bild.status === Image.Ready && url !== ""
    implicitWidth: 40
    implicitHeight: 40

    Rectangle {                                    // Glut-Ring
        anchors.fill: parent
        radius: width / 2
        visible: portraet.bereit
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: farbe.cyan }
            GradientStop { position: 1; color: farbe.lila }
        }
    }
    Rectangle {
        anchors { fill: parent; margins: portraet.ring }
        radius: width / 2
        visible: portraet.bereit
        color: farbe.flaeche_hoch
    }
    Image {
        id: bild
        anchors { fill: parent; margins: portraet.ring }
        source: portraet.url
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        smooth: true
        mipmap: true
        sourceSize: Qt.size(Math.max(64, width * 2), Math.max(64, height * 2))
        visible: false
    }
    Item {
        id: maske
        anchors.fill: bild
        layer.enabled: true
        visible: false
        Rectangle { anchors.fill: parent; radius: width / 2; color: "black" }
    }
    MultiEffect {
        anchors.fill: bild
        source: bild
        visible: portraet.bereit
        maskEnabled: true
        maskSource: maske
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1.0
        opacity: portraet.bereit ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }
    }
}
