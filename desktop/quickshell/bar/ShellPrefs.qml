pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "BarItemsLogic.js" as Items
import "WidgetLogic.js" as Widgets
import "NotificationLogic.js" as NotificationLogic

Singleton {
    id: root
    property var favorites: ["network", "bluetooth", "dnd", "awake", "nightlight", "microphone"]
    property var layouts: ({primary: {top: ["launchers", "workspaces", "status"], bottom: ["media", "window", "metrics"], hidden: []}, secondary: {top: ["launchers", "workspaces", "status"], bottom: ["media", "window", "metrics"], hidden: []}})
    property var ui: ({last: "network", scroll: {}})
    property var items: Items.DEFAULTS
    readonly property string cardMode: ["normal", "work", "call", "music", "game"].includes(Shared.StationMode.mode)
        ? Shared.StationMode.mode : ""
    property var cardSets: ({})
    readonly property bool ownCards: !!cardSets[cardMode]
    readonly property var desktopCards: Object.assign({}, baseCards, cardSets[cardMode] || {})
    property var baseCards: ({ today: true, office: false, visualizer: false })
    property var savedCardLayouts: ({})
    property var savedNotificationPopups: NotificationLogic.popupPrefs(null)
    readonly property var notificationPopups: {
        const value = Object.assign({}, savedNotificationPopups)
        for (const task of [activeTask].concat(queue))
            if (task?.[0] === "notification-popups") Object.assign(value, task[1])
        return NotificationLogic.popupPrefs(value)
    }
    function setNotificationPopups(patch) { send("notification-popups", patch) }
    property var savedClock: ({format: 0, sunday: false})
    property var savedTray: ({})
    readonly property var clock: {
        const value = Object.assign({}, savedClock)
        for (const task of [activeTask].concat(queue))
            if (task?.[0] === "clock") Object.assign(value, task[1])
        return value
    }
    readonly property string clockFormat: ["ddd d · HH:mm", "HH:mm", "HH:mm:ss", "ddd d · h:mm AP"][clock.format]
    function nextClock() { send("clock", {format: (clock.format + 1) % 4}) }
    function toggleWeekStart() { send("clock", {sunday: !clock.sunday}) }
    readonly property string compactTime: ["HH:mm", "HH:mm", "HH:mm:ss", "h:mm AP"][clock.format]
    function trayId(item) {
        const id = item?.id || ""
        return id.length > 160 || id === "__proto__" || /^(chrome_status_icon|electron)[_-]?[0-9]*$/i.test(id) ? "" : id
    }
    function trayMode(item) {
        const key = trayId(item)
        let value = savedTray[key]
        for (const task of [activeTask].concat(queue))
            if (task?.[0] === "tray" && task[1].id === key) value = task[1].mode
        return ["hidden", "pinned"].includes(value) ? value : "normal"
    }
    function nextTrayMode(item) {
        const key = trayId(item)
        const mode = trayMode(item)
        if (key) send("tray", {id: key, mode: mode === "normal" ? "pinned" : mode === "pinned" ? "hidden" : "normal"})
    }
    property var savedAiChip: ({ pinned: [], window: "max" })
    readonly property var aiChip: aiChipPreview(savedAiChip, [activeTask].concat(queue))
    function aiChipPrefs(value) {
        const pins = Array.isArray(value?.pinned) ? value.pinned : [value?.pinned]
        return { pinned: ["codex", "claude", "google"].filter(id => pins.includes(id)),
            window: ["max", "short", "long"].includes(value?.window) ? value.window : "max" }
    }
    function aiChipPreview(saved, tasks) {
        let value = aiChipPrefs(saved)
        for (const task of tasks) {
            if (task?.[0] === "ai-chip") value = aiChipPrefs(Object.assign({}, value, task[1]))
            if (task?.[0] === "ai-chip-pin") {
                const {id, enabled} = task[1]
                const pins = value.pinned.filter(pin => pin !== id)
                if (enabled) pins.push(id)
                value = aiChipPrefs({ pinned: pins, window: value.window })
            }
        }
        return value
    }
    function setAiChip(patch) { send("ai-chip", patch) }
    function setAiPin(id, enabled) { send("ai-chip-pin", { id: id, enabled: enabled }) }
    readonly property var hubPinIds: ["resources", "weather", "care", "updates", "draw", "ai", "tray", "capture", "power"]
    property var savedHubPins: []
    property bool hubFollowAi: true
    readonly property var hubPins: hubPinsPreview(hubFollowAi && aiChip.pinned.length
        ? savedHubPins.concat("ai") : savedHubPins, [activeTask].concat(queue))
    function hubPinsPrefs(value) {
        const list = Array.isArray(value) ? value : []
        return hubPinIds.filter(id => list.includes(id))
    }
    function hubPinsPreview(saved, tasks) {
        let pins = hubPinsPrefs(saved)
        for (const task of tasks) {
            if (task?.[0] !== "hub-pin") continue
            const {id, enabled} = task[1]
            if (typeof enabled !== "boolean") continue
            const next = pins.filter(pin => pin !== id)
            if (enabled) next.push(id)
            pins = hubPinsPrefs(next)
        }
        return pins
    }
    function setHubPin(id, enabled) { send("hub-pin", { id: id, enabled: Boolean(enabled) }) }
    function isHubPinned(id) { return hubPins.includes(id) }
    function toggleHubPin(id) { setHubPin(id, !isHubPinned(id)) }
    property var savedWidgetLayouts: ({})
    readonly property var widgetLayouts: widgetLayoutsPreview(savedWidgetLayouts, [activeTask].concat(queue))
    function widgetLayoutsPreview(saved, tasks) {
        let layouts = saved
        for (const task of tasks) {
            if (task?.[0] !== "widget-layout") continue
            if (layouts === saved) layouts = Object.assign({}, saved)
            const {style, spec} = task[1]
            if (spec === null) delete layouts[style]
            else layouts[style] = spec
        }
        return layouts
    }
    function setWidgetLayout(style, spec) {
        if (!["omarchy", "classic", "plasma", "lagoon"].includes(style)) return
        send("widget-layout", {style: style, spec: spec})
    }
    property var widgetLibrary: ({})
    signal widgetSaved(string id, string error)
    function saveWidget(id, spec) {
        send("widget-save", {id: id, spec: spec})
    }
    property var activeTask: null
    readonly property var desktopCardLayouts: {
        const layouts = Object.assign({}, savedCardLayouts)
        for (const task of [activeTask].concat(queue)) {
            if (task?.[0] !== "desktop-card-layout") continue
            const patch = task[1]
            const value = patch.geometry ? {geometry: patch.geometry} : {locked: patch.locked}
            layouts[patch.id] = Object.assign({}, layouts[patch.id], value)
        }
        return layouts
    }
    property var savedLaunchpad: null
    readonly property var launchpadSize: {
        let size = savedLaunchpad
        for (const task of [activeTask].concat(queue))
            if (task?.[0] === "launchpad-size") size = task[1]
        return size
    }
    readonly property var placed: Items.resolve(items, PinnedApps.visibleIds)
    property var looks: []
    property var devices: ({})
    property bool undoAvailable: false
    property string undoLabel: ""
    property string error: ""
    property bool loaded: false
    property bool editingPanels: false
    property string editRole: "primary"
    property string draggedGroup: ""
    property var queue: []
    readonly property bool busy: activeTask !== null || worker.running || queue.length > 0
    signal ready()
    signal changed()
    function accept(data) {
        if (data.error) { error = data.error; return }
        if (!data.prefs) return
        if (Array.isArray(data.prefs.favorites))
            data.prefs.favorites = data.prefs.favorites.filter(id => !String(id).startsWith("mode:") && !String(id).startsWith("vpn:"))
        for (const key of ["favorites", "layouts", "ui", "items"])
            if (JSON.stringify(root[key]) !== JSON.stringify(data.prefs[key])) root[key] = data.prefs[key]
        if (data.prefs.desktopCards && JSON.stringify(baseCards) !== JSON.stringify(data.prefs.desktopCards))
            baseCards = data.prefs.desktopCards
        const sets = data.prefs.desktopCardSets || ({})
        if (JSON.stringify(cardSets) !== JSON.stringify(sets)) cardSets = sets
        const cardLayouts = data.prefs.desktopCardLayouts || ({})
        if (JSON.stringify(savedCardLayouts) !== JSON.stringify(cardLayouts)) savedCardLayouts = cardLayouts
        if (JSON.stringify(savedLaunchpad) !== JSON.stringify(data.prefs.launchpad || null))
            savedLaunchpad = data.prefs.launchpad || null
        const popups = NotificationLogic.popupPrefs(data.prefs.notificationPopups)
        if (JSON.stringify(savedNotificationPopups) !== JSON.stringify(popups)) savedNotificationPopups = popups
        if (data.prefs.clock && JSON.stringify(savedClock) !== JSON.stringify(data.prefs.clock)) savedClock = data.prefs.clock
        const tray = data.prefs.tray || ({})
        if (JSON.stringify(savedTray) !== JSON.stringify(tray)) savedTray = tray
        const chip = aiChipPrefs(data.prefs.aiChip)
        if (JSON.stringify(savedAiChip) !== JSON.stringify(chip)) savedAiChip = chip
        const hPins = hubPinsPrefs(data.prefs.hubPins)
        hubFollowAi = data.prefs.hubFollowAi !== false
        if (JSON.stringify(savedHubPins) !== JSON.stringify(hPins)) savedHubPins = hPins
        const widgets = data.prefs.widgetLayouts || ({})
        if (JSON.stringify(savedWidgetLayouts) !== JSON.stringify(widgets)) savedWidgetLayouts = widgets
        const library = data.prefs.widgetLibrary || ({})
        if (JSON.stringify(widgetLibrary) !== JSON.stringify(library)) widgetLibrary = library
        for (const key of ["looks", "devices"])
            if (JSON.stringify(root[key]) !== JSON.stringify(data[key])) root[key] = data[key]
        undoAvailable = !!data.undo; undoLabel = data.undoLabel || ""
        if (!loaded) { loaded = true; ready() }
        changed()
    }
    function send(action, value) {
        const next = queue.slice()
        if (action === "ui") for (let i = next.length - 1; i >= 0; i--) if (next[i][0] === "ui") next.splice(i, 1)
        next.push([action, value]); queue = next; pump()
    }
    function refresh() { if (!busy) send("data", undefined) }
    function pump() {
        if (activeTask !== null || worker.running || !queue.length) return
        const next = queue.slice(), task = next.shift()
        if (task[0] === "widget-layout" && task[1].spec) {
            const spec = task[1].spec
            const ids = spec.order.filter(id => !id.startsWith("w_") || widgetLibrary[id])
            if (ids.length !== spec.order.length) task[1].spec = Widgets.resolve(spec, ids)
        }
        activeTask = task; queue = next
        worker.response = null; worker.code = null
        worker.command = [DesktopData.helper, "shell", task[0]]
        if (task[1] !== undefined) worker.command = worker.command.concat([JSON.stringify(task[1])])
        error = ""; worker.running = true
    }
    function finishTask(timeout) {
        if (!activeTask || (!timeout && (worker.response === null || worker.code === null))) return
        let data = null
        try {
            data = JSON.parse(worker.response)
            if (worker.code !== 0 || !data?.prefs) error = data?.error || "Could not read shell settings"
            else accept(data)
        } catch (_) { error = "Could not read shell settings" }
        if (activeTask[0] === "widget-save") {
            if (!error && !data?.widgetId) error = "Could not save widget"
            widgetSaved(error ? activeTask[1].id : data.widgetId, error)
        }
        activeTask = null
        Qt.callLater(root.pump)
    }
    function moveFavorite(item, before) {
        const items = favorites.filter(i => i !== item), pos = items.indexOf(before)
        items.splice(pos < 0 ? items.length : pos, 0, item)
        send("favorites", items)
    }
    function toggleFavorite(item) {
        send("favorites", favorites.includes(item) ? favorites.filter(i => i !== item) : favorites.concat([item]))
    }
    function moveItem(token, group, before) {
        const next = Items.move(items, PinnedApps.visibleIds, token, group, before)
        if (Items.same(next, placed)) return
        items = next
        send("items", next)
    }
    function moveGroup(role, item, bar, before) {
        const layout = JSON.parse(JSON.stringify(layouts[role]))
        for (const edge of ["top", "bottom", "hidden"]) layout[edge] = layout[edge].filter(i => i !== item)
        const pos = layout[bar].indexOf(before)
        layout[bar].splice(pos < 0 ? layout[bar].length : pos, 0, item)
        send("layout", {role: role, layout: layout})
    }
    Component.onCompleted: refresh()
    Connections { target: DesktopData; function onActionDone(name) { if (name === "appearance") root.refresh() } }
    Process {
        id: worker
        property var response: null
        property var code: null
        stdout: StdioCollector { onStreamFinished: { worker.response = text; root.finishTask(false) } }
        onExited: exitCode => { code = exitCode; root.finishTask(false) }
    }
    Timer {
        interval: 1500
        running: root.activeTask !== null && !worker.running
        onTriggered: root.finishTask(true)
    }
    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/control-center.json"
        watchChanges: true; printErrors: false
        onFileChanged: { reload(); refreshDelay.restart() }
    }
    Timer { id: refreshDelay; interval: 150; onTriggered: root.refresh() }
}
