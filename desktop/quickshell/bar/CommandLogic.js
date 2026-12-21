.pragma library

var scopes = [
    ["all", "All", "\u{F0349}"], ["apps", "Apps", "\u{F003B}"],
    ["files", "Files", "\u{F024B}"], ["windows", "Windows", "\u{F05AF}"],
    ["settings", "Settings", "\u{F0493}"], ["projects", "Projects", "\u{F062D}"],
    ["agents", "Agents", "\u{F06A9}"], ["meetings", "Meetings", "\u{F036C}"],
    ["shelf", "Shelf", "\u{F0C3F}"],
    ["notes", "Obsidian", "\u{F03EB}"]
]
function orderedIds(saved) {
    const ids = scopes.map(item => item[0])
    return Array.from(new Set(saved.split(",").filter(id => ids.includes(id)).concat(ids)))
}
function moveId(ids, from, to) {
    if (![from, to].every(i => Number.isInteger(i) && i >= 0 && i < ids.length) || from === to) return ids
    const copy = ids.slice()
    copy.splice(to, 0, copy.splice(from, 1)[0])
    return copy
}

function tabRects(widths, width, height, gap) {
    const boxes = []
    let y = 0, first = 0
    while (first < widths.length) {
        const remaining = widths.slice(first).reduce((sum, w) => sum + w + gap, 0)
        const lines = Math.max(1, Math.ceil(remaining / (width + gap)))
        const target = remaining / lines
        let end = first, used = 0
        while (end < widths.length) {
            const next = widths[end] + gap
            if (end > first && (used + next > width + gap || used + next / 2 > target)) break
            used += next
            end++
        }
        const extra = (width + gap - used) / (end - first)
        let x = 0
        for (let i = first; i < end; i++) {
            const right = x + widths[i] + extra
            boxes.push({x:Math.round(x), y, width:Math.round(right) - Math.round(x)})
            x = right + gap
        }
        first = end
        y += height + gap
    }
    return boxes
}

var remoteKinds = ["all", "files", "projects", "agents", "shelf", "notes"]
var engines = [
    ["", "Auto"], ["codex", "Codex"], ["agy", "Agy"], ["claude", "Claude"], ["opencode", "OpenCode"]
]
function openRequest(row, serial, engineIndex, fresh) {
    if (!row || row.serial !== serial) return null
    const request = {op:"open", serial, index:row.index}
    if (row.kind === "agents") {
        if (!engines[engineIndex]) return null
        if (engineIndex) request.engine = engines[engineIndex][0]
        request.fresh = !!fresh
    }
    return request
}
var tools = [
    ["actions", "OniNix actions", "System and desktop commands", "tools actions действия команды", "--show-actions"],
    ["agents", "Agent projects", "Start an agent in a project", "sessions agent агенты сессии", "--show-agents"],
    ["projects", "Project browser", "Terminal, editor and agent shortcuts", "projects проекты", "--show-projects"],
    ["shelf", "Shelf", "Show staged items", "shelf clipboard files полка полку полки"],
    ["meetings", "Meeting recorder", "History and setup", "meet meetings transcript встречи встреча расшифровка запись"],
    ["settings", "Control Station", "System settings", "settings preferences controls настройки параметры"]
]

function normalize(text) {
    return String(text || "").toLowerCase().replace(/\u0451/g, "е").replace(/[\s._+\-/]+/g, " ").trim()
}
function score(query, title, detail) {
    const q = normalize(query)
    if (!q) return 50
    const name = normalize(title)
    if (name === q) return 0
    if (name.startsWith(q)) return 5
    if (name.includes(q)) return 11
    const words = q.split(" ")
    if (words.every(w => name.includes(w))) return 15
    const extra = " " + normalize(detail)
    return words.every(w => name.includes(w) || extra.includes(" " + w)) ? 24 : -1
}
function validPacket(reply, serial, offset) {
    if (reply?.serial !== serial || !Array.isArray(reply.rows) || reply.rows.length > 8 ||
        (reply.more !== undefined && typeof reply.more !== "boolean") ||
        offset + reply.rows.length > 60 || (reply.more && reply.rows.length !== 8)) return false
    return reply.rows.every((row, i) => row?.serial === serial && row.index === offset + i &&
        row.kind !== "all" && remoteKinds.includes(row.kind) && Number.isFinite(row.score) &&
        typeof row.title === "string" && typeof row.detail === "string")
}

function settings(query, catalog) {
    const result = []
    for (const page of catalog.search(query)) {
        const hits = catalog.matches(query, page.id)
        if (!hits.length) hits.push({target: "", title: page.title})
        for (const hit of hits) {
            const rank = score(query, hit.title, page.title)
            result.push({kind:"settings", key:"settings/" + page.id + "/" + hit.target,
                title:hit.title, detail:"Control Station · " + page.title,
                page:page.id === "notifications" ? "notification-settings" : page.id,
                target:hit.target, score:rank < 0 ? 17 : rank})
        }
    }
    return result
}

function actions(query, scope) {
    const result = []
    for (const [id, title, detail, tags, flag] of tools) {
        if (scope !== "all" && scope !== id) continue
        const rank = score(query, title, tags)
        if (rank >= 0) result.push({key:"tool/" + id, kind:"tools", tool:id, flag, title, detail, score:rank})
    }
    return result
}

function combine(nativeRows, diskRows, scope) {
    const items = nativeRows.concat(diskRows.map(r => Object.assign({}, r, {key:"local/" + r.serial + "/" + r.index})))
    const counts = {}
    return items.sort((a,b) => a.score - b.score).filter(row => {
        counts[row.kind] = (counts[row.kind] || 0) + 1
        return scope !== "all" || counts[row.kind] <= 9
    }).slice(0, 100)
}
function step(index, delta, count) {
    if (!count) return -1
    if (Math.abs(delta) > 1) return Math.max(0, Math.min(count - 1, index + delta))
    return (index + delta + count) % count
}
