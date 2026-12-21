pragma Singleton
import QtQuick
import "LaunchpadLogic.js" as Launch
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    property var data: ({family: "papirus", icons: {}, families: []})
    readonly property var searchIndex: Launch.applicationIndex(apps)
    readonly property var apps: {
        const out = {}
        for (const e of DesktopEntries.applications.values) if (!e.noDisplay) out[e.id] = e
        return out
    }
    readonly property var dockThemeIcons: [
        "view-app-grid", "applications-all",
        "accessories-notes", "knotes", "accessories-text-editor",
        "folder-bookmark", "folder-favorites", "folder",
        "multitasking-view", "preferences-system-windows", "preferences-desktop-activities",
        "utilities-terminal", "preferences-desktop-remote-desktop", "computer",
        "applications-system", "applications-games"
    ]
    function icon(entry) {
        if (!entry) return ""
        return data.icons[entry.icon || ""] || Quickshell.iconPath(entry.icon || "", "application-x-executable")
    }
    function namedIcon(candidates) {
        for (const name of (candidates || [])) {
            const path = data.icons[name] || ""
            if (path && !path.includes("application-x-executable")) return path
        }
        return ""
    }
    function classIcon(appClass) {
        const cls = (appClass || "").toLowerCase()
        if (cls.includes("agent") || cls.includes("term") || cls.includes("kitty") || cls.includes("tmux"))
            return namedIcon(["utilities-terminal", "applications-system"])
        if (cls.includes("rdp") || cls.includes("vnc") || cls.includes("remmina") || cls.includes("rustdesk"))
            return namedIcon(["preferences-desktop-remote-desktop", "computer"])
        if (cls.includes("steam") || cls.includes("game"))
            return namedIcon(["applications-games", "preferences-system-windows"])
        return namedIcon(["preferences-system-windows", "applications-system"])
    }
    property var mono: ({})
    property var wanted: ({})
    readonly property var byClass: {
        const out = {}
        const entries = Object.values(apps)
        for (const e of entries) if (e.name) out[e.name.toLowerCase()] = e
        for (const e of entries) out[e.id.toLowerCase()] = e
        for (const e of entries) if (e.startupClass) out[e.startupClass.toLowerCase()] = e
        return out
    }
    function monoKey(cls, appId) {
        return appId && apps[appId] ? "id:" + appId : (cls || "").toLowerCase()
    }
    function symbol(cls, appId) {
        return mono[monoKey(cls, appId)] || null
    }
    function want(cls, appId) {
        if (Quickshell.env("ONINIX_MONO_ICONS") === "0") return
        const key = monoKey(cls, appId)
        if (!key || wanted[key]) return
        wanted[key] = true
        monoDelay.restart()
    }
    function monoRequest() {
        return Object.keys(wanted).map(key => {
            const e = key.startsWith("id:") ? apps[key.slice(3)] : byClass[key]
            if (!e) return key.startsWith("id:") ? {key: key} : {key: key, cls: key}
            const file = data.icons[e.icon || ""] && !data.icons[e.icon].includes("application-x-executable") ? data.icons[e.icon] : ""
            return {key: key, id: e.id, name: e.name, cls: e.startupClass || "", icon: e.icon || "",
                exec: e.execString || "", file: file.startsWith("file://") ? file : ""}
        })
    }
    onDataChanged: if (Object.keys(wanted).length) monoDelay.restart()
    function windowEntry(cls) {
        const key = (cls || "").toLowerCase()
        if (!key.startsWith("chrome-") && !key.startsWith("crx_")) return null
        return Object.values(apps).find(e => e.startupClass && e.startupClass.toLowerCase() === key) || null
    }
    function refresh() { delay.restart() }
    onAppsChanged: refresh()
    Component.onCompleted: refresh()
    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/icon-theme"
        watchChanges: true; printErrors: false
        onFileChanged: { reload(); root.refresh() }
    }
    Timer { id: delay; interval: 150; onTriggered: {
        if (resolve.running) restart()
        else resolve.running = true
    } }
    Timer { id: monoDelay; interval: 200; onTriggered: {
        if (monoResolve.running) restart()
        else monoResolve.running = true
    } }
    Process {
        id: monoResolve
        command: ["oninix-theme", "icons-mono"]
        stdinEnabled: true
        onStarted: { write(JSON.stringify(root.monoRequest())); stdinEnabled = false }
        onExited: stdinEnabled = true
        stdout: StdioCollector { onStreamFinished: {
            try { root.mono = JSON.parse(text) } catch (e) { console.warn("Monochrome icons:", e) }
        } }
    }
    Process {
        id: resolve
        command: ["oninix-theme", "icons-resolve"]
        stdinEnabled: true
        onStarted: { write(JSON.stringify(Object.values(root.apps).map(e => e.icon || "").concat(root.dockThemeIcons))); stdinEnabled = false }
        onExited: stdinEnabled = true
        stdout: StdioCollector { onStreamFinished: {
            try { root.data = JSON.parse(text) } catch (e) { console.warn("Icon catalog:", e) }
        } }
    }
}
