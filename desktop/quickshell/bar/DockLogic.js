.pragma library

var CLASS_OF = {
    "com.google.chrome": "google-chrome",
    "com.anthropic.claude": "claude",
    "md.obsidian.obsidian": "obsidian"
}
var MAX_MAGNIFY_SCALE = 1.46

function prettyClassName(cls) {
    var raw = String(cls || "").trim()
    var key = raw.toLowerCase()
    if (!key) return ""
    if (key === "oninix-spirit") return "Agent Terminal"
    if (key.indexOf(".") >= 0) {
        var tail = raw.split(".").pop()
        if (tail) return tail.charAt(0).toUpperCase() + tail.slice(1)
    }
    return raw.charAt(0).toUpperCase() + raw.slice(1)
}

function magnifyScale(distancePx, baseSize, mode) {
    if (mode === "off" || !(baseSize > 0) || distancePx === null || distancePx === undefined)
        return 1.0
    var subtle = mode === "subtle"
    var maxScale = subtle ? 1.24 : MAX_MAGNIFY_SCALE
    var radius = baseSize * (subtle ? 2.1 : 2.6)
    var d = Math.abs(distancePx)
    if (d >= radius) return 1.0
    var wave = 0.5 * (1.0 + Math.cos(Math.PI * d / radius))
    return 1.0 + (maxScale - 1.0) * wave
}

function dockLift(scale, baseSize) {
    if (!(scale > 1.0) || !(baseSize > 0)) return 0
    return Math.round((scale - 1.0) * baseSize * 0.42)
}

function isVertical(edge) {
    return edge === "left" || edge === "right"
}

function mainAxis(vertical, x, y) { return vertical ? y : x }
function crossAxis(vertical, x, y) { return vertical ? x : y }

function edgeRect(edge, center, length, depth, gap, crossSize) {
    var start = Math.round(center - length / 2)
    var cross = edge === "left" ? gap : crossSize - gap - depth
    return isVertical(edge)
        ? { x: cross, y: start, width: depth, height: length }
        : { x: start, y: cross, width: length, height: depth }
}

function maxSideLength(screenHeight, topChrome, padding) {
    return Math.max(0, screenHeight - 2 * topChrome - padding)
}

function scrollOffset(offset, contentLength, viewLength) {
    return Math.max(0, Math.min(offset, Math.max(0, contentLength - viewLength)))
}

function scrollIntoView(offset, slotStart, slotLength, viewLength, contentLength) {
    if (!(viewLength > 0) || !(contentLength > viewLength)) return 0
    var cur = scrollOffset(offset || 0, contentLength, viewLength)
    var start = Math.max(0, slotStart || 0)
    var end = start + Math.max(0, slotLength || 0)
    if (start < cur) return scrollOffset(start, contentLength, viewLength)
    if (end > cur + viewLength) return scrollOffset(end - viewLength, contentLength, viewLength)
    return cur
}

function groupPinnedSlots(slots) {
    var list = slots || []
    var out = []
    for (var i = 0; i < list.length; i++) {
        var slot = list[i]
        if (!slot || !slot.target) continue
        var prev = out.length ? out[out.length - 1] : null
        if (prev && prev.target === slot.target) {
            var end = Math.max(prev.start + prev.length, slot.start + slot.length)
            prev.start = Math.min(prev.start, slot.start)
            prev.length = end - prev.start
        } else {
            out.push({ target: slot.target, start: slot.start, length: slot.length })
        }
    }
    return out
}

function pinnedDropSlot(main, slots) {
    for (var i = 0; i < slots.length; i++) {
        var slot = slots[i]
        if (main < slot.start + slot.length / 2)
            return { target: slot.target, after: false, main: slot.start }
    }
    if (!slots.length) return null
    var last = slots[slots.length - 1]
    return { target: last.target, after: true, main: last.start + last.length }
}

function dockSlotMetrics(pinnedCount, extraCount, hasShelf, baseCellLength, slotGap, dividerLength, shelfLength) {
    var p = Math.max(0, pinnedCount || 0)
    var e = Math.max(0, extraCount || 0)
    var step = baseCellLength + slotGap
    var pinnedStart = 2 * step + dividerLength + slotGap
    var afterPinned = p > 0 ? (pinnedStart + p * step) : pinnedStart
    var extraStart = afterPinned + (e > 0 ? dividerLength + slotGap : 0)
    var afterExtra = e > 0 ? (extraStart + e * step) : afterPinned
    var shelfStart = afterExtra + dividerLength + slotGap
    var overviewStart = shelfStart + (hasShelf ? shelfLength + slotGap : 0)
    var totalLength = overviewStart + baseCellLength
    return {
        step: step,
        baseCellLength: baseCellLength,
        shelfLength: shelfLength,
        pinnedStart: pinnedStart,
        extraStart: extraStart,
        shelfStart: shelfStart,
        overviewStart: overviewStart,
        totalLength: totalLength
    }
}

function slotCenter(group, index, metrics) {
    if (!metrics) return 0
    var half = metrics.baseCellLength / 2
    if (group === "left") return index * metrics.step + half
    if (group === "pinned") return metrics.pinnedStart + index * metrics.step + half
    if (group === "extra") return metrics.extraStart + index * metrics.step + half
    if (group === "shelf") return metrics.shelfStart + (metrics.shelfLength || metrics.baseCellLength) / 2
    if (group === "overview") return metrics.overviewStart + half
    return 0
}

function settledSlot(center, maxStripLength, offset, group, index, metrics) {
    var visibleStrip = Math.min(metrics.totalLength, Math.max(0, maxStripLength))
    var contentStart = center - visibleStrip / 2 - scrollOffset(offset, metrics.totalLength, visibleStrip)
    return contentStart + slotCenter(group, index, metrics)
}

function iconRasterSize(baseSize, devicePixelRatio) {
    return Math.ceil(baseSize * MAX_MAGNIFY_SCALE * devicePixelRatio)
}

function pointerToBase(pointer, center, totalLength, maxStripLength, offset) {
    var visibleStrip = Math.min(totalLength, Math.max(0, maxStripLength))
    return pointer - center + visibleStrip / 2 + offset
}

function isMonitorFullscreen(clients, monitors, screenName) {
    var list = monitors || []
    var monitor = null
    for (var i = 0; i < list.length; i++) {
        if (list[i] && list[i].name === screenName) { monitor = list[i]; break }
    }
    if (!monitor || monitor.disabled || monitor.dpmsStatus === false) return false
    var activeWs = monitor.activeWorkspace ? monitor.activeWorkspace.id : null
    var specialWs = monitor.specialWorkspace ? monitor.specialWorkspace.id : null
    var windows = clients || []
    for (var j = 0; j < windows.length; j++) {
        var c = windows[j]
        if (!c || c.monitor !== monitor.id || c.hidden || c.mapped === false || c.visible === false) continue
        if (c.workspace && (c.workspace.id === activeWs || (specialWs && c.workspace.id === specialWs)) && (c.fullscreen || 0) >= 2)
            return true
    }
    return false
}

function geometryPollScreen(clients, monitors, screens, edge) {
    for (var i = 0; i < screens.length; i++) {
        var name = screens[i].name
        if (name === edge) continue
        var monitor = monitors.find(function (m) { return m && m.name === name })
        if (!monitor || monitor.disabled || monitor.dpmsStatus === false || monitor.dpmsStatus === 0) continue
        if (isMonitorFullscreen(clients, monitors, name)) continue
        var active = monitor.activeWorkspace && monitor.activeWorkspace.id
        var special = monitor.specialWorkspace && monitor.specialWorkspace.id
        if (clients.some(function (c) {
            return c && c.monitor === monitor.id && c.floating && c.mapped !== false && !c.hidden
                && c.visible !== false && (c.fullscreen || 0) < 1 && c.workspace
                && (c.workspace.id === active || (special && c.workspace.id === special) || c.pinned)
        })) return name
    }
    return ""
}

function className(c) {
    return ((c && (c["class"] || c.initialClass)) || "").toLowerCase()
}

function classIndex(apps) {
    var out = Object.create(null)
    if (!apps) return out
    Object.keys(apps).forEach(function (id) {
        var key = id.toLowerCase()
        var list = [key, CLASS_OF[key], ((apps[id] || {}).startupClass || "").toLowerCase()]
        list.forEach(function (cls) {
            if (cls && !(cls in out)) out[cls] = id
        })
    })
    return out
}

function matchesApp(id, c, apps) {
    var cls = className(c)
    var key = (id || "").toLowerCase()
    if (!cls || !key) return false
    if (key.indexOf("class:") === 0) return key.slice(6) === cls
    var entry = apps ? apps[id] : null
    return cls === key || cls === CLASS_OF[key] || (!!entry && (entry.startupClass || "").toLowerCase() === cls)
}

function isMinimized(c) {
    return !!(c && c.workspace && c.workspace.name === "special:minimized")
}

function isVisibleRegular(c) {
    return !!(c && c.mapped !== false && !c.hidden && c.workspace && c.workspace.id > 0 && c.workspace.name !== "edge")
}

function rankMinimized(c, order) {
    if (order && order[c.address] !== undefined) return order[c.address]
    return typeof c.focusHistoryID === "number" ? -c.focusHistoryID : Infinity
}

function extraDockIds(clients, pinnedIds, apps, minimizedOrder, showRunning) {
    var pinned = pinnedIds || []
    var index = classIndex(apps)
    var seen = []
    var list = clients || []

    function pushForClient(c) {
        var cls = className(c)
        if (!cls || cls === "org.quickshell") return
        if (pinned.some(function (id) { return matchesApp(id, c, apps) })) return
        var resolved = index[cls] || ("class:" + cls)
        if (seen.indexOf(resolved) < 0) seen.push(resolved)
    }

    if (showRunning) {
        list.filter(isVisibleRegular).forEach(pushForClient)
        seen.sort(function (a, b) {
            return a.replace(/^class:/, "").localeCompare(b.replace(/^class:/, ""))
        })
    }

    var minimized = list.filter(isMinimized).slice().sort(function (a, b) {
        return rankMinimized(a, minimizedOrder) - rankMinimized(b, minimizedOrder)
    })
    minimized.forEach(pushForClient)
    return seen
}

var TERMINAL_CLASSES = {
    "kitty": true,
    "oninix-spirit": true,
    "alacritty": true,
    "ghostty": true,
    "com.mitchellh.ghostty": true,
    "foot": true,
    "footclient": true,
    "org.codeberg.dnkl.foot": true,
    "wezterm": true,
    "org.wezfurlong.wezterm": true,
    "konsole": true,
    "org.kde.konsole": true,
    "gnome-terminal": true,
    "gnome-terminal-server": true,
    "org.gnome.terminal": true,
    "org.gnome.console": true,
    "kgx": true,
    "tilix": true,
    "terminator": true,
    "xterm": true,
    "uxterm": true,
    "urxvt": true,
    "st": true,
    "rio": true,
    "com.raggesilver.blackbox": true,
    "warp": true,
    "dev.warp.warp": true,
    "cool-retro-term": true,
    "sakura": true,
    "xfce4-terminal": true,
    "mate-terminal": true
}

function normalizeGrouping(mode) {
    return mode === "terminals" || mode === "window" ? mode : "grouped"
}

function isAgentTerminalClass(cls) {
    return cls === "oninix-spirit" || cls === "oninix-agents" || cls === "org.oninix.agent"
}

function isTerminalApp(appId, client, apps) {
    var cls = className(client)
    if (cls && (TERMINAL_CLASSES[cls] || isAgentTerminalClass(cls))) return true
    var key = String(appId || "").toLowerCase().replace(/^class:/, "").replace(/\.desktop$/, "")
    if (key && (TERMINAL_CLASSES[key] || isAgentTerminalClass(key))) return true
    var entry = apps && appId ? apps[appId] : null
    if (entry) {
        if (entry.runInTerminal) return true
        var sc = String(entry.startupClass || "").toLowerCase()
        if (sc && (TERMINAL_CLASSES[sc] || isAgentTerminalClass(sc))) return true
    }
    return false
}

function shouldSplitApp(grouping, appId, client, apps) {
    var mode = normalizeGrouping(grouping)
    if (mode === "window") return true
    if (mode === "terminals") return isTerminalApp(appId, client, apps)
    return false
}

function isDockClient(c) {
    if (!c || !c.address) return false
    var cls = className(c)
    if (!cls || cls === "org.quickshell") return false
    return isVisibleRegular(c) || isMinimized(c)
}

function updateWindowOrder(order, sequence, clients) {
    var prev = order || {}
    var next = {}
    var n = typeof sequence === "number" && isFinite(sequence) ? sequence : 0
    // Keep the rank across a temporary move to a hidden workspace.
    var active = (clients || []).filter(function(c) { return c && c.address })
    var unseen = []
    for (var i = 0; i < active.length; i++) {
        var c = active[i]
        if (prev[c.address] !== undefined) next[c.address] = prev[c.address]
        else unseen.push(c)
    }
    unseen.sort(function (a, b) {
        var wa = (a.workspace && typeof a.workspace.id === "number" && a.workspace.id > 0) ? a.workspace.id : 1e9
        var wb = (b.workspace && typeof b.workspace.id === "number" && b.workspace.id > 0) ? b.workspace.id : 1e9
        if (wa !== wb) return wa - wb
        return String(a.address || "").localeCompare(String(b.address || ""))
    })
    for (var j = 0; j < unseen.length; j++) {
        next[unseen[j].address] = ++n
    }
    return { order: next, sequence: n }
}

function rankWindow(c, windowOrder) {
    if (windowOrder && c && windowOrder[c.address] !== undefined) return windowOrder[c.address]
    return Infinity
}

function sortSplitWindows(windows, windowOrder) {
    return windows.slice().sort(function (a, b) {
        var ra = rankWindow(a, windowOrder)
        var rb = rankWindow(b, windowOrder)
        if (ra !== rb) return ra - rb
        return String(a.address || "").localeCompare(String(b.address || ""))
    })
}

// Identify agent sessions inside terminals or Machine Spirit terminals so multiple
// agent windows in the dock can be distinguished at a glance.
function agentInfo(client, appId, apps, rawTitle) {
    if (!isTerminalApp(appId, client, apps)) return null
    var cls = className(client)
    var title = String(rawTitle || (client && (client.title || client.initialTitle)) || "")
    var dedicated = isAgentTerminalClass(cls) || isAgentTerminalClass(String(appId || "").toLowerCase().replace(/^class:/, ""))
    var initial = String((client && client.initialTitle) || "")
    // A project path or SSH destination is not an agent identity.
    var prefix = /^\s*agent\s*:\s*/i
    if (!dedicated && !prefix.test(title) && !prefix.test(initial)) return null
    var label = (prefix.test(title) ? title : prefix.test(initial) ? initial : title).replace(prefix, "").trim().toLowerCase()
    if (/^claude(?:$|[\s:\u00b7|])/.test(label))
        return { key: "claude", name: "Claude", tag: "CL", tone: "claude", glyph: "\u{EC82}" }
    if (/^(?:codex|chatgpt)(?:$|[\s:\u00b7|])/.test(label))
        return { key: "codex", name: "Codex", tag: "CX", tone: "green", glyph: "\u{EC81}" }
    if (/^(?:antigravity|agy)(?:$|[\s:\u00b7|])/.test(label))
        return { key: "agy", name: "Antigravity", tag: "AG", tone: "cyan", glyph: "\u{F0674}" }
    if (/^opencode(?:$|[\s:\u00b7|])/.test(label))
        return { key: "opencode", name: "OpenCode", tag: "OC", tone: "blue", glyph: "\u{F06A9}" }
    if (/^machine spirit(?:$|[\s:\u00b7|])/.test(label))
        return { key: "spirit", name: "Machine Spirit", tag: "MS", tone: "accent", glyph: "" }
    if (cls === "oninix-spirit") return { key: "spirit", name: "Machine Spirit", tag: "MS", tone: "accent", glyph: "" }
    if (dedicated) return { key: "agent", name: "Agent", tag: "AI", tone: "accent", glyph: "" }
    return null
}

function cleanWindowTitle(rawTitle, appName) {
    var t = String(rawTitle || "").replace(/^\s+|\s+$/g, "")
    var name = String(appName || "").replace(/^\s+|\s+$/g, "")
    if (!t) return ""
    if (name) {
        var seps = [" - ", " \u2014 ", " \u2013 ", " | ", " \u00b7 "]
        var nl = name.toLowerCase()
        var aliases = (nl === "code" || nl === "vs code") ? ["visual studio code"] : []
        for (var i = 0; i < seps.length; i++) {
            var sep = seps[i]
            var idx = t.toLowerCase().lastIndexOf(sep)
            if (idx > 0) {
                var tail = t.slice(idx + sep.length).toLowerCase()
                if (tail === nl || aliases.indexOf(tail) >= 0 || (nl.length >= 3 && tail.slice(-(nl.length + 1)) === " " + nl)) {
                    t = t.slice(0, idx).replace(/^\s+|\s+$/g, "")
                    break
                }
            }
        }
    }
    return t
}

function windowLabel(appName, rawTitle, agent, minimized) {
    var base = String(appName || "Window")
    var cleaned = cleanWindowTitle(rawTitle, base)
    var out = base
    if (agent && agent.name) {
        var trimmed = cleaned.replace(/^agent\s*:\s*/i, "").replace(/^\s+|\s+$/g, "")
        if (!trimmed || trimmed.toLowerCase() === agent.name.toLowerCase()) {
            out = agent.key === "agent" ? base : agent.name
        } else if (trimmed.toLowerCase().indexOf(agent.name.toLowerCase()) === 0) {
            out = agent.name + trimmed.slice(agent.name.length)
        } else if (trimmed.toLowerCase().indexOf(agent.name.toLowerCase()) > 0) {
            out = trimmed
        } else {
            out = (agent.key === "agent" ? base : agent.name) + " \u00b7 " + trimmed
        }
    } else if (cleaned && cleaned.toLowerCase() !== base.toLowerCase()) {
        out = cleaned.toLowerCase().indexOf(base.toLowerCase()) === 0 ? cleaned : (base + " \u00b7 " + cleaned)
    }
    return minimized ? (out + " \u00b7 minimized") : out
}

function makeAppSlot(key, appId, pinned) {
    return {
        key: key,
        kind: "app",
        appId: appId,
        pinned: !!pinned,
        pinAnchor: !!pinned,
        address: "",
        window: null,
        minimized: false,
        showBadge: true,
        siblingIndex: 0,
        siblingCount: 1,
        agentKey: "",
        agentName: "",
        agentTone: "",
        agentGlyph: "",
        baseTag: "",
        tag: ""
    }
}

function makeWindowSlot(appId, pinned, client, index, count, apps, titleResolver) {
    var rawTitle = typeof titleResolver === "function" ? titleResolver(client) : ((client && client.title) || "")
    var info = agentInfo(client, appId, apps, rawTitle)
    return {
        key: "win:" + client.address,
        kind: "window",
        appId: appId,
        pinned: !!pinned,
        pinAnchor: !!pinned && index === 0,
        address: client.address,
        window: client,
        minimized: isMinimized(client),
        showBadge: index === 0,
        siblingIndex: index,
        siblingCount: count,
        agentKey: info ? info.key : "",
        agentName: info ? info.name : "",
        agentTone: info ? info.tone : "",
        agentGlyph: info ? info.glyph : "",
        baseTag: info ? info.tag : "",
        tag: ""
    }
}

// Build dock slot models for both pinned and extra sections across all grouping modes:
// - "grouped": one icon per app (default)
// - "terminals": one icon per terminal/agent window; other apps stay grouped
// - "window": one icon per open window for every app (closed pinned apps remain as launchers)
function dockSlots(clients, pinnedIds, apps, minimizedOrder, showRunning, grouping, windowOrder, titleResolver, previousTags) {
    var mode = normalizeGrouping(grouping)
    var tags = Object.create(null)
    for (var address in previousTags) {
        if (windowOrder && windowOrder[address] !== undefined) tags[address] = previousTags[address]
    }
    var pinned = pinnedIds || []
    var list = (clients || []).filter(isDockClient)
    var pinnedOut = []
    var extraOut = []

    if (mode === "grouped") {
        for (var p = 0; p < pinned.length; p++) {
            pinnedOut.push(makeAppSlot("pin:" + pinned[p], pinned[p], true))
        }
        var extras = extraDockIds(clients, pinned, apps, minimizedOrder, showRunning)
        for (var e = 0; e < extras.length; e++) {
            extraOut.push(makeAppSlot("app:" + extras[e], extras[e], false))
        }
        return { pinned: pinnedOut, extra: extraOut, tags: tags }
    }

    var index = classIndex(apps)
    var byPinned = Object.create(null)
    for (var i = 0; i < pinned.length; i++) byPinned[pinned[i]] = []

    var unpinnedRunning = Object.create(null)
    var unpinnedMinimized = Object.create(null)
    var unpinnedRunningIds = []
    var unpinnedMinOnlyIds = []

    for (var j = 0; j < list.length; j++) {
        var c = list[j]
        var matchedPin = ""
        for (var k = 0; k < pinned.length; k++) {
            if (matchesApp(pinned[k], c, apps)) { matchedPin = pinned[k]; break }
        }
        if (matchedPin) {
            byPinned[matchedPin].push(c)
            continue
        }
        var cls = className(c)
        var resolved = index[cls] || ("class:" + cls)
        if (isVisibleRegular(c)) {
            if (showRunning) {
                if (!unpinnedRunning[resolved]) {
                    unpinnedRunning[resolved] = []
                    unpinnedRunningIds.push(resolved)
                }
                unpinnedRunning[resolved].push(c)
            }
        } else if (isMinimized(c)) {
            if (!unpinnedMinimized[resolved]) unpinnedMinimized[resolved] = []
            unpinnedMinimized[resolved].push(c)
        }
    }

    for (var pi = 0; pi < pinned.length; pi++) {
        var pid = pinned[pi]
        var pClients = byPinned[pid]
        if (!pClients.length || !shouldSplitApp(mode, pid, pClients[0], apps)) {
            pinnedOut.push(makeAppSlot("pin:" + pid, pid, true))
        } else {
            var sortedPin = sortSplitWindows(pClients, windowOrder)
            for (var pw = 0; pw < sortedPin.length; pw++) {
                pinnedOut.push(makeWindowSlot(pid, true, sortedPin[pw], pw, sortedPin.length, apps, titleResolver))
            }
        }
    }

    unpinnedRunningIds.sort(function (a, b) {
        return a.replace(/^class:/, "").localeCompare(b.replace(/^class:/, ""))
    })
    var minClients = list.filter(isMinimized).slice().sort(function (a, b) {
        return rankMinimized(a, minimizedOrder) - rankMinimized(b, minimizedOrder)
    })
    for (var m = 0; m < minClients.length; m++) {
        var mc = minClients[m]
        if (pinned.some(function (id) { return matchesApp(id, mc, apps) })) continue
        var mId = index[className(mc)] || ("class:" + className(mc))
        if (!unpinnedRunning[mId] && unpinnedMinOnlyIds.indexOf(mId) < 0) unpinnedMinOnlyIds.push(mId)
    }

    var extraIdsOrder = unpinnedRunningIds.concat(unpinnedMinOnlyIds)
    for (var ei = 0; ei < extraIdsOrder.length; ei++) {
        var eid = extraIdsOrder[ei]
        var eClients = (unpinnedRunning[eid] || []).concat(unpinnedMinimized[eid] || [])
        if (!eClients.length) continue
        if (!shouldSplitApp(mode, eid, eClients[0], apps)) {
            extraOut.push(makeAppSlot("app:" + eid, eid, false))
        } else {
            var sortedExtra = sortSplitWindows(eClients, windowOrder)
            for (var ew = 0; ew < sortedExtra.length; ew++) {
                extraOut.push(makeWindowSlot(eid, false, sortedExtra[ew], ew, sortedExtra.length, apps, titleResolver))
            }
        }
    }

    var windows = pinnedOut.concat(extraOut).filter(function(s) { return s.kind === "window" })
    var totals = Object.create(null)
    var taken = Object.create(null)
    function group(s) { return s.agentKey ? "agent:" + s.agentKey : "app:" + s.appId }
    // Reserve existing numbers first, including windows temporarily off the dock.
    windows.forEach(function(s) {
        var g = group(s)
        totals[g] = (totals[g] || 0) + 1
        if (tags[s.address] && tags[s.address].group !== g) delete tags[s.address]
    })
    for (var addr in tags) {
        var saved = tags[addr]
        if (!taken[saved.group]) taken[saved.group] = {}
        taken[saved.group][saved.number] = true
    }
    windows.forEach(function(s) {
        var g = group(s)
        if (!tags[s.address] && (totals[g] > 1 || taken[g])) {
            if (!taken[g]) taken[g] = {}
            var number = 1
            while (taken[g][number]) number++
            tags[s.address] = { group: g, number: number }
            taken[g][number] = true
        }
        s.tag = s.baseTag + (tags[s.address] ? String(tags[s.address].number) : "")
    })
    return { pinned: pinnedOut, extra: extraOut, tags: tags }
}

// Retain each delegate and its popup anchor while other windows open or close.
function syncKeys(model, keys) {
    var changed = false
    for (var i = 0; i < keys.length; i++) {
        if (i < model.count && model.get(i).slotKey === keys[i]) continue
        var found = i + 1
        while (found < model.count && model.get(found).slotKey !== keys[i]) found++
        if (found < model.count) model.move(found, i, 1)
        else model.insert(i, { slotKey: keys[i] })
        changed = true
    }
    if (model.count > keys.length) {
        model.remove(keys.length, model.count - keys.length)
        changed = true
    }
    return changed
}

function isCoveredByWindow(clients, monitors, screenName, depth, gap, edge, sideLength, horizLength) {
    var list = monitors || []
    var monitor = null
    for (var i = 0; i < list.length; i++) {
        if (list[i] && list[i].name === screenName) { monitor = list[i]; break }
    }
    if (!monitor || monitor.disabled || monitor.dpmsStatus === false) return false
    var scale = monitor.scale || 1
    var rotated = ((monitor.transform || 0) % 2) !== 0
    var width = (rotated ? monitor.height : monitor.width) / scale
    var height = (rotated ? monitor.width : monitor.height) / scale
    var mx = monitor.x || 0
    var my = monitor.y || 0
    var zoneDepth = Math.max(0, depth + gap + 4)
    var hz = (horizLength > 0 && horizLength < width) ? horizLength : width
    var hx = Math.round((width - hz) / 2)
    var zone = isVertical(edge)
        ? edgeRect(edge, height / 2, sideLength, depth, gap, width)
        : edge === "top"
            ? { x: hx, y: 0, width: hz, height: zoneDepth }
            : { x: hx, y: height - zoneDepth, width: hz, height: zoneDepth }
    var x = mx + zone.x
    var y = my + zone.y
    var activeWs = monitor.activeWorkspace ? monitor.activeWorkspace.id : null
    var specialWs = monitor.specialWorkspace ? monitor.specialWorkspace.id : null
    var windows = clients || []
    for (var j = 0; j < windows.length; j++) {
        var c = windows[j]
        if (!c || c.monitor !== monitor.id || c.hidden || c.mapped === false || c.visible === false) continue
        if (!c.workspace) continue
        var onDesk = c.workspace.id === activeWs || (specialWs && c.workspace.id === specialWs) || c.pinned
        if (!onDesk) continue
        if ((c.fullscreen || 0) >= 1) return true
        if (!c.at || !c.size || !(c.size[0] > 0) || !(c.size[1] > 0)) continue
        var wx1 = c.at[0], wy1 = c.at[1]
        var wx2 = wx1 + c.size[0], wy2 = wy1 + c.size[1]
        if (zone.width > 0 && zone.height > 0 && wx2 > x && wx1 < x + zone.width && wy2 > y && wy1 < y + zone.height)
            return true
    }
    return false
}

function telemetryMode(screenWidth, setting) {
    if (setting === "full" || setting === "quiet" || setting === "compact") return setting
    return (screenWidth || 0) >= 2200 ? "quiet" : "compact"
}

function topBarGeometry(configuredHeight, style, px) {
    var height = Math.max(configuredHeight, px(28))
    var gap = style === "floating" ? px(6) : 0
    return { height: height, gap: gap, clearance: height + gap }
}

function catcherInputRect(edge, catcherWidth, catcherHeight, topInset, dockWidth, dockInput) {
    if (!dockInput) return { x: 0, y: 0, width: 0, height: 0 }
    if (!isVertical(edge)) {
        var ry = edge === "top" ? 0 : catcherHeight - dockInput.height
        var rh = edge === "top" ? Math.max(0, dockInput.height - (topInset || 0)) : dockInput.height
        return { x: dockInput.x, y: ry, width: dockInput.width, height: rh }
    }
    var x = dockInput.x + (edge === "right" ? catcherWidth - dockWidth : 0)
    var y = dockInput.y - topInset
    var top = Math.max(0, y)
    return { x: x, y: top, width: dockInput.width, height: Math.max(0, Math.min(catcherHeight, y + dockInput.height) - top) }
}

function panelCatcherRect(edge, catcherWidth, catcherHeight, ownerWidth, ownerHeight, panelInput) {
    if (!panelInput) return { x: 0, y: 0, width: 0, height: 0 }
    var baseX = edge === "right" ? Math.max(0, catcherWidth - (ownerWidth || 0)) : 0
    var baseY = edge === "bottom" ? Math.max(0, catcherHeight - (ownerHeight || 0)) : 0
    var rx = baseX + panelInput.x
    var ry = baseY + panelInput.y
    var x1 = Math.max(0, rx)
    var y1 = Math.max(0, ry)
    var x2 = Math.min(catcherWidth, rx + panelInput.width)
    var y2 = Math.min(catcherHeight, ry + panelInput.height)
    return { x: x1, y: y1, width: Math.max(0, x2 - x1), height: Math.max(0, y2 - y1) }
}

function sidePopupTop(anchorY, cardHeight, screenHeight, top, gap) {
    return Math.max(top, Math.min(screenHeight - cardHeight - gap, anchorY - cardHeight / 2))
}

function cardLeft(center, cardWidth, screenWidth, left, right) {
    return Math.max(left, Math.min(screenWidth - cardWidth - right, center - cardWidth / 2))
}

function dockCapsuleRadius(configuredRadius, surfaceCap, depth) {
    if (!(surfaceCap > 0)) return 0
    var maxDepth = Math.max(0, depth || 0) / 2
    if (configuredRadius === null || configuredRadius === undefined)
        return Math.min(surfaceCap, maxDepth)
    var r = Math.max(0, configuredRadius || 0)
    if (r === 0) return 0
    return Math.min(r, maxDepth)
}

function dockTileRadius(tileWidth, capsuleRadius, defaultCapsuleRadius) {
    var maxTile = Math.max(0, Math.round((tileWidth || 0) * 0.27))
    if (maxTile === 0) return 0
    // Panel corners = Square disables the dock radius slider and keeps icon tile shapes intact.
    if (!(defaultCapsuleRadius > 0)) return maxTile
    var r = Math.max(0, capsuleRadius || 0)
    if (r === 0) return 0
    var ratio = Math.min(1, r / defaultCapsuleRadius)
    return Math.max(1, Math.round(maxTile * ratio))
}

function topBarRadius(configuredRadius, barHeight, px) {
    var maxHeight = Math.max(0, barHeight || 0) / 2
    var value = configuredRadius === null || configuredRadius === undefined ? 14 : configuredRadius
    var r = Math.max(0, value || 0)
    if (r === 0) return 0
    return Math.min(px(r), maxHeight)
}

function topBarItemRadius(configuredRadius, tokenRadius, itemHeight) {
    if (!(tokenRadius > 0)) return 0
    var maxHeight = Math.max(0, itemHeight || 0) / 2
    var base = Math.min(tokenRadius, maxHeight)
    if (configuredRadius === null || configuredRadius === undefined)
        return base
    var r = Math.max(0, configuredRadius || 0)
    if (r === 0) return 0
    var ratio = Math.min(1, r / 14)
    return Math.min(base, Math.max(1, Math.round(base * ratio)))
}
