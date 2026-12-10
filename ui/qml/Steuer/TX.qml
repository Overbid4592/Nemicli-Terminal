import QtQuick
import Nemi

// Text im Controllcenter: `gr` ist die Größe bei Faktor 1 – sie wächst mit A−/A+ (schrift.faktor).
T {
    property real gr: 14
    font.pixelSize: Math.round(gr * schrift.faktor)
}
