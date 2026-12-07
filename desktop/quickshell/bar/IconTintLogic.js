.pragma library
var MODES = ["off", "mono", "duotone"]
var ROLES = ["accent", "foreground", "bright", "muted", "dim", "selection", "background",
             "red", "green", "yellow", "blue", "magenta", "cyan"]
var SCOPES = {launchpad: "iconTintLaunchpad", dock: "iconTintDock", panel: "iconTintPanel"}
var SCOPE_DEFAULTS = {launchpad: true, dock: true, panel: false}
var DEFAULT_ROLES = {mono: "accent", shadow: "accent", highlight: "foreground"}

function mode(state) { return MODES.includes((state || {}).iconTint) ? state.iconTint : "off" }
function role(value, fallback) { return ROLES.includes(value) ? value : fallback }
function roles(state) {
    const saved = state || {}
    return {mono: role(saved.iconTintRole, DEFAULT_ROLES.mono), shadow: role(saved.iconTintShadow, DEFAULT_ROLES.shadow),
            highlight: role(saved.iconTintHighlight, DEFAULT_ROLES.highlight)}
}
function scope(state, name) {
    const saved = (state || {})[SCOPES[name]]
    return typeof saved === "boolean" ? saved : SCOPE_DEFAULTS[name] === true
}
function active(state, name) { return mode(state) !== "off" && scope(state, name) }

function linear(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
function encoded(v) { return v <= 0.0031308 ? v * 12.92 : 1.055 * Math.pow(v, 1 / 2.4) - 0.055 }
function luminance(c) {
    return 0.2126 * linear(c.r) + 0.7152 * linear(c.g) + 0.0722 * linear(c.b)
}
function contrast(a, b) {
    const x = luminance(a), y = luminance(b)
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}
function legible(c, surface) { return contrast(c, surface) >= 3 }
function readable(candidates, surface) {
    let best = candidates[0]
    for (const candidate of candidates) {
        if (legible(candidate, surface)) return candidate
        if (contrast(candidate, surface) > contrast(best, surface)) best = candidate
    }
    return best
}
function rampColor(low, high, amount) {
    const channel = (a, b) => encoded(linear(a) + (linear(b) - linear(a)) * amount)
    return {r: channel(low.r, high.r), g: channel(low.g, high.g), b: channel(low.b, high.b)}
}
function mix(a, b, amount) {
    return {r: a.r + (b.r - a.r) * amount, g: a.g + (b.g - a.g) * amount, b: a.b + (b.b - a.b) * amount}
}
function mono(c) {
    return {low: mix(c, {r: 0, g: 0, b: 0}, 0.62), high: mix(c, {r: 1, g: 1, b: 1}, 0.18)}
}
function duotone(a, b) {
    return luminance(a) <= luminance(b) ? {low: a, high: b} : {low: b, high: a}
}
