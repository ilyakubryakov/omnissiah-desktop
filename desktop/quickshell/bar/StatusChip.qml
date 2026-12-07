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
        model: chip.meters
        RowLayout {
            id: meter
            required property var modelData
            required property int index
            spacing: Shared.DesktopStyle.space1
            Layout.leftMargin: index > 0 ? Shared.DesktopStyle.space1 : 0
            ChipGlyph { text: meter.modelData.glyph; color: chip.glyphColor }
            Item {
                implicitWidth: meterText.implicitWidth
                implicitHeight: meterText.implicitHeight
                Text {
                    id: meterText
                    text: meter.modelData.value; color: meter.modelData.color
                    font.family: Colors.textFont; font.pixelSize: chip.labelSize
                    font.features: { "tnum": 1 }
                }
                Rectangle {
                    anchors { left: parent.left; right: parent.right; top: meterText.bottom; topMargin: 1 }
                    height: Shared.DesktopStyle.gapHair; color: Colors.outline
                    Rectangle {
                        height: parent.height; color: meter.modelData.color
                        width: parent.width * Math.max(0, Math.min(1, meter.modelData.fill))
                        Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.normal } }
                    }
                }
            }
        }
    },
    Row {
        visible: chip.dots.length > 0
        spacing: Shared.DesktopStyle.space1
        Repeater {
            model: chip.dots
            Rectangle {
                required property var modelData
                width: chip.dot; height: chip.dot; radius: width / 2
                color: modelData
                Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.normal } }
            }
        }
    },
    Row {
        visible: chip.bars.length > 0
        spacing: Shared.DesktopStyle.gapHair
        Repeater {
            model: chip.bars
            Rectangle {
                required property var modelData
                width: Shared.DesktopStyle.space1; height: Shared.DesktopStyle.px(14)
                radius: Math.min(width / 2, Shared.DesktopStyle.radiusPanel)
                color: Colors.outline
                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width; radius: parent.radius
                    height: Math.max(Shared.DesktopStyle.gapHair, parent.height * Math.max(0, Math.min(1, modelData.value / 100)))
                    color: modelData.color
                    Behavior on height { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
                }
            }
        }
    }
    ]
}
