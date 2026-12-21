const imageFormats = ["image/png", "image/jpeg", "image/webp", "image/gif"]

function parseObject(text) {
    try {
        const value = JSON.parse(text)
        return value && typeof value === "object" && !Array.isArray(value) ? value : null
    } catch (_) {
        return null
    }
}

function snapshot(value) {
    if (value && value.version === 1 && Array.isArray(value.items) && Array.isArray(value.stacks))
        return { items: value.items, stacks: value.stacks, capacity: value.capacity || {},
                 downloads_watch: !!value.downloads_watch }
    return { items: [], stacks: [], capacity: {}, downloads_watch: false }
}

function filterTiles(rows, query) {
    const needle = String(query || "").trim().toLowerCase()
    if (!needle) return rows
    return rows.filter(row => {
        const hay = [row.name, row.preview, row.device, row.origin, row.kind,
                     row.pinned ? "pinned" : ""].filter(Boolean).join(" ").toLowerCase()
        return hay.includes(needle)
    })
}

function formatBytes(bytes) {
    const n = Number(bytes || 0)
    if (!isFinite(n) || n <= 0) return "0 B"
    if (n < 1024) return Math.round(n) + " B"
    if (n < 1024 * 1024) return (n / 1024).toFixed(n < 10 * 1024 ? 1 : 0) + " KB"
    return (n / (1024 * 1024)).toFixed(1) + " MB"
}

function tiles(view) {
    const stacks = new Map(view.stacks.map(stack => [stack.id, stack]))
    const seen = new Set()
    const rows = []
    for (const item of view.items) {
        const stack = stacks.get(item.stack)
        if (!stack) rows.push(item)
        else if (!seen.has(stack.id)) {
            seen.add(stack.id)
            rows.push(stack)
        }
    }
    return rows
}

function isStack(item) {
    return Array.isArray(item.members)
}

function members(view, keys) {
    const seen = new Set(), rows = []
    for (const key of keys) {
        const ids = view.stacks.find(s => s.id === key)?.members || [key]
        for (const id of ids) {
            const item = view.items.find(i => i.id === id)
            if (!item) return []
            if (!seen.has(id)) rows.push(item)
            seen.add(id)
        }
    }
    return rows
}

function canCompare(rows) {
    return rows.length === 2 && rows.every(i => i.kind === "image" && !i.remote && !i.sensitive
        && !!i.uri && i.thumb !== "")
}

function canPrint(rows) {
    return rows.length > 0 && rows.every(i => !i.remote && (i.kind === "image" || i.mime === "application/pdf"))
}

function groups(view) {
    const result = [{id: "", name: "All"}]
    for (const [id, name] of [["phone", "Android"]])
        if (view.items.some(i => i.origin === id)) result.push({id, name})
    for (const label of new Set(view.items.map(i => i.collection).filter(Boolean)))
        result.push({id: "collection:" + label, name: label})
    return result
}

function groupItems(view, group) {
    if (!group) return tiles(view)
    return view.items.filter(i => group.startsWith("collection:")
        ? i.collection === group.slice(11) : i.origin === group)
}

function handedTile(item, view, ids) {
    if (!Array.isArray(ids)) return null
    if (!isStack(item)) {
        const fresh = view.items.find(row => row.id === item.id)
        return fresh && fresh.handed && ids.includes(fresh.id) ? fresh : null
    }
    const fresh = view.stacks.find(row => row.id === item.id)
    if (!fresh || ids.length !== item.members.length || fresh.members.length !== ids.length) return null
    return item.members.every(id => ids.includes(id) && fresh.members.includes(id)) ? fresh : null
}

function dragFormats(item) {
    if (isStack(item)) return { "text/uri-list": item.uri_list }
    if (item.kind === "text" && typeof item.text === "string") return { "text/plain": item.text }
    if (item.kind === "text") return { "text/uri-list": item.uri + "\r\n" }
    return { "text/uri-list": item.uri + "\r\n", "text/plain": item.path }
}

function thumbnailUrl(item) {
    if (!item || item.thumb === "") return ""
    const source = item.thumb || item.uri || ""
    return source.startsWith("/") ? "file://" + source.split("/").map(encodeURIComponent).join("/") : source
}

function dragThumbnailUrl(item, thumbsDir) {
    if (!item || !thumbsDir || typeof item.thumb !== "string" || !item.thumb) return ""
    const prefix = thumbsDir.endsWith("/") ? thumbsDir : thumbsDir + "/"
    if (!item.thumb.startsWith(prefix)) return ""
    return thumbnailUrl(item)
}

function dropFormat(formats, urls, hasText) {
    if (urls.some(url => /^file:\/\//i.test(url))) return "text/uri-list"
    const image = imageFormats.find(mime => formats.includes(mime)) || formats.find(mime => mime.startsWith("image/"))
    if (image) return image
    if (urls.length || formats.includes("text/uri-list")) return "text/uri-list"
    return hasText ? "text/plain" : ""
}

function supportsImageFormat(mime) {
    return imageFormats.includes(mime)
}

function imageDropError(size) {
    if (size === 0) return "The dropped picture is empty."
    if (size > 16 * 1024 * 1024) return "The dropped picture exceeds 16 MB. Drop it as a file instead."
    return ""
}

function base64Bytes(bytes) {
    const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    const parts = []
    let part = ""
    for (let i = 0; i < bytes.length; i += 3) {
        const a = bytes[i]
        const b = bytes[i + 1] || 0
        const c = bytes[i + 2] || 0
        part += alphabet[a >> 2] + alphabet[((a & 3) << 4) | (b >> 4)]
        part += i + 1 < bytes.length ? alphabet[((b & 15) << 2) | (c >> 6)] : "="
        part += i + 2 < bytes.length ? alphabet[c & 63] : "="
        if (part.length === 8192) {
            parts.push(part)
            part = ""
        }
    }
    parts.push(part)
    return parts.join("")
}

function confirmation(reasons, action) {
    const clauses = []
    if (reasons.includes("sensitive")) clauses.push("This looks sensitive.")
    const question = action === "pin" || action === "collect" ? "Keep it on disk anyway?"
        : action === "save" ? "Save it anyway?" : "Continue anyway?"
    return clauses.concat([question]).join(" ")
}

function expiring(item, now) {
    const seconds = item.expires - now
    if (item.pinned || !item.expires || seconds >= 3600) return ""
    return seconds <= 0 ? "Expired" : "Expires in " + Math.ceil(seconds / 60) + " min"
}

function nearCapacity(capacity) {
    return capacity.max_items > 0 && capacity.items >= capacity.max_items - 2
}

if (typeof module !== "undefined") module.exports = {
    parseObject, snapshot, filterTiles, formatBytes, tiles, isStack, handedTile, dragFormats, thumbnailUrl, dropFormat, supportsImageFormat, imageDropError,
    base64Bytes, confirmation, expiring, nearCapacity, members, canCompare, canPrint, groups, groupItems, dragThumbnailUrl
}
