.pragma library

var catalog = [
    {id: "clock", title: "Clock", group: "Today"},
    {id: "weather", title: "Weather", group: "Today"},
    {id: "calendar", title: "Calendar", group: "Today"},
    {id: "upnext", title: "Up next", group: "Today"},
    {id: "day", title: "Daylight", group: "Today"},
    {id: "date", title: "Date", group: "Today"},
    {id: "world", title: "World clock", group: "Today"},
    {id: "digital", title: "Digital clock", group: "Today"},
    {id: "countdown", title: "Countdown", group: "Today"},
    {id: "media", title: "Now playing", group: "Media"},
    {id: "vinyl", title: "Vinyl", group: "Media"},
    {id: "lyrics", title: "Lyrics", group: "Media"},
    {id: "audio", title: "Audio", group: "Media"},
    {id: "controls", title: "Controls", group: "System"},
    {id: "vitals", title: "Vitals", group: "System"},
    {id: "batteries", title: "Batteries", group: "System"},
    {id: "network", title: "Network", group: "System"},
    {id: "bluetooth", title: "Bluetooth", group: "System"},
    {id: "storage", title: "Storage", group: "System"},
    {id: "performance", title: "Performance", group: "System"},
    {id: "workspaces", title: "Workspaces", group: "System"},
    {id: "uptime", title: "Uptime", group: "System"},
    {id: "screentime", title: "Screen time", group: "System"},
    {id: "tasks", title: "Tasks", group: "Notes"},
    {id: "notes", title: "Notes", group: "Notes"},
    {id: "timers", title: "Timers", group: "Notes"},
    {id: "focus", title: "Focus", group: "Notes"},
    {id: "attention", title: "Attention", group: "Notes"},
    {id: "deliveries", title: "Deliveries", group: "Notes"},
    {id: "news", title: "System news", group: "Notes"},
    {id: "photo", title: "Photo", group: "Decor"},
    {id: "palette", title: "Palette", group: "Decor"},
    {id: "profile", title: "Profile", group: "Decor"},
    {id: "oninixtoday", title: "Meeting agenda", group: "Desktop", icon: "F00F0"},
    {id: "oninixoffice", title: "Agent office", group: "Desktop", icon: "F000E"},
    {id: "oninixvisualizer", title: "Visualizer", group: "Desktop", icon: "F075A"}
]

function toolId(id) { return id.startsWith("oninix") ? id.slice(6) : "" }
function withTools(widgets, flags) {
    return widgets.filter(id => !toolId(id)).concat(catalog.filter(item => toolId(item.id)
        && flags[toolId(item.id)]).map(item => item.id))
}

// Expand legacy card visibility in memory. An explicit gallery selection
// freezes the set for this style without modifying the other styles.
function selection(saved, base, modes) {
    const data = settings(saved)
    if (!data.extras) return data
    data.widgets = withTools(data.widgets, base)
    for (const mode of Object.keys(Object.assign({}, modes, data.sets)))
        data.sets[mode] = withTools(data.sets[mode] ?? data.widgets, Object.assign({}, base, modes[mode]))
    return data
}

// Keep saved looks portable across displays. Only scale at the point of use.
function settings(saved) {
    var s = saved || {}
    function choice(key, options) {
        return options.includes(s[key]) ? s[key] : options[0]
    }
    function number(key, fallback, low, high) {
        return Number.isInteger(s[key]) ? Math.min(high, Math.max(low, s[key])) : fallback
    }
    var available = catalog.map(item => item.id)
    var sets = {}
    for (const mode of ["normal", "work", "call", "music", "game"]) {
        const ids = s.sets?.[mode]
        if (Array.isArray(ids)) sets[mode] = ids.filter((id, i) => available.includes(id) && ids.indexOf(id) === i)
    }
    var cards = {}
    for (const id of available) {
        const c = s.cards?.[id]
        if (!c) continue
        const safe = {}
        if (["small", "medium", "large"].includes(c.size)) safe.size = c.size
        if (["solid", "tinted", "clear"].includes(c.surface)) safe.surface = c.surface
        if (Number.isInteger(c.anchor) && c.anchor >= 0 && c.anchor <= 8) safe.anchor = c.anchor
        if (Number.isInteger(c.opacity) && c.opacity >= 40 && c.opacity <= 100) safe.opacity = c.opacity
        if (Number.isInteger(c.radius) && c.radius >= 0 && c.radius <= 36) safe.radius = c.radius
        if (Object.keys(safe).length) cards[id] = safe
    }
    return {
        widgets: Array.isArray(s.widgets) ? s.widgets.filter((id, i) => available.includes(id) && s.widgets.indexOf(id) === i)
            : ["controls", "calendar", "weather"],
        cards: cards,
        sets: sets,
        face: choice("face", ["balanced", "music", "day", "quiet"]),
        start: choice("start", ["controls", "overview", "widgets"]),
        dockIcons: choice("dockIcons", ["theme", "mono"]),
        dockItems: choice("dockItems", ["all", "pinned"]),
        dockGrouping: choice("dockGrouping", ["grouped", "terminals", "window"]),
        shelf: choice("shelf", ["show", "hide"]),
        controlShape: choice("controlShape", ["tiles", "discs"]),
        frame: choice("frame", ["glass", "solid", "open"]),
        placement: choice("placement", ["corners", "mirror"]),
        screens: choice("screens", ["main", "all"]),
        extras: s.extras === true,
        tint: choice("tint", ["wallpaper", "theme", "accent"]),
        opacity: number("opacity", 84, 65, 100),
        "radius": number("radius", 22, 8, 32),
        island: choice("island", ["notch", "pill"]),
        align: choice("align", ["center", "left", "right"]),
        width: number("width", 264, 220, 360),
        dockOpacity: Number.isInteger(s.dockOpacity) ? number("dockOpacity", 84, 40, 100) : undefined,
        dockRadius: Number.isInteger(s.dockRadius) ? number("dockRadius", 24, 0, 24) : undefined,
        dockPosition: choice("dockPosition", ["bottom", "left", "right"]),
        dockVisibility: choice("dockVisibility", ["smart", "autohide", "always"]),
        dockIconSize: number("dockIconSize", 40, 36, 64),
        dockMagnify: choice("dockMagnify", ["subtle", "smooth", "off"])
    }
}

function outputWidgets(widgets, mainOutput) {
    return mainOutput ? widgets : widgets.filter(id => !toolId(id))
}

function overflow(widgets, pages) {
    const placed = new Set()
    for (const page of pages) for (const tile of page) placed.add(tile.id)
    return widgets.filter(id => !placed.has(id))
}

// Try the requested anchor, then the nearest free edge. A fresh page lets
// large widgets keep their size instead of shrinking the entire collection.
function pages(draft, width, height, scale, occupied, layouts, left, top) {
    const gap = Math.round(16 * scale)
    const reserved = occupied || []
    const anchors = {controls: 0, calendar: 2, weather: 8, media: 6}
    const at = (index, axis) => axis === "x" ? index % 3 : Math.floor(index / 3)
    const sizes = {small: 236, medium: 300, large: 368}
    const result = []
    const minimum = Math.max(1, Math.round(184 * scale))
    let freeSide = Math.floor(Math.min(width, height))
    function place(page, id) {
        if (freeSide < minimum) return false
        const card = draft.cards[id] || {}
        let anchor = card.anchor ?? anchors[id] ?? [0, 2, 8, 6][page.length % 4]
        if (draft.placement === "mirror") anchor += 2 - 2 * (anchor % 3)
        const taken = reserved.concat(page)
        const rows = draft.widgets.length > 1 ? 2 : 1
        const preferred = Math.min(Math.round(scale * (sizes[card.size] || 368)),
            Math.max(Math.round(230 * scale), Math.floor((height - gap * (rows - 1)) / rows)), freeSide)
        function fit(side) {
            function positions(axis, limit, extent) {
                const goal = Math.round(at(anchor, axis) * (limit - side) / 2)
                const coords = [goal, 0, limit - side]
                for (const r of taken) coords.push(r[axis] + r[extent] + gap, r[axis] - side - gap)
                return coords.filter(n => n >= 0 && n + side <= limit).sort((a, b) => Math.abs(a - goal) - Math.abs(b - goal))
            }
            const xs = positions("x", width, "width"), ys = positions("y", height, "height")
            for (const x of xs) for (const y of ys) {
                if (taken.some(r => x < r.x + r.width + gap && x + side + gap > r.x
                    && y < r.y + r.height + gap && y + side + gap > r.y)) continue
                return {id, x, y, width: side, height: side}
            }
            return null
        }
        let tile = fit(preferred)
        if (!tile && !page.length) {
            let low = minimum, high = preferred - 1
            while (low <= high) {
                const side = Math.floor((low + high) / 2)
                const candidate = fit(side)
                if (candidate) {
                    tile = candidate
                    low = side + 1
                } else high = side - 1
            }
            freeSide = tile ? tile.height : 0
        }
        if (!tile) return false
        page.push(tile)
        return true
    }
    const pinned = id => draft.cards[id]?.anchor !== undefined
    const ids = draft.widgets.filter(pinned).concat(draft.widgets.filter(id => !pinned(id)))
    const manual = []
    for (const id of ids) {
        const tool = toolId(id)
        const rect = tool && layouts?.[tool]?.geometry
        if (!rect || pinned(id) || draft.cards[id]?.size || width <= 0 || height <= 0) continue
        const w = Math.min(width, rect.width), h = Math.min(height, rect.height)
        const x = Math.max(0, Math.min(width - w, rect.x - left))
        const y = Math.max(0, Math.min(height - h, rect.y - top))
        manual.push({id, x, y, width: w, height: h})
    }
    if (manual.length) result.push(manual.slice())
    for (const id of ids) {
        if (manual.some(tile => tile.id === id)) continue
        if (result.some(page => place(page, id))) continue
        const page = []
        if (place(page, id)) result.push(page)
    }
    return result
}

// Both docks use the same controls. Translate appearance commands at the
// storage boundary so Omarchy keeps its own preferences.
function dockPatch(command, value) {
    switch (command) {
    case "dock-visibility": return {dockVisibility: value}
    case "dock-position": return {dockPosition: value}
    case "dock-icon-size": return {dockIconSize: Number(value)}
    case "dock-magnify": return {dockMagnify: value}
    case "dock-icon-style": return {dockIcons: value}
    case "dock-running": return {dockItems: value === "on" ? "all" : "pinned"}
    case "dock-grouping": return {dockGrouping: value}
    case "dock-shelf": return {shelf: value === "on" ? "show" : "hide"}
    case "dock-opacity": return {dockOpacity: Number(value)}
    case "dock-radius": return {dockRadius: Number(value)}
    default: return null
    }
}
