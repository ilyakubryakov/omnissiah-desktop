.pragma library

function clampCoord(value, max) {
    const upper = Math.max(1, Math.floor(max || 1)) - 1
    return Math.max(0, Math.min(upper, Math.floor(value || 0)))
}

function nudge(x, y, dx, dy, width, height, fast) {
    const step = fast ? 10 : 1
    return {
        x: clampCoord(x + dx * step, width),
        y: clampCoord(y + dy * step, height)
    }
}

function zoomStep(current, delta) {
    const sizes = [7, 9, 11, 13, 15, 17, 19, 21]
    const idx = sizes.indexOf(current)
    const start = idx >= 0 ? idx : 2
    const next = Math.max(0, Math.min(sizes.length - 1, start + (delta > 0 ? -1 : 1)))
    return sizes[next]
}

function clipRect(px, py, grid, imgW, imgH) {
    const w = Math.max(1, Math.floor(imgW || 1))
    const h = Math.max(1, Math.floor(imgH || 1))
    const size = Math.max(3, Math.min(Math.floor(grid || 11), Math.min(w, h)))
    const half = Math.floor(size / 2)
    const x = Math.max(0, Math.min(w - size, clampCoord(px, w) - half))
    const y = Math.max(0, Math.min(h - size, clampCoord(py, h) - half))
    return { x: x, y: y, w: size, h: size }
}

function loupePosition(cursorX, cursorY, screenW, screenH, boxW, boxH, gap) {
    const pad = Math.max(0, gap || 16)
    let x = cursorX + pad
    let y = cursorY + pad
    if (x + boxW + pad > screenW) x = cursorX - boxW - pad
    if (y + boxH + pad > screenH) y = cursorY - boxH - pad
    x = Math.max(pad, Math.min(Math.max(pad, screenW - boxW - pad), x))
    y = Math.max(pad, Math.min(Math.max(pad, screenH - boxH - pad), y))
    return { x: Math.round(x), y: Math.round(y) }
}

function isDarkRgb(r, g, b) {
    return (0.2126 * (r || 0) + 0.7152 * (g || 0) + 0.0722 * (b || 0)) < 140
}
