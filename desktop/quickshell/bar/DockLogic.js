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
