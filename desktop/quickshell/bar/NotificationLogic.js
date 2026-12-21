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
    var live = Object.create(null), out = {attention: [], today: [], earlier: [], quiet: [], flat: true, count: 0}
    var folds = Object.create(null), bySender = Object.create(null)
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
    if (!/\b(?:verif|one.time|login|sign.in|authentic|security|patvirtin|prisijung)|\b(?:kodas|otp|2fa|mfa|auth)\b|(?:^|[^а-я])(?:код(?:а|ом|ы)?(?:$|[^а-я])|подтвержд|вход(?:а|у|ом)?(?:$|[^а-я]))|\bcode\b/i.test(text.replace(/\b(?:vs code|claude code|code review)\b/ig, ""))) return ""
    text = text.replace(/\+\d(?:[\d -]*\d)?/g, " ")
    const matches = (text.match(/\b(?:\d{3}[ -]\d{3}|\d{4,8})\b/g) || []).map(x => x.replace(/[ -]/g, ""))
    return new Set(matches).size === 1 ? matches[0] : ""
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
    var shown = fullscreen ? (rows || []).filter(function (n) { return !popupSuppressed(n, {fullscreen: true}) }) : rows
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
    if (n.restored || (app === "OniNix Notebook" && !n.resident)) return "dismiss"
    if (Object.keys(actions).length > 0)
        return Object.prototype.hasOwnProperty.call(actions, "default") ? "open" : "none"
    if (n.resident) return "none"
    if (n.urgency === "critical" && app !== "crash-watch") return "none"
    return "open"
}

function popupActions(n, button) {
    var ids = popupIds(n), id = String(n.id)
    if (button === "right") return [["dismiss", ids]]
    var click = popupClick(n)
    if (click === "none") return []
    if (click === "dismiss") return [["dismiss", ids]]
    var rest = ids.filter(function (i) { return i !== id })
    return rest.length ? [["open", [id]], ["dismiss", rest]] : [["open", [id]]]
}

function popupIds(n) {
    var ids = Array.isArray(n.group_ids) && n.group_ids.length ? n.group_ids : [n.id]
    return ids.map(function (id) { return String(id) })
}

var UNSTORED = 1000000000
var DEFAULT_TIMEOUT = 7000
var DEFAULT_RULES = []

function uiId(row, wire) { return row > 0 ? row : UNSTORED + wire }

function reference(n) { return n.row > 0 ? "r" + n.row : (n.owner ? n.owner + "/" : "") + String(n.wire || 0) }

function deliveryTier(n, rules) {
    if (n.urgency === "critical" || (!n.live && n.tier === "critical")) return "critical"
    const app = n.app_name || "", title = n.summary || ""
    const matches = (rules || []).filter(r => r.app === app)
    return (matches.find(r => r.summary && r.summary === title) || matches.find(r => !r.summary))?.tier || "normal"
}

function fallbackTier(urgency) { return urgency === "critical" ? "critical" : "normal" }

function arrival(n, fullscreenAtArrival) {
    if (n.tier === "hidden" || n.tier === "quiet") return -1
    if (n.tier === "critical" || n.tier === "important") return 0
    var timeout = Number(n.timeout)
    if (timeout === 0) return 0
    if (hasActions(n)) {
        if (n.app_name === "KDE Connect" || n.app_name === "blueman") return 0
    } else if (fullscreenAtArrival) return -1
    return isNaN(timeout) || timeout < 0 ? DEFAULT_TIMEOUT : timeout
}

function popupSuppressed(n, state) {
    if (!state) return false
    if (state.gaming) return true
    if (state.dnd && n.tier !== "critical") return true
    return !!(state.fullscreen && n.urgency !== "critical" && n.tier !== "important")
}

function popupCards(rows, state) {
    var out = [], groups = Object.create(null)
    ;(rows || []).forEach(function (n) {
        if (n.tier === "quiet" || n.tier === "hidden") return
        if (popupSuppressed(n, state)) return
        var key = hasActions(n) || n.tier === "critical" || n.restored || n.resident ? null
            : [n.app_name || "", n.summary || "", n.tier].join("\u0000")
        var first = key === null ? null : groups[key]
        if (first) {
            var ids = first.group_ids.concat([n.id])
            if (n.id > first.id) Object.assign(first, n)
            first.count = ids.length; first.group_ids = ids
            return
        }
        var card = Object.assign({}, n, {count: 1, group_ids: [n.id]})
        if (key !== null) groups[key] = card
        out.push(card)
    })
    return out
}

function duringRead(rows, wires) {
    if (!wires) return rows
    return rows.filter(n => wires.has(n.wire) || n.tier === "critical" || n.urgency === "critical" || n.tier === "important")
}

function toastSelection(slots, current, step) {
    const choices = slots.filter(s => s && !s.isLeaving && !s.place.hidden &&
        (s.place.front || s.deckOpen) && s.maskActive).sort((a, b) => a.y - b.y)
    if (!choices.length) return null
    const index = choices.findIndex(s => s.cardKey === current)
    return choices[index < 0 ? 0 : (index + step + choices.length) % choices.length]
}

function historyRow(r) { return Object.assign({}, r, {id: r.row, wire: 0, live: false}) }

function modeNames(dnd, gaming, fullscreen) {
    var out = ["default"]
    if (dnd) out.push("do-not-disturb")
    if (gaming) out.push("gaming")
    if (fullscreen) out.push("fullscreen-quiet", "fullscreen-quiet-actions")
    return out
}

var DECK_PEEK = 10
var DECK_SHRINK = 0.035
var DECK_VISIBLE = 3
var DECK_SECOND_OPACITY = 0.85
var DECK_FADE = 0.55
var MASK_OPACITY_THRESHOLD = 0.5

function popupKey(n) {
    if (!n) return "r:0"
    return n.wire > 0 ? "w:" + n.wire : "r:" + (n.id || 0)
}

function deckGroupKey(n) {
    if (!n) return "#"
    if (n.tier === "critical" || n.tier === "important" || n.urgency === "critical"
            || hasActions(n) || n.resident || n.restored) {
        return "#" + popupKey(n)
    }
    return sender(n).key
}

function cardDeeds(n, live, compact, canDiagnose) {
    if (!n) return []
    var out = []
    var body = n.body || ""
    var summary = n.summary || "Notification"
    links(body).forEach(function (url) {
        out.push({id: "link:" + url, kind: "link", label: "Open link", url: url, accessible: "Open " + url})
    })
    var code = verificationCode(summary, body)
    if (live && code !== "") {
        out.push({id: "code", kind: "code", label: "Copy code", code: code, accessible: "Copy code"})
    }
    if (live && n.actions) {
        Object.keys(n.actions).forEach(function (key) {
            var label = n.actions[key] || "Open"
            out.push({id: "action:" + key, kind: "action", key: key, label: label, accessible: label})
        })
    }
    if (!compact && canDiagnose) {
        out.push({id: "diagnose", kind: "diagnose", label: "Diagnose", glyph: "\u{F04D9}", accessible: "Diagnose"})
    }
    return out
}

function toastX(placement, containerWidth, cardWidth) {
    var w = Math.max(0, containerWidth || 0)
    var cw = Math.max(0, cardWidth || 0)
    var p = popupPrefs({placement: placement}).placement
    if (/-right$/.test(p)) return Math.max(0, w - cw)
    if (/-left$/.test(p)) return 0
    return Math.max(0, Math.round((w - cw) / 2))
}

function cardMaskActive(isLeaving, hidden, opacity) {
    return !isLeaving && !hidden && Number(opacity) > MASK_OPACITY_THRESHOLD
}

function cardMaskRect(x, y, width, height, scale, originBottom, viewW, viewH) {
    var w = width > 0 ? width : 0
    var h = height > 0 ? height : 0
    var s = scale > 0 ? scale : 0
    if (w <= 0 || h <= 0 || s <= 0 || !(viewW > 0) || !(viewH > 0)) {
        return {x: 0, y: 0, width: 0, height: 0}
    }
    var sw = w * s
    var sh = h * s
    var left = (x || 0) + (w - sw) / 2
    var top = originBottom ? ((y || 0) + (h - sh)) : (y || 0)
    var l = Math.max(0, Math.floor(left))
    var t = Math.max(0, Math.floor(top))
    var r = Math.min(Math.ceil(viewW), Math.ceil(left + sw))
    var b = Math.min(Math.ceil(viewH), Math.ceil(top + sh))
    if (r <= l || b <= t) return {x: 0, y: 0, width: 0, height: 0}
    return {x: l, y: t, width: r - l, height: b - t}
}

function deckAt(from, to, t) {
    if (!to) return {y: 0, height: 0, width: 0, scale: 1, opacity: 0}
    if (t >= 1 || !from) return to
    var lerp = function (a, b) { return a === undefined ? b : a + (b - a) * t }
    return {
        y: lerp(from.y, to.y),
        height: lerp(from.height, to.height),
        width: lerp(from.width, to.width),
        scale: lerp(from.scale, to.scale),
        opacity: lerp(from.opacity, to.opacity)
    }
}

function deckLayout(rows, opts) {
    opts = opts || {}
    var expanded = !!opts.expanded
    var openDeck = opts.openDeck === undefined ? "" : String(opts.openDeck)
    var peek = opts.peek > 0 ? opts.peek : DECK_PEEK
    var shrink = opts.shrink > 0 ? opts.shrink : DECK_SHRINK
    var visibleCount = opts.visibleCount > 0 ? opts.visibleCount : DECK_VISIBLE
    var gap = opts.gap >= 0 ? opts.gap : 6
    var deckGap = opts.deckGap >= 0 ? opts.deckGap : 12
    var defaultHeight = opts.defaultHeight > 0 ? opts.defaultHeight : 76
    var defaultWidth = opts.defaultWidth > 0 ? opts.defaultWidth : 420
    var heightOf = opts.heightOf || function () { return defaultHeight }
    var widthOf = opts.widthOf || function () { return defaultWidth }
    var bottomEdge = !!opts.atBottom && opts.order !== "top"

    var sorted = (rows || []).slice().sort(function (a, b) { return (b.id || 0) - (a.id || 0) })
    var order = [], byKey = Object.create(null)
    for (var i = 0; i < sorted.length; i++) {
        var row = sorted[i]
        var gKey = deckGroupKey(row)
        if (!byKey[gKey]) { byKey[gKey] = {key: gKey, rows: []}; order.push(gKey) }
        byKey[gKey].rows.push(row)
    }
    var decks = order.map(function (k) { return byKey[k] })
    if (bottomEdge) decks.reverse()

    var placements = Object.create(null)
    var y = 0
    var maxWidth = 0

    for (var k = 0; k < decks.length; k++) {
        var deck = decks[k]
        var items = deck.rows
        var open = expanded && (openDeck === "" || openDeck === deck.key)
        var deckTop = y
        var frontKey = popupKey(items[0])
        var frontH = heightOf(frontKey) || defaultHeight
        var frontW = widthOf(frontKey) || defaultWidth

        if (open) {
            for (var step = 0; step < items.length; step++) {
                var r = bottomEdge ? (items.length - 1 - step) : step
                var item = items[r]
                var key = popupKey(item)
                var h = heightOf(key) || defaultHeight
                var w = widthOf(key) || defaultWidth
                placements[key] = {
                    y: y, height: h, width: w, scale: 1, opacity: 1,
                    z: 1000 - r, front: r === 0, hidden: false,
                    deckKey: deck.key, deckIndex: r, deckSize: items.length
                }
                if (w > maxWidth) maxWidth = w
                y += h + (step < items.length - 1 ? gap : 0)
            }
        } else {
            var visibleBehind = Math.min(items.length - 1, visibleCount - 1)
            for (var r2 = 0; r2 < items.length; r2++) {
                var item2 = items[r2]
                var key2 = popupKey(item2)
                var drawn = r2 < visibleCount
                var clamped = Math.min(r2, visibleCount - 1)
                var cardY = bottomEdge
                    ? deckTop + (visibleBehind - clamped) * peek
                    : deckTop + clamped * peek
                var opacity = r2 === 0 ? 1
                    : drawn ? (r2 === visibleCount - 1 ? DECK_FADE : DECK_SECOND_OPACITY)
                    : 0
                placements[key2] = {
                    y: cardY, height: frontH, width: frontW,
                    scale: Math.max(0.7, 1 - clamped * shrink),
                    opacity: opacity, z: 1000 - r2,
                    front: r2 === 0, hidden: !drawn,
                    deckKey: deck.key, deckIndex: r2, deckSize: items.length
                }
                if (drawn && frontW > maxWidth) maxWidth = frontW
            }
            y = deckTop + frontH + visibleBehind * peek
        }

        if (k < decks.length - 1) y += deckGap
    }

    return {decks: decks, placements: placements, height: Math.max(0, y), width: maxWidth}
}
