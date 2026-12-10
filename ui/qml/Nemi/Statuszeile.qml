import QtQuick

// Zeile am unteren Rand; Kinder stehen nebeneinander (z. B. T-Texte).
Rectangle {
    id: zeile
    default property alias inhalt: reihe.data
    implicitHeight: 32
    color: farbe.leiste
    Row {
        id: reihe
        anchors.verticalCenter: parent.verticalCenter
        x: 18
        spacing: 22
    }
}
