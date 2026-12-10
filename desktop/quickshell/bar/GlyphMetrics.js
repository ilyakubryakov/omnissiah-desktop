.pragma library

var METRICS_SCALE = 100
var _inkCache = Object.create(null)
var _inkCount = 0
var _INK_MAX = 2048

function cachedInk(family, pixelSize, text, measureFn) {
    if (!text || !(pixelSize > 0)) return { x: 0, y: 0, width: 0, height: 0 }
    var key = (family || "") + "\u0000" + pixelSize + "\u0000" + text
    var hit = _inkCache[key]
    if (hit) return hit
    if (_inkCount >= _INK_MAX) {
        _inkCache = Object.create(null)
        _inkCount = 0
    }
    var entry = measureFn ? measureFn() : { x: 0, y: 0, width: 0, height: 0 }
    _inkCache[key] = entry
    _inkCount += 1
    return entry
}

function fitGlyph(tightRect, metricsScale, boxWidth, boxHeight, paintedSize, baselineOffset) {
    var div = metricsScale > 0 ? metricsScale : METRICS_SCALE
    var rawW = tightRect && tightRect.width > 0 ? tightRect.width / div : 0
    var rawH = tightRect && tightRect.height > 0 ? tightRect.height / div : 0
    var inkX = tightRect ? (tightRect.x || 0) / div : 0
    var inkY = tightRect ? (tightRect.y || 0) / div : 0
    if (rawW <= 0 || rawH <= 0) {
        return {
            hasInk: false,
            scale: 1,
            x: 0,
            y: 0,
            paintedWidth: 0,
            paintedHeight: 0
        }
    }
    var extent = Math.max(rawW, rawH)
    var limit = paintedSize > 0 ? paintedSize : 0
    if (limit > 0 && boxWidth > 0) limit = Math.min(limit, boxWidth)
    if (limit > 0 && boxHeight > 0) limit = Math.min(limit, boxHeight)
    var scale = limit > 0 ? limit / extent : 1
    var x = boxWidth / 2 - (inkX + rawW / 2) * scale
    var y = boxHeight / 2 - ((baselineOffset || 0) + inkY + rawH / 2) * scale
    return {
        hasInk: true,
        scale: scale,
        x: x,
        y: y,
        paintedWidth: rawW * scale,
        paintedHeight: rawH * scale
    }
}
