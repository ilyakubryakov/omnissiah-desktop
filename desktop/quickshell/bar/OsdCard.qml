import QtQuick
import "../shared" as Shared
import "GlyphMetrics.js" as GlyphMetrics
import "OsdLogic.js" as Logic

Rectangle {
    id: card
    property string kind: "Output"
    property real level: 0
    property bool muted: false
    property bool animated: false

    readonly property int pad: Shared.DesktopStyle.space4
    readonly property int gap: Shared.DesktopStyle.space4
    readonly property int barWidth: Shared.DesktopStyle.px(160)
    readonly property int iconPixelSize: Shared.DesktopStyle.iconLarge
    readonly property string glyph: Logic.glyphFor(kind, level, muted)
    readonly property string valueLabel: Logic.formatValue(level, muted)
    readonly property real progress: Logic.progressRatio(level, muted)

    readonly property int iconColumnWidth: {
        let w = iconPixelSize
        for (let i = 0; i < Logic.ALL_GLYPHS.length; i++) {
            const m = GlyphCache.measure(Colors.iconFont, iconPixelSize, Logic.ALL_GLYPHS[i])
            if (m && m.width > 0) w = Math.max(w, Math.ceil(m.width / GlyphMetrics.METRICS_SCALE))
        }
        return w
    }
    readonly property int valueColumnWidth: Math.ceil(Math.max(maxValueMetrics.advanceWidth, offValueMetrics.advanceWidth))
    readonly property int rowContentWidth: iconColumnWidth + gap + barWidth + gap + valueColumnWidth
    readonly property int rowContentHeight: Math.max(Math.ceil(iconPixelSize * 1.2), Math.ceil(maxValueMetrics.height))

    implicitWidth: 2 * Shared.DesktopStyle.stroke + 2 * pad + rowContentWidth
    implicitHeight: 2 * Shared.DesktopStyle.stroke + 2 * pad + rowContentHeight
    color: ShellLayout.glassPopups
        ? Qt.rgba(Colors.background.r, Colors.background.g, Colors.background.b, 0.84)
        : Colors.background
    radius: Shared.DesktopStyle.radiusCard
    border.color: Colors.windowOutline
    border.width: Shared.DesktopStyle.stroke

    TextMetrics { id: maxValueMetrics; font: valueText.font; text: "888%" }
    TextMetrics { id: offValueMetrics; font: valueText.font; text: "Off" }

    Row {
        anchors.centerIn: parent
        spacing: card.gap

        Item {
            width: card.iconColumnWidth
            height: card.rowContentHeight
            UiIcon {
                anchors.centerIn: parent
                width: parent.width
                height: parent.height
                text: card.glyph
                size: card.iconPixelSize
                color: card.muted ? Colors.statusUrgent : Colors.foreground
            }
        }

        Rectangle {
            width: card.barWidth
            height: Shared.DesktopStyle.px(6)
            radius: height / 2
            anchors.verticalCenter: parent.verticalCenter
            color: Colors.lightBackground
            clip: true

            Rectangle {
                anchors.left: parent.left
                height: parent.height
                radius: parent.radius
                width: parent.width * card.progress
                color: card.muted ? Colors.statusUrgent : Colors.accent

                Behavior on width {
                    enabled: card.animated
                    NumberAnimation {
                        duration: Shared.DesktopStyle.glide
                        easing.type: Easing.BezierSpline
                        easing.bezierCurve: Shared.DesktopStyle.easeOut
                    }
                }
            }
        }

        Text {
            id: valueText
            width: card.valueColumnWidth
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignRight
            textFormat: Text.PlainText
            text: card.valueLabel
            color: card.muted ? Colors.statusUrgent : Colors.foreground
            font.family: Colors.textFont
            font.pixelSize: Shared.DesktopStyle.textTitle
            font.weight: Font.DemiBold
            font.features: ({ "tnum": 1 })
            elide: Text.ElideRight
            maximumLineCount: 1
        }
    }
}
