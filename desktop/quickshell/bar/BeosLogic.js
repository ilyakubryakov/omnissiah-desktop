.pragma library

var REPLICANT_CATALOG = [
    { id: "workspaces", title: "Workspaces mini-grid", subtitle: "Interactive 4-column miniature desktop grid with live windows" },
    { id: "pulse", title: "Pulse (CPU / RAM / GPU)", subtitle: "Classic BeOS segmented load meters and temperatures" },
    { id: "ai", title: "AI Quotas", subtitle: "Live Antigravity, Claude and Codex subscription bars" },
    { id: "media", title: "Media & Spectrum", subtitle: "Now playing controls and live audio spectrum" },
    { id: "meeting", title: "Next Meeting", subtitle: "Upcoming calendar event countdown or active meeting timer" },
    { id: "care", title: "Care (Doctor / Updates)", subtitle: "System health and waiting updates" },
    { id: "weather", title: "Weather", subtitle: "Current temperature and forecast card" },
    { id: "shelf", title: "Shelf drop zone", subtitle: "Drag-and-drop file staging strip at the bottom of the Deskbar" }
]

function isVertical(edge) {
    return edge === "left" || edge === "right"
}

function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v))
}

function popupEdge(mode, edge) {
    return mode === "mini" && isVertical(edge) ? "top" : edge
}

function popupClearance(mode, geom) {
    if (!geom) return 0
    return mode === "mini" ? geom.height : geom.clearance
}

function revealRect(mode, edge, geom, winW, winH, depth) {
    var side = popupEdge(mode, edge)
    var mini = mode === "mini"
    var stripW = mini ? Math.min(winW, geom.width) : winW
    if (isVertical(side)) {
        return { x: side === "right" ? winW - depth : 0, y: 0, width: depth, height: winH }
    }
    return {
        x: mini && edge === "right" ? Math.max(0, winW - stripW) : 0,
        y: side === "bottom" ? winH - depth : 0,
        width: stripW,
        height: depth
    }
}

function deskbarGeometry(mode, edge, widthPx, heightMode, screenH, pxFn) {
    var px = typeof pxFn === "function" ? pxFn : function(n) { return n }
    var vertical = isVertical(edge)
    if (mode === "mini") {
        return {
            vertical: vertical,
            mini: true,
            width: px(262),
            height: px(36),
            clearance: vertical ? px(262) : px(36)
        }
    }
    if (!vertical) {
        var barH = px(38)
        return {
            vertical: false,
            mini: false,
            width: 0,
            height: barH,
            clearance: barH
        }
    }
    var w = px(clamp(typeof widthPx === "number" && isFinite(widthPx) ? widthPx : 212, 168, 280))
    return {
        vertical: true,
        mini: false,
        width: w,
        height: heightMode === "full" ? screenH : 0,
        clearance: w
    }
}

function norm(s) {
    return String(s || "").toLowerCase()
}

function isMinimizedClient(c) {
    return !!(c && c.workspace && c.workspace.name === "special:minimized")
}

function isTrackableClient(c) {
    if (!c || !c.address || c.mapped === false) return false
    if (isMinimizedClient(c)) return true
    return !!(c.workspace && typeof c.workspace.id === "number" && c.workspace.id > 0)
}

function prettyClass(cls) {
    var raw = String(cls || "Application")
    if (raw.indexOf(".") !== -1) {
        var parts = raw.split(".")
        raw = parts[parts.length - 1] || raw
    }
    return raw.charAt(0).toUpperCase() + raw.slice(1)
}

var CLASS_OF = {
    "com.google.chrome": "google-chrome",
    "com.anthropic.claude": "claude",
    "md.obsidian.obsidian": "obsidian"
}

function matchAppId(client, appsMap) {
    var cls = norm(client["class"] || client.initialClass)
    if (!cls || !appsMap) return ""
    var alias = CLASS_OF[cls] || ""
    var ids = Object.keys(appsMap)
    var i, id, entry, sc, base
    for (i = 0; i < ids.length; i++) {
        id = ids[i]
        entry = appsMap[id]
        sc = entry && entry.startupClass ? norm(entry.startupClass) : ""
        base = norm(id).replace(/\.desktop$/, "")
        if (cls === base || (sc && cls === sc) || (alias && (base === alias || sc === alias))) return id
    }
    for (i = 0; i < ids.length; i++) {
        id = ids[i]
        entry = appsMap[id]
        sc = entry && entry.startupClass ? norm(entry.startupClass) : ""
        base = norm(id).replace(/\.desktop$/, "")
        if ((base && cls.indexOf(base) !== -1) || (sc && cls.indexOf(sc) !== -1)) return id
    }
    return ""
}

function buildRunningApps(clients, appsMap, activeAddress, sortMode, expandedMap, expandNew) {
    var list = Array.isArray(clients) ? clients.filter(isTrackableClient) : []
    var map = appsMap || {}
    var activeAddr = String(activeAddress || "")
    var exp = expandedMap || {}
    var byKey = {}
    var order = []
    var i, c, cls, appId, key, entry, name

    for (i = 0; i < list.length; i++) {
        c = list[i]
        cls = String(c["class"] || c.initialClass || "")
        appId = matchAppId(c, map)
        key = appId ? ("app:" + appId) : ("class:" + norm(cls || c.address))
        if (!byKey[key]) {
            entry = appId ? map[appId] : null
            name = (entry && entry.name) ? entry.name : prettyClass(cls)
            byKey[key] = {
                key: key,
                appId: appId,
                appClass: cls || (entry ? entry.startupClass || "" : ""),
                name: name,
                windows: [],
                active: false,
                minimizedOnly: false,
                count: 0,
                expanded: false
            }
            order.push(key)
        }
        byKey[key].windows.push(c)
        if (c.address === activeAddr) byKey[key].active = true
    }

    var out = []
    for (i = 0; i < order.length; i++) {
        var g = byKey[order[i]]
        g.count = g.windows.length
        var allMin = true
        var j
        for (j = 0; j < g.windows.length; j++) {
            if (!isMinimizedClient(g.windows[j])) { allMin = false; break }
        }
        g.minimizedOnly = allMin
        if (exp[g.key] === true) g.expanded = true
        else if (exp[g.key] === false) g.expanded = false
        else g.expanded = !!(expandNew && g.count > 1)
        out.push(g)
    }

    if (sortMode === "alpha") {
        out.sort(function(a, b) {
            return a.name.toLowerCase().localeCompare(b.name.toLowerCase())
        })
    }
    return out
}

function hasReplicant(list, id) {
    return Array.isArray(list) && list.indexOf(id) !== -1
}

function categoryOf(entry) {
    var cats = (entry && Array.isArray(entry.categories)) ? entry.categories : []
    var i, c
    for (i = 0; i < cats.length; i++) {
        c = cats[i]
        if (c === "Development" || c === "IDE" || c === "TextEditor" || c === "TerminalEmulator") return "Coding"
        if (c === "Network" || c === "WebBrowser" || c === "Chat" || c === "InstantMessaging" || c === "Email" || c === "RemoteAccess") return "Internet"
        if (c === "Audio" || c === "Music" || c === "Midi" || c === "AudioVideo" || c === "Video" || c === "Player") return "Music & Media"
        if (c === "Game") return "Gaming"
        if (c === "Office" || c === "WordProcessor" || c === "Spreadsheet" || c === "Presentation") return "Office"
        if (c === "Graphics" || c === "3DGraphics" || c === "Engineering") return "Design"
    }
    return "System & Utilities"
}

function parseHexRgb(hex) {
    var h = String(hex || "").replace(/^#/, "")
    if (h.length !== 6) return { r: 0, g: 0, b: 0 }
    return {
        r: parseInt(h.slice(0, 2), 16) / 255,
        g: parseInt(h.slice(2, 4), 16) / 255,
        b: parseInt(h.slice(4, 6), 16) / 255
    }
}

function rgbMix(a, b, t) {
    return {
        r: a.r + (b.r - a.r) * t,
        g: a.g + (b.g - a.g) * t,
        b: a.b + (b.b - a.b) * t
    }
}

function rgbLuminance(c) {
    function lin(v) { return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
    return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b)
}

function rgbContrast(a, b) {
    var la = rgbLuminance(a)
    var lb = rgbLuminance(b)
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}

function rgbLighter(c, factor) {
    var maxC = Math.max(c.r, c.g, c.b)
    var minC = Math.min(c.r, c.g, c.b)
    if (maxC <= 0) return { r: 0, g: 0, b: 0 }
    var v = Math.min(1, maxC * factor)
    var scale = v / maxC
    if (maxC * factor <= 1) {
        return { r: Math.min(1, c.r * scale), g: Math.min(1, c.g * scale), b: Math.min(1, c.b * scale) }
    }
    var s = (maxC - minC) / maxC
    var lo = 1 - s
    var span = maxC - minC
    function normCh(ch) { return span <= 1e-6 ? 1 : lo + ((ch - minC) / span) * (1 - lo) }
    return { r: normCh(c.r), g: normCh(c.g), b: normCh(c.b) }
}

function rgbFirstLegible(candidates, under) {
    var i, best = candidates[0], bestRatio = 0
    for (i = 0; i < candidates.length; i++) {
        var r = rgbContrast(candidates[i], under)
        if (r >= 4.5) return candidates[i]
        if (r > bestRatio) { bestRatio = r; best = candidates[i] }
    }
    return best
}

function bevelPalette(pal, beveled) {
    var isBeveled = beveled !== false
    var surface = parseHexRgb(pal.background)
    var surfaceRaised = parseHexRgb(pal.lightBackground)
    var darkBackground = parseHexRgb(pal.darkBackground)
    var outline = parseHexRgb(pal.selection)
    var shadow = parseHexRgb(pal.shadow)
    var foreground = parseHexRgb(pal.foreground)
    var muted = parseHexRgb(pal.muted)
    var bright = parseHexRgb(pal.bright)
    var isLight = rgbLuminance(surface) > 0.5
    var bevelDark, bevelSurface, bevelLight, wellFill, i, cand, t

    if (isLight) {
        bevelSurface = isBeveled ? rgbMix(surface, darkBackground, 0.28) : surface
        bevelLight = rgbLighter(surface, 1.2)
        bevelDark = rgbMix(outline, shadow, 0.35)
        wellFill = rgbMix(surface, darkBackground, 0.72)
    } else {
        bevelDark = rgbMix(darkBackground, shadow, 0.85)
        if (!isBeveled) {
            bevelSurface = surface
        } else {
            var base = rgbMix(surface, surfaceRaised, 0.55)
            bevelSurface = rgbMix(base, foreground, 0.12)
            if (rgbContrast(base, bevelDark) >= 1.32) {
                bevelSurface = base
            } else {
                for (i = 1; i <= 24; i++) {
                    cand = rgbMix(base, foreground, i * 0.005)
                    if (rgbContrast(cand, bevelDark) >= 1.32) {
                        bevelSurface = cand
                        break
                    }
                }
            }
        }
        bevelLight = rgbMix(bevelSurface, bright, 1.0)
        for (i = 0; i <= 19; i++) {
            t = Math.min(1.0, 0.25 + i * 0.04)
            cand = rgbMix(bevelSurface, bright, t)
            if (rgbContrast(cand, bevelSurface) >= 1.38) {
                bevelLight = cand
                break
            }
        }
        wellFill = rgbMix(darkBackground, shadow, 0.40)
    }

    var bevelMuted = rgbFirstLegible([muted, rgbMix(muted, foreground, 0.5), foreground], bevelSurface)
    var wellMuted = rgbFirstLegible([muted, rgbMix(muted, foreground, 0.5), foreground], wellFill)
    return {
        isLight: isLight,
        bevelSurface: bevelSurface,
        bevelLight: bevelLight,
        bevelDark: bevelDark,
        wellFill: wellFill,
        bevelMuted: bevelMuted,
        wellMuted: wellMuted
    }
}
