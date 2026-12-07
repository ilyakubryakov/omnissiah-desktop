.pragma library

function trackChipShown(hasPlayer, playing, cardOpen) {
    return !!hasPlayer && (!!playing || !!cardOpen)
}

function clamp(value, low, high) { return Math.max(low, Math.min(high, value)) }

function parse(line, bars) {
    const values = String(line || "").split(";").filter(v => v !== "")
    if (!values.length || values.length < bars) return null
    return values.slice(0, bars).map(v => clamp(parseInt(v) || 0, 0, 100) / 100)
}

function resample(levels, columns) {
    const group = Math.max(1, Math.floor(levels.length / Math.max(1, columns)))
    const out = []
    for (let i = 0; i < columns; i++) {
        let peak = 0
        for (let j = i * group; j < (i + 1) * group && j < levels.length; j++) peak = Math.max(peak, levels[j] || 0)
        out.push(peak)
    }
    return out
}

function smooth(current, target, dt, attack, release) {
    const up = 1 - Math.exp(-Math.max(0, dt) / attack), down = 1 - Math.exp(-Math.max(0, dt) / release)
    const out = []
    for (let i = 0; i < target.length; i++) {
        const from = current[i] || 0, to = target[i] || 0
        out.push(from + (to - from) * (to > from ? up : down))
    }
    return out
}

function settled(current, target, epsilon) {
    if (current.length !== target.length) return false
    for (let i = 0; i < target.length; i++)
        if (Math.abs((current[i] || 0) - (target[i] || 0)) > epsilon) return false
    return true
}

function layout(width, height, bars, minPitch, maxPitch) {
    const fit = Math.max(1, Math.floor(Math.max(0, width) / minPitch))
    const group = Math.max(1, Math.ceil(bars / fit))
    const columns = Math.max(1, Math.floor(bars / group))
    const pitch = Math.floor(clamp(Math.max(0, width) / columns, minPitch, maxPitch))
    const rows = Math.max(1, Math.floor(Math.max(0, height) / 2 / pitch))
    return {columns: columns, group: group, pitch: pitch, rows: rows,
        dot: Math.max(1, Math.round(pitch * 0.62)), width: columns * pitch, height: rows * 2 * pitch}
}

function litRows(level, rows) {
    return clamp(Math.round(clamp(level || 0, 0, 1) * rows), 1, rows)
}

function playedColumns(position, length, columns) {
    if (!(length > 0) || !(position >= 0)) return -1
    return clamp(Math.round(position / length * columns), 0, columns)
}

function seen(mapped, minimized, locked, workspace, activeWorkspace, dpms) {
    if (!mapped || minimized || locked || dpms === false || dpms === 0) return false
    const known = id => id !== null && id !== undefined
    return !known(workspace) || !known(activeWorkspace) || workspace === activeWorkspace
}

var attack = 0.018
var release = 0.16

function animating(seen, playing, current, target) {
    return !!seen && (!!playing || !settled(current, target, 0.002))
}

function litPacked(levels, columns, rows, slots) {
    const out = []
    for (let i = 0; i < slots; i++) out.push(i < columns ? litRows(levels[i], rows) : 0)
    return out
}

function playhead(position, length, columns) {
    if (!(length > 0) || !(position >= 0)) return -1
    return clamp(position / length * columns, 0, columns)
}

function cavaWanted(windowSeen, cardSeen, screenOn, playing) {
    return (!!windowSeen || !!cardSeen) && !!screenOn && !!playing
}

function windowedSize(sizes, current) {
    for (let i = sizes.length - 1; i >= 0; i--)
        if (!current || (sizes[i].width !== current.width && sizes[i].height !== current.height)) return sizes[i]
    return null
}

function formatTime(seconds) {
    const s = Math.max(0, Math.floor(seconds || 0))
    const tail = String(Math.floor(s / 60) % 60).padStart(s >= 3600 ? 2 : 1, "0") + ":" + String(s % 60).padStart(2, "0")
    return s >= 3600 ? Math.floor(s / 3600) + ":" + tail : tail
}

function subtitle(artist, album) {
    return [artist, album].map(s => String(s || "").trim()).filter(s => s).join(" · ")
}

function tier(width, height, unit) {
    if (width < 30 * unit || height < 20 * unit) return "compact"
    return width < 48 * unit || height < 30 * unit ? "regular" : "full"
}

function restoredSize(saved, fallback, minimum, maximum) {
    const ok = saved && isFinite(saved.width) && isFinite(saved.height) && saved.width > 0 && saved.height > 0
    const source = ok ? saved : fallback
    return {width: Math.round(clamp(source.width, minimum.width, maximum.width)),
        height: Math.round(clamp(source.height, minimum.height, maximum.height))}
}
