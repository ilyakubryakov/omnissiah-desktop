pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    property bool defaultFloating: false
    property var modes: ({})
    property bool missing: false
    readonly property var monitor: Hypr.monitors.find(row => row.focused) || ({})
    readonly property int workspace: monitor.specialWorkspace?.id || monitor.activeWorkspace?.id || 0
    readonly property bool floating: modes[workspace] === "floating"
        || (modes[workspace] !== "tiling" && defaultFloating)

    function toggleWorkspace() {
        Quickshell.execDetached(["hyprctl", "eval",
            'require("windowmode").toggle_workspace(hl.get_active_special_workspace() or hl.get_active_workspace())'])
    }
    function toggleWindow() {
        Quickshell.execDetached(["hyprctl", "eval",
            'local w = hl.get_active_window(); if not w then return end; local mode = require("windowmode"); '
            + 'if w.floating then mode.tile_window("address:" .. w.address) '
            + 'elseif mode.floating_ws(w.workspace) then mode.float_window("address:" .. w.address) '
            + 'else hl.dispatch(hl.dsp.window.float({window = w, action = "enable"})); require("appsizes").later(w) end'])
    }

    Timer { interval: 2000; running: root.missing; repeat: true; onTriggered: store.reload() }
    FileView {
        id: store
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix/window-mode.conf"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            const next = {}
            const lines = text().split("\n")
            for (const line of lines) {
                const match = line.match(/^ws\.(\d+)=(floating|tiling)$/)
                if (match) next[match[1]] = match[2]
            }
            root.defaultFloating = lines.includes("mode=floating")
            root.modes = next
            root.missing = false
        }
        onLoadFailed: { root.missing = true; root.defaultFloating = false; root.modes = ({}) }
    }
}
