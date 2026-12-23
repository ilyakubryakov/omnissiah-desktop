pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "WeatherLogic.js" as Forecast

// Read the shared forecast. The timeline samples every other hour,
// preserving the provider's local time and leaving room for six labels.
ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.space2
    readonly property var hours: Weather.hours.filter((hour, i) => i % 2 === 0)
    readonly property var days: (Weather.data.daily || []).filter(d => d.date >= Weather.localHour.slice(0, 10)
        && Number.isFinite(d.tempMin) && Number.isFinite(d.tempMax)).slice(0, 3)
    readonly property real low: days.length ? Math.min(...days.map(d => d.tempMin)) : 0
    readonly property real high: days.length ? Math.max(...days.map(d => d.tempMax)) : 0
    readonly property real span: Math.max(1, high - low)

    RowLayout {
        Layout.fillWidth: true
        UiLabel { text: Weather.location || "Weather"; font.weight: Font.DemiBold }
        UiLabel {
            Layout.fillWidth: true
            text: Weather.loading ? "Updating…" : Weather.error ? "Update failed" : Weather.stale ? "Out of date"
                : Weather.checkedAt ? "Open-Meteo · " + Qt.formatTime(new Date(Weather.checkedAt), "HH:mm") : "No forecast"
            color: Weather.error || Weather.stale ? Colors.yellow : Colors.muted
            font.pixelSize: Shared.DesktopStyle.textCaption
            horizontalAlignment: Text.AlignRight
        }
        UiButton {
            subtle: true
            size: "small"
            glyph: "\u{F0450}"
            Accessible.name: "Refresh forecast"
            enabled: !Weather.loading
            onClicked: Weather.refresh()
        }
    }

    RowLayout {
        Layout.fillWidth: true
        UiLabel {
            Layout.fillWidth: true
            text: Weather.now || "--"
            font.pixelSize: Shared.DesktopStyle.px(48)
        }
        UiIcon { text: Weather.glyph(Weather.code, Weather.isDay); size: Shared.DesktopStyle.iconLarge; color: Colors.accent }
        ColumnLayout {
            spacing: Shared.DesktopStyle.space1
            UiLabel { text: Weather.description(Weather.code); font.pixelSize: Shared.DesktopStyle.textLabel }
            UiLabel {
                visible: Number.isFinite(Weather.current.feelsLike)
                text: "Feels like " + Forecast.roundTemp(Weather.current.feelsLike)
                color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.textSmall
            }
        }
    }

    Item {
        id: timeline
        Layout.fillWidth: true
        Layout.fillHeight: true
        readonly property real slotWidth: width / Math.max(1, root.hours.length)
        readonly property var temperatures: root.hours.map(h => h.temp).filter(t => Number.isFinite(t))
        readonly property real cold: temperatures.length ? Math.min(...temperatures) : 0
        readonly property real hot: temperatures.length ? Math.max(...temperatures) : 0
        readonly property int header: Shared.DesktopStyle.px(24)
        readonly property int footer: Shared.DesktopStyle.px(22)
        function ordinate(temp) {
            const ratio = Number.isFinite(temp) && hot > cold ? (hot - temp) / (hot - cold) : 0.5
            return header + ratio * Math.max(0, height - header - footer)
        }

        Canvas {
            id: chart
            anchors.fill: parent
            readonly property color ink: Colors.accent
            readonly property var points: root.hours.map((hour, i) => Qt.point(
                (i + 0.5) * timeline.slotWidth, timeline.ordinate(hour.temp)))
            onInkChanged: requestPaint()
            onPointsChanged: requestPaint()
            onPaint: {
                const ctx = getContext("2d")
                ctx.reset()
                if (points.length < 2 || timeline.temperatures.length !== points.length) return
                ctx.beginPath()
                ctx.moveTo(0, points[0].y)
                ctx.lineTo(points[0].x, points[0].y)
                for (let i = 1; i < points.length; ++i) {
                    const a = points[i - 1], b = points[i], mid = (a.x + b.x) / 2
                    ctx.bezierCurveTo(mid, a.y, mid, b.y, b.x, b.y)
                }
                ctx.lineTo(width, points[points.length - 1].y)
                ctx.lineWidth = Shared.DesktopStyle.gapHair
                ctx.strokeStyle = ink
                ctx.stroke()
                ctx.lineTo(width, height)
                ctx.lineTo(0, height)
                ctx.closePath()
                const fill = ctx.createLinearGradient(0, timeline.header, 0, height)
                fill.addColorStop(0, Qt.alpha(ink, 0.32))
                fill.addColorStop(1, Qt.alpha(ink, 0))
                ctx.fillStyle = fill
                ctx.fill()
            }
        }
        Repeater {
            model: root.hours
            Item {
                id: hour
                required property int index
                required property var modelData
                x: index * timeline.slotWidth
                width: timeline.slotWidth
                height: timeline.height
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: timeline.ordinate(hour.modelData.temp) - timeline.header
                    spacing: Shared.DesktopStyle.gapHair
                    UiIcon { text: Weather.glyph(hour.modelData.code, hour.modelData.day); color: Colors.accent }
                    UiLabel {
                        anchors.verticalCenter: parent.verticalCenter
                        text: Forecast.roundTemp(hour.modelData.temp) || "--"
                        font.pixelSize: Shared.DesktopStyle.textCaption
                    }
                }
                UiLabel {
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom }
                    text: hour.modelData.time.slice(11, 16)
                    color: hour.index === 0 ? Colors.foreground : Colors.muted
                    font.pixelSize: Shared.DesktopStyle.textCaption
                }
            }
        }
        UiLabel {
            anchors.centerIn: parent
            visible: !root.hours.length
            text: "Hourly forecast unavailable"
            color: Colors.muted
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.preferredHeight: Shared.DesktopStyle.px(28)
        UiLabel {
            text: Number.isFinite(root.hours[0]?.rain) ? "Rain " + root.hours[0].rain + "%" : ""
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.textSmall
        }
        Item { Layout.fillWidth: true }
        UiLabel {
            text: Number.isFinite(Weather.current.windMs) ? "Wind " + Math.round(Weather.current.windMs) + " m/s" : ""
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.textSmall
        }
        Item { Layout.fillWidth: true }
        UiLabel {
            text: Weather.sun ? (Weather.sunrise ? "Sunrise " : "Sunset ") + Weather.sun : ""
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.textSmall
        }
    }

    Repeater {
        model: root.days
        RowLayout {
            id: day
            required property var modelData
            Layout.fillWidth: true
            Layout.preferredHeight: Shared.DesktopStyle.px(24)
            spacing: Shared.DesktopStyle.space2
            UiLabel {
                Layout.preferredWidth: Shared.DesktopStyle.px(66)
                text: day.modelData.date === Weather.localHour.slice(0, 10) ? "Today" : Forecast.weekday(day.modelData.date)
                font.pixelSize: Shared.DesktopStyle.textLabel
            }
            UiIcon { text: Weather.glyph(day.modelData.code, 1); color: Colors.accent }
            UiLabel {
                Layout.preferredWidth: Shared.DesktopStyle.px(36)
                horizontalAlignment: Text.AlignRight
                text: Forecast.roundTemp(day.modelData.tempMin)
                font.pixelSize: Shared.DesktopStyle.textLabel
                color: Colors.muted
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Shared.DesktopStyle.px(5)
                radius: height / 2
                color: Qt.alpha(Colors.accent, 0.16)
                Rectangle {
                    height: parent.height
                    radius: height / 2
                    color: Colors.accent
                    x: Math.max(0, parent.width - height) * (day.modelData.tempMin - root.low) / root.span
                    width: height + Math.max(0, parent.width - height) * (day.modelData.tempMax - day.modelData.tempMin) / root.span
                }
            }
            UiLabel {
                Layout.preferredWidth: Shared.DesktopStyle.px(36)
                text: Forecast.roundTemp(day.modelData.tempMax)
                font.pixelSize: Shared.DesktopStyle.textLabel
            }
        }
    }
}
