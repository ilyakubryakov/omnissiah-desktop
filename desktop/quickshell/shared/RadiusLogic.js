.pragma library

var names = ["small", "control", "card", "panel"]
var bounds = {small: 24, control: 24, card: 32}

function configured(preferences, defaults, name) {
    const text = preferences ? String(preferences["ui_radius_" + name]) : ""
    if (bounds[name] !== undefined && /^\d+$/.test(text) && Number(text) <= bounds[name]) return Number(text)
    return defaults["soft_radius_" + name]
}

function panelCorners(preferences) {
    for (const key of ["panel_corners", "windows"]) {
        const value = preferences ? preferences[key] : undefined
        if (value === "flat" || value === "soft") return value
    }
    return "flat"
}

function backgroundsSquare(preferences) {
    return !!preferences && preferences.panel_corners === "flat" && preferences.panel_backgrounds !== "own"
}

function radii(live, preferences, defaults) {
    const number = key => live && typeof live[key] === "number" && isFinite(live[key]) && live[key] >= 0 ? live[key] : null
    const square = panelCorners(preferences) !== "soft"
    const out = {}
    for (const name of names) {
        const soft = number("soft_radius_" + name)
        out["soft_" + name] = soft !== null ? soft : configured(preferences, defaults, name)
        const panel = number("panel_radius_" + name)
        out["panel_" + name] = panel !== null ? panel : square ? 0 : out["soft_" + name]
    }
    return out
}
