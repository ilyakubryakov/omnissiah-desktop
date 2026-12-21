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

function galleryIndex(rows, current, selected) {
    if (!rows.length) return -1
    const index = rows.findIndex(row => row.path === current)
    if (index >= 0) return index
    return Math.max(0, rows.findIndex(row => row.path === selected))
}

function cycle(index, step, count) {
    return count > 0 ? ((index + step) % count + count) % count : -1
}

function vertical(index, delta, columns, count) {
    if (index < 0 || index >= count || columns < 1) return -1
    const column = index % columns
    const height = Math.ceil((count - column) / columns)
    return column + cycle(Math.floor(index / columns), delta, height) * columns
}

function scrub(start, fromX, x, spacing, count) {
    if (spacing <= 0) return start
    return cycle(start, Math.trunc((x - fromX) / spacing), count)
}

function thumbnailIndex(rows, previews, selected, first, end, settled) {
    if (selected < 0 || !rows[selected]) return -1
    if (previews[rows[selected].path] === undefined) return selected
    if (!settled) return -1
    first = Math.max(0, first)
    end = Math.min(end, rows.length)
    let next = -1
    for (let i = first; i < end; i++) {
        if (previews[rows[i].path] !== undefined) continue
        if (next < 0 || Math.abs(i - selected) < Math.abs(next - selected)) next = i
    }
    return next
}

function thumbnailBatch(rows, previews, selected, first, end, settled) {
    const next = thumbnailIndex(rows, previews, selected, first, end, settled)
    if (next < 0) return []
    if (next === selected) return [rows[next].path]
    const pending = []
    for (let i = Math.max(0, first); i < Math.min(end, rows.length); i++)
        if (previews[rows[i].path] === undefined) pending.push(i)
    pending.sort((a, b) => Math.abs(a - selected) - Math.abs(b - selected))
    return pending.slice(0, 12).map(i => rows[i].path)
}

function rememberThumbnail(cache, path, url, selected, viewport) {
    const next = Object.assign({}, cache, {[path]:url})
    const keys = Object.keys(next)
    const limit = Math.max(128, viewport * 3)
    let remove = keys.length - limit
    for (const key of keys) {
        if (remove <= 0) break
        if (key !== selected && key !== path) { delete next[key]; remove-- }
    }
    return next
}
