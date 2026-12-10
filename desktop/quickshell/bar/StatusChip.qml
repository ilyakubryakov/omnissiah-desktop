pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Seg {
    id: chip
    property string value
    property color valueColor: Colors.foreground
    property var dots: []
    property var meters: []
    property var bars: []
    tint: "transparent"
    label: value
    labelColor: valueColor
    tabular: true
    readonly property int labelSize: Math.max(Shared.DesktopStyle.textLabel, Colors.fontSize)
    readonly property int dot: Shared.DesktopStyle.px(7)

    extras: [
    Repeater {
        model: chip.meters.length
        RowLayout {
            id: meter
            required property int index
            readonly property var entry: chip.meters[index] || ({glyph: "", value: "", fill: 0, color: Colors.foreground})
            spacing: Shared.DesktopStyle.space1
            Layout.leftMargin: index > 0 ? Shared.DesktopStyle.space1 : 0
            ChipGlyph { text: meter.entry.glyph; color: chip.glyphColor }
            QuotaBlocks { Layout.alignment: Qt.AlignVCenter; fill: meter.entry.fill }
            Text {
                text: meter.entry.value; color: meter.entry.color
                font.family: Colors.textFont; font.pixelSize: chip.labelSize
                font.features: { "tnum": 1 }
            }
        }
    },
    Row {
        visible: chip.dots.length > 0
        spacing: Shared.DesktopStyle.space1
        Repeater {
            model: chip.dots.length
            Rectangle {
                required property int index
                width: chip.dot; height: chip.dot; radius: width / 2
                color: chip.dots[index] ?? Colors.muted
                Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast; easing.type: Easing.OutCubic } }
            }
        }
    },
    Row {
        visible: chip.bars.length > 0
        spacing: Shared.DesktopStyle.gapHair
        Repeater {
            model: chip.bars.length
            Rectangle {
                required property int index
                readonly property var entry: chip.bars[index] || ({value: 0, color: Colors.accent})
                width: Shared.DesktopStyle.space1; height: Shared.DesktopStyle.px(14)
                radius: Math.min(width / 2, Shared.DesktopStyle.radiusPanel)
                color: Colors.outline
                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width; radius: parent.radius
                    height: Math.max(Shared.DesktopStyle.gapHair, parent.height * Math.max(0, Math.min(1, parent.entry.value / 100)))
                    color: parent.entry.color
                    Behavior on height { NumberAnimation { duration: Shared.DesktopStyle.fast; easing.type: Easing.OutCubic } }
                }
            }
        }
    }
    ]
}
