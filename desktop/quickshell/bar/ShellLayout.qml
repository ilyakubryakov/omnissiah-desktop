pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "LagoonLogic.js" as Lagoon
import "WidgetLogic.js" as Widgets
import "WallpaperLogic.js" as Walls

Singleton {
    id: root
    property var state: ({})
    property bool missing: true
    property bool loaded: false
    readonly property string requestedLayout: state.layout || Quickshell.env("ONINIX_DESKTOP_STYLE") || "classic"
    readonly property string layout: ["omarchy", "beos", "plasma", "lagoon"].includes(requestedLayout) ? requestedLayout : "classic"
    readonly property bool isDock: layout === "omarchy" || layout === "lagoon"
    readonly property bool isLagoon: layout === "lagoon"
    readonly property bool isBeos: layout === "beos"
    readonly property bool isPlasma: layout === "plasma"
    readonly property bool isSinglePanel: isBeos || isPlasma

    // Merge legacy DesktopCardPrefs with ShellPrefs.baseCards for built-in tools.
    readonly property var effectiveBaseCards: {
        const base = Object.assign({}, ShellPrefs.loaded ? ShellPrefs.baseCards : ({}))
        if (DesktopCardPrefs.loaded) {
            for (const key of ["today", "office", "visualizer"]) {
                if (typeof DesktopCardPrefs.cards[key]?.enabled === "boolean")
                    base[key] = DesktopCardPrefs.cards[key].enabled
            }
        }
        return base
    }
    function desktopSelection(style) {
        const saved = pendingDesktop?.style === style ? pendingDesktop.value
            : style === "lagoon" ? state.lagoon : Object.assign({widgets: [], extras: true}, state.desktopWidgets?.[style])
        return Lagoon.selection(saved, effectiveBaseCards, ShellPrefs.cardSets)
    }
    function desktopPayload(data) {
        return data.extras ? Object.assign({}, data, {
            widgets: data.widgets.filter(id => !Lagoon.toolId(id)),
            // Keep persisted mode selections separate from the inherited tools added for display.
            sets: Lagoon.settings(layout === "lagoon" ? state.lagoon : state.desktopWidgets?.[layout]).sets
        }) : data
    }
    function forMode(data) {
        const ids = data.sets[ShellPrefs.cardMode]
        return ids ? Object.assign({}, data, {widgets: ids}) : data
    }
    function desktopSettings(style) { return forMode(desktopSelection(style)) }
    property bool changingStyle: false
    property var pendingDesktop: null
    readonly property var selection: desktopSelection(layout)
    readonly property var lagoon: forMode(selection)
    readonly property bool ownWidgets: !!selection.sets[ShellPrefs.cardMode]
    function separateWidgets(enabled) {
        const sets = Object.assign({}, selection.sets)
        if (enabled) sets[ShellPrefs.cardMode] = lagoon.widgets
        else delete sets[ShellPrefs.cardMode]
        patchDesktop({sets})
    }
    signal revealWidget(string id)
    function toggleWidget(id, enabled) {
        if (lagoonWidgets.includes(id) === enabled) return true
        return patchDesktop({widgets: enabled ? lagoonWidgets.concat([id]) : lagoonWidgets.filter(key => key !== id)})
    }
    function patchDesktop(fields) {
        if (changingStyle || !loaded) return false
        const update = Object.assign({}, fields)
        if (update.widgets && ownWidgets) {
            update.sets = Object.assign({}, selection.sets, {[ShellPrefs.cardMode]: update.widgets})
            delete update.widgets
        }
        if (selection.extras && (update.widgets || update.sets)) {
            if (!ShellPrefs.loaded || !DesktopCardPrefs.loaded) return false
            update.extras = false
            update.widgets = update.widgets ?? selection.widgets
            if (!update.sets) {
                const saved = desktopPayload(selection).sets
                update.sets = {}
                for (const [mode, ids] of Object.entries(selection.sets)) {
                    // Only inherited modes follow an edit to the shared selection.
                    update.sets[mode] = saved[mode] ? ids : update.widgets.filter(id => !Lagoon.toolId(id))
                        .concat(ids.filter(id => Lagoon.toolId(id)))
                }
            }
        }
        const next = Lagoon.settings(Object.assign({}, selection, update))
        if (JSON.stringify(next) === JSON.stringify(selection)) return true
        const before = desktopPayload(selection)
        const payload = desktopPayload(next)
        pendingDesktop = {style: layout, value: payload}
        change(["lagoon", layout, Object.keys(update).join(","), JSON.stringify(payload), JSON.stringify(before)])
        return true
    }
    property var desktopMetrics: []
    property var desktopOverflow: []
    property bool galleryOpen: false
    readonly property var lagoonWidgets: lagoon.widgets
    readonly property string lagoonPlacement: lagoon.placement
    readonly property string lagoonScreens: lagoon.screens
    readonly property bool lagoonExtras: lagoon.extras
    readonly property real lagoonOpacity: lagoon.opacity / 100
    readonly property int lagoonRadius: Shared.DesktopStyle.px(lagoon.radius)
    readonly property color lagoonSurface: lagoon.tint === "wallpaper" && wallpaperColorsReady
        ? wallpaperSurface(wallpaperColors.colors, Colors.background, Colors.foreground, Colors.muted)
        : blend(Colors.background, Colors.accent, lagoon.tint === "accent" ? 0.13 : 0)

    readonly property string dockVisibility: isLagoon ? lagoon.dockVisibility : ["smart", "always", "autohide"].includes(state.dockVisibility) ? state.dockVisibility : "smart"
    readonly property string dockPosition: isLagoon ? lagoon.dockPosition : ["bottom", "left", "right"].includes(state.dockPosition) ? state.dockPosition : "bottom"
    readonly property int dockIconSize: isLagoon ? lagoon.dockIconSize : typeof state.dockIconSize === "number" ? Math.max(36, Math.min(64, Math.round(state.dockIconSize))) : 46
    readonly property string dockMagnify: isLagoon ? lagoon.dockMagnify : ["off", "subtle", "smooth"].includes(state.dockMagnify) ? state.dockMagnify : "smooth"
    readonly property string dockIconStyle: isLagoon ? lagoon.dockIcons : ["theme", "mono"].includes(state.dockIconStyle) ? state.dockIconStyle : "theme"
    readonly property bool dockRunning: isLagoon ? lagoon.dockItems === "all" : state.dockRunning !== false
    readonly property string dockGrouping: isLagoon ? lagoon.dockGrouping : ["grouped", "terminals", "window"].includes(state.dockGrouping) ? state.dockGrouping : "grouped"
    readonly property bool dockShelf: isLagoon ? lagoon.shelf === "show" : state.dockShelf !== false
    readonly property real dockOpacity: isLagoon ? (lagoon.dockOpacity ?? lagoon.opacity) / 100 : typeof state.dockOpacity === "number" ? Math.max(0.4, Math.min(1, state.dockOpacity / 100)) : 0.82
    readonly property bool hasDockRadius: isLagoon ? lagoon.dockRadius !== undefined : typeof state.dockRadius === "number" && isFinite(state.dockRadius)
    readonly property int dockRadius: isLagoon ? (lagoon.dockRadius ?? 24) : hasDockRadius ? Math.max(0, Math.min(24, Math.round(state.dockRadius))) : 22
    readonly property string dockBarStyle: isLagoon ? (lagoon.island === "pill" ? "floating" : "full") : ["floating", "full"].includes(state.dockBarStyle) ? state.dockBarStyle : "floating"
    readonly property int dockBarHeight: isLagoon ? Shared.DesktopStyle.px(42) : typeof state.dockBarHeight === "number" ? Math.max(28, Math.min(48, Math.round(state.dockBarHeight))) : 34
    readonly property real dockBarOpacity: typeof state.dockBarOpacity === "number" ? Math.max(0.4, Math.min(1, state.dockBarOpacity / 100)) : 0.82
    readonly property bool hasDockBarRadius: typeof state.dockBarRadius === "number" && isFinite(state.dockBarRadius)
    readonly property int dockBarRadius: hasDockBarRadius ? Math.max(0, Math.min(24, Math.round(state.dockBarRadius))) : 14
    readonly property string dockBarBackground: ["plain", "accent", "wallpaper"].includes(state.dockBarBackground) ? state.dockBarBackground : "plain"
    readonly property string dockBarClock: ["center", "right"].includes(state.dockBarClock) ? state.dockBarClock : "center"
    readonly property string panelMode: ["auto", "laptop", "desktop"].includes(state.panelMode) ? state.panelMode : "auto"
    readonly property bool dockAdaptiveBar: state.dockAdaptiveBar !== false
    readonly property string dockTelemetry: ["auto", "quiet", "full", "hub"].includes(state.dockTelemetry)
        ? state.dockTelemetry
        : (state.dockTelemetry === "compact" ? "hub" : "auto")
    readonly property bool dockGlassPopups: isLagoon ? true : state.dockGlassPopups !== false
    readonly property bool glassPopups: (isDock && dockGlassPopups) || (isPlasma && plasmaOpacity < 0.99)
    readonly property string beosMode: ["expanded", "mini"].includes(state.beosMode) ? state.beosMode : "expanded"
    readonly property string beosEdge: ["right", "left", "top", "bottom"].includes(state.beosEdge) ? state.beosEdge : "right"
    readonly property string beosHeight: ["auto", "full"].includes(state.beosHeight) ? state.beosHeight : "auto"
    readonly property int beosWidth: typeof state.beosWidth === "number" ? Math.max(168, Math.min(280, Math.round(state.beosWidth))) : 212
    readonly property string beosSurface: ["bevel", "flat"].includes(state.beosSurface) ? state.beosSurface : "bevel"
    readonly property string beosWindowList: ["expando", "submenu"].includes(state.beosWindowList) ? state.beosWindowList : "expando"
    readonly property bool beosExpandNew: state.beosExpandNew === true
    readonly property string beosSort: ["launch", "alpha"].includes(state.beosSort) ? state.beosSort : "launch"
    readonly property string beosVisibility: ["always", "autohide"].includes(state.beosVisibility) ? state.beosVisibility : "always"
    readonly property var beosAllReplicants: ["workspaces", "pulse", "ai", "media", "meeting", "care", "weather", "shelf"]
    readonly property var beosReplicants: Array.isArray(state.beosReplicants)
        ? state.beosReplicants.filter(id => beosAllReplicants.includes(id))
        : ["workspaces", "pulse", "ai", "media", "meeting", "care", "shelf"]
    readonly property string beosTabDoubleClick: ["minimize", "maximize"].includes(state.beosTabDoubleClick) ? state.beosTabDoubleClick : "minimize"
    readonly property string beosTabMiddleClick: ["lower", "close", "none"].includes(state.beosTabMiddleClick) ? state.beosTabMiddleClick : "lower"
    readonly property string plasmaEdge: ["bottom", "top", "left"].includes(state.plasmaEdge) ? state.plasmaEdge : "bottom"
    readonly property string plasmaWidth: ["fill", "fit"].includes(state.plasmaWidth) ? state.plasmaWidth : "fill"
    readonly property int plasmaHeight: typeof state.plasmaHeight === "number" ? Math.max(32, Math.min(60, Math.round(state.plasmaHeight))) : 44
    readonly property bool plasmaFloating: state.plasmaFloating !== false
    readonly property bool plasmaDeFloat: state.plasmaDeFloat !== false
    readonly property string plasmaVisibility: ["always", "dodge", "autohide"].includes(state.plasmaVisibility) ? state.plasmaVisibility : "always"
    readonly property real plasmaOpacity: typeof state.plasmaOpacity === "number" ? Math.max(0.4, Math.min(1, state.plasmaOpacity / 100)) : 0.90
    readonly property string plasmaLauncher: ["kickoff", "launchpad"].includes(state.plasmaLauncher) ? state.plasmaLauncher : "kickoff"
    readonly property string plasmaTasks: ["icons-text", "icons-only"].includes(state.plasmaTasks) ? state.plasmaTasks : "icons-only"
    readonly property bool plasmaGroupTasks: state.plasmaGroupTasks !== false
    readonly property string plasmaClickActive: ["minimize", "none"].includes(state.plasmaClickActive) ? state.plasmaClickActive : "minimize"
    readonly property string plasmaMiddleClick: ["new", "close"].includes(state.plasmaMiddleClick) ? state.plasmaMiddleClick : "new"
    readonly property string plasmaClockLines: ["two", "one"].includes(state.plasmaClockLines) ? state.plasmaClockLines : "two"
    readonly property bool plasmaPeek: state.plasmaPeek !== false
    readonly property var plasmaAllTrayItems: ["notebook", "shelf", "tools", "controls", "network", "volume", "microphone", "notifications", "doctor", "updates", "resources", "ai", "media", "weather", "capture"]
    readonly property var plasmaTrayInline: Array.isArray(state.plasmaTrayInline)
        ? state.plasmaTrayInline.filter(id => plasmaAllTrayItems.includes(id))
        : ["network", "volume", "microphone", "notifications"]
    property var pendingPlasmaTrayInline: null
    readonly property var effectivePlasmaTrayInline: Array.isArray(pendingPlasmaTrayInline) ? pendingPlasmaTrayInline : plasmaTrayInline
    Timer {
        id: plasmaTrayPendingTimer
        interval: 5000
        onTriggered: root.pendingPlasmaTrayInline = null
    }
    function plasmaWidgetVisible(id) {
        const saved = ShellPrefs.widgetLayouts.plasma
        const token = id === "doctor" ? "care" : id
        if (Widgets.protectedItem(token)) return true
        if (saved && Widgets.defaults("plasma").includes(token))
            return Widgets.plan("plasma", saved, ShellPrefs.placed, effectivePlasmaTrayInline, ShellPrefs.widgetLibrary).modes[token] !== "hidden"
        return effectivePlasmaTrayInline.includes(id)
    }
    function togglePlasmaTrayInline(id) {
        if (Widgets.protectedItem(id)) return
        const saved = ShellPrefs.widgetLayouts.plasma
        const token = id === "doctor" ? "care" : id
        if (saved && Widgets.defaults("plasma").includes(token)) {
            const spec = Widgets.plan("plasma", saved, ShellPrefs.placed, effectivePlasmaTrayInline, ShellPrefs.widgetLibrary)
            ShellPrefs.setWidgetLayout("plasma", Widgets.save("plasma", saved, Widgets.change(spec, token, "mode", plasmaWidgetVisible(id) ? "hidden" : "auto")))
            return
        }
        if (!plasmaAllTrayItems.includes(id)) return
        const cur = effectivePlasmaTrayInline.slice()
        const idx = cur.indexOf(id)
        if (idx >= 0) cur.splice(idx, 1)
        else cur.push(id)
        pendingPlasmaTrayInline = cur
        plasmaTrayPendingTimer.restart()
        change(["plasma-tray-inline", cur.join(",")])
    }
    readonly property bool wallpaperDimOnWindows: state.wallpaperDimOnWindows === true
    property var dockClearances: ({})
    function setDockClearance(screenName, owner, depth, edge = "bottom") {
        if (!screenName) return
        const next = Object.assign({}, dockClearances)
        if (depth > 0) {
            next[screenName] = { owner: owner, depth: depth, edge: edge }
        } else if (next[screenName] && next[screenName].owner === owner) {
            delete next[screenName]
        } else {
            return
        }
        dockClearances = next
    }
    function dockClearanceFor(screenName) {
        return dockEdgeClearanceFor(screenName, "bottom")
    }
    function dockEdgeClearanceFor(screenName, edge) {
        if (!screenName) return 0
        const entry = dockClearances[screenName]
        if (!entry || entry.edge !== edge) return 0
        if (isDock) return entry.edge === dockPosition ? entry.depth : 0
        if (typeof isBeos !== "undefined" && isBeos) return entry.depth
        if (typeof isPlasma !== "undefined" && isPlasma) return entry.depth
        return 0
    }
    property string previousLayout: ""
    onLayoutChanged: {
        // Switching between Omarchy and Lagoon keeps StationDock mounted.
        const bothDock = ["omarchy", "lagoon"].includes(previousLayout) && ["omarchy", "lagoon"].includes(layout)
        previousLayout = layout
        if (!bothDock) dockClearances = ({})
        if (wantsWallpaper) refreshWallpaper()
        else wallpaperPreview = ""
    }
    readonly property bool adaptivePanels: state.adaptivePanels !== false
    readonly property real panelOpacity: typeof state.panelOpacity === "number" ? Math.max(0.4, Math.min(1, state.panelOpacity / 100)) : 1
    readonly property string panelBackground: ["plain", "accent", "wallpaper"].includes(state.panelBackground) ? state.panelBackground : "plain"
    readonly property bool wantsWallpaper: isLagoon || galleryOpen || lagoonWidgets.length > 0 || panelBackground === "wallpaper" || (isDock && dockBarBackground === "wallpaper")
    property var wallpapers: Walls.parse("")
    readonly property string wallpaperOutput: Shared.Screens.main?.name || ""
    readonly property string wallpaperKey: Walls.imageKey(wallpapers, wallpaperOutput)
    readonly property string wallpaperPath: wallpaperKey.slice(wallpaperKey.indexOf(" ") + 1)
    readonly property bool frameActive: !!wallpapers.outputs[wallpaperOutput]
        && /\/oninix-livewall\/(frame|still)-[^/]+\.png$/.test(wallpaperPath)
    function wallpaperImage(output) {
        const key = Walls.imageKey(wallpapers, output)
        return key ? Walls.url(key) : wallpaperPreview
    }
    onWallpaperKeyChanged: refreshWallpaper()
    property string wallpaperPreview: ""
    readonly property color panelSurface: panelBackground === "wallpaper" && wallpaperColorsReady
        ? wallpaperSurface(wallpaperColors.colors, Colors.background, Colors.foreground, Colors.muted)
        : blend(Colors.background, Colors.accent, panelBackground === "accent" ? 0.06 : 0)
    readonly property color dockBarSurface: isLagoon ? lagoonSurface : dockBarBackground === "wallpaper" && wallpaperColorsReady
        ? wallpaperSurface(wallpaperColors.colors, Colors.background, Colors.foreground, Colors.muted)
        : blend(Colors.background, Colors.accent, dockBarBackground === "accent" ? 0.06 : 0)
    readonly property bool wallpaperColorsReady: wallpaperPreview !== "" && wallpaperColors.colors.length > 0
    function luminance(c) {
        function linear(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
        return 0.2126 * linear(c.r) + 0.7152 * linear(c.g) + 0.0722 * linear(c.b)
    }
    function contrast(a, b) {
        const x = luminance(a), y = luminance(b)
        return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
    }
    function wallpaperSurface(colors, base, foreground, muted) {
        if (!colors.length) return base
        let r = 0, g = 0, b = 0, total = 0
        for (const c of colors) {
            const hi = Math.max(c.r, c.g, c.b), lo = Math.min(c.r, c.g, c.b)
            const light = (hi + lo) / 2
            const weight = (0.15 + hi - lo) * Math.max(0.05, 1 - Math.abs(light - 0.5) * 2)
            r += c.r * weight; g += c.g * weight; b += c.b * weight; total += weight
        }
        const hi = Math.max(r, g, b) / total
        const level = Math.max(base.r, base.g, base.b)
        const dark = luminance(base) < 0.5
        const brightness = Math.min(1, level + (dark ? 0.035 : 0))
        const tint = hi > 0.001
            ? Qt.rgba(r / total / hi * brightness, g / total / hi * brightness, b / total / hi * brightness, 1)
            : Qt.rgba(brightness, brightness, brightness, 1)
        const neutral = Qt.rgba(brightness, brightness, brightness, 1)
        const colored = blend(neutral, tint, dark ? 0.8 : 0.16)
        const foregroundFloor = Math.min(4.5, contrast(foreground, base))
        const mutedFloor = Math.min(3, contrast(muted, base))
        for (let amount = 1; amount > 0.01; amount -= 0.02) {
            const candidate = blend(base, colored, amount)
            if (contrast(foreground, candidate) >= foregroundFloor && contrast(muted, candidate) >= mutedFloor) return candidate
        }
        return base
    }
    ColorQuantizer {
        id: wallpaperColors
        source: root.wallpaperPreview
        depth: 3
        rescaleSize: 64
    }
    function refreshWallpaper() { if (wantsWallpaper) wallpaperRefresh.restart() }
    onWantsWallpaperChanged: {
        if (wantsWallpaper) refreshWallpaper()
        else wallpaperPreview = ""
    }
    Component.onCompleted: { previousLayout = layout; refreshWallpaper() }
    Timer {
        id: wallpaperRefresh
        interval: 120
        onTriggered: {
            if (wallpaperLookup.running) restart()
            else {
                wallpaperLookup.key = root.wallpaperKey
                wallpaperLookup.command = ["oninix-desktop", "wallpaper-preview"]
                    .concat(root.wallpaperPath ? [root.wallpaperPath] : [])
                wallpaperLookup.running = true
            }
        }
    }
    Process {
        id: wallpaperLookup
        property string key: ""
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    if (wallpaperLookup.key !== root.wallpaperKey) return
                    const result = JSON.parse(text)
                    if (root.wantsWallpaper) root.wallpaperPreview = result.url || ""
                } catch (_) { root.wallpaperPreview = "" }
            }
        }
    }
    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/wallpapers.json"
        watchChanges: true; printErrors: false
        onFileChanged: { reload(); root.refreshWallpaper() }
    }
    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/name"
        watchChanges: true; printErrors: false
        onFileChanged: { reload(); root.refreshWallpaper() }
    }
    readonly property real groupStrength: typeof state.groupStrength === "number" ? Math.max(0, Math.min(0.3, state.groupStrength / 100)) : 0.12
    readonly property var groups: [
        { id: "launchers", name: "Launchers", tone: "neutral" },
        { id: "workspaces", name: "Workspaces", tone: "accent" },
        { id: "status", name: "Status & tray", tone: "cyan" },
        { id: "media", name: "Now: media, agenda, weather", tone: "accent" },
        { id: "window", name: "Desk", tone: "accent" },
        { id: "metrics", name: "Station", tone: "green" }
    ]
    readonly property var tones: [
        {id:"none", name:"No tint"}, {id:"neutral", name:"Neutral"}, {id:"accent", name:"Theme accent"},
        {id:"warm", name:"Amber"}, {id:"green", name:"Sage"}, {id:"cyan", name:"Teal"},
        {id:"blue", name:"Slate"}, {id:"magenta", name:"Mauve"}
    ]
    function toneName(group) {
        const saved = (state.groupTones || {})[group]
        return tones.some(t => t.id === saved) ? saved : (groups.find(g => g.id === group) || {}).tone || "none"
    }
    function toneColor(name) {
        if (panelBackground === "wallpaper" && wallpaperColorsReady) {
            const index = Math.max(0, tones.findIndex(t => t.id === name)) % wallpaperColors.colors.length
            return wallpaperSurface([wallpaperColors.colors[index]], Colors.lightBackground, Colors.foreground, Colors.muted)
        }
        return ({none: Colors.background, neutral: Colors.foreground, accent: Colors.accent,
            warm: Colors.yellow, green: Colors.green, cyan: Colors.cyan, blue: Colors.blue, magenta: Colors.magenta})[name] || Colors.accent
    }
    function groupSurface(group) {
        const name = toneName(group)
        return blend(panelSurface, toneColor(name), name === "none" ? 0 : groupStrength)
    }
    readonly property string buttonMode: ["neutral", "theme", "groups"].includes(state.buttonMode) ? state.buttonMode : "groups"
    readonly property real buttonStrength: typeof state.buttonStrength === "number" ? Math.max(0, Math.min(1, state.buttonStrength / 100)) : 0.65
    function buttonTone(group) {
        const saved = (state.buttonTones || {})[group]
        return tones.some(t => t.id === saved) ? saved : (groups.find(g => g.id === group) || {}).tone || "neutral"
    }
    function paletteTone(name) {
        return ({none: Colors.foreground, neutral: Colors.foreground, accent: Colors.accent,
            warm: Colors.yellow, green: Colors.green, cyan: Colors.cyan, blue: Colors.blue, magenta: Colors.magenta})[name] || Colors.foreground
    }
    function buttonColor(group) {
        if (buttonMode === "neutral") return Colors.foreground
        const tone = paletteTone(buttonMode === "theme" ? "accent" : buttonTone(group))
        let candidate = blend(Colors.foreground, tone, buttonStrength)
        for (let amount = buttonStrength; amount > 0 && contrast(candidate, panelSurface) < 3; amount -= 0.05)
            candidate = blend(Colors.foreground, tone, amount)
        return candidate
    }
    function blend(a, b, amount) {
        return Qt.rgba(a.r + (b.r - a.r) * amount, a.g + (b.g - a.g) * amount, a.b + (b.b - a.b) * amount, 1)
    }
    property var queue: []
    property string error: ""
    property bool startingWriter: false
    readonly property bool busy: startingWriter || writer.running || queue.length > 0
    function change(args) {
        if (args[0] === "layout") changingStyle = true
        const patch = isLagoon ? Lagoon.dockPatch(args[0], args[1]) : null
        if (patch) { patchDesktop(patch); return }
        queue = queue.concat([args])
        pump()
    }
    function pump() {
        if (startingWriter || writer.running || !queue.length) return
        startingWriter = true
        const args = queue[0]
        queue = queue.slice(1)
        writer.command = ["oninix-desktop", "appearance"].concat(args)
        writer.running = true
    }
    // Quickshell does not emit onExited when the executable cannot start.
    Timer {
        interval: 500
        running: root.startingWriter && !writer.running
        onTriggered: {
            if (!root.startingWriter || writer.running) return
            root.startingWriter = false
            root.error = "Could not start the layout helper. Try again."
            store.reload()
            root.pump()
        }
    }
    Process {
        id: writer
        onStarted: root.startingWriter = false
        stdout: StdioCollector { onStreamFinished: { try { const result = JSON.parse(text); if (result.error) root.error = result.error } catch (_) {} } }
        stderr: StdioCollector { onStreamFinished: if (text.trim()) root.error = text.trim() }
        onExited: (code, status) => {
            root.startingWriter = false
            if (code === 0) {
                root.error = ""
                ShellPrefs.refresh()
            } else {
                if (!root.error) root.error = "Could not save layout settings"
                if (!root.queue.length) {
                    root.pendingPlasmaTrayInline = null
                    plasmaTrayPendingTimer.stop()
                }
            }
            store.reload()
            Qt.callLater(root.pump)
        }
    }
    Timer { interval: 2000; repeat: true; running: root.missing; onTriggered: store.reload() }
    FileView {
        id: store
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/shell.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            root.missing = false
            try { root.state = JSON.parse(text()) || ({}) }
            catch (_) { root.error = "Invalid shell settings; using defaults"; root.state = ({}) }
            if (!root.busy) {
                root.changingStyle = false
                root.pendingDesktop = null
                root.pendingPlasmaTrayInline = null
                plasmaTrayPendingTimer.stop()
            }
            root.loaded = true
        }
        onLoadFailed: {
            if (!root.busy) { root.changingStyle = false; root.pendingDesktop = null }
            root.missing = true; root.state = ({}); root.loaded = true
        }
    }
}
