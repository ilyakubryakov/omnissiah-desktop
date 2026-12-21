.pragma library

var roles = ["background", "foreground", "accent", "red", "green", "yellow", "blue", "magenta", "cyan"]
var moods = ["soft", "vivid", "muted"]
var modes = ["dark", "light"]
var limit = 12

function colors(value, partial) {
    if (!value || typeof value !== "object" || Array.isArray(value)) return null
    const copy = {}
    for (const role of roles) {
        const color = value[role]
        if (partial && color === undefined) continue
        if (typeof color !== "string" || !/^#[0-9a-f]{6}$/i.test(color)) return null
        copy[role] = color
    }
    return copy
}

function request(op, path, mood, mode, blur, current) {
    if (op === "preview") {
        if (typeof path !== "string" || !path || !moods.includes(mood) || !modes.includes(mode)) return null
        const locked = colors(current?.locked || {}, true)
        return locked ? {op, path, mood, mode, blur: Math.max(0, Math.min(20, Math.round(Number(blur) || 0))), locked} : null
    }
    if (!["save", "favorite", "export"].includes(op) || !current || !modes.includes(current.mode)) return null
    const clean = colors(current.colors, false)
    if (!clean) return null
    const payload = {op, colors: clean, mode: current.mode}
    if (op === "save") payload.title = String(current.title || "").trim()
    return payload
}

function savedId(reply, request) {
    if (reply?.ok !== true || request?.op !== "save" || typeof reply.id !== "string") return ""
    const match = /^studio-(light|dark)-[a-f0-9]{16}$/.exec(reply.id)
    return match && match[1] === request.mode ? reply.id : ""
}

function candidate(reply, request) {
    const clean = colors(reply?.colors, false)
    if (!clean || !reply.ok || reply.mode !== request.mode) return null
    for (const name of Object.keys(request.locked)) {
        if (request.locked[name].toLowerCase() !== clean[name].toLowerCase()) return null
    }
    return {
        colors: clean, mode: reply.mode, mood: request.mood, blur: request.blur,
        locked: Object.assign({}, request.locked),
        preview: typeof reply.preview === "string" && reply.preview.startsWith("file:///") ? reply.preview : "",
        nearest: typeof reply.nearest === "string" ? reply.nearest : ""
    }
}

function append(history, index, entry) {
    return history.slice(0, index + 1).concat([entry]).slice(-limit)
}

function toggle(history, index, role) {
    const entry = history[index]
    if (!entry || !roles.includes(role)) return history
    const next = history.slice()
    const locked = Object.assign({}, entry.locked)
    if (locked[role]) delete locked[role]
    else locked[role] = entry.colors[role]
    next[index] = Object.assign({}, entry, {locked})
    return next
}

function rgb(hex) {
    return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
}

function linear(hex) {
    return rgb(hex).map(v => {
        const x = v / 255
        return x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4)
    })
}

function luminance(hex) {
    const v = linear(hex)
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
}

function contrast(a, b) {
    const x = luminance(a), y = luminance(b)
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

function hsl(hex) {
    const channels = rgb(hex).map(v => v / 255)
    const r = channels[0], g = channels[1], b = channels[2]
    const high = Math.max(r, g, b), low = Math.min(r, g, b)
    const span = high - low, light = (high + low) / 2
    const hue = !span ? 0 : high === r ? (g - b) / span : high === g ? 2 + (b - r) / span : 4 + (r - g) / span
    return [Math.round((hue * 60 + 360) % 360) % 360,
        span ? Math.round(100 * span / (1 - Math.abs(2 * light - 1))) : 0, Math.round(light * 100)]
}

function oklch(hex) {
    const v = linear(hex)
    const cone = (r, g, b) => Math.pow(v[0] * r + v[1] * g + v[2] * b, 1 / 3)
    const l = cone(0.4122214708, 0.5363325363, 0.0514459929)
    const m = cone(0.2119034982, 0.6806995451, 0.1073969566)
    const s = cone(0.0883024619, 0.2817188376, 0.6299787005)
    const light = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s
    const a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s
    const b = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
    const chroma = Math.hypot(a, b)
    return [light, chroma, chroma < 0.00001 ? null : (Math.atan2(b, a) * 180 / Math.PI + 360) % 360]
}

function inspect(hex) {
    const h = hsl(hex), c = oklch(hex)
    return "RGB " + rgb(hex).join(" ") + "   ·   HSL " + h[0] + "° " + h[1] + "% " + h[2] +
        "%   ·   OKLCH " + (c[0] * 100).toFixed(1) + "% " + c[1].toFixed(3) +
        (c[2] === null ? "" : " " + Math.round(c[2]) % 360 + "°")
}
