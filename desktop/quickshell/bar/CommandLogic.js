.pragma library

var scopes = [
    ["all", "All", "\u{F0349}"], ["apps", "Apps", "\u{F003B}"],
    ["files", "Files", "\u{F024B}"], ["windows", "Windows", "\u{F05AF}"],
    ["settings", "Settings", "\u{F0493}"], ["projects", "Projects", "\u{F062D}"],
    ["agents", "Agents", "\u{F06A9}"], ["meetings", "Meetings", "\u{F036C}"],
    ["shelf", "Shelf", "\u{F0C3F}"], ["notes", "Obsidian", "\u{F03EB}"],
    ["actions", "Actions", "\u{F049B}"]
]

function orderedIds(saved) {
    const ids = scopes.map(item => item[0])
    return Array.from(new Set(String(saved || "").split(",").filter(id => ids.includes(id)).concat(ids)))
}

function moveId(ids, from, to) {
    if (![from, to].every(i => Number.isInteger(i) && i >= 0 && i < ids.length) || from === to) return ids
    const copy = ids.slice()
    copy.splice(to, 0, copy.splice(from, 1)[0])
    return copy
}

function scopeNumber(position) {
    return position >= 0 && position < 10 ? String((position + 1) % 10) : ""
}

function glyph(row) {
    if (row.live) return "\u{F018D}"
    const icons = {
        terminal: "\u{F018D}", code: "\u{F0A1E}", agent: "\u{F06A9}", emacs: "\u{F03EB}",
        resume: "\u{F0450}", new: "\u{F0415}", newSession: "\u{F0415}", end: "\u{F04DB}",
        confirm: "\u{F002A}", cancel: "\u{F004D}", open: "\u{F03CC}", reveal: "\u{F0770}"
    }
    const key = row.action || row.tool || row.kind
    return icons[key] || scopes.find(s => s[0] === key)?.[2] || "\u{F0054}"
}

function shortcuts(row, caps) {
    const allow = key => {
        if (!caps || typeof caps !== "object") return true
        if (key === "terminal") return caps.terminal !== false
        if (key === "code") return caps.code !== false
        if (key === "emacs") return caps.emacs !== false
        if (["agent", "new", "newSession", "resume"].includes(key))
            return caps.terminal !== false && caps.hasAgent !== false
        return true
    }
    switch (row?.kind) {
    case "projects":
        return [["terminal", "Terminal", 1], ["code", "VS Code", 2], ["agent", "Agent", 3],
                ["emacs", "Emacs", 4], ["resume", "Resume", 5], ["new", "New session", 6]]
            .filter(item => allow(item[0]))
    case "agents":
        return [["newSession", "New session", 0], ["resume", "Resume", 5], ["code", "VS Code", 6]]
            .filter(item => allow(item[0]))
            .concat(row.live ? [["end", row.stopping ? "Force close" : "End session", 0]] : [])
    case "shelf": return row.history ? [] : [["open", "Open item", 1]]
    case "files": return [["reveal", "Show in folder", 1]]
    default: return []
    }
}

function actionRows(row, caps) {
    return shortcuts(row, caps).map(([action, title], index) => ({
        kind: "pickAction", key: "action/" + action, action, title,
        digit: action === "end" ? "" : String(index + 1),
        detail: action === "end" ? "Confirmation required" : ""
    }))
}

var remoteKinds = ["all", "files", "projects", "agents", "shelf", "notes", "actions"]
var engines = [
    ["", "Auto"], ["codex", "Codex"], ["agy", "Agy"], ["claude", "Claude"], ["opencode", "OpenCode"]
]

function openRequest(row, serial, engineIndex, fresh, action) {
    if (!row || row.serial !== serial) return null
    const request = {op: "open", serial, index: row.index}
    if (row.kind === "agents" || row.kind === "projects") {
        if (!engines[engineIndex]) return null
        if (row.kind === "agents") {
            if (!action) request.fresh = !!fresh
            if (engineIndex && (action === "resume" || (!action && (fresh || !row.live))))
                request.engine = engines[engineIndex][0]
        } else {
            if (fresh && !action) action = "terminal"
            if (engineIndex && ["agent", "new", "resume"].includes(action))
                request.engine = engines[engineIndex][0]
        }
    } else if (fresh && !action) {
        if (row.kind === "files") action = "reveal"
        if (row.kind === "shelf" && !row.history) action = "open"
    }
    if (action) request.action = action
    return request
}

function choices(items, text) {
    if (!items) return []
    return items.map((item, index) => ({text: item, index, score: score(text, item, "")}))
        .filter(row => row.score >= 0).sort((a, b) => a.score - b.score)
}

var tools = [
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
        offset + reply.rows.length > 500 || (reply.more && reply.rows.length !== 8)) return false
    return reply.rows.every((row, i) => row?.serial === serial && row.index === offset + i &&
        row.kind !== "all" && remoteKinds.includes(row.kind) && Number.isFinite(row.score) &&
        typeof row.title === "string" && typeof row.detail === "string")
}

function settings(query, catalog, laptop = false) {
    const result = []
    for (const page of catalog.search(query, laptop)) {
        const hits = catalog.matches(query, page.id, laptop)
        if (!hits.length) hits.push({target: "", title: page.title})
        for (const hit of hits) {
            const rank = score(query, hit.title, page.title)
            result.push({kind: "settings", key: "settings/" + page.id + "/" + hit.target,
                title: hit.title, detail: "Control Station · " + page.title,
                page: page.id === "notifications" ? "notification-settings" : page.id,
                target: hit.target, score: rank < 0 ? 17 : rank})
        }
    }
    return result
}

function actions(query, scope) {
    const result = []
    for (const [id, title, detail, tags] of tools) {
        if (scope !== "all" && scope !== id) continue
        const rank = score(query, title, tags)
        if (rank >= 0) result.push({key: "tool/" + id, kind: "tools", tool: id, title, detail, score: rank})
    }
    return result
}

function combine(nativeRows, diskRows, scope) {
    const items = nativeRows.concat(diskRows.map(r => Object.assign({}, r, {key: "local/" + r.serial + "/" + r.index})))
    // Equal scores keep source order: exact app names before same-named files.
    const counts = {}
    // Keep running sessions together and preserve provider/recency order within each rank.
    return items.map((row, order) => ({row, order})).sort((a, b) =>
        (scope === "agents" ? Number(!!b.row.live) - Number(!!a.row.live) : 0)
        || a.row.score - b.row.score || a.order - b.order).map(item => item.row).filter(row => {
        counts[row.kind] = (counts[row.kind] || 0) + 1
        return scope !== "all" || counts[row.kind] <= 9
    }).slice(0, scope === "all" ? 100 : items.length)
}

function step(index, delta, count) {
    if (!count) return -1
    if (Math.abs(delta) > 1) return Math.max(0, Math.min(count - 1, index + delta))
    return (index + delta + count) % count
}
