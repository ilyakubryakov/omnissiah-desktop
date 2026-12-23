pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

RowLayout {
    id: root
    required property var barWindow
    readonly property bool vertical: !!(barWindow && barWindow.vertical)
    property bool roomy: false
    property bool compact: false
    property bool currentOnly: false
    property bool quiet: false
    function activate() { weatherSeg.activate() }
    spacing: 0
    Layout.fillHeight: !vertical
    BarCluster {
        id: nowCluster
        quiet: root.quiet && !root.currentOnly && !root.compact
        Seg {
            id: weatherSeg
            glyph: Weather.glyph(Weather.code, Weather.isDay)
            label: root.vertical || root.compact ? "" : Weather.now
                ? Weather.now + (!root.currentOnly && Weather.next !== "" && nowCluster.expanded ? " → " + Weather.next : "") : "--"
            Accessible.name: label || ("Weather " + (Weather.now || ""))
            onClicked: weatherPopup.togglePinned()
        }
        Seg {
            id: sunSeg
            onClicked: weatherPopup.togglePinned()
            visible: !root.vertical && !root.compact && !root.currentOnly && Weather.sun !== "" && nowCluster.expanded
            glyph: Weather.sunrise ? "\u{F059C}" : "\u{F059B}"
            label: Weather.sun
        }
    }
    BarCluster {
        HoverHandler { id: daysHover; enabled: root.roomy && Weather.nextDays.length > 0; blocking: false }
        Repeater {
            model: root.roomy ? Weather.nextDays : []
            Seg {
                id: day
                required property var modelData
                glyph: Weather.glyph(modelData.code, 1)
                label: modelData.weekday
                Accessible.name: label + " " + modelData.high + "/" + modelData.low
                onClicked: weatherPopup.togglePinned()
                extras: Row {
                    UiLabel { text: day.modelData.high + "/"; font.pixelSize: Math.max(Shared.DesktopStyle.textLabel, Colors.fontSize) }
                    UiLabel { text: day.modelData.low; font.pixelSize: Math.max(Shared.DesktopStyle.textLabel, Colors.fontSize); color: Colors.muted }
                }
            }
        }
    }
    BarPopup {
        id: weatherPopup
        anchorItem: weatherSeg; barWindow: root.barWindow; above: root.barWindow.edge === "bottom"
        cardWidth: Shared.DesktopStyle.cardWide
        triggerHovered: weatherSeg.hovered || sunSeg.hovered || daysHover.hovered
        onOpenedChanged: if (opened && (Weather.stale || Weather.checkedAt === 0 || Weather.error !== "")) Weather.refresh()
        WeatherCard { Layout.fillWidth: true }
    }
}
