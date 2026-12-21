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

function applicationIndex(apps) {
    return Object.values(apps).map(e => {
        const name = e.name || e.id
        const words = name.replace(/([a-zа-я])([A-ZА-Я])/g, "$1 $2").split(/[\s._+\-\/]+/).filter(Boolean)
        const initials = words.length > 1 ? words.map(w => w[0]).join("").toLowerCase() : ""
        const text = [name, e.id, e.genericName, e.comment].concat(Array.from(e.keywords || []), Array.from(e.categories || [])).join(" ").toLowerCase()
        return {key: "app:" + e.id, id: e.id.toLowerCase(), name: name.toLowerCase(), initials: initials, text: text}
    })
}
function search(index, raw) {
    const q = raw.trim().toLowerCase()
    if (!q) return []
    const words = q.split(/\s+/)
    const matches = []
    for (const app of index) {
        if (!words.every(w => app.text.includes(w) || (w.length > 1 && app.initials.startsWith(w)))) continue
        const rank = app.id === q ? 0 : app.name === q ? 1 : app.name.startsWith(q) ? 2 :
            app.initials === q ? 3 : app.id.startsWith(q) ? 4 : app.name.includes(q) ? 5 : 6
        matches.push({app: app, rank: rank})
    }
    return matches.sort((a, b) => a.rank - b.rank || a.app.name.length - b.app.name.length ||
        a.app.name.localeCompare(b.app.name) || a.app.key.localeCompare(b.app.key)).map(r => r.app.key)
}
