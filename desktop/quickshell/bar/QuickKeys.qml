pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "../ShortcutLogic.js" as Shortcuts

ToolOverlay {
    id: root
    title: "Shortcuts"
    cardWidth: Shared.DesktopStyle.px(1000)
    cardHeight: Shared.DesktopStyle.px(760)
    property var binds: []
    readonly property var groups: [
        {title: "Apps", items: ["terminal", "command palette", "launcher:", "files", "Chrome (focus or start)", "Telegram", "Slack", "1Password quick access"]},
        {title: "Windows", items: ["close window", "maximize", "fullscreen", "float / tile window", "minimize window to the panel", "group into tabs / ungroup", "switch between all application windows", "window and workspace overview"]},
        {title: "Desktops", items: ["go to workspace (1..0)", "send window to workspace (1..0)", "show desktop / bring windows back"]},
        {title: "System", items: ["control center: quick toggles and sliders", "settings (Control Station)", "displays: quick layout switcher (extend / mirror / external / laptop)", "shelf: drop box for files, pictures and text", "clipboard with previews", "notification history", "capture focused display to clipboard and shelf", "capture: area / screen / video (bar menu), to clipboard", "lock", "dictation: hold Right Alt to speak, release to insert", "machine spirit: ask the system to change itself", "this cheatsheet"]}
    ]
    function label(description) {
        const text = description === "this cheatsheet" ? "all shortcuts, with search" : description.replace(/ \(1\.\.0\)$/, "")
        return text.charAt(0).toUpperCase() + text.slice(1)
    }
    onOpenedChanged: if (opened) read.running = true
    Process {
        id: read
        command: ["hyprctl", "binds", "-j"]
        stdout: StdioCollector { onStreamFinished: { try { root.binds = JSON.parse(text) } catch (_) { root.binds = [] } } }
    }
    component KeyCap: Rectangle {
        property string text: ""
        implicitWidth: Math.max(implicitHeight, cap.implicitWidth + Shared.DesktopStyle.px(14))
        implicitHeight: Shared.DesktopStyle.px(24)
        radius: Shared.DesktopStyle.radiusBadge
        color: Colors.background
        border.width: 1; border.color: Colors.selection
        Text { id: cap; anchors.centerIn: parent; text: parent.text; color: Colors.foreground; font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.px(12) }
    }
    GridLayout {
        Layout.fillWidth: true
        readonly property int twoColumnWidth: Shared.DesktopStyle.px(860)
        columns: width >= twoColumnWidth ? 2 : 1
        columnSpacing: Shared.DesktopStyle.space4; rowSpacing: Shared.DesktopStyle.space4
        Repeater {
            model: root.groups
            SettingsGroup {
                id: group
                required property var modelData
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: 1
                title: modelData.title
                Repeater {
                    model: group.modelData.items.map(d => Shortcuts.findBind(root.binds, d)).filter(b => b)
                    SettingsRow {
                        id: shortcut
                        required property var modelData
                        title: root.label(modelData.description)
                        Repeater {
                            model: Shortcuts.bindKeys(shortcut.modelData)
                            KeyCap { required property string modelData; text: modelData }
                        }
                    }
                }
            }
        }
    }
    UiLabel {
        Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter
        text: "Super+Shift+H lists every shortcut. Esc closes."
        color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(12)
    }
}
