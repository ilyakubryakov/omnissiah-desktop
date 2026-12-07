.pragma library
var DEFAULT = {width: 600, height: 600}
var MIN = 300
var MAX = 950

function clampPermille(value, fallback) {
    return typeof value === "number" && isFinite(value) ? Math.max(MIN, Math.min(MAX, Math.round(value))) : fallback
}
function clampSize(pref) {
    const value = pref && typeof pref === "object" ? pref : {}
    return {width: clampPermille(value.width, DEFAULT.width), height: clampPermille(value.height, DEFAULT.height)}
}
function cardSize(screenW, screenH, pref, minW, minH) {
    const size = clampSize(pref)
    const fit = (screen, permille, least) => Math.max(0, Math.min(screen, Math.max(Math.min(least, screen), Math.round(screen * permille / 1000))))
    return {width: fit(screenW, size.width, minW), height: fit(screenH, size.height, minH)}
}
function resized(startW, startH, dx, dy, edgeX, edgeY, screenW, screenH, stored, minW, minH) {
    const kept = clampSize(stored)
    const permille = (start, delta, edge, screen, keep, least) => {
        if (edge === 0 || delta === 0 || !(screen > 0)) return keep
        const raw = start + 2 * delta * edge
        const floor = Math.min(least || 0, screen)
        const shown = Math.max(floor, Math.min(screen, raw))
        return Math.round(shown) === Math.round(Math.max(floor, Math.min(screen, start))) ? keep : raw * 1000 / screen
    }
    return clampSize({width: permille(startW, dx, edgeX, screenW, kept.width, minW),
                      height: permille(startH, dy, edgeY, screenH, kept.height, minH)})
}
function inside(x, y, width, height) {
    return x >= 0 && y >= 0 && x < width && y < height
}
function columns(gridWidth, minCell, most) {
    return Math.max(1, Math.min(most, Math.floor(gridWidth / Math.max(1, minCell))))
}
function cellWidth(gridWidth, count) {
    return Math.max(1, Math.floor(gridWidth / Math.max(1, count)))
}
