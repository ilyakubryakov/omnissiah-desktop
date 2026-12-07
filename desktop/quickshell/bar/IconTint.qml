pragma Singleton
import QtQuick
import Quickshell
import "IconTintLogic.js" as Logic

Singleton {
    id: root
    readonly property string mode: Logic.mode(ShellLayout.state)
    readonly property var roles: Logic.roles(ShellLayout.state)
    readonly property bool launchpad: Logic.active(ShellLayout.state, "launchpad")
    readonly property bool dock: Logic.active(ShellLayout.state, "dock")
    readonly property bool panel: Logic.active(ShellLayout.state, "panel")
    readonly property bool launchpadScope: Logic.scope(ShellLayout.state, "launchpad")
    readonly property bool dockScope: Logic.scope(ShellLayout.state, "dock")
    readonly property bool panelScope: Logic.scope(ShellLayout.state, "panel")
    readonly property var roleNames: [
        {id: "accent", name: "Accent"}, {id: "foreground", name: "Text"}, {id: "bright", name: "Bright text"},
        {id: "muted", name: "Muted"}, {id: "dim", name: "Dim"}, {id: "selection", name: "Selection"},
        {id: "background", name: "Background"}, {id: "red", name: "Red"}, {id: "green", name: "Green"},
        {id: "yellow", name: "Yellow"}, {id: "blue", name: "Blue"}, {id: "magenta", name: "Magenta"}, {id: "cyan", name: "Cyan"}
    ]
    function roleColor(name) {
        return ({accent: Colors.accent, foreground: Colors.foreground, bright: Colors.bright, muted: Colors.muted,
            dim: Colors.dim, selection: Colors.selection, background: Colors.background, red: Colors.red,
            green: Colors.green, yellow: Colors.yellow, blue: Colors.blue, magenta: Colors.magenta, cyan: Colors.cyan})[name] || Colors.accent
    }
    readonly property var ramp: mode === "duotone"
        ? Logic.duotone(roleColor(roles.shadow), roleColor(roles.highlight))
        : Logic.mono(roleColor(roles.mono))
    readonly property color low: Qt.rgba(ramp.low.r, ramp.low.g, ramp.low.b, 1)
    readonly property color high: Qt.rgba(ramp.high.r, ramp.high.g, ramp.high.b, 1)
    readonly property color flat: mode === "duotone" ? high : roleColor(roles.mono)
    function panelColor(group, fallback) {
        if (!panel) return fallback
        const picked = Logic.readable([flat, fallback, Colors.foreground], ShellLayout.groupSurface(group))
        return Qt.rgba(picked.r, picked.g, picked.b, 1)
    }
    function setMode(id) { ShellLayout.change(["icon-tint", id]) }
    function setRole(slot, id) { ShellLayout.change(["icon-tint-role", slot, id]) }
    function setScope(scope, on) { ShellLayout.change(["icon-tint-scope", scope, on ? "on" : "off"]) }
}
