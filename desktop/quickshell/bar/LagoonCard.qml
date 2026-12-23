pragma ComponentBehavior: Bound
import QtQuick
import "LagoonLogic.js" as Lagoon
import "../shared" as Shared

// A single renderer for the desktop, the scaled layout and the gallery.
DesktopWidgetSurface {
    id: card
    property string wallpaper: ""
    property var cal: null
    property bool preview: false
    signal openPanel(string page)
    enabled: !preview
    Loader {
        id: content
        anchors.centerIn: parent
        width: card.design - Shared.DesktopStyle.space8
        height: width
        scale: Math.min(card.width, card.height) / card.design
        sourceComponent: {
            const tool = Lagoon.toolId(card.kind)
            if (tool === "today") return agendaSample
            if (tool === "visualizer") return spectrumSample
            if (tool) return desktopTool
            switch (card.kind) {
            case "controls": return controls
            case "calendar": return calendar
            case "weather": return weather
            case "media": return media
            case "vitals": case "batteries": case "network": case "storage":
            case "bluetooth": case "workspaces": case "performance": case "audio": return system
            case "tasks": case "notes": case "timers": case "upnext": case "countdown":
            case "attention": case "deliveries": case "focus": return today
            case "clock": case "world": case "day": case "digital": case "vinyl": case "photo": return time
            default: return detail
            }
        }
    }
    // Gallery samples never start real feeds or run animations.
    // DesktopCards hosts the interactive desktop tools on the main screen.
    Component {
        id: agendaSample
        DesktopTodayCard {
            lockInset: 0
            actionsEnabled: false
            calendarReady: true
            calendarStale: false
            feed: ({next: {title: "Team sync", minutes: 15},
                events: [{title: "Team sync", start: "2026-01-05T10:00:00"},
                         {title: "Planning", start: "2026-01-05T11:30:00"}]})
        }
    }
    Component {
        id: spectrumSample
        Item {
            Row {
                anchors.centerIn: parent
                height: parent.height
                spacing: Shared.DesktopStyle.space1
                Repeater {
                    model: [14, 34, 24, 50, 80, 46, 60, 38, 18, 30, 65, 50, 22, 38, 18]
                    Rectangle {
                        required property int modelData
                        anchors.verticalCenter: parent.verticalCenter
                        width: Shared.DesktopStyle.px(16)
                        height: Shared.DesktopStyle.px(modelData * 3)
                        radius: width / 2
                        color: Colors.mix(Colors.accent, Colors.foreground, modelData / 100)
                    }
                }
            }
        }
    }
    Component {
        id: desktopTool
        Item {
            readonly property var entry: Lagoon.catalog.find(item => item.id === card.kind)
            UiIcon {
                anchors.centerIn: parent
                anchors.verticalCenterOffset: -Shared.DesktopStyle.space6
                text: String.fromCodePoint(parseInt(parent.entry?.icon || "F072C", 16))
                color: Colors.accent
                size: Shared.DesktopStyle.px(112)
            }
            UiLabel {
                anchors { bottom: parent.bottom; bottomMargin: Shared.DesktopStyle.space8; horizontalCenter: parent.horizontalCenter }
                text: parent.entry?.title || ""
                font.pixelSize: Shared.DesktopStyle.textHeadline
                font.weight: Font.DemiBold
            }
        }
    }
    Component {
        id: controls
        Item {
            LagoonControls {
                discs: card.draft.controlShape === "discs"
                preview: card.preview
                anchors.centerIn: parent
                width: parent.width
                scale: Math.min(1, parent.height / Math.max(1, implicitHeight))
                onOpenPanel: page => card.openPanel(page)
            }
        }
    }
    Component {
        id: calendar
        LagoonCalendar { cal: card.cal; onOpenPanel: page => card.openPanel(page) }
    }
    Component { id: weather; LagoonWeather {} }
    Component {
        id: media
        Item {
            MediaCard {
                anchors.centerIn: parent
                width: parent.width
                player: PanelBriefing.player
                active: !card.preview && pointer.hovered && Shared.PowerState.screenOn && !Shared.StationMode.gaming
                HoverHandler { id: pointer }
            }
        }
    }
    Component {
        id: system
        LagoonSystem { kind: card.kind; preview: card.preview; onOpenPanel: page => card.openPanel(page) }
    }
    Component {
        id: today
        LagoonToday { kind: card.kind; preview: card.preview; cal: card.cal; onOpenPanel: page => card.openPanel(page) }
    }
    Component {
        id: time
        LagoonTime { kind: card.kind; preview: card.preview; wallpaper: card.wallpaper; onOpenPanel: page => card.openPanel(page) }
    }
    Component {
        id: detail
        LagoonDetail { kind: card.kind; preview: card.preview; onOpenPanel: page => card.openPanel(page) }
    }
}
