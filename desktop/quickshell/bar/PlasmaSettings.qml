pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

ColumnLayout {
    id: root
    property string tab: "panel"
    spacing: Shared.DesktopStyle.space6
    readonly property int sliderWidth: Shared.DesktopStyle.px(300)

    readonly property var toggleableInline: [
        { id: "notebook", title: "Notebook & meetings" },
        { id: "shelf", title: "Shelf drop zone" },
        { id: "tools", title: "Desktop tools" },
        { id: "controls", title: "Control Center" },
        { id: "network", title: "Network" },
        { id: "volume", title: "Audio output" },
        { id: "microphone", title: "Microphone" },
        { id: "notifications", title: "Notifications" },
        { id: "doctor", title: "OniNix Doctor" },
        { id: "updates", title: "System updates" },
        { id: "resources", title: "CPU / RAM / GPU" },
        { id: "ai", title: "AI quotas" },
        { id: "media", title: "Media player" },
        { id: "weather", title: "Weather" },
        { id: "capture", title: "Capture" }
    ]

    SettingsGroup {
        visible: root.tab === "panel"
        title: "Plasma panel"
        footer: "De-float on maximize smoothly docks the floating Breeze panel flush to the screen edge whenever a maximized or tiled window touches it."

        SettingsRow {
            title: "Position"
            Segmented {
                model: [{ id: "bottom", title: "Bottom" }, { id: "top", title: "Top" }, { id: "left", title: "Left" }]
                current: ShellLayout.plasmaEdge
                onChosen: id => ShellLayout.change(["plasma-edge", id])
            }
        }
        SettingsRow {
            title: "Panel width"
            subtitle: "Applies when Floating panel is enabled"
            enabled: ShellLayout.plasmaFloating
            Segmented {
                model: [{ id: "fill", title: "Fill width" }, { id: "fit", title: "Fit content" }]
                current: ShellLayout.plasmaWidth
                onChosen: id => ShellLayout.change(["plasma-width", id])
            }
        }
        SettingsRow {
            title: "Panel height"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 32; to: 60; stepSize: 2
                value: ShellLayout.plasmaHeight
                format: v => Math.round(v) + " px"
                onCommitted: v => ShellLayout.change(["plasma-height", String(Math.round(v))])
            }
        }
        SettingsRow {
            title: "Floating panel"
            subtitle: "Breeze inset capsule with rounded corners"
            UiSwitch {
                name: "Floating panel"
                checked: ShellLayout.plasmaFloating
                onToggled: on => ShellLayout.change(["plasma-floating", on ? "on" : "off"])
            }
        }
        SettingsRow {
            title: "De-float on maximize"
            subtitle: "Merge seamlessly with maximized or tiled windows"
            enabled: ShellLayout.plasmaFloating
            UiSwitch {
                name: "De-float on maximize"
                checked: ShellLayout.plasmaDeFloat
                onToggled: on => ShellLayout.change(["plasma-defloat", on ? "on" : "off"])
            }
        }
        SettingsRow {
            title: "Visibility"
            Segmented {
                model: [
                    { id: "always", title: "Always visible" },
                    { id: "dodge", title: "Dodge windows" },
                    { id: "autohide", title: "Auto-hide" }
                ]
                current: ShellLayout.plasmaVisibility
                onChosen: id => ShellLayout.change(["plasma-visibility", id])
            }
        }
        SettingsRow {
            title: "Panel opacity"
            subtitle: "Applies when Floating panel is enabled"
            enabled: ShellLayout.plasmaFloating
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 40; to: 100; stepSize: 5
                value: ShellLayout.plasmaOpacity * 100
                format: v => Math.round(v) + "%"
                onCommitted: v => ShellLayout.change(["plasma-opacity", String(Math.round(v))])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "panel"
        title: "Launcher & Task Manager"
        footer: "Pinned applications stay shared across Classic, Dock, BeOS and Plasma."

        SettingsRow {
            title: "Application launcher"
            Segmented {
                model: [{ id: "kickoff", title: "Kickoff menu" }, { id: "launchpad", title: "Launchpad grid" }]
                current: ShellLayout.plasmaLauncher
                onChosen: id => ShellLayout.change(["plasma-launcher", id])
            }
        }
        SettingsRow {
            title: "Task Manager style"
            Segmented {
                model: [{ id: "icons-only", title: "Icons only" }, { id: "icons-text", title: "Icons & text" }]
                current: ShellLayout.plasmaTasks
                onChosen: id => ShellLayout.change(["plasma-tasks", id])
            }
        }
        SettingsRow {
            title: "Group windows by application"
            UiSwitch {
                name: "Group windows by application"
                checked: ShellLayout.plasmaGroupTasks
                onToggled: on => ShellLayout.change(["plasma-group-tasks", on ? "on" : "off"])
            }
        }
        SettingsRow {
            title: "Clicking active task"
            Segmented {
                model: [{ id: "minimize", title: "Minimize" }, { id: "none", title: "Do nothing" }]
                current: ShellLayout.plasmaClickActive
                onChosen: id => ShellLayout.change(["plasma-click-active", id])
            }
        }
        SettingsRow {
            title: "Middle-clicking task"
            Segmented {
                model: [{ id: "new", title: "New instance" }, { id: "close", title: "Close window" }]
                current: ShellLayout.plasmaMiddleClick
                onChosen: id => ShellLayout.change(["plasma-middle-click", id])
            }
        }
        SettingsRow {
            title: "Digital clock layout"
            Segmented {
                model: [{ id: "two", title: "Time + date" }, { id: "one", title: "Single line" }]
                current: ShellLayout.plasmaClockLines
                onChosen: id => ShellLayout.change(["plasma-clock-lines", id])
            }
        }
        SettingsRow {
            title: "Peek at Desktop button"
            subtitle: "Slim edge button to toggle showing the desktop"
            UiSwitch {
                name: "Peek at Desktop button"
                checked: ShellLayout.plasmaPeek
                onToggled: on => ShellLayout.change(["plasma-peek", on ? "on" : "off"])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "tray"
        title: "Inline System Tray"
        footer: "The System Tray popup holds unpinned items. Recording, unread notifications, and system alerts can appear inline automatically."

        Repeater {
            model: root.toggleableInline
            SettingsRow {
                id: trayRow
                required property var modelData
                readonly property bool isOn: ShellLayout.plasmaWidgetVisible(modelData.id)
                title: modelData.title
                UiSwitch {
                    name: trayRow.modelData.title
                    enabled: !["microphone", "controls"].includes(trayRow.modelData.id)
                    checked: trayRow.isOn
                    onToggled: _on => ShellLayout.togglePlasmaTrayInline(trayRow.modelData.id)
                }
            }
        }
    }
}
