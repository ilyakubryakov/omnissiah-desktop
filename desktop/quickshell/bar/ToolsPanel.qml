pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "../ShortcutLogic.js" as Shortcuts
import "../shared/ToolLogic.js" as Tools

ColumnLayout {
    id: root
    required property bool opened
    required property real heightLimit
    signal actionRequested(var command)
    property var binds: []
    readonly property var groups: [
        {title: "Desktop", tiles: [
            {label: "Command palette", bind: "command palette", glyph: "\u{F0349}", command: ["oninix-shell", "ipc", "call", "commands", "toggle"]},
            {label: "Displays", bind: "displays: quick layout switcher (extend / mirror / external / laptop)", glyph: "\u{F0379}", command: ["oninix-shell", "ipc", "call", "displays", "toggle"]},
            {label: "Windows", bind: "window and workspace overview", glyph: "\u{F0574}", command: ["oninix-shell", "ipc", "call", "tools", "toggle", "overview"]},
            {label: "Clipboard", bind: "clipboard with previews", glyph: "\u{F014C}", command: ["oninix-shell", "ipc", "call", "tools", "toggle", "clipboard"]},
            {label: "Keyboard shortcuts", bind: "this cheatsheet", glyph: "\u{F030C}", command: ["oninix-shell", "ipc", "call", "--", "cheat", "show"]}
        ]},
        {title: "System", tiles: [
            {label: "System monitor", glyph: "\u{F029A}", command: ["oninix-app", "kitty", "-e", "btop"]},
            {label: "Diagnostics", glyph: "\u{F1663}", command: ["oninix-shell", "ipc", "call", "desktop", "control", "system"]},
            {label: "Soundcheck", glyph: "\u{F147D}", command: ["oninix-app", "kitty", "--hold", "-e", "oninix-soundcheck"]},
            {label: "Frame time logs", glyph: "\u{F012A}", command: ["oninix-app", "kitty", "--hold", "-e", "oninix-frametimes", "list"]}
        ]}
    ]
    readonly property bool wide: width >= Shared.DesktopStyle.px(440)
    readonly property var layout: Tools.toolColumns(Tools.visibleToolGroups(groups, Shared.StationMode.mode), wide ? 2 : 1)

    onOpenedChanged: if (opened && !bindReader.running) bindReader.running = true
    Process {
        id: bindReader
        command: ["hyprctl", "binds", "-j"]
        stdout: StdioCollector { id: bindOutput }
        onExited: exitCode => {
            if (!root.opened) return
            try { root.binds = exitCode === 0 ? JSON.parse(bindOutput.text) : [] }
            catch (_) { root.binds = [] }
        }
    }
    CardHeader { glyph: "\u{F1064}"; title: "Tools" }
    Flickable {
        id: viewport
        Layout.fillWidth: true
        implicitHeight: Math.min(toolColumns.implicitHeight, Math.max(Shared.DesktopStyle.tileHeight, root.heightLimit - Shared.DesktopStyle.space8))
        clip: true
        contentWidth: width
        contentHeight: toolColumns.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        RowLayout {
            id: toolColumns
            width: viewport.width
            spacing: Shared.DesktopStyle.space4
            Repeater {
                model: root.layout
                ColumnLayout {
                    id: column
                    required property var modelData
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    spacing: Shared.DesktopStyle.space3
                    Repeater {
                        model: column.modelData
                        ColumnLayout {
                            id: group
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: Shared.DesktopStyle.space2
                            SectionLabel { text: group.modelData.title }
                            Repeater {
                                model: group.modelData.tiles
                                Tile {
                                    id: tile
                                    required property var modelData
                                    Layout.fillWidth: true
                                    dense: true
                                    title: modelData.label
                                    glyph: modelData.glyph
                                    keys: Shortcuts.bindKeys(Shortcuts.findBind(root.binds, modelData.bind))
                                    toolTip: modelData.label + (keys.length ? " · " + keys.join("+") : "")
                                    onActiveFocusChanged: if (activeFocus) {
                                        const top = mapToItem(viewport.contentItem, 0, 0).y
                                        if (top < viewport.contentY) viewport.contentY = top
                                        else if (top + height > viewport.contentY + viewport.height)
                                            viewport.contentY = top + height - viewport.height
                                    }
                                    onClicked: root.actionRequested(modelData.command)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
