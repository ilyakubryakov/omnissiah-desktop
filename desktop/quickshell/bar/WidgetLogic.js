.pragma library

// Stable public widget IDs across hosts. A missing sensor never deletes its preference.
var maintenance = ["care", "updates"]
var telemetry = ["ai", "draw", "resources", "weather"]
var applets = ["tray", "network", "battery", "displays", "recording", "awake", "capture", "microphone", "notifications", "volume", "controls"]
var icons = ["layers", "devices", "sound", "system", "tools", "cloud", "star", "heart"]
var glyphs = ["\u{F0328}", "\u{F0AAB}", "\u{F057E}", "\u{F0EE0}", "\u{F1064}", "\u{F015F}", "\u{F04CE}", "\u{F02D1}"]
var groupIds = ["g1", "g2", "g3", "g4"]
var catalog = {
    care: ["Machine Spirit", "\u{F1663}", 49], updates: ["System updates", "\u{F06B0}", 93],
    ai: ["AI usage", "\u{F06A9}", 46],
    draw: ["Power draw", "\u{F0241}", 32], resources: ["System load", "\u{F0EE0}", 53],
    weather: ["Weather", "\u{F0595}", 37], tray: ["System tray", "\u{F0141}", 35],
    network: ["Network", "\u{F05A9}", 80], battery: ["Battery", "\u{F0079}", 94],
    displays: ["Displays", "\u{F0379}", 55], recording: ["Recording", "\u{F0EC3}", 1200],
    awake: ["Keep awake", "\u{F0176}", 69],
    capture: ["Screen capture", "\u{F0100}", 63], microphone: ["Microphone", "\u{F036C}", 1100],
    notifications: ["Notifications", "\u{F009A}", 78], volume: ["Volume", "\u{F057E}", 85],
    controls: ["Control Station", "\u{F062E}", 1000], notebook: ["Notebook", "\u{F03EB}", 43],
    power: ["Power menu", "\u{F0425}", 54]
}

var sources = {
    temperature: ["CPU temperature", "thermometer", "°C", 130],
    gpuTemp: ["GPU temperature", "thermometer", "°C", 130],
    cpu: ["CPU usage", "cpu", "%", 100], memory: ["Memory usage", "memory", "%", 100],
    disk: ["Disk usage", "disk", "%", 100], gpu: ["GPU usage", "system", "%", 100],
    battery: ["Battery", "battery", "%", 100], draw: ["Power draw", "power", " W", 300],
    health: ["System health", "heart", "", 1], updates: ["System updates", "updates", "", 1]
}
var nativeSources = {resources: "temperature", battery: "battery", care: "health", updates: "updates", draw: "draw"}
var symbols = {updates: "\u{F06B0}", thermometer: "\u{F050F}", battery: "\u{F0079}", cpu: "\u{F035B}", memory: "\u{F035B}",
    disk: "\u{F02CA}", network: "\u{F05A9}", shield: "\u{F0498}", power: "\u{F0241}"}

function glyph(spec, fallback) {
    var key = spec && spec.icon
    if (["gear-heart", "gear-bolt", "gear-shield"].includes(key)) return key
    if (key === "skull") return "\u{F068C}"
    if (!key || key === "auto") {
        if (fallback) return fallback
        key = (sources[spec && spec.source] || [])[1]
    }
    return symbols[key] || icon(key)
}

function aliases(id) {
    if (id === "care") return "Doctor System health OniNix Doctor"
    if (id === "updates") return "System updates maintenance"
    return ""
}

function meta(id, library) {
    var spec = (library || {})[id]
    var data = catalog[id] || [id, "", 55]
    return {title: spec ? spec.name : data[0], glyph: glyph(spec, data[1]), priority: data[2]}
}

function customIds(library, target) {
    return Object.keys(library || {}).filter(id => /^w_[a-f0-9]{12}$/.test(id)
        && (library[id].target === target || library[id].target === "both"))
}

function critical(spec, value, discharging, previous) {
    if (!spec || !Number.isFinite(spec.threshold) || !Number.isFinite(value) || value < 0) return false
    if (spec.source === "battery") return discharging && value <= spec.threshold + (previous ? 2 : 0)
    if (sources[spec.source]?.[3] === 1) return value === 1
    // A small recovery band prevents a noisy sensor from reshuffling the bar.
    return value >= spec.threshold || (!!previous && value > Math.max(0, spec.threshold - 3))
}

// Never write temporary promotions back to preferences.
function promote(plan, urgent) {
    if (!urgent.length) return plan
    var out = resolve(plan, plan.order.concat(urgent))
    for (var id of urgent) {
        delete out.groups[id]
        out.modes[id] = "compact"
    }
    return out
}

function icon(key) { return glyphs[Math.max(0, icons.indexOf(key))] }
function protectedItem(id) { return ["recording", "microphone", "controls"].includes(id) }

function defaults(style) {
    if (style === "lagoon") return applets.concat(["notebook"], maintenance, telemetry, ["power"])
    if (style === "omarchy") return maintenance.concat(telemetry, applets, ["power"])
    if (style === "plasma") return ["recording", "awake", "displays", "battery", "notebook", "network",
        "microphone", "volume", "notifications", "controls", "capture"].concat(maintenance)
    return applets.concat(["notebook"], maintenance)
}

function base(style, placed, inline) {
    if (style === "classic" && Array.isArray(placed && placed.status))
        return placed.status.filter(id => applets.includes(id) || id === "notebook").concat(maintenance)
    return defaults(style)
}

function groupTitle(spec, id) {
    return (spec.names || {})[id] || (id ? "Group " + id.slice(1) : "None")
}

function groupList(spec) {
    var ids = Object.keys(spec.names || {}).filter(id => /^g[1-9][0-9]{0,6}$/.test(id))
    var used = Object.values(spec.groups || {}).concat(Object.keys(spec.icons || {}))
    for (var id of groupIds) if (used.includes(id) && !ids.includes(id)) ids.push(id)
    return ids.sort((a, b) => Number(a.slice(1)) - Number(b.slice(1)))
}

function nameError(spec, id, text) {
    var name = text.trim()
    if (!name) return "Enter a group name."
    if (name.length > 40 || /[\x00-\x1f\x7f-\x9f\u2028\u2029]/.test(name)) return "Use up to 40 characters on one line."
    if (name.toLowerCase() === "none" || groupList(spec).some(g =>
        g !== id && groupTitle(spec, g).toLowerCase() === name.toLowerCase())) return "Choose a different name."
    return ""
}

function nameGroup(spec, id, text, member) {
    var ids = groupList(spec)
    if (nameError(spec, id, text) || (id && !ids.includes(id))) return spec
    var out = resolve(spec, spec.order)
    if (!id) {
        if (!out.order.includes(member) || protectedItem(member)) return spec
        var n = 1
        while (ids.includes("g" + n)) n++
        id = "g" + n
        out.groups[member] = id
        out.icons[id] = icons[(n - 1) % icons.length]
    }
    if (!out.names) out.names = {}
    out.names[id] = text.trim()
    return out
}

function deleteGroup(spec, id) {
    var out = resolve(spec, spec.order)
    Object.keys(out.groups).forEach(key => { if (out.groups[key] === id) delete out.groups[key] })
    delete out.icons[id]
    if (out.names) {
        delete out.names[id]
        if (!Object.keys(out.names).length) delete out.names
    }
    return out
}

function resolve(spec, ids) {
    var s = spec || {}
    var out = {order: [], modes: {}, groups: {}, icons: {}, pins: []}
    var defined = groupList(s)
    if (defined.length) {
        out.names = {}
        defined.forEach(id => { out.names[id] = groupTitle(s, id) })
    }
    ;(s.order || []).concat(ids).forEach(id => {
        if (!ids.includes(id) || out.order.includes(id)) return
        out.order.push(id)
        var mode = (s.modes || {})[id], group = (s.groups || {})[id]
        if (mode === "compact" || mode === "expanded" || (mode === "hidden" && !protectedItem(id))) out.modes[id] = mode
        if (!protectedItem(id) && defined.includes(group)) out.groups[id] = group
        if ((s.pins || []).includes(id)) out.pins.push(id)
    })
    defined.forEach(g => { if (icons.includes((s.icons || {})[g])) out.icons[g] = s.icons[g] })
    return out
}

function plan(style, spec, placed, inline, library) {
    var custom = customIds(library, "panel")
    var out = resolve(spec, base(style, placed, inline).concat(custom))
    if (style === "omarchy" && spec?.order?.includes("care") && !spec.order.includes("updates")) {
        out.order.splice(out.order.indexOf("updates"), 1)
        out.order.splice(out.order.indexOf("care") + 1, 0, "updates")
        if (out.modes.care === "hidden" && !out.modes.updates) out.modes.updates = "hidden"
    }
    if (style === "plasma") out.order.forEach(id => {
        if (spec && (!maintenance.includes(id) || spec.order?.includes(id) || spec.modes?.[id])) return
        if (!custom.includes(id) && !protectedItem(id) && !["awake", "displays", "battery"].includes(id)
            && !(inline || []).includes(id === "care" ? "doctor" : id))
            out.modes[id] = "hidden"
    })
    return out
}

function hubPlan(plan, pins) {
    var adjusted = resolve(plan, plan.order)
    maintenance.concat(telemetry, ["tray", "capture", "power"]).forEach(id => {
        if (!pins.includes(id)) adjusted.modes[id] = "hidden"
        else if (adjusted.modes[id] === "hidden") delete adjusted.modes[id]
    })
    return adjusted
}

function omarchyReordered(spec) {
    return !!spec?.order?.length && plan("omarchy", spec).order.join() !== defaults("omarchy").join()
}

function hasOverrides(spec) {
    return !!spec && (Object.keys(spec.modes || {}).length > 0 ||
        Object.keys(spec.groups || {}).length > 0 || (spec.pins || []).length > 0)
}

function save(style, stored, next) {
    if (!stored) return next
    var custom = (stored.order || []).filter(id => id.startsWith("w_"))
    var full = resolve(stored, defaults(style).concat(custom))
    var missing = full.order.filter(id => !next.order.includes(id) && (stored.order || []).includes(id))
    if (!missing.length) return next
    var merged = resolve(next, next.order)
    missing.forEach(id => {
        merged.order.splice(full.order.indexOf(id), 0, id)
        if (full.modes[id]) merged.modes[id] = full.modes[id]
        if (full.groups[id] && groupList(merged).includes(full.groups[id])) merged.groups[id] = full.groups[id]
        if (full.pins.includes(id)) merged.pins.push(id)
    })
    return merged
}

function change(spec, id, key, value) {
    var out = resolve(spec, spec.order)
    if (key === "icon" && groupList(out).includes(id)) {
        if (icons.includes(value)) out.icons[id] = value
        return out
    }
    if (!out.order.includes(id)) return out
    if (key === "mode") {
        if (value === "auto") delete out.modes[id]
        else if (value === "compact" || value === "expanded" || (value === "hidden" && !protectedItem(id))) out.modes[id] = value
    } else if (key === "group" && !protectedItem(id)) {
        if (groupList(out).includes(value)) {
            if (out.groups[id] === value) return out
            const last = out.order.filter(key => out.groups[key] === value).pop()
            if (last) {
                out.order = out.order.filter(key => key !== id)
                out.order.splice(out.order.indexOf(last) + 1, 0, id)
            }
            out.groups[id] = value
        } else delete out.groups[id]
    } else if (key === "pin") {
        out.pins = out.pins.filter(x => x !== id)
        if (value) out.pins.push(id)
    }
    return out
}

function editorRows(spec) {
    var rows = [], seen = {}
    spec.order.forEach(id => {
        var group = spec.groups[id]
        if (!group) rows.push(id)
        else if (!seen[group]) {
            seen[group] = true
            rows.push(group, ...spec.order.filter(key => spec.groups[key] === group))
        }
    })
    return rows
}

function moveRow(spec, row, before) {
    var group = spec.groups[row]
    if (!group) {
        var members = spec.order.filter(key => key === row || spec.groups[key] === row)
        var target = before && spec.order.find(key => key === before || spec.groups[key] === before)
        return moveBlock(spec, members, target || "")
    }
    if (row === before || (before && spec.groups[before] !== group)) return spec
    var out = resolve(spec, spec.order)
    var siblings = out.order.filter(key => out.groups[key] === group && key !== row)
    siblings.splice(before ? siblings.indexOf(before) : siblings.length, 0, row)
    out.order = out.order.map(key => out.groups[key] === group ? siblings.shift() : key)
    return out
}

function moveBlock(spec, ids, before) {
    if (!ids.length || ids.includes(before)) return spec
    var out = resolve(spec, spec.order)
    var groups = ids.map(id => out.groups[id]).filter(Boolean)
    ids = out.order.filter(id => ids.includes(id) || groups.includes(out.groups[id]))
    if (out.groups[before]) before = out.order.find(id => out.groups[id] === out.groups[before])
    if (ids.includes(before)) return spec
    var moving = out.order.filter(id => ids.includes(id))
    out.order = out.order.filter(id => !ids.includes(id))
    var pos = out.order.indexOf(before)
    if (pos < 0) pos = out.order.length
    out.order = out.order.slice(0, pos).concat(moving, out.order.slice(pos))
    return out
}

// Reduce whole cells. Widths come from rendered delegates, never from allocated width.
function fit(spec, sizes, budget, gap, button, vertical, extraPins, alerts, urgent) {
    var list = [], groups = {}
    var total = 0
    var limit = Math.max(0, Math.floor(budget))
    function add(item) {
        if (list.length) total += gap
        list.push(item)
        total += item.size
    }
    spec.order.forEach(id => {
        var dims = sizes[id]
        if (!dims || spec.modes[id] === "hidden") return
        var priority = meta(id).priority
        if (spec.pins.includes(id) || (extraPins || []).includes(id)) priority += 300
        if ((alerts || []).includes(id)) priority += 500
        if ((urgent || []).includes(id)) priority += 2000
        var g = spec.groups[id]
        if (g) {
            if (!groups[g]) {
                groups[g] = {id: g, members: [], size: button, min: button, priority: 0, compact: true}
                add(groups[g])
            }
            groups[g].members.push(id)
            groups[g].priority = Math.max(priority, groups[g].priority)
            return
        }
        var mode = spec.modes[id]
        var small = Math.ceil(dims.small)
        var compact = vertical || mode === "compact"
        var large = compact ? small : Math.max(small, Math.ceil(dims.large))
        add({id: id, members: [id], size: large, min: small, priority: priority, compact: compact,
             explicit: mode === "expanded", index: list.length})
    })
    if (Object.keys(groups).length) {
        var order = spec.order.map(id => spec.groups[id] || id)
        list.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id))
    }
    var wanted = total
    list.forEach((v, i) => v.index = i)
    var ranked = list.slice().sort((a, b) => a.priority - b.priority || a.index - b.index)
    ;[false, true].forEach(explicit => {
        ranked.forEach(v => {
            if (total <= limit || v.explicit !== explicit || v.size <= v.min) return
            total -= v.size - v.min
            v.compact = true
            v.size = v.min
        })
    })
    var overflow = []
    if (total > limit) {
        total += button + gap
        ranked.forEach(v => {
            if (total <= limit || v.members.some(protectedItem)) return
            total -= v.size + gap
            v.omitted = true
        })
        list.forEach(v => { if (v.omitted) overflow = overflow.concat(v.members) })
        list = list.filter(v => !v.omitted)
        if (overflow.length) list.unshift({id: "more", members: overflow, compact: true, size: button})
    }
    var pos = 0, byId = {}
    list.forEach(item => {
        item.start = pos
        pos += item.size + gap
        byId[item.id] = item
        item.members.forEach(id => { byId[id] = item })
    })
    return {cells: list, byId: byId, more: overflow, used: Math.max(0, pos - gap), wanted: wanted}
}
