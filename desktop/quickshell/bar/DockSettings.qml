pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

ColumnLayout {
    id: root
    property string tab: "dock"
    spacing: Shared.DesktopStyle.space6
    readonly property int sliderWidth: Shared.DesktopStyle.px(300)
    readonly property var backgrounds: ["plain", "accent", "wallpaper"]

    SettingsGroup {
        visible: root.tab === "dock"
        title: "Dock"
        footer: "Smart hide slides the dock away when a window reaches it. Move the pointer to the dock's screen edge to bring it back."

        SettingsRow {
            title: "Dock visibility"
            Segmented {
                model: [{id: "smart", title: "Smart hide"}, {id: "always", title: "Always visible"}, {id: "autohide", title: "Auto-hide"}]
                current: ShellLayout.dockVisibility
                onChosen: id => ShellLayout.change(["dock-visibility", id])
            }
        }
        SettingsRow {
            title: "Position"
            Segmented {
                model: [{id: "bottom", title: "Bottom"}, {id: "left", title: "Left"}, {id: "right", title: "Right"}]
                current: ShellLayout.dockPosition
                onChosen: id => ShellLayout.change(["dock-position", id])
            }
        }
        SettingsRow {
            title: "Dock icon size"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 36; to: 64; stepSize: 2
                value: ShellLayout.dockIconSize
                format: v => Math.round(v) + " px"
                onCommitted: v => ShellLayout.change(["dock-icon-size", String(Math.round(v))])
            }
        }
        SettingsRow {
            title: "Dock magnification"
            subtitle: "Respects Animations Off and fullscreen windows"
            Segmented {
                model: [{id: "off", title: "Off"}, {id: "subtle", title: "Subtle"}, {id: "smooth", title: "Smooth"}]
                current: ShellLayout.dockMagnify
                onChosen: id => ShellLayout.change(["dock-magnify", id])
            }
        }
        SettingsRow {
            title: "Dock icons"
            subtitle: "App theme icons follow the family chosen in Apps & icons"
            Segmented {
                model: [{id: "theme", title: "App theme icons"}, {id: "mono", title: "Monochrome"}]
                current: ShellLayout.dockIconStyle
                onChosen: id => ShellLayout.change(["dock-icon-style", id])
            }
        }
        SettingsRow {
            title: "Dock opacity"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 40; to: 100; stepSize: 5
                value: ShellLayout.dockOpacity * 100
                format: v => Math.round(v) + "%"
                onCommitted: v => ShellLayout.change(["dock-opacity", String(Math.round(v))])
            }
        }
        SettingsRow {
            title: "Dock corner radius"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 0; to: 24; stepSize: 2
                value: ShellLayout.dockRadius
                format: v => Math.round(v) + " px"
                onCommitted: v => ShellLayout.change(["dock-radius", String(Math.round(v))])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "dock"
        title: "Dock items"
        footer: "Pinned applications stay shared with Classic. Drag icons in the dock to reorder, or right-click any icon for windows and pin options."

        SettingsRow {
            title: "Window grouping"
            subtitle: "Group icons by app, split terminals and agents, or show every open window separately"
            Segmented {
                model: [{id: "grouped", title: "By app"}, {id: "terminals", title: "Split terminals"}, {id: "window", title: "Per window"}]
                current: ShellLayout.dockGrouping
                onChosen: id => ShellLayout.change(["dock-grouping", id])
            }
        }
        SettingsRow {
            title: "Running unpinned apps"
            subtitle: "Minimized windows always appear so nothing is lost"
            Segmented {
                model: [{id: "on", title: "Show"}, {id: "off", title: "Hide"}]
                current: ShellLayout.dockRunning ? "on" : "off"
                onChosen: id => ShellLayout.change(["dock-running", id])
            }
        }
        SettingsRow {
            title: "Shelf in dock"
            subtitle: "Drop files, pictures or text directly onto the dock"
            Segmented {
                model: [{id: "on", title: "Show"}, {id: "off", title: "Hide"}]
                current: ShellLayout.dockShelf ? "on" : "off"
                onChosen: id => ShellLayout.change(["dock-shelf", id])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "topbar"
        title: "Top bar"
        footer: "Every Classic applet and popup remains reachable. Auto shows quiet groups on wide monitors and folds secondary telemetry into a compact capsule on laptops."

        SettingsRow {
            title: "Top bar style"
            Segmented {
                model: [{id: "floating", title: "Floating glass"}, {id: "full", title: "Full edge"}]
                current: ShellLayout.dockBarStyle
                onChosen: id => ShellLayout.change(["dock-bar-style", id])
            }
        }
        SettingsRow {
            title: "Top bar height"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 28; to: 48; stepSize: 2
                value: ShellLayout.dockBarHeight
                format: v => Math.round(v) + " px"
                onCommitted: v => ShellLayout.change(["dock-bar-height", String(Math.round(v))])
            }
        }
        SettingsRow {
            title: "Top bar opacity"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 40; to: 100; stepSize: 5
                value: ShellLayout.dockBarOpacity * 100
                format: v => Math.round(v) + "%"
                onCommitted: v => ShellLayout.change(["dock-bar-opacity", String(Math.round(v))])
            }
        }
        SettingsRow {
            title: "Top bar corner radius"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 0; to: 24; stepSize: 2
                value: ShellLayout.dockBarRadius
                format: v => Math.round(v) + " px"
                onCommitted: v => ShellLayout.change(["dock-bar-radius", String(Math.round(v))])
            }
        }
        SettingsRow {
            title: "Top bar background"
            SettingCombo {
                Layout.preferredWidth: Shared.DesktopStyle.px(220)
                model: ["Theme background", "Soft accent tint", "Wallpaper tint"]
                currentIndex: root.backgrounds.indexOf(ShellLayout.dockBarBackground)
                onActivated: ShellLayout.change(["dock-bar-background", root.backgrounds[currentIndex]])
            }
        }
        SettingsRow {
            title: "Top bar on filled workspaces"
            subtitle: "Expands the floating bar to edge-to-edge on maximized or filled workspaces"
            Segmented {
                model: [{id: "on", title: "Adapt bar"}, {id: "off", title: "Keep my style"}]
                current: ShellLayout.dockAdaptiveBar ? "on" : "off"
                onChosen: id => ShellLayout.change(["dock-adaptive-bar", id])
            }
        }
        SettingsRow {
            title: "Clock position"
            subtitle: "Right keeps the clock at the end of the bar and frees space for widgets"
            Segmented {
                model: [{id: "center", title: "Center"}, {id: "right", title: "Right"}]
                current: ShellLayout.dockBarClock
                onChosen: id => ShellLayout.change(["dock-bar-clock", id])
            }
        }
        SettingsRow {
            title: "System telemetry"
            subtitle: Widgets.hasOverrides(ShellPrefs.widgetLayouts.omarchy)
                ? "Custom widgets are active. Reset the Panel widgets tab to restore this preset."
                : "Auto fits individual widgets beside the clock. Quiet and Full use richer groups when space permits."
            Segmented {
                model: [{id: "auto", title: "Auto"}, {id: "quiet", title: "Quiet"}, {id: "full", title: "Full"}]
                current: ShellLayout.dockTelemetry === "hub" ? "auto" : ShellLayout.dockTelemetry
                onChosen: id => ShellLayout.change(["dock-telemetry", id])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "topbar"
        title: "Overlays & popups"
        footer: "Uses native Hyprland compositor blur behind cards and menus while Omarchy Dock is active."

        SettingsRow {
            title: "Frosted glass popups"
            subtitle: "Translucent blur on cards, audio OSD, window switcher and desktop menu"
            UiSwitch {
                name: "Frosted glass popups"
                checked: ShellLayout.dockGlassPopups
                onToggled: on => ShellLayout.change(["dock-glass-popups", on ? "on" : "off"])
            }
        }
    }

    UiLabel { visible: ShellLayout.error !== ""; text: ShellLayout.error; color: Colors.red; Layout.fillWidth: true; wrapMode: Text.WordWrap }
}
