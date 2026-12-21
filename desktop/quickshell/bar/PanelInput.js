.pragma library

function addressOf(value) { return value && !value.startsWith("0x") ? "0x" + value : value }
function windowsByAddress(windows) {
    const index = new Map()
    for (const window of windows) {
        const key = addressOf(window?.address)
        if (key && !index.has(key)) index.set(key, window)
    }
    return index
}

function wheel(remainder, delta) {
    const total = (remainder * delta < 0 ? 0 : remainder) + delta
    return {remainder: total % 120, step: Math.abs(total) < 120 ? 0 : Math.sign(total)}
}
function adjacent(workspaces, current, step) {
    const ids = workspaces.map(w => w.id).filter(id => id >= 1 && id <= 10)
    const index = ids.indexOf(current)
    return index < 0 || !step ? null : ids[index + step] || null
}
function typingKeyboard(name) {
    return !/power-button|sleep-button|video-bus|hotkeys|consumer-control|system-control|virtual-keyboard|headset|wmi-/i.test(name)
}
function track(player, direction) {
    if (!player) return
    if (direction > 0 && player.canGoPrevious) player.previous()
    if (direction < 0 && player.canGoNext) player.next()
}

function nextEnabled(rows, index, direction) {
    const n = rows.length
    if (!n) return -1
    let cursor = index < 0 && direction < 0 ? 0 : index
    for (let i = 0; i < n; i++) {
        cursor = (cursor + direction + n) % n
        if (rows[cursor] && rows[cursor].enabled !== false) return cursor
    }
    return -1
}

function currentFirst(pages, current, query) {
    if (!query.trim()) return pages
    return pages.filter(p => p.id === current).concat(pages.filter(p => p.id !== current))
}

function panelStrip(iw, ih, sw, sh, height, bottom) {
    if (!(iw > 0 && ih > 0 && sw > 0 && sh > 0 && height > 0)) return null
    const scale = Math.max(sw / iw, sh / ih)
    const x = Math.max(0, Math.floor((iw - sw / scale) / 2))
    const y = Math.max(0, Math.floor((ih - sh / scale) / 2))
    const band = Math.max(1, Math.min(ih - 2 * y, Math.ceil(height / scale)))
    return {x:x, y:bottom ? ih - y - band : y, width:iw - 2 * x, height:band}
}
