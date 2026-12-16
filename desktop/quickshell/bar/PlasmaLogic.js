.pragma library

var TRAY_ITEMS = [
    { id: "notebook", label: "Notebook", glyph: "\u{F03EB}", group: "assistant" },
    { id: "shelf", label: "Shelf", glyph: "\u{F0C3F}", group: "workspace" },
    { id: "tools", label: "Tools", glyph: "\u{F1064}", group: "workspace" },
    { id: "controls", label: "Control Center", glyph: "\u{F062E}", group: "system" },
    { id: "network", label: "Network", glyph: "\u{F05A9}", group: "system" },
    { id: "volume", label: "Audio", glyph: "\u{F057E}", group: "system" },
    { id: "microphone", label: "Microphone", glyph: "\u{F036C}", group: "system" },
    { id: "notifications", label: "Notifications", glyph: "\u{F009A}", group: "system" },
    { id: "battery", label: "Battery", glyph: "\u{F0079}", group: "system" },
    { id: "doctor", label: "Doctor", glyph: "\u{F1663}", group: "care" },
    { id: "updates", label: "Updates", glyph: "\u{F06B0}", group: "care" },
    { id: "resources", label: "Resources", glyph: "\u{F0EE0}", group: "telemetry" },
    { id: "ai", label: "AI Quotas", glyph: "\u{F0674}", group: "telemetry" },
    { id: "media", label: "Media", glyph: "\u{F0387}", group: "media" },
    { id: "weather", label: "Weather", glyph: "\u{F0590}", group: "info" },
    { id: "capture", label: "Capture", glyph: "\u{F0100}", group: "workspace" },
    { id: "power", label: "Session", glyph: "\u{F0425}", group: "system" }
]

function isVertical(edge) {
    return edge === "left" || edge === "right"
}

function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v))
}

function panelGeometry(height, floating, edge, pxFn) {
    var px = typeof pxFn === "function" ? pxFn : function(n) { return n }
    var thickness = px(clamp(typeof height === "number" && isFinite(height) ? height : 44, 32, 60))
    var floatGap = floating ? px(8) : 0
    var sideInset = floating ? px(12) : 0
    return {
        vertical: isVertical(edge),
        thickness: thickness,
        floatGap: floatGap,
        sideInset: sideInset,
        clearance: thickness + floatGap
    }
}

function frameRect(winW, winH, edge, floating, widthMode, contentLength, progress, geom, radiusBase, square) {
    var p = floating ? clamp(progress || 0, 0, 1) : 1
    var gap = geom.floatGap * (1 - p)
    var inset = geom.sideInset * (1 - p)
    var radius = (!floating || square) ? 0 : Math.round(radiusBase * (1 - p))
    if (geom.vertical) {
        var availH = Math.max(0, winH - 2 * inset)
        var h = widthMode === "fit" && contentLength > 0
            ? Math.min(availH, Math.max(geom.thickness * 4, contentLength)) * (1 - p) + winH * p
            : availH
        var y = Math.round((winH - h) / 2)
        var x = edge === "right" ? Math.round(winW - geom.thickness - gap) : Math.round(gap)
        return { x: x, y: y, width: geom.thickness, height: Math.round(h), radius: radius }
    }
    var availW = Math.max(0, winW - 2 * inset)
    var w = widthMode === "fit" && contentLength > 0
        ? Math.min(availW, Math.max(geom.thickness * 8, contentLength)) * (1 - p) + winW * p
        : availW
    var rx = Math.round((winW - w) / 2)
    var ry = edge === "top" ? Math.round(gap) : Math.round(winH - geom.thickness - gap)
    return { x: rx, y: ry, width: Math.round(w), height: geom.thickness, radius: radius }
}

function norm(s) {
    return String(s || "").toLowerCase()
}

function isMinimizedClient(c) {
    return !!(c && c.workspace && c.workspace.name === "special:minimized")
}

function isTrackableClient(c) {
    if (!c || !c.address || c.mapped === false) return false
    if (isMinimizedClient(c)) return true
    return !!(c.workspace && typeof c.workspace.id === "number" && c.workspace.id > 0)
}

var CLASS_OF = {
    "com.google.chrome": "google-chrome",
    "com.anthropic.claude": "claude",
    "md.obsidian.obsidian": "obsidian"
}

function matchAppId(client, appIds, appsMap, exactOnly) {
    var cls = norm(client["class"] || client.initialClass)
    if (!cls) return ""
    var alias = CLASS_OF[cls] || ""
    var i, id, entry, sc, base
    for (i = 0; i < appIds.length; i++) {
        id = appIds[i]
        entry = appsMap ? appsMap[id] : null
        sc = entry && entry.startupClass ? norm(entry.startupClass) : ""
        base = norm(id).replace(/\.desktop$/, "")
        if (cls === base || (sc && cls === sc) || (alias && (base === alias || sc === alias))) return id
    }
    if (exactOnly) return ""
    for (i = 0; i < appIds.length; i++) {
        id = appIds[i]
        entry = appsMap ? appsMap[id] : null
        sc = entry && entry.startupClass ? norm(entry.startupClass) : ""
        base = norm(id).replace(/\.desktop$/, "")
        if ((base && cls.indexOf(base) !== -1) || (sc && cls.indexOf(sc) !== -1)) return id
    }
    return ""
}

var TITLE_ALIASES = {
    "vs code": ["visual studio code"],
    "code": ["visual studio code"]
}

function cleanTitle(title, appName) {
    var t = String(title || "").replace(/^\s+|\s+$/g, "")
    var name = String(appName || "").replace(/^\s+|\s+$/g, "")
    if (!t) return name || "Window"
    if (name) {
        var seps = [" - ", " \u2014 ", " \u2013 ", " | ", " \u00b7 "]
        var nl = name.toLowerCase()
        var aliases = TITLE_ALIASES[nl] || []
        var i, s, idx, tail
        for (i = 0; i < seps.length; i++) {
            s = seps[i]
            idx = t.toLowerCase().lastIndexOf(s)
            if (idx > 0) {
                tail = t.slice(idx + s.length).toLowerCase()
                var aliasHit = aliases.indexOf(tail) !== -1
                var wordPrefixed = nl.length >= 3 && tail.slice(-(nl.length + 1)) === " " + nl
                if (tail === nl || aliasHit || wordPrefixed) {
                    t = t.slice(0, idx).replace(/^\s+|\s+$/g, "")
                    break
                }
            }
        }
    }
    return t || name || "Window"
}

function prettyClass(cls) {
    var raw = String(cls || "Window")
    if (raw.indexOf(".") !== -1) {
        var parts = raw.split(".")
        raw = parts[parts.length - 1] || raw
    }
    return raw.charAt(0).toUpperCase() + raw.slice(1)
}

function buildTasks(clients, pinnedIds, appsMap, activeAddress, grouped) {
    var list = Array.isArray(clients) ? clients.filter(isTrackableClient) : []
    var pins = Array.isArray(pinnedIds) ? pinnedIds.slice() : []
    var map = appsMap || {}
    var activeAddr = String(activeAddress || "")
    var byKey = {}
    var order = []
    var i, id, c, matched, key, entry, appName, cls

    for (i = 0; i < pins.length; i++) {
        id = pins[i]
        if (!id) continue
        key = "app:" + id
        if (byKey[key]) continue
        entry = map[id] || null
        byKey[key] = {
            key: key,
            appId: id,
            appClass: (entry && entry.startupClass) ? entry.startupClass : id,
            name: (entry && entry.name) ? entry.name : prettyClass(id),
            title: (entry && entry.name) ? entry.name : prettyClass(id),
            pinned: true,
            windows: [],
            active: false,
            minimizedOnly: false,
            urgent: false,
            count: 0
        }
        order.push(key)
    }

    var allEntryIds = Object.keys(map)
    for (i = 0; i < list.length; i++) {
        c = list[i]
        cls = String(c["class"] || c.initialClass || "")
        matched = matchAppId(c, pins, map, true)
        if (!matched) matched = matchAppId(c, allEntryIds, map, true)
        if (!matched) matched = matchAppId(c, pins, map, false)
        if (!matched) matched = matchAppId(c, allEntryIds, map, false)

        if (grouped) {
            key = matched ? ("app:" + matched) : ("class:" + norm(cls || c.address))
            if (!byKey[key]) {
                entry = matched ? map[matched] : null
                appName = (entry && entry.name) ? entry.name : prettyClass(cls)
                byKey[key] = {
                    key: key,
                    appId: matched || "",
                    appClass: cls || (entry ? entry.startupClass || "" : ""),
                    name: appName,
                    title: c.title || appName,
                    pinned: false,
                    windows: [],
                    active: false,
                    minimizedOnly: false,
                    urgent: false,
                    count: 0
                }
                order.push(key)
            }
            byKey[key].windows.push(c)
            if (c.address === activeAddr) {
                byKey[key].active = true
                byKey[key].title = c.title || byKey[key].name
            }
        } else {
            if (matched && byKey["app:" + matched] && byKey["app:" + matched].windows.length === 0) {
                byKey["app:" + matched].windows.push(c)
                byKey["app:" + matched].title = c.title || byKey["app:" + matched].name
                byKey["app:" + matched].active = (c.address === activeAddr)
                byKey["app:" + matched].appClass = cls || byKey["app:" + matched].appClass
            } else {
                entry = matched ? map[matched] : null
                appName = (entry && entry.name) ? entry.name : prettyClass(cls)
                key = "win:" + c.address
                byKey[key] = {
                    key: key,
                    appId: matched || "",
                    appClass: cls,
                    name: appName,
                    title: c.title || appName,
                    pinned: !!matched && pins.indexOf(matched) !== -1,
                    windows: [c],
                    active: c.address === activeAddr,
                    minimizedOnly: isMinimizedClient(c),
                    urgent: false,
                    count: 1
                }
                order.push(key)
            }
        }
    }

    var out = []
    for (i = 0; i < order.length; i++) {
        var item = byKey[order[i]]
        item.count = item.windows.length
        if (item.count > 0) {
            var allMin = true
            var j
            for (j = 0; j < item.windows.length; j++) {
                if (!isMinimizedClient(item.windows[j])) { allMin = false; break }
            }
            item.minimizedOnly = allMin
            if (!item.active) item.title = item.windows[0].title || item.name
        }
        out.push(item)
    }
    return out
}

function partitionTray(inlineIds, attentionMap) {
    var inlineSet = {}
    var arr = Array.isArray(inlineIds) ? inlineIds : []
    var att = attentionMap || {}
    var i, id
    for (i = 0; i < arr.length; i++) inlineSet[arr[i]] = true

    var inline = []
    var promoted = []
    var hidden = []
    for (i = 0; i < TRAY_ITEMS.length; i++) {
        id = TRAY_ITEMS[i].id
        if (inlineSet[id]) {
            inline.push(id)
        } else if (att[id]) {
            inline.push(id)
            promoted.push(id)
        } else {
            hidden.push(id)
        }
    }
    return { inline: inline, promoted: promoted, hidden: hidden }
}

function pagerWindows(clients, wsId, monX, monY, monW, monH, tileW, tileH) {
    var out = []
    var list = Array.isArray(clients) ? clients : []
    var mw = monW > 0 ? monW : 1920
    var mh = monH > 0 ? monH : 1080
    var i, c, at, sz, rx, ry, rw, rh
    for (i = 0; i < list.length; i++) {
        c = list[i]
        if (!c || c.mapped === false || !c.workspace || c.workspace.id !== wsId) continue
        at = Array.isArray(c.at) && c.at.length >= 2 ? c.at : [monX, monY]
        sz = Array.isArray(c.size) && c.size.length >= 2 ? c.size : [mw * 0.5, mh * 0.5]
        rx = clamp((at[0] - monX) / mw, 0, 0.92) * tileW
        ry = clamp((at[1] - monY) / mh, 0, 0.92) * tileH
        rw = Math.max(3, Math.min(tileW - rx, (sz[0] / mw) * tileW))
        rh = Math.max(3, Math.min(tileH - ry, (sz[1] / mh) * tileH))
        out.push({
            address: c.address || "",
            x: Math.round(rx),
            y: Math.round(ry),
            width: Math.round(rw),
            height: Math.round(rh),
            floating: !!c.floating,
            pinned: !!c.pinned
        })
    }
    return out
}

var USER_DIR_PLACES = [
    { key: "DOCUMENTS", title: "Documents", fallback: "Documents", glyph: "\u{F0219}" },
    { key: "DOWNLOAD", title: "Downloads", fallback: "Downloads", glyph: "\u{F01DA}" },
    { key: "PICTURES", title: "Pictures", fallback: "Pictures", glyph: "\u{F02E9}" },
    { key: "MUSIC", title: "Music", fallback: "Music", glyph: "\u{F075A}" },
    { key: "VIDEOS", title: "Videos", fallback: "Videos", glyph: "\u{F0567}" }
];

function expandUserDir(value, home) {
    var raw = String(value || "").trim();
    if (raw.charAt(0) === '"') {
        var out = "";
        var closed = false;
        for (var i = 1; i < raw.length; i++) {
            var ch = raw.charAt(i);
            if (ch === '\\' && i + 1 < raw.length) {
                var next = raw.charAt(i + 1);
                if (next === '"' || next === '\\' || next === '$' || next === '`') {
                    out += next;
                    i++;
                    continue;
                }
            }
            if (ch === '"') {
                closed = true;
                break;
            }
            out += ch;
        }
        if (!closed) return "";
        raw = out;
    } else {
        var hash = raw.indexOf("#");
        if (hash !== -1) raw = raw.slice(0, hash).trim();
    }
    if (raw === "$HOME") raw = home;
    else if (raw.indexOf("$HOME/") === 0) raw = home + raw.slice(5);
    else if (raw.charAt(0) !== "/") return "";
    while (raw.length > 1 && raw.charAt(raw.length - 1) === "/") raw = raw.slice(0, -1);
    return raw;
}

function parseUserDirs(text, home) {
    var dirs = {};
    var lines = String(text || "").split("\n");
    for (var i = 0; i < lines.length; i++) {
        var match = /^\s*XDG_([A-Z]+)_DIR\s*=\s*(.*)$/.exec(lines[i]);
        if (!match) continue;
        var path = expandUserDir(match[2], home);
        if (path) dirs[match[1]] = path;
    }
    return dirs;
}

function userDirPlaces(home, fileText, env) {
    var fromFile = parseUserDirs(fileText, home);
    var result = [];
    for (var i = 0; i < USER_DIR_PLACES.length; i++) {
        var place = USER_DIR_PLACES[i];
        var fromEnv = env ? expandUserDir(env["XDG_" + place.key + "_DIR"], home) : "";
        var path = fromEnv || fromFile[place.key] || (home + "/" + place.fallback);
        if (path === home) continue;
        result.push({ title: place.title, subtitle: path, glyph: place.glyph, path: path });
    }
    return result;
}
