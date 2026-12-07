.pragma library

function fullscreenOn(clients, monitor) {
    if (!monitor || monitor.disabled || monitor.dpmsStatus === false) return false
    const workspace = monitor.specialWorkspace?.id || monitor.activeWorkspace?.id
    return workspace !== undefined && clients.some(client => client.monitor === monitor.id
        && client.workspace?.id === workspace && client.mapped !== false && client.hidden !== true
        && client.visible !== false && (client.fullscreen & 2) !== 0 && !musicVisualizer(client))
}

function musicVisualizer(client) {
    return client["class"] === "org.quickshell" && client.title === "Music visualizer"
}

function sender(n) {
    var app = n.app_name || "Application"
    if (app === "KDE Connect" && n.summary)
        return {key: app + "\u0000" + n.summary, title: app + " · " + n.summary, relayed: true}
    return {key: app, title: app, relayed: false}
}

function relayedLines(n) {
    var lines = plainText(n.body).split("\n").map(function (line) { return line.trim() })
    while (lines.length && lines[0] === "") lines.shift()
    return lines
}
function headline(n) {
    if (!sender(n).relayed) return n.summary || "Notification"
    return relayedLines(n)[0] || n.summary
}
function detail(n) {
    return sender(n).relayed ? relayedLines(n).slice(1).join("\n").trim() : plainText(n.body)
}
function foldText(n) { return sender(n).relayed ? plainText(n.body) || n.summary : (n.summary || "") }
function hasActions(n) { return !!n.actions && Object.keys(n.actions).length > 0 }

function dayStart(now) {
    var day = new Date(now)
    day.setHours(0, 0, 0, 0)
    return day.getTime() / 1000
}

function timeLabel(time, now) {
    if (!(time > 0)) return ""
    var today = dayStart(now), at = new Date(time * 1000)
    var two = function (value) { return (value < 10 ? "0" : "") + value }
    if (time >= today) return two(at.getHours()) + ":" + two(at.getMinutes())
    var yesterday = new Date(today * 1000)
    yesterday.setDate(yesterday.getDate() - 1)
    if (time >= yesterday.getTime() / 1000) return "Yesterday"
    return at.getDate() + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][at.getMonth()]
}

function stacks(current, history, now) {
    var live = {}, out = {attention: [], today: [], earlier: [], quiet: [], flat: true, count: 0}
    var folds = {}, bySender = {}
    current.forEach(function (n) { live[n.id] = true })
    var all = current.concat(history.filter(function (n) { return !live[n.id] }))
        .sort(function (a, b) { return b.id - a.id })
    out.flat = !all.some(function (n) { return n.time > 0 })
    var today = dayStart(now)
    all.forEach(function (n) {
        var isLive = !!live[n.id], from = sender(n)
        var section = isLive && (n.tier === "critical" || n.tier === "important") ? "attention"
            : n.tier === "quiet" ? "quiet"
            : out.flat || n.time >= today ? "today" : "earlier"
        var alone = isLive && (section === "attention" || hasActions(n))
        var foldKey = section + "\u0000" + from.key + "\u0000" + (alone ? "#" + n.id : foldText(n))
        var row = folds[foldKey]
        out.count++
        if (row) {
            row.ids.push(String(n.id)); row.count++
            row.stack.ids.push(String(n.id)); row.stack.count++
            return
        }
        var stackKey = alone || section === "attention" ? foldKey : section + "\u0000" + from.key
        var stack = bySender[stackKey]
        if (!stack) {
            stack = bySender[stackKey] = {key: stackKey, title: from.title, rows: [], ids: [], count: 0, time: n.time || 0, live: false}
            out[section].push(stack)
        }
        row = folds[foldKey] = {key: foldKey, notification: n, ids: [String(n.id)], count: 1, live: isLive, time: n.time || 0, stack: stack}
        stack.rows.push(row); stack.ids.push(String(n.id)); stack.count++
        stack.live = stack.live || isLive
    })
    return out
}

function editorKey(owner, id) { return String(owner || "") + "#" + id }
function rowEdited(row, owner, editing) {
    return !!editing && row.ids.some(function (id) { return editorKey(owner, id) === editing })
}

function preview(model, limit) {
    return model.attention.concat(model.today, model.earlier)
        .sort(function (a, b) { return b.rows[0].notification.id - a.rows[0].notification.id }).slice(0, limit)
}

function shadowEdges(stack) { return Math.max(0, Math.min(2, stack.rows.length - 1)) }

function chunks(ids, size) {
    var out = []
    for (var i = 0; i < ids.length; i += size) out.push(ids.slice(i, i + size))
    return out
}

function ruleTier(rules, app, summary) {
    for (var i = 0; i < (rules || []).length; i++) {
        var r = rules[i]
        if (r.app === app && r.summary === summary) return r.tier
    }
    return "normal"
}

function tierLabel(tier) {
    return {important: "Important", quiet: "Quiet", hidden: "Hidden", critical: "Critical"}[tier] || ""
}

function plainText(body) {
    return String(body || "").replace(/<[^>]*>/g, "")
        .replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
        .replace(/&quot;/g, '"').replace(/&#39;/g, "'")
}

function links(body) {
    var matches = String(body || "").match(/https?:\/\/[^\s<>"']+/gi) || []
    var out = []
    matches.forEach(function (url) {
        url = url.replace(/&amp;/g, "&").replace(/[.,;!?)]+$/, "")
        if (out.indexOf(url) < 0 && out.length < 3) out.push(url)
    })
    return out
}

function verificationCode(summary, body) {
    var text = plainText(summary + " " + body)
    if (!/verif|one.time|login|sign.in|authentic|security|код|подтвержд|вход/i.test(text)) return ""
    var match = text.match(/\b\d{4,8}\b/)
    return match ? match[0] : ""
}

var POPUP_PLACEMENTS = ["top-left", "top-center", "top-right", "bottom-left", "bottom-right"]
var POPUP_ORDERS = ["edge", "top"]
var POPUP_DEFAULTS = {placement: "top-right", screen: "main", order: "edge"}

function placementLabel(placement) {
    return {"top-left": "Top left", "top-center": "Top center", "top-right": "Top right",
            "bottom-left": "Bottom left", "bottom-right": "Bottom right"}[placement] || ""
}

function popupPrefs(value) {
    var v = value && typeof value === "object" ? value : {}
    return {
        placement: POPUP_PLACEMENTS.indexOf(v.placement) >= 0 ? v.placement : POPUP_DEFAULTS.placement,
        screen: typeof v.screen === "string" && /^[\w.:-]{1,64}$/.test(v.screen) ? v.screen : POPUP_DEFAULTS.screen,
        order: POPUP_ORDERS.indexOf(v.order) >= 0 ? v.order : POPUP_DEFAULTS.order
    }
}

function popupAtBottom(placement) { return String(placement).indexOf("bottom-") === 0 }

function popupAnchors(placement) {
    var p = popupPrefs({placement: placement}).placement
    return {top: !popupAtBottom(p), bottom: popupAtBottom(p), left: /-left$/.test(p), right: /-right$/.test(p)}
}

function popupOrder(rows, placement, order) {
    var newestFirst = (rows || []).slice().sort(function (a, b) { return (b.id || 0) - (a.id || 0) })
    return popupAtBottom(placement) && order !== "top" ? newestFirst.reverse() : newestFirst
}

function popupRows(rows, fullscreen, placement, order) {
    var shown = fullscreen ? (rows || []).filter(function (n) { return n.urgency === "critical" || n.tier === "important" }) : rows
    return popupOrder(shown, placement, order)
}

function popupOutputs(names, edge) {
    return (names || []).filter(function (name) { return !!name && name !== edge })
}

function popupOutput(choice, main, focused, names, edge, roles) {
    if (roles === "main") return (names || []).indexOf(main) >= 0 ? main : ""
    if (roles !== "known") return ""
    var allowed = popupOutputs(names, edge)
    var wanted = choice === "focused" ? focused : choice === "main" ? main : choice
    if (allowed.indexOf(wanted) >= 0) return wanted
    return allowed.indexOf(main) >= 0 ? main : (allowed[0] || "")
}

function popupRoles(state, noEdgeHost, waited) {
    if (state === "loaded") return "known"
    return noEdgeHost && waited ? "known" : "wait"
}

function popupHiddenByDrawer(drawerOutput, stackOutput) {
    return !!drawerOutput && drawerOutput === stackOutput
}

function popupAtEnd(contentY, contentHeight, height, slack) {
    return contentY >= contentHeight - height - (slack || 0)
}

function popupNewestY(newestLast, contentHeight, height) {
    return newestLast ? Math.max(0, contentHeight - height) : 0
}

function popupPinned(newestLast, contentY, contentHeight, height, slack) {
    return newestLast ? popupAtEnd(contentY, contentHeight, height, slack) : contentY <= (slack || 0)
}

function popupScreenChoices(names, edge, current) {
    var out = [{value: "main", label: "Main display"}, {value: "focused", label: "Focused display"}]
    popupOutputs(names, edge).forEach(function (name) { out.push({value: name, label: name}) })
    if (current && !out.some(function (o) { return o.value === current }))
        out.push({value: current, label: current + " (not connected)"})
    return out
}

function popupClick(n) {
    var app = n.app_name || "", actions = n.actions || {}
    if (app === "OniNix Notebook") return "dismiss"
    if (Object.keys(actions).length > 0)
        return Object.prototype.hasOwnProperty.call(actions, "default") ? "open" : "none"
    if (n.urgency === "critical" && app !== "crash-watch") return "none"
    return "open"
}

function popupActions(n, button) {
    var ids = popupIds(n), id = String(n.id), owner = String(n.owner || "")
    if (button === "right") return [["popup-dismiss", [owner].concat(ids)]]
    var click = popupClick(n)
    if (click === "none") return []
    if (click === "dismiss") return [["popup-dismiss", [owner].concat(ids)]]
    var rest = ids.filter(function (i) { return i !== id })
    return rest.length ? [["popup-open", [owner, id]], ["popup-dismiss", [owner].concat(rest)]]
                       : [["popup-open", [owner, id]]]
}

function popupIds(n) {
    var ids = Array.isArray(n.group_ids) && n.group_ids.length ? n.group_ids : [n.id]
    return ids.map(function (id) { return String(id) })
}
