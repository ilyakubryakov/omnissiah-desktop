pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

// The same view is used on the desktop, in the panel popup and in the editor.
Item {
    id: root
    required property var spec
    property string nativeGlyph: ""
    property bool critical: false
    readonly property var sample: WidgetData.reading(spec?.source)
    readonly property real maximum: Widgets.sources[spec?.source]?.[3] ?? 100
    readonly property bool binary: maximum === 1
    readonly property string valueText: sample.value === null ? "Unavailable"
        : spec?.source === "updates" ? (sample.value ? "Due" : "Not due")
        : binary ? sample.value ? "Failure" : "OK" : Math.round(sample.value * 10) / 10 + sample.unit
    readonly property color ink: critical ? Colors.statusUrgent : Colors.accent
    readonly property bool roomy: height >= Shared.DesktopStyle.px(78)
    readonly property string caption: !spec ? "" : spec.threshold === null ? "Alerts off"
        : spec.source === "updates" ? "Alert when due" : binary ? "Alert on failure" : (spec.source === "battery" ? "≤ " : "≥ ") + spec.threshold + sample.unit
    clip: true
    implicitHeight: Shared.DesktopStyle.px(100)
    Accessible.role: Accessible.StaticText
    Accessible.name: (spec?.name ?? "") + " " + valueText + (critical ? " Critical" : "")
    ColumnLayout {
        anchors.fill: parent
        spacing: Shared.DesktopStyle.space1
        RowLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2
            WidgetIcon {
                symbol: Widgets.glyph(root.spec, root.nativeGlyph)
                color: root.ink
                size: Shared.DesktopStyle.iconMedium
            }
            UiLabel {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: root.spec?.name ?? ""
                font.weight: Font.DemiBold
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
            }
            UiLabel {
                visible: !root.roomy
                text: root.valueText
                color: root.ink
                font.pixelSize: Shared.DesktopStyle.textSmall
            }
        }
        RowLayout {
            visible: root.roomy
            Layout.fillWidth: true
            UiLabel {
                text: root.valueText
                font.pixelSize: Shared.DesktopStyle.textTitle
                font.weight: Font.DemiBold
                color: root.ink
            }
            UiLabel {
                Layout.fillWidth: true
                text: (root.critical ? "Critical · " : "") + root.caption
                horizontalAlignment: Text.AlignRight
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                color: root.critical ? root.ink : Colors.muted
                font.pixelSize: Shared.DesktopStyle.textCaption
            }
        }
        Rectangle {
            visible: root.spec?.view === "meter"
            Layout.fillWidth: true
            implicitHeight: Shared.DesktopStyle.space2
            color: Colors.controlFill
            radius: height / 2
            Rectangle {
                height: parent.height
                width: parent.width * Math.min(1, (root.sample.value ?? 0) / root.maximum)
                radius: parent.radius
                color: root.ink
            }
        }
        Item {
            id: chart
            visible: root.spec?.view === "trend"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Shared.DesktopStyle.space3
            readonly property var points: root.sample.history.length || root.sample.value === null
                ? root.sample.history : [root.sample.value]
            readonly property real step: width / 24
            Repeater {
                model: chart.visible ? 24 : 0
                Rectangle {
                    required property int index
                    readonly property real level: chart.points[index + chart.points.length - 24] ?? -1
                    x: Math.round(index * chart.step)
                    anchors.bottom: parent.bottom
                    width: Math.max(0, Math.round((index + 1) * chart.step) - x - Shared.DesktopStyle.gapHair)
                    height: Math.max(Shared.DesktopStyle.stroke, chart.height * Math.min(1, level / root.maximum))
                    color: level < 0 ? Colors.controlFill : root.ink
                }
            }
        }
    }
}
