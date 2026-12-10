.pragma library

var DEFAULT_PEEK_RATIO = 0.55

function colorOf(text) {
    var s = String(text || "").trim()
    var m = s.match(/^#?([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$/i)
    if (m) return "#" + (m[1].length === 8 ? m[1].slice(6) + m[1].slice(0, 6) : m[1])
    return /^rgba?\(\s*[\d.]+%?\s*,\s*[\d.]+%?\s*,\s*[\d.]+%?\s*(,\s*[\d.]+\s*)?\)$/i.test(s) ? s : ""
}

function isJson(text) {
    var raw = String(text || "")
    var s = raw.trim()
    if (!/^[\[{]/.test(s)) return false
    if (raw.length >= 8192) return true
    try { JSON.parse(s); return true } catch (_) { return false }
}

function isBase64(text) {
    var s = String(text || "").trim()
    return s.length >= 16 && s.length <= 65536
        && /^[A-Za-z0-9+/_-]+={0,2}$/.test(s)
        && /[0-9+/_=-]/.test(s)
        && !/^\d+$/.test(s)
}

function pad2(n) { return n < 10 ? "0" + n : String(n) }

function timestampOf(text) {
    var s = String(text || "").trim()
    if (!/^\d{10}(\d{3})?$/.test(s)) return ""
    var ms = s.length === 13 ? Number(s) : Number(s) * 1000
    if (ms < Date.UTC(2000, 0, 1) || ms > Date.UTC(2100, 0, 1)) return ""
    var d = new Date(ms)
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate())
        + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds())
}

function previewLine(text, isPicture) {
    var s = String(text || "").replace(/\s+/g, " ").trim()
    if (s !== "") return s
    return isPicture ? "Screenshot" : ""
}

function foldedListHeight(count, rowHeight, spacing, availableHeight, peekRatio) {
    if (!(count > 0) || !(rowHeight > 0)) return 0
    var gap = Math.max(0, spacing || 0)
    var total = count * rowHeight + (count - 1) * gap
    if (!(availableHeight > 0) || total <= availableHeight) return total
    var ratio = peekRatio > 0 && peekRatio < 1 ? peekRatio : DEFAULT_PEEK_RATIO
    var peek = Math.round(rowHeight * ratio)
    var step = rowHeight + gap
    var full = Math.floor((availableHeight - peek) / step)
    if (full >= count) return total
    if (full < 1) return Math.min(total, Math.max(rowHeight, availableHeight))
    return full * step + peek
}
