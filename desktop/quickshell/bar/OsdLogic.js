.pragma library

var GLYPH_VOLUME_OFF = "\u{F0581}"
var GLYPH_VOLUME_LOW = "\u{F057F}"
var GLYPH_VOLUME_MED = "\u{F0580}"
var GLYPH_VOLUME_HIGH = "\u{F057E}"
var GLYPH_MIC_ON = "\u{F036C}"
var GLYPH_MIC_OFF = "\u{F036D}"
var GLYPH_BRIGHTNESS_LOW = "\u{F00DE}"
var GLYPH_BRIGHTNESS_MED = "\u{F00DF}"
var GLYPH_BRIGHTNESS_HIGH = "\u{F00E0}"
var ALL_GLYPHS = [
    GLYPH_VOLUME_OFF, GLYPH_VOLUME_LOW, GLYPH_VOLUME_MED, GLYPH_VOLUME_HIGH,
    GLYPH_MIC_ON, GLYPH_MIC_OFF,
    GLYPH_BRIGHTNESS_LOW, GLYPH_BRIGHTNESS_MED, GLYPH_BRIGHTNESS_HIGH
]

function clampLevel(level) {
    var n = Number(level)
    if (isNaN(n) || n <= 0) return 0
    return Math.min(1, n)
}

function progressRatio(level, muted) {
    return muted ? 0 : clampLevel(level)
}

function formatValue(level, muted) {
    if (muted) return "Off"
    var n = Number(level)
    var pct = isNaN(n) || n <= 0 ? 0 : Math.round(n * 100)
    return pct + "%"
}

function glyphFor(kind, level, muted) {
    var k = String(kind || "").toLowerCase()
    var v = clampLevel(level)
    if (k === "microphone" || k === "mic" || k === "input") {
        return muted ? GLYPH_MIC_OFF : GLYPH_MIC_ON
    }
    if (k === "brightness" || k === "backlight") {
        if (v < 0.34) return GLYPH_BRIGHTNESS_LOW
        if (v < 0.67) return GLYPH_BRIGHTNESS_MED
        return GLYPH_BRIGHTNESS_HIGH
    }
    if (muted || v <= 0) return GLYPH_VOLUME_OFF
    if (v < 0.34) return GLYPH_VOLUME_LOW
    if (v < 0.67) return GLYPH_VOLUME_MED
    return GLYPH_VOLUME_HIGH
}
