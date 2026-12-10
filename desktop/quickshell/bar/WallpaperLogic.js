.pragma library

function parse(text) {
    let saved = null
    try { saved = JSON.parse(text) } catch (_) {}
    const object = value => value !== null && typeof value === "object" && !Array.isArray(value)
    const path = value => typeof value === "string" && value.startsWith("/") && !value.includes("\u0000") ? value : ""
    const state = { fallback: "", outputs: {}, stamps: {} }
    if (!object(saved)) return state
    state.fallback = path(saved.default)
    for (const [name, value] of Object.entries(object(saved.outputs) ? saved.outputs : {}))
        if (path(value)) state.outputs[name] = value
    for (const [name, value] of Object.entries(object(saved.stamps) ? saved.stamps : {}))
        if (Number.isFinite(value)) state.stamps[name] = value
    return state
}

function imageKey(state, output) {
    const path = state.outputs[output] || state.fallback
    return path ? (state.stamps[path] || 0) + " " + path : ""
}

function url(key) {
    if (!key) return ""
    const split = key.indexOf(" ")
    if (split < 0) return ""
    const path = key.slice(split + 1)
    return "file://" + path.split("/").map(encodeURIComponent).join("/") + "?v=" + encodeURIComponent(key.slice(0, split))
}
