import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Services.Mpris
import "../shared" as Shared

RowLayout {
    id: bar
    implicitHeight: PanelStyle.barHeight
    Layout.fillHeight: true
    property real availableWidth: 1920
    property bool compact: false
    property var cal: null
    property var barWindow: null
    signal openCalendar()
    spacing: 0

    readonly property var w: Hypr.active
    readonly property bool any: w && w.address !== undefined
    readonly property bool tabbed: any && w.grouped && w.grouped.length > 1
    readonly property bool floating: any && w.floating

    BarCluster {
        ShelfChip { barWindow: bar.barWindow }
        Seg {
            visible: !!AppIcons.apps["dev.noctalia.luciole"]
            glyph: "\u{F024B}"
            toolTip: "Files"
            onClicked: PinnedApps.launch("dev.noctalia.luciole")
        }
        StatusChip {
            id: toolsChip
            visible: bar.barWindow !== null
            glyph: "\u{F1064}"
            Accessible.name: "Tools"
            onClicked: toolsPopup.togglePinned()

            BarToolTip {
                target: toolsChip
                shown: toolsChip.hovered && !toolsPopup.opened
                text: "Tools"
            }

            BarPopup {
                id: toolsPopup
                anchorItem: toolsChip
                barWindow: bar.barWindow
                cardWidth: Shared.DesktopStyle.cardWide
                catchBarClicks: true

                ToolsPanel {
                    Layout.fillWidth: true
                    opened: toolsPopup.opened
                    heightLimit: Math.max(0, (toolsPopup.screen ? toolsPopup.screen.height : Shared.DesktopStyle.px(720))
                                             - PanelStyle.barHeight - PanelStyle.outerGap - Shared.DesktopStyle.px(50))
                    onActionRequested: command => {
                        toolsPopup.dismiss()
                        if (command) Qt.callLater(() => Quickshell.execDetached(command))
                    }
                }
            }
        }
    }

    BarCluster {
        Seg {
            glyph: WindowMode.floating ? '\u{F0137}' : '\u{F0574}'
            Accessible.name: WindowMode.floating ? 'Desktop mode: Floating' : 'Desktop mode: Tiling'
            tint: WindowMode.floating ? Colors.accent : Colors.foreground
            toolTip: WindowMode.floating ? 'Desktop mode: Floating\nClick to restore tiling for windows changed by this mode. Utility windows stay floating.' : 'Desktop mode: Tiling\nClick to float this workspace. New windows here will also float.'
            onClicked: WindowMode.toggleWorkspace()
        }

        Seg {
            visible: !bar.compact && bar.any && label !== ""
            maximumLabelWidth: Math.min(Shared.DesktopStyle.px(180), bar.availableWidth)
            label: bar.any ? (bar.w.title || bar.w.class || "") : ""
            toolTip: bar.any ? bar.w.class + " · " + bar.w.title : ""
            tint: Colors.dim
        }
        Seg {
            visible: !WindowMode.floating && !bar.compact
            toolTip: bar.tabbed ? "Ungroup active window\nClick to remove it from its tab group." : "Group active window\nClick to toggle a tab group for this window."
            glyph: "\u{F04E9}"
            tint: bar.tabbed ? Colors.accent : Colors.dim
            onClicked: Hyprland.dispatch("hl.dsp.group.toggle()")
        }
        Seg {
            visible: !WindowMode.floating && !bar.compact
            toolTip: "Tile split direction\nClick to switch between horizontal and vertical splits for the active tiled window."
            glyph: "\u{F056D}"
            tint: bar.any && !bar.tabbed && !bar.floating ? Colors.accent : Colors.dim
            onClicked: Hyprland.dispatch("hl.dsp.layout(\"togglesplit\")")
        }
        Seg {
            visible: bar.any && !bar.compact
            toolTip: bar.floating ? "Active window: Floating\nClick to tile this window." : "Active window: Tiled\nClick to float this window. Other windows keep their mode."
            glyph: "\u{F05B2}"
            tint: bar.floating ? Colors.accent : Colors.dim
            onClicked: WindowMode.toggleWindow()
        }
    }
}
