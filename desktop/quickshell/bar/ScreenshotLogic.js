.pragma library

var DEFAULT_DURATION_MS = 5000
var MIN_RESUME_MS = 1500

function normalizeDir(dir) {
    if (typeof dir !== "string" || dir.length === 0) return ""
    var out = dir
    while (out.length > 1 && out.charAt(out.length - 1) === "/") {
        out = out.slice(0, -1)
    }
    return out
}

function hasUnsafePathChars(path) {
    if (typeof path !== "string" || path.length === 0) return true
    if (path.indexOf("\0") !== -1 || path.indexOf("\n") !== -1 || path.indexOf("\r") !== -1) return true
    var parts = path.split("/")
    for (var i = 0; i < parts.length; i++) {
        if (parts[i] === "..") return true
    }
    return false
}

function validPreviewPath(path, runtimeDir) {
    if (hasUnsafePathChars(path)) return false
    var base = normalizeDir(runtimeDir)
    if (base.length === 0 || base.charAt(0) !== "/") return false
    var prefix = base + "/oninix-shot-preview/"
    if (path.indexOf(prefix) !== 0) return false
    var rest = path.slice(prefix.length)
    if (rest.length === 0 || rest.indexOf("/") !== -1) return false
    return rest.slice(-4).toLowerCase() === ".png"
}

function validSavedPath(path, homeDir) {
    if (typeof path !== "string" || path.length === 0) return true
    if (hasUnsafePathChars(path)) return false
    var base = normalizeDir(homeDir)
    if (base.length === 0 || base.charAt(0) !== "/") return false
    var prefix = base + "/Pictures/Screenshots/"
    if (path.indexOf(prefix) !== 0) return false
    var name = path.slice(prefix.length)
    if (name.length <= 4 || name.indexOf("/") !== -1 || name.charAt(0) === ".") return false
    return name.slice(-4).toLowerCase() === ".png"
}

function pickOutput(requested, focused, main, screenNames) {
    var names = Array.isArray(screenNames) ? screenNames : []
    var usable = function(name) {
        if (typeof name !== "string" || name.length === 0) return false
        return names.indexOf(name) !== -1
    }
    if (usable(requested)) return requested
    if (usable(focused)) return focused
    if (usable(main)) return main
    for (var i = 0; i < names.length; i++) {
        if (usable(names[i])) return names[i]
    }
    return ""
}

function fileUrl(path) {
    if (typeof path !== "string" || path.length === 0) return ""
    return "file://" + encodeURI(path).replace(/#/g, "%23").replace(/\?/g, "%3F")
}

function editCommand(shotPath, savedPath) {
    var cmd = ["oninix-app", "oninix-shot-edit"]
    if (typeof savedPath === "string" && savedPath.length > 0) {
        cmd.push("--saved", savedPath)
    }
    cmd.push("--", shotPath)
    return cmd
}

function saveCommand(shotPath) {
    return ["oninix-shot-edit", "--save-only", "--", shotPath]
}

function resumeDuration(remainingMs) {
    if (typeof remainingMs !== "number" || isNaN(remainingMs) || remainingMs <= 0) {
        return MIN_RESUME_MS
    }
    return Math.max(MIN_RESUME_MS, Math.min(DEFAULT_DURATION_MS, Math.round(remainingMs)))
}
