import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Rectangle {
    id: root
    property string label: ""
    property var value: null
    property string suffix: "%"
    property string detail: ""
    property color tone: Colors.accent
    property color valueTone: tone
    property bool alertDot: false
    property real minValue: 0
    property real maxValue: 100
    property var history: []
    property bool sparklineSlot: false
    readonly property bool known: typeof value === "number" && isFinite(value) && value >= 0
    readonly property real span: Math.max(1, maxValue - minValue)
    readonly property real fraction: known ? Math.max(0, Math.min(1, (value - minValue) / span)) : 0
    readonly property bool hasSparkline: Array.isArray(history) && history.length >= 2
    Layout.fillWidth: true; Layout.preferredWidth: 1
    implicitHeight: (sparklineSlot || hasSparkline) ? Shared.DesktopStyle.px(94) : Shared.DesktopStyle.px(86)
    radius: Shared.DesktopStyle.radiusSmall
    color: Colors.lightBackground
    ColumnLayout {
        anchors { fill: parent; margins: Shared.DesktopStyle.space3 }
        spacing: Shared.DesktopStyle.space1
        RowLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space1
            Rectangle {
                visible: root.alertDot
                Layout.preferredWidth: Shared.DesktopStyle.px(6)
                Layout.preferredHeight: Shared.DesktopStyle.px(6)
                radius: width / 2
                color: root.tone
            }
            UiLabel { text: root.label; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(12); Layout.fillWidth: true }
            UiLabel {
                text: root.known ? Math.round(root.value) + root.suffix : "--"
                font.pixelSize: Shared.DesktopStyle.textTitle
                color: root.known ? root.valueTone : Colors.muted
            }
        }
        Rectangle {
            Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.px(4); radius: Shared.DesktopStyle.radiusBadge; color: Colors.selection
            Rectangle {
                height: parent.height; radius: Shared.DesktopStyle.radiusBadge; color: root.tone
                width: parent.width * root.fraction
                Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            }
        }
        Canvas {
            id: spark
            visible: root.sparklineSlot || root.hasSparkline
            Layout.fillWidth: true
            implicitHeight: Shared.DesktopStyle.px(14)
            property var samples: root.history
            property color lineColor: root.tone
            property real rangeMin: root.minValue
            property real rangeMax: root.maxValue
            function schedulePaint() {
                if (spark.visible && spark.Window.window && spark.Window.window.visible) spark.requestPaint()
            }
            onVisibleChanged: schedulePaint()
            onSamplesChanged: schedulePaint()
            onLineColorChanged: schedulePaint()
            onRangeMinChanged: schedulePaint()
            onRangeMaxChanged: schedulePaint()
            onWidthChanged: schedulePaint()
            onHeightChanged: schedulePaint()
            Connections {
                target: spark.Window.window
                function onVisibleChanged() { spark.schedulePaint() }
            }
            onPaint: {
                const ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                const data = root.history
                if (!Array.isArray(data) || data.length < 2 || width <= 0 || height <= 0) return
                const lo = root.minValue
                const hi = Math.max(lo + 1, root.maxValue)
                const pad = Shared.DesktopStyle.px(1)
                const h = Math.max(1, height - pad * 2)
                const step = width / Math.max(1, data.length - 1)
                const c = root.tone

                ctx.beginPath()
                for (let i = 0; i < data.length; i++) {
                    const f = Math.max(0, Math.min(1, (data[i] - lo) / (hi - lo)))
                    const x = i * step
                    const y = pad + h * (1 - f)
                    if (i === 0) ctx.moveTo(x, y)
                    else ctx.lineTo(x, y)
                }
                ctx.lineTo((data.length - 1) * step, height)
                ctx.lineTo(0, height)
                ctx.closePath()
                ctx.fillStyle = Qt.rgba(c.r, c.g, c.b, 0.16)
                ctx.fill()

                ctx.beginPath()
                for (let i = 0; i < data.length; i++) {
                    const f = Math.max(0, Math.min(1, (data[i] - lo) / (hi - lo)))
                    const x = i * step
                    const y = pad + h * (1 - f)
                    if (i === 0) ctx.moveTo(x, y)
                    else ctx.lineTo(x, y)
                }
                ctx.strokeStyle = c
                ctx.lineWidth = Math.max(1, Shared.DesktopStyle.px(1.5))
                ctx.lineJoin = "round"
                ctx.stroke()
            }
        }
        UiLabel {
            text: root.detail || (root.known ? "" : "Unavailable")
            visible: text !== ""
            font.pixelSize: Shared.DesktopStyle.px(10)
            color: Colors.muted
            Layout.fillWidth: true
            elide: Text.ElideRight
            maximumLineCount: 1
        }
    }
}
