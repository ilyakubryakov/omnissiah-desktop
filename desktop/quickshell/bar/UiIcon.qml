import QtQuick
import "../shared" as Shared

Item {
    id: icon
    property alias text: glyph.text
    property alias color: glyph.color
    property real size: Shared.DesktopStyle.iconSmall
    implicitWidth: Math.ceil(size * 1.2)
    implicitHeight: Math.ceil(size * 1.2)
    TextMetrics { id: ink; font: glyph.font; text: glyph.text }
    Text {
        id: glyph
        x: Math.round((icon.width - ink.tightBoundingRect.width) / 2 - ink.tightBoundingRect.x)
        anchors.verticalCenter: parent.verticalCenter
        color: Colors.foreground
        font.family: Colors.iconFont; font.pixelSize: icon.size
    }
}
