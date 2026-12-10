.pragma library

var width = 17
var height = 25
var framePxW = 68
var framePxH = 100
var waitBubbleWidth = 10
var waitBubbleHeight = 8
var mascotWidth = 15
var mascotHeight = 12
var droneSize = 7

var frames = ["stepA", "stepB", "typeA", "typeB", "read", "run", "thinkA", "thinkB",
    "waitA", "waitB", "wait", "rest", "sleep", "chat", "coffee", "stand"]
var identities = ["agy", "claude", "codex", "opencode"]
var stripWidth = framePxW * frames.length
var stripHeight = framePxH

var cachedPaletteKey = ""
var cachedStrips = new Map()
var cachedMascots = new Map()
var cachedNetworkIcons = new Map()
var cachedDrones = new Map()
var cachedGlows = new Map()
var cachedWaitBubbleKey = ""
var cachedWaitBubbleUrl = ""
var cachedRoomKey = ""
var cachedRoomUrl = ""

var skins = {
    agy: {
        accent: "cyan",
        role: "accent",
        variants: [
            ["cyan", "yellow"], ["cyan", "claudeBrand"], ["magenta", "foreground"],
            ["magenta", "green"], ["blue", "claudeBrand"], ["accent", "yellow"]
        ]
    },
    claude: {
        accent: "claudeBrand",
        role: "claudeBrand",
        variants: [
            ["claudeBrand", "foreground"], ["claudeBrand", "yellow"], ["red", "claudeBrand"],
            ["red", "foreground"], ["yellow", "claudeBrand"], ["yellow", "blue"]
        ]
    },
    codex: {
        accent: "blue",
        role: "blue",
        variants: [
            ["blue", "foreground"], ["blue", "green"], ["cyan", "blue"],
            ["cyan", "foreground"], ["green", "cyan"], ["green", "claudeBrand"]
        ]
    },
    opencode: {
        accent: "green",
        role: "green",
        variants: [
            ["green", "yellow"], ["green", "foreground"], ["yellow", "green"],
            ["cyan", "yellow"], ["claudeBrand", "green"], ["blue", "green"]
        ]
    }
}

var networkPaths = {
    web: '<circle cx="8" cy="8" r="5.5" fill="none" stroke-width="1.3"/><ellipse cx="8" cy="8" rx="2.6" ry="5.5" fill="none" stroke-width="1.1"/><line x1="2.5" y1="8" x2="13.5" y2="8" stroke-width="1.1"/>',
    git: '<circle cx="5" cy="4" r="1.6" fill="none" stroke-width="1.3"/><circle cx="11" cy="5.5" r="1.6" fill="none" stroke-width="1.3"/><circle cx="5" cy="12" r="1.6" fill="none" stroke-width="1.3"/><path d="M5 5.6V10.4M11 7.1C11 9.5 5 8.5 5 10.4" fill="none" stroke-width="1.3"/>',
    github: '<circle cx="5" cy="4" r="1.6" fill="none" stroke-width="1.3"/><circle cx="11" cy="5.5" r="1.6" fill="none" stroke-width="1.3"/><circle cx="5" cy="12" r="1.6" fill="none" stroke-width="1.3"/><path d="M5 5.6V10.4M11 7.1C11 9.5 5 8.5 5 10.4" fill="none" stroke-width="1.3"/>',
    ssh: '<rect x="2" y="3" width="12" height="10" rx="1.8" fill="none" stroke-width="1.3"/><path d="M4.8 6.4L7.2 8.2L4.8 10M8.5 10H11.2" fill="none" stroke-width="1.3" stroke-linecap="round"/>',
    k8s: '<polygon points="8,2.2 13,5.2 13,10.8 8,13.8 3,10.8 3,5.2" fill="none" stroke-width="1.3"/><circle cx="8" cy="8" r="2" fill="none" stroke-width="1.2"/>',
    slack: '<path d="M6 3V13M10 3V13M3 6H13M3 10H13" fill="none" stroke-width="1.4" stroke-linecap="round"/>',
    mail: '<rect x="2" y="3.5" width="12" height="9" rx="1.4" fill="none" stroke-width="1.3"/><path d="M2.6 4.5L8 8.8L13.4 4.5" fill="none" stroke-width="1.3"/>',
    calendar: '<rect x="2.4" y="3.5" width="11.2" height="10" rx="1.5" fill="none" stroke-width="1.3"/><path d="M2.4 6.8H13.6M5.5 2.2V4.5M10.5 2.2V4.5" fill="none" stroke-width="1.3" stroke-linecap="round"/>',
    drive: '<polygon points="8,2.8 13.5,12.2 2.5,12.2" fill="none" stroke-width="1.3" stroke-linejoin="round"/><line x1="5.2" y1="8.2" x2="10.8" y2="8.2" stroke-width="1.1"/>',
    docs: '<path d="M4 2.5H10L12.5 5V13.5H4Z" fill="none" stroke-width="1.3" stroke-linejoin="round"/><path d="M6 7.5H10.5M6 10.2H9.5" fill="none" stroke-width="1.2" stroke-linecap="round"/>',
    jira: '<polygon points="8,2.2 13.8,8 8,13.8 2.2,8" fill="none" stroke-width="1.3"/><circle cx="8" cy="8" r="1.5"/>',
    linear: '<circle cx="8" cy="8" r="5.5" fill="none" stroke-width="1.3"/><path d="M4 10L10 4M6 12L12 6" fill="none" stroke-width="1.2"/>',
    notion: '<rect x="2.8" y="2.8" width="10.4" height="10.4" rx="1.5" fill="none" stroke-width="1.3"/><path d="M5.5 10.5V5.5L10.5 10.5V5.5" fill="none" stroke-width="1.3" stroke-linejoin="round"/>',
    datadog: '<path d="M2.5 12V9M6 12V6.5M9.5 12V4.5M13 12V7.5" fill="none" stroke-width="1.6" stroke-linecap="round"/>',
    pagerduty: '<path d="M8 2.5C5.5 2.5 4 4.4 4 7V10.5L2.8 12H13.2L12 10.5V7C12 4.4 10.5 2.5 8 2.5Z" fill="none" stroke-width="1.3" stroke-linejoin="round"/>',
    service: '<path d="M4.5 11.5H11.5C13 11.5 13.8 10.4 13.8 9.2C13.8 8 12.9 7 11.7 6.9C11.4 4.8 9.6 3.5 7.6 3.8C5.9 4 4.6 5.4 4.4 7.1C3.1 7.3 2.2 8.4 2.2 9.6C2.2 10.7 3.2 11.5 4.5 11.5Z" fill="none" stroke-width="1.3"/>'
}

var frameRects = {}
frames.forEach((frame, index) => frameRects[frame] = Qt.rect(index * framePxW, 0, framePxW, framePxH))

function frameRect(frame) { return frameRects[frame] ?? frameRects.stand }

function channels(color) {
    const clean = String(color || "").replace("#", "")
    const hex = clean.length === 8 ? clean.slice(2) : clean
    const value = parseInt(hex, 16) || 0
    return [value >> 16 & 255, value >> 8 & 255, value & 255]
}

function mix(a, b, weight) {
    const target = channels(b)
    return "#" + channels(a).map((value, index) =>
        (256 + Math.round(value + (target[index] - value) * weight)).toString(16).slice(1)).join("")
}

function daylight(palette) {
    const rgb = channels(palette.background)
    return (3 * rgb[0] + 6 * rgb[1] + rgb[2]) > 1420
}

function identityRole(character) {
    return (skins[character] && skins[character].role) || "accent"
}

function svgUrl(w, h, contents, viewBox) {
    const vb = viewBox ? ` viewBox="${viewBox}"` : ""
    const xml = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${w}" height="${h}"${vb}>${contents}</svg>`
    return "data:image/svg+xml;utf8," + encodeURIComponent(xml)
}

function clearCachesForPalette(paletteKey) {
    if (paletteKey === cachedPaletteKey) return
    cachedStrips.clear()
    cachedMascots.clear()
    cachedDrones.clear()
    cachedPaletteKey = paletteKey
}

function glowOrb(color) {
    const key = String(color || "")
    if (cachedGlows.has(key)) return cachedGlows.get(key)
    const url = svgUrl(64, 64,
        `<defs><radialGradient id="g" cx="50%" cy="50%" r="50%">`
        + `<stop offset="0%" stop-color="${key}" stop-opacity="0.85"/>`
        + `<stop offset="42%" stop-color="${key}" stop-opacity="0.34"/>`
        + `<stop offset="100%" stop-color="${key}" stop-opacity="0"/>`
        + `</radialGradient></defs><circle cx="32" cy="32" r="32" fill="url(#g)"/>`,
        "0 0 64 64")
    if (cachedGlows.size >= 48) cachedGlows.clear()
    cachedGlows.set(key, url)
    return url
}

function waitingBubble(palette) {
    const key = [palette.darkBackground, palette.selection, palette.statusWarning, palette.background].join(":")
    if (key === cachedWaitBubbleKey) return cachedWaitBubbleUrl
    const bg = mix(palette.darkBackground, palette.statusWarning, 0.22)
    const url = svgUrl(waitBubbleWidth * 4, waitBubbleHeight * 4,
        `<path d="M4 1H16L19 4V11L16 14H9L6 17V14H4L1 11V4Z" fill="${bg}" stroke="${palette.statusWarning}" stroke-width="1.5" stroke-linejoin="round"/>`
        + `<circle cx="10" cy="10.8" r="1.2" fill="${palette.statusWarning}"/>`
        + `<path d="M8.5 5.4C8.5 4.3 9.2 3.7 10.2 3.7C11.2 3.7 11.8 4.3 11.8 5.2C11.8 6 11.1 6.4 10.4 6.9C10.1 7.2 10 7.6 10 8.2" fill="none" stroke="${palette.statusWarning}" stroke-width="1.5" stroke-linecap="round"/>`,
        "0 0 20 18")
    cachedWaitBubbleKey = key
    cachedWaitBubbleUrl = url
    return url
}

function networkIcon(net, color) {
    const key = net + ":" + color
    if (cachedNetworkIcons.has(key)) return cachedNetworkIcons.get(key)
    const path = networkPaths[net] ?? networkPaths.service
    const url = svgUrl(24, 24, `<g stroke="${color}" fill="${color}">${path}</g>`, "0 0 16 16")
    if (cachedNetworkIcons.size >= 48) cachedNetworkIcons.clear()
    cachedNetworkIcons.set(key, url)
    return url
}

function drone(palette, paletteKey, role) {
    clearCachesForPalette(paletteKey)
    const key = role || "cyan"
    if (cachedDrones.has(key)) return cachedDrones.get(key)
    const core = palette[key] ?? palette.cyan
    const shell = mix(palette.selection, core, 0.28)
    const url = svgUrl(28, 28,
        `<circle cx="12" cy="12" r="9.5" fill="${core}" fill-opacity="0.24"/>`
        + `<polygon points="12,3.2 19.2,12 12,20.8 4.8,12" fill="${palette.darkBackground}" stroke="${shell}" stroke-width="1.3" stroke-linejoin="round"/>`
        + `<path d="M2.2 12H5.2M18.8 12H21.8M12 2.2V5" stroke="${core}" stroke-width="1.2" stroke-linecap="round"/>`
        + `<circle cx="12" cy="12" r="3" fill="${core}"/>`
        + `<circle cx="11" cy="11" r="1" fill="${palette.foreground}" fill-opacity="0.92"/>`,
        "0 0 24 24")
    cachedDrones.set(key, url)
    return url
}

function mascot(palette, paletteKey, pose) {
    clearCachesForPalette(paletteKey)
    const name = pose || "nap"
    if (cachedMascots.has(name)) return cachedMascots.get(name)
    const furDark = mix(palette.darkBackground, palette.selection, 0.45)
    const furLight = mix(palette.selection, palette.foreground, 0.26)
    const rim = mix(palette.selection, palette.cyan, 0.35)
    const eye = palette.cyan
    const accent = palette.accent
    const heart = palette.claudeBrand
    const p = []
    p.push(`<defs><linearGradient id="cf" x1="0" y1="0" x2="0" y2="1">`
        + `<stop offset="0%" stop-color="${furLight}"/><stop offset="100%" stop-color="${furDark}"/>`
        + `</linearGradient></defs>`)
    if (name === "nap") {
        p.push(`<ellipse cx="16" cy="21.5" rx="11.5" ry="3.2" fill="${palette.darkBackground}" fill-opacity="0.42"/>`)
        p.push(`<ellipse cx="16.5" cy="18" rx="9.5" ry="5.2" fill="url(#cf)" stroke="${rim}" stroke-width="0.9"/>`)
        p.push(`<path d="M24.2 18.8C27.5 18 28.4 14 25.5 12.6C24.2 12 23 13 23.2 14.2" fill="none" stroke="${accent}" stroke-width="1.7" stroke-linecap="round"/>`)
        p.push(`<circle cx="23.2" cy="14.2" r="1.2" fill="${eye}"/>`)
        p.push(`<ellipse cx="11.5" cy="16.4" rx="4.8" ry="4.1" fill="url(#cf)" stroke="${rim}" stroke-width="0.9"/>`)
        p.push(`<polygon points="8.2,13.5 7.2,8.8 11.2,12.2" fill="${furLight}" stroke="${rim}" stroke-width="0.7"/>`)
        p.push(`<polygon points="14.8,13.5 15.8,8.8 12,12.2" fill="${furLight}" stroke="${rim}" stroke-width="0.7"/>`)
        p.push(`<polygon points="8.6,12.5 8.1,10.2 10.2,12" fill="${eye}" fill-opacity="0.65"/>`)
        p.push(`<polygon points="14.4,12.5 14.9,10.2 12.8,12" fill="${eye}" fill-opacity="0.65"/>`)
        p.push(`<path d="M9.1 16.5Q10.1 17.5 11.1 16.5M12.1 16.5Q13.1 17.5 14.1 16.5" fill="none" stroke="${eye}" stroke-width="1.1" stroke-linecap="round"/>`)
        p.push(`<path d="M19.5 6.8H22.6L19.5 9.8H22.8" fill="none" stroke="${eye}" stroke-width="0.9" stroke-opacity="0.8" stroke-linecap="round" stroke-linejoin="round"/>`)
        p.push(`<path d="M24.2 4.5H26.4L24.2 6.6H26.5" fill="none" stroke="${palette.foreground}" stroke-width="0.8" stroke-opacity="0.6" stroke-linecap="round" stroke-linejoin="round"/>`)
    } else {
        const hover = name === "glideA" || name === "glideB"
        const bob = name === "glideB" ? -1.4 : name === "happy" ? -1.8 : 0
        p.push(`<ellipse cx="16" cy="23.2" rx="${hover ? 9.2 : 8}" ry="2.2" fill="${hover ? eye : palette.darkBackground}" fill-opacity="${hover ? 0.34 : 0.42}"/>`)
        if (hover) p.push(`<ellipse cx="16" cy="22.4" rx="6.2" ry="1.3" fill="none" stroke="${eye}" stroke-width="1" stroke-opacity="0.85"/>`)
        p.push(`<g transform="translate(0 ${bob})">`)
        const tailTipY = name === "glideB" || name === "happy" ? 8.2 : 10.2
        p.push(`<path d="M22.2 17.5C26.4 16.8 27.6 12.5 25.4 ${tailTipY}" fill="none" stroke="${accent}" stroke-width="1.7" stroke-linecap="round"/>`)
        p.push(`<circle cx="25.4" cy="${tailTipY}" r="1.2" fill="${eye}"/>`)
        p.push(`<path d="M10.5 14.8C10.5 12.5 12.8 12 16 12C19.2 12 21.8 13.2 22.2 16.5L21.5 20.5C21.2 21.4 20 21.8 18.8 21.8H12.5C11 21.8 10.2 21 10.2 19.6Z" fill="url(#cf)" stroke="${rim}" stroke-width="0.9"/>`)
        p.push(`<path d="M12.2 14.8Q16 16.2 19.8 14.8" fill="none" stroke="${accent}" stroke-width="1.1"/>`)
        p.push(`<circle cx="16" cy="15.9" r="1.3" fill="${eye}"/>`)
        p.push(`<ellipse cx="16" cy="10.2" rx="5.6" ry="4.6" fill="url(#cf)" stroke="${rim}" stroke-width="0.9"/>`)
        p.push(`<polygon points="11.4,7.4 10,2.2 14.8,6" fill="${furLight}" stroke="${rim}" stroke-width="0.75"/>`)
        p.push(`<polygon points="20.6,7.4 22,2.2 17.2,6" fill="${furLight}" stroke="${rim}" stroke-width="0.75"/>`)
        p.push(`<polygon points="11.8,6.5 11.1,3.8 13.8,5.8" fill="${eye}" fill-opacity="0.7"/>`)
        p.push(`<polygon points="20.2,6.5 20.9,3.8 18.2,5.8" fill="${eye}" fill-opacity="0.7"/>`)
        if (name === "happy") {
            p.push(`<path d="M12.4 10.6L13.8 9.2L15.2 10.6M16.8 10.6L18.2 9.2L19.6 10.6" fill="none" stroke="${eye}" stroke-width="1.3" stroke-linecap="round"/>`)
            p.push(`<path d="M23.2 4.6C23.2 3.4 24.6 2.9 25.5 3.9C26.4 2.9 27.8 3.4 27.8 4.6C27.8 6 25.5 7.6 25.5 7.6C25.5 7.6 23.2 6 23.2 4.6Z" fill="${heart}"/>`)
        } else {
            p.push(`<ellipse cx="13.7" cy="10" rx="1.4" ry="1.6" fill="${palette.darkBackground}"/>`)
            p.push(`<ellipse cx="18.3" cy="10" rx="1.4" ry="1.6" fill="${palette.darkBackground}"/>`)
            p.push(`<ellipse cx="13.7" cy="9.9" rx="0.9" ry="1.2" fill="${eye}"/>`)
            p.push(`<ellipse cx="18.3" cy="9.9" rx="0.9" ry="1.2" fill="${eye}"/>`)
            p.push(`<circle cx="14.1" cy="9.4" r="0.45" fill="${palette.foreground}"/>`)
            p.push(`<circle cx="18.7" cy="9.4" r="0.45" fill="${palette.foreground}"/>`)
        }
        p.push(`</g>`)
    }
    const url = svgUrl(mascotWidth * 4, mascotHeight * 4, p.join(""), "0 0 32 26")
    cachedMascots.set(name, url)
    return url
}

function characterInks(palette, identity, variant) {
    const skin = skins[identity] ?? skins.claude
    const [jacketRole, trimRole] = skin.variants[variant % 6]
    const jacket = palette[jacketRole] ?? palette.accent
    const trim = palette[trimRole] ?? palette.foreground
    const accent = palette[skin.accent] ?? palette.cyan
    const hair = identity === "agy" ? mix(palette.foreground, palette.cyan, 0.22)
        : identity === "codex" ? mix(palette.darkBackground, palette.blue, 0.46)
        : identity === "opencode" ? mix(palette.darkBackground, palette.yellow, 0.34)
        : mix(jacket, palette.darkBackground, 0.16)
    return {
        outline: mix(palette.darkBackground, jacket, 0.2),
        shadow: palette.darkBackground,
        jacket,
        jacketLight: mix(jacket, palette.foreground, 0.24),
        jacketDark: mix(jacket, palette.darkBackground, 0.42),
        under: mix(palette.darkBackground, palette.selection, 0.45),
        boots: mix(palette.darkBackground, palette.selection, 0.28),
        trim,
        accent,
        hair,
        hairHi: mix(hair, palette.foreground, 0.32),
        skin: mix(palette.foreground, palette.claudeBrand, 0.22),
        skinShade: mix(palette.foreground, palette.claudeBrand, 0.36),
        visor: identity === "claude" ? mix(palette.yellow, palette.foreground, 0.25)
            : identity === "opencode" ? palette.yellow : palette.cyan,
        fg: palette.foreground,
        green: palette.green,
        cyan: palette.cyan,
        yellow: palette.yellow,
        red: palette.red
    }
}

function buildHead(identity, inks, variant, sleeping) {
    const p = []
    const eyeGlow = sleeping ? inks.under : inks.visor
    if (identity === "agy") {
        p.push(`<path d="M10.5 9.2L17 5.2L23.5 9.2" fill="none" stroke="${inks.accent}" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="${sleeping ? 0.3 : 0.92}"/>`)
        p.push(`<path d="M10 17.5C9.5 11.5 12.5 8.2 17 8.2C21.5 8.2 24.5 11.5 24 17.5L22.6 20.5H11.4Z" fill="${inks.hair}" stroke="${inks.outline}" stroke-width="0.7"/>`)
        p.push(`<rect x="15.4" y="20.4" width="3.2" height="2.6" rx="1" fill="${inks.skinShade}"/>`)
        p.push(`<path d="M12.2 15.2C12.2 12.4 14.2 11.2 17 11.2C19.8 11.2 21.8 12.4 21.8 15.2C21.8 18.6 19.6 21.2 17 21.2C14.4 21.2 12.2 18.6 12.2 15.2Z" fill="${inks.skin}" stroke="${inks.outline}" stroke-width="0.6"/>`)
        p.push(`<path d="M11.2 14.2C12 10.2 15.2 8.8 19.2 9.4C22.2 9.9 23.6 12.4 23.4 15.4L21.5 13.4L19.4 15.2L17.4 12.8L14.2 14.8Z" fill="${inks.hair}"/>`)
        p.push(`<path d="M13 10.6C15.5 9.6 18.8 9.8 21 11.2" fill="none" stroke="${inks.hairHi}" stroke-width="0.9" stroke-linecap="round"/>`)
        p.push(`<path d="M19.8 10.2L22.2 13.8" stroke="${inks.accent}" stroke-width="1.1" stroke-linecap="round"/>`)
        p.push(`<rect x="12.2" y="15.1" width="9.6" height="2.6" rx="1.1" fill="${inks.shadow}" fill-opacity="0.78" stroke="${eyeGlow}" stroke-width="0.75"/>`)
        if (!sleeping) {
            p.push(`<line x1="13.4" y1="16.4" x2="20.6" y2="16.4" stroke="${eyeGlow}" stroke-width="1.2" stroke-linecap="round"/>`)
            p.push(`<line x1="14.2" y1="15.8" x2="16.4" y2="15.8" stroke="${inks.fg}" stroke-width="0.6" stroke-opacity="0.85"/>`)
        }
    } else if (identity === "claude") {
        p.push(`<path d="M17 6.8C12 8.2 9.4 12.4 9.6 18.2L11.5 22.6H22.5L24.4 18.2C24.6 12.4 22 8.2 17 6.8Z" fill="url(#jgrad)" stroke="${inks.outline}" stroke-width="0.75" stroke-linejoin="round"/>`)
        p.push(`<path d="M17 8.4C13.6 9.6 11.8 13 12 17.5C12.2 19.8 14.2 21.4 17 21.4C19.8 21.4 21.8 19.8 22 17.5C22.2 13 20.4 9.6 17 8.4Z" fill="${inks.shadow}"/>`)
        p.push(`<path d="M12.4 12.5C13.4 10 15.2 8.6 17 8C18.8 8.6 20.6 10 21.6 12.5" fill="none" stroke="${inks.trim}" stroke-width="0.8" stroke-opacity="0.8"/>`)
        if (sleeping) {
            p.push(`<path d="M13.8 16.8Q14.8 17.6 15.8 16.8M18.2 16.8Q19.2 17.6 20.2 16.8" fill="none" stroke="${inks.trim}" stroke-width="0.9" stroke-linecap="round"/>`)
        } else {
            p.push(`<ellipse cx="14.7" cy="16.4" rx="1.2" ry="1.4" fill="${eyeGlow}"/>`)
            p.push(`<ellipse cx="19.3" cy="16.4" rx="1.2" ry="1.4" fill="${eyeGlow}"/>`)
            p.push(`<circle cx="15.1" cy="16" r="0.45" fill="${inks.fg}"/><circle cx="19.7" cy="16" r="0.45" fill="${inks.fg}"/>`)
        }
    } else if (identity === "codex") {
        p.push(`<path d="M10.4 16.8L9.6 13.2L11.8 10L15.8 8.2L19.6 8.8L23.2 10.6L24.4 14L23.4 17.4L21.8 19.8H12.2Z" fill="${inks.hair}" stroke="${inks.outline}" stroke-width="0.7" stroke-linejoin="round"/>`)
        p.push(`<rect x="15.4" y="20.4" width="3.2" height="2.6" rx="1" fill="${inks.skinShade}"/>`)
        p.push(`<path d="M12.3 15.2C12.3 12.4 14.3 11.4 17 11.4C19.7 11.4 21.7 12.4 21.7 15.2C21.7 18.6 19.5 21.2 17 21.2C14.5 21.2 12.3 18.6 12.3 15.2Z" fill="${inks.skin}" stroke="${inks.outline}" stroke-width="0.6"/>`)
        p.push(`<path d="M11.6 14.4L13.4 10.2L18 9.2L22.2 11.2L22.6 14.6L20.4 12.8L17.4 14L14.5 12.6Z" fill="${inks.hair}"/>`)
        p.push(`<path d="M21.4 12.4L23.6 14.8" stroke="${inks.cyan}" stroke-width="1.1" stroke-linecap="round"/>`)
        if (sleeping) {
            p.push(`<path d="M13.6 16.6H15.6M18.4 16.6H20.4" stroke="${inks.outline}" stroke-width="1" stroke-linecap="round"/>`)
        } else {
            p.push(`<circle cx="14.6" cy="16.5" r="1.05" fill="${inks.shadow}"/>`)
            p.push(`<polygon points="17.4,15.1 21.6,15.1 21.9,17.7 17.6,17.7" fill="${inks.cyan}" fill-opacity="0.34" stroke="${inks.cyan}" stroke-width="0.85"/>`)
            p.push(`<circle cx="19.5" cy="16.4" r="0.85" fill="${inks.cyan}"/>`)
        }
    } else {
        p.push(`<path d="M10.4 17.2C10 11.5 12.8 8.6 17 8.6C21.2 8.6 24 11.5 23.6 17.2L22 20H12Z" fill="${inks.hair}" stroke="${inks.outline}" stroke-width="0.7"/>`)
        p.push(`<rect x="15.4" y="20.4" width="3.2" height="2.6" rx="1" fill="${inks.skinShade}"/>`)
        p.push(`<path d="M12.3 15.4C12.3 12.6 14.3 11.6 17 11.6C19.7 11.6 21.7 12.6 21.7 15.4C21.7 18.8 19.5 21.2 17 21.2C14.5 21.2 12.3 18.8 12.3 15.4Z" fill="${inks.skin}" stroke="${inks.outline}" stroke-width="0.55"/>`)
        p.push(`<line x1="11.5" y1="12.2" x2="22.5" y2="12.2" stroke="${inks.shadow}" stroke-width="1.6" stroke-linecap="round"/>`)
        p.push(`<circle cx="14.5" cy="12.2" r="2.2" fill="${inks.shadow}" stroke="${inks.trim}" stroke-width="0.85"/>`)
        p.push(`<circle cx="19.5" cy="12.2" r="2.2" fill="${inks.shadow}" stroke="${inks.trim}" stroke-width="0.85"/>`)
        p.push(`<circle cx="14.5" cy="12.2" r="1.2" fill="${inks.yellow}" fill-opacity="${sleeping ? 0.3 : 0.85}"/>`)
        p.push(`<circle cx="19.5" cy="12.2" r="1.2" fill="${inks.yellow}" fill-opacity="${sleeping ? 0.3 : 0.85}"/>`)
        if (sleeping) {
            p.push(`<path d="M13.7 16.8H15.5M18.5 16.8H20.3" stroke="${inks.shadow}" stroke-width="0.95" stroke-linecap="round"/>`)
        } else {
            p.push(`<circle cx="14.7" cy="16.6" r="1.05" fill="${inks.shadow}"/><circle cx="19.3" cy="16.6" r="1.05" fill="${inks.shadow}"/>`)
            p.push(`<circle cx="15" cy="16.3" r="0.35" fill="${inks.fg}"/><circle cx="19.6" cy="16.3" r="0.35" fill="${inks.fg}"/>`)
        }
    }
    const pins = [
        `<circle cx="12.4" cy="12.6" r="0.9" fill="${inks.trim}"/>`,
        `<circle cx="21.6" cy="12.6" r="0.9" fill="${inks.trim}"/>`,
        `<line x1="11.6" y1="13" x2="13.4" y2="11.8" stroke="${inks.trim}" stroke-width="1.1" stroke-linecap="round"/>`,
        `<line x1="20.6" y1="11.8" x2="22.4" y2="13" stroke="${inks.trim}" stroke-width="1.1" stroke-linecap="round"/>`,
        `<polygon points="17,7.2 18.1,8.5 17,9.7 15.9,8.5" fill="${inks.trim}"/>`,
        `<circle cx="13.2" cy="11.6" r="0.7" fill="${inks.trim}"/><circle cx="20.8" cy="11.6" r="0.7" fill="${inks.trim}"/>`
    ]
    if (identity !== "opencode") p.push(pins[variant % 6])
    return p.join("")
}

function buildBody(identity, inks, pose) {
    const p = []
    const walking = pose === "stepA" || pose === "stepB"
    const resting = pose === "rest" || pose === "sleep" || pose === "chat"
    const standing = pose === "stand" || pose === "coffee" || pose.startsWith("wait")
    const hover = identity === "agy"
    if (hover && !resting) {
        p.push(`<ellipse cx="17" cy="46.4" rx="8.6" ry="2.2" fill="${inks.accent}" fill-opacity="0.28"/>`)
        p.push(`<ellipse cx="17" cy="45.2" rx="6.2" ry="1.4" fill="none" stroke="${inks.accent}" stroke-width="1.1" stroke-opacity="0.88"/>`)
    } else {
        p.push(`<ellipse cx="17" cy="46.4" rx="8.2" ry="2.2" fill="${inks.shadow}" fill-opacity="0.4"/>`)
    }
    const lift = hover && !resting ? -2.2 : 0
    p.push(`<g transform="translate(0 ${lift})">`)
    if (walking) {
        const a = pose === "stepA"
        p.push(`<path d="M14.2 37.5L${a ? 12.4 : 15} 45.2H${a ? 15.2 : 17.4}L16.4 37.5Z" fill="${inks.boots}" stroke="${inks.outline}" stroke-width="0.6"/>`)
        p.push(`<path d="M19.8 37.5L${a ? 19 : 21.6} 45.2H${a ? 16.6 : 18.8}L17.6 37.5Z" fill="${inks.boots}" stroke="${inks.outline}" stroke-width="0.6"/>`)
    } else if (standing) {
        p.push(`<path d="M13.6 37.2H16.4L15.9 45.2H13.4Z" fill="${inks.boots}" stroke="${inks.outline}" stroke-width="0.6"/>`)
        p.push(`<path d="M17.6 37.2H20.4L20.6 45.2H18.1Z" fill="${inks.boots}" stroke="${inks.outline}" stroke-width="0.6"/>`)
    } else {
        p.push(`<rect x="12.4" y="38.2" width="3.8" height="6.2" rx="1.6" fill="${inks.boots}" stroke="${inks.outline}" stroke-width="0.6"/>`)
        p.push(`<rect x="17.8" y="38.2" width="3.8" height="6.2" rx="1.6" fill="${inks.boots}" stroke="${inks.outline}" stroke-width="0.6"/>`)
    }

    const y0 = resting ? 23.4 : 22.4
    p.push(`<path d="M12.6 ${y0 + 1}L17 ${y0}L21.4 ${y0 + 1}L20.6 38.6H13.4Z" fill="${inks.under}"/>`)

    if (identity === "claude") {
        p.push(`<path d="M10.4 ${y0 + 2.2}C11.2 ${y0} 13.8 ${y0 - 0.6} 17 ${y0 - 0.6}C20.2 ${y0 - 0.6} 22.8 ${y0} 23.6 ${y0 + 2.2}L25 39.2L20.4 40.6L17 37.4L13.6 40.2L9 38.4Z" fill="url(#jgrad)" stroke="${inks.outline}" stroke-width="0.7" stroke-linejoin="round"/>`)
        p.push(`<path d="M11.6 ${y0 + 4.4}Q17 ${y0 + 7.2} 22.8 ${y0 + 3.6}" fill="none" stroke="${inks.trim}" stroke-width="1" stroke-opacity="0.85"/>`)
        p.push(`<path d="M17 ${y0 + 3.2}V${y0 + 6.4}M15.4 ${y0 + 4.8}H18.6" stroke="${inks.trim}" stroke-width="1.1" stroke-linecap="round"/>`)
    } else if (identity === "agy") {
        p.push(`<path d="M10.5 ${y0 + 2.2}L13.6 ${y0 - 0.5}L15.4 ${y0 + 5.2}L14.2 40.5L9.4 39.2Z" fill="url(#jgrad)" stroke="${inks.outline}" stroke-width="0.65" stroke-linejoin="round"/>`)
        p.push(`<path d="M23.5 ${y0 + 2.2}L20.4 ${y0 - 0.5}L18.6 ${y0 + 5.2}L19.8 40.5L24.6 39.2Z" fill="url(#jgrad)" stroke="${inks.outline}" stroke-width="0.65" stroke-linejoin="round"/>`)
        p.push(`<path d="M13.8 ${y0 + 0.4}L15.4 ${y0 + 5.2}M20.2 ${y0 + 0.4}L18.6 ${y0 + 5.2}" stroke="${inks.trim}" stroke-width="1.1" stroke-linecap="round"/>`)
        p.push(`<line x1="17" y1="${y0 + 3.5}" x2="17" y2="${y0 + 13.5}" stroke="${inks.accent}" stroke-width="1.3" stroke-linecap="round"/>`)
    } else {
        p.push(`<path d="M10.4 ${y0 + 2}C11.2 ${y0} 13.6 ${y0 - 0.5} 17 ${y0 - 0.5}C20.4 ${y0 - 0.5} 22.8 ${y0} 23.6 ${y0 + 2}L22.6 35.8H11.4Z" fill="url(#jgrad)" stroke="${inks.outline}" stroke-width="0.7" stroke-linejoin="round"/>`)
        p.push(`<path d="M12.6 ${y0 + 0.8}L17 ${y0 + 4.8}L21.4 ${y0 + 0.8}" fill="none" stroke="${inks.trim}" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>`)
        if (identity === "opencode") {
            p.push(`<circle cx="17" cy="${y0 + 7.6}" r="2.2" fill="${inks.shadow}" stroke="${inks.trim}" stroke-width="0.9"/>`)
            p.push(`<circle cx="17" cy="${y0 + 7.6}" r="1.1" fill="${inks.yellow}"/>`)
        } else {
            p.push(`<path d="M13.8 ${y0 + 8.2}H20.2M14.8 ${y0 + 10.6}H19.2" stroke="${inks.cyan}" stroke-width="1" stroke-linecap="round"/>`)
        }
    }

    if (pose === "typeA" || pose === "typeB") {
        const alt = pose === "typeB"
        p.push(`<path d="M10.6 28L9.2 33.2L14 ${alt ? 32.4 : 33.8}" fill="none" stroke="${inks.jacketLight}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`)
        p.push(`<path d="M23.4 28L24.8 33.2L20 ${alt ? 33.8 : 32.4}" fill="none" stroke="${inks.jacketLight}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`)
        p.push(`<rect x="10.2" y="30.6" width="13.6" height="3.2" rx="1.2" fill="${inks.cyan}" fill-opacity="0.22" stroke="${inks.cyan}" stroke-width="0.75"/>`)
        p.push(`<line x1="${alt ? 12 : 14}" y1="32.2" x2="${alt ? 16 : 18.5}" y2="32.2" stroke="${inks.fg}" stroke-width="1.1" stroke-linecap="round"/>`)
        p.push(`<line x1="${alt ? 18.5 : 12}" y1="32.2" x2="${alt ? 21.8 : 13.4}" y2="32.2" stroke="${inks.cyan}" stroke-width="1.1" stroke-linecap="round"/>`)
    } else if (pose === "read") {
        p.push(`<rect x="10.6" y="28.2" width="12.8" height="7.6" rx="1.4" fill="${inks.shadow}" fill-opacity="0.88" stroke="${inks.cyan}" stroke-width="0.9"/>`)
        p.push(`<path d="M12.6 30.8H21.4M12.6 33H19" stroke="${inks.fg}" stroke-width="0.95" stroke-linecap="round"/>`)
    } else if (pose === "run") {
        p.push(`<rect x="10.4" y="28.4" width="13.2" height="7" rx="1.4" fill="${inks.shadow}" fill-opacity="0.9" stroke="${inks.green}" stroke-width="0.95"/>`)
        p.push(`<path d="M12.4 30.8L14.6 32L12.4 33.2M16 32.8H21" fill="none" stroke="${inks.green}" stroke-width="1.05" stroke-linecap="round"/>`)
    } else if (pose === "coffee") {
        p.push(`<rect x="21.5" y="30" width="4.8" height="5.2" rx="1.2" fill="${inks.shadow}" stroke="${inks.cyan}" stroke-width="0.9"/>`)
        p.push(`<path d="M23 28.6C23 27 24.8 27 24.8 25.4" fill="none" stroke="${inks.fg}" stroke-width="0.9" stroke-linecap="round" stroke-opacity="0.8"/>`)
    } else if (pose === "waitA" || pose === "waitB") {
        const up = pose === "waitA"
        p.push(`<path d="M23 27.6L27.6 ${up ? 20.4 : 23.6}" stroke="${inks.jacketLight}" stroke-width="2.2" stroke-linecap="round"/>`)
        p.push(`<circle cx="28" cy="${up ? 19.6 : 23}" r="1.8" fill="${inks.yellow}"/>`)
    }
    p.push(`</g>`)
    return p.join("")
}

function buildOverlay(inks, pose) {
    if (pose === "thinkA" || pose === "thinkB") {
        const alt = pose === "thinkB"
        return `<circle cx="${alt ? 24.5 : 23.5}" cy="5.2" r="${alt ? 1.5 : 1.1}" fill="${inks.accent}" fill-opacity="0.9"/>`
            + `<circle cx="${alt ? 28.2 : 27.4}" cy="3.6" r="${alt ? 1 : 1.5}" fill="${inks.cyan}" fill-opacity="0.9"/>`
            + `<circle cx="21" cy="7.2" r="0.8" fill="${inks.fg}" fill-opacity="0.7"/>`
    }
    if (pose === "chat") {
        return `<path d="M23.5 6.8A3.2 3.2 0 0 1 26.8 3.6M24.8 8.2A5.2 5.2 0 0 1 29.8 3.2" fill="none" stroke="${inks.cyan}" stroke-width="1.1" stroke-linecap="round"/>`
    }
    if (pose === "sleep") {
        return `<path d="M22.5 3H26.8L22.5 7.2H27" fill="none" stroke="${inks.fg}" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.78"/>`
            + `<path d="M27.8 1.2H30.4L27.8 3.8H30.6" fill="none" stroke="${inks.cyan}" stroke-width="0.9" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.65"/>`
    }
    return ""
}

function strip(palette, paletteKey, identity, variant) {
    clearCachesForPalette(paletteKey)
    const id = identities.includes(identity) ? identity : "claude"
    const v = Number.isInteger(variant) && variant >= 0 && variant < 6 ? variant : 0
    const key = id + ":" + v
    if (cachedStrips.has(key)) return cachedStrips.get(key)
    const inks = characterInks(palette, id, v)
    const headNormal = buildHead(id, inks, v, false)
    const headSleep = buildHead(id, inks, v, true)
    const defs = `<defs>`
        + `<linearGradient id="jgrad" x1="0" y1="0" x2="0" y2="1">`
        + `<stop offset="0%" stop-color="${inks.jacketLight}"/><stop offset="100%" stop-color="${inks.jacketDark}"/>`
        + `</linearGradient>`
        + `<g id="h0">${headNormal}</g><g id="h1">${headSleep}</g></defs>`
    const drawings = []
    frames.forEach((pose, index) => {
        const x = index * 34
        const bob = (pose === "stepB" || pose === "thinkB" || pose === "waitA") ? -0.9 : (pose === "rest" || pose === "sleep") ? 1.1 : 0
        const hoverShift = id === "agy" && !["rest", "sleep", "chat"].includes(pose) ? -2.2 : 0
        const headId = pose === "sleep" ? "#h1" : "#h0"
        drawings.push(
            `<g transform="translate(${x} 0)">`
            + buildBody(id, inks, pose)
            + `<use xlink:href="${headId}" y="${(bob + hoverShift).toFixed(1)}"/>`
            + buildOverlay(inks, pose)
            + `</g>`
        )
    })
    const url = svgUrl(stripWidth, stripHeight, defs + drawings.join(""), `0 0 ${34 * frames.length} 50`)
    cachedStrips.set(key, url)
    return url
}

function buildViewport(palette, win, sky, shutters) {
    const x = win.x - Math.floor(win.w / 2)
    const y = 2
    const w = win.w
    const h = win.h
    const phase = sky?.phase || (daylight(palette) ? "day" : "night")
    const weather = sky?.weather || "clear"
    const topColor = phase === "night" ? mix(palette.darkBackground, palette.blue, 0.28)
        : phase === "dawn" ? mix(palette.darkBackground, palette.magenta, 0.4)
        : phase === "dusk" ? mix(palette.darkBackground, palette.claudeBrand, 0.44)
        : mix(palette.background, palette.blue, 0.48)
    const midColor = phase === "night" ? mix(palette.darkBackground, palette.magenta, 0.16)
        : phase === "dawn" ? mix(palette.claudeBrand, palette.yellow, 0.42)
        : phase === "dusk" ? mix(palette.red, palette.magenta, 0.42)
        : mix(palette.background, palette.cyan, 0.34)
    const botColor = phase === "night" ? mix(palette.darkBackground, palette.cyan, 0.2)
        : phase === "dawn" ? palette.yellow
        : phase === "dusk" ? mix(palette.yellow, palette.claudeBrand, 0.5)
        : mix(palette.lightBackground, palette.cyan, 0.38)
    const frameFill = mix(palette.darkBackground, palette.selection, 0.32)
    const rim = mix(palette.selection, palette.foreground, 0.34)
    const parts = []
    parts.push(`<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">`
        + `<stop offset="0%" stop-color="${topColor}"/>`
        + `<stop offset="60%" stop-color="${midColor}"/>`
        + `<stop offset="100%" stop-color="${botColor}"/>`
        + `</linearGradient>`
        + `<clipPath id="vclip"><polygon points="${x + 2.5},${y + 1} ${x + w - 2.5},${y + 1} ${x + w - 1},${y + h - 1} ${x + 1},${y + h - 1}"/></clipPath></defs>`)
    parts.push(`<polygon points="${x + 1.5},${y} ${x + w - 1.5},${y} ${x + w},${y + h} ${x},${y + h}" fill="${frameFill}" stroke="${rim}" stroke-width="0.75"/>`)
    parts.push(`<g clip-path="url(#vclip)">`)
    parts.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="url(#sky)"/>`)

    if (phase === "night") {
        parts.push(`<ellipse cx="${x + w * 0.65}" cy="${y + h * 0.34}" rx="${w * 0.28}" ry="3.6" fill="${palette.magenta}" fill-opacity="0.22"/>`)
        const px = x + w * 0.2, py = y + 6.4
        parts.push(`<circle cx="${px.toFixed(1)}" cy="${py}" r="3.2" fill="${palette.foreground}" fill-opacity="0.88"/>`)
        parts.push(`<circle cx="${(px + 1.4).toFixed(1)}" cy="${py - 0.6}" r="2.8" fill="${topColor}"/>`)
        parts.push(`<ellipse cx="${px.toFixed(1)}" cy="${py + 0.4}" rx="5.6" ry="1.1" fill="none" stroke="${palette.cyan}" stroke-width="0.6" stroke-opacity="0.72" transform="rotate(-14 ${px.toFixed(1)} ${py + 0.4})"/>`)
        const stars = [[0.36, 0.24, 0.7], [0.48, 0.44, 0.55], [0.58, 0.22, 0.8], [0.72, 0.3, 0.65],
            [0.84, 0.48, 0.75], [0.42, 0.64, 0.5], [0.64, 0.54, 0.6], [0.91, 0.24, 0.65], [0.1, 0.52, 0.55]]
        for (const [sx, sy, sr] of stars)
            parts.push(`<circle cx="${(x + w * sx).toFixed(1)}" cy="${(y + h * sy).toFixed(1)}" r="${sr}" fill="${palette.foreground}" fill-opacity="0.88"/>`)
    } else if (phase === "dawn" || phase === "dusk") {
        const sunX = phase === "dawn" ? x + w * 0.25 : x + w * 0.75
        parts.push(`<circle cx="${sunX.toFixed(1)}" cy="${y + h - 4}" r="6.5" fill="${palette.yellow}" fill-opacity="0.34"/>`)
        parts.push(`<circle cx="${sunX.toFixed(1)}" cy="${y + h - 4}" r="3.4" fill="${palette.yellow}" fill-opacity="0.92"/>`)
    } else {
        parts.push(`<circle cx="${x + w * 0.19}" cy="${y + 5.8}" r="5.5" fill="${palette.yellow}" fill-opacity="0.25"/>`)
        parts.push(`<circle cx="${x + w * 0.19}" cy="${y + 5.8}" r="2.8" fill="${palette.yellow}" fill-opacity="0.95"/>`)
    }

    const spireFill = mix(palette.darkBackground, palette.blue, 0.22)
    parts.push(`<path d="M${x} ${y + h}V${y + h - 3.6}H${x + w * 0.08}V${y + h - 6.8}L${x + w * 0.11} ${y + h - 8.2}L${x + w * 0.14} ${y + h - 6.8}V${y + h - 4}H${x + w * 0.24}V${y + h - 6}H${x + w * 0.31}V${y + h - 3.6}H${x + w * 0.44}V${y + h - 7.4}L${x + w * 0.47} ${y + h - 8.6}L${x + w * 0.5} ${y + h - 7.4}V${y + h - 4.2}H${x + w * 0.68}V${y + h - 6.4}H${x + w * 0.76}V${y + h - 3.8}H${x + w * 0.86}V${y + h - 5.6}H${x + w}V${y + h}Z" fill="${spireFill}" fill-opacity="0.88"/>`)
    if (phase === "night" || phase === "dusk") {
        parts.push(`<circle cx="${(x + w * 0.11).toFixed(1)}" cy="${y + h - 8.2}" r="0.65" fill="${palette.cyan}"/>`)
        parts.push(`<circle cx="${(x + w * 0.47).toFixed(1)}" cy="${y + h - 8.6}" r="0.65" fill="${palette.accent}"/>`)
        parts.push(`<rect x="${(x + w * 0.26).toFixed(1)}" y="${y + h - 4.8}" width="1.2" height="0.7" fill="${palette.yellow}" fill-opacity="0.85"/>`)
        parts.push(`<rect x="${(x + w * 0.7).toFixed(1)}" y="${y + h - 5.2}" width="1.2" height="0.7" fill="${palette.cyan}" fill-opacity="0.85"/>`)
    }

    if (weather === "cloudy" || weather === "storm" || weather === "rain" || weather === "snow") {
        const cloudBase = weather === "storm" ? mix(palette.darkBackground, palette.muted, 0.36)
            : mix(palette.foreground, topColor, 0.32)
        const cloudTop = weather === "storm" ? palette.muted : palette.foreground
        const c1x = x + w * 0.32, c2x = x + w * 0.7
        parts.push(`<path d="M${c1x - 9} ${y + 7.4}C${c1x - 9} ${y + 5.2} ${c1x - 6} ${y + 4.4} ${c1x - 4} ${y + 5}C${c1x - 2.6} ${y + 3.2} ${c1x + 2.2} ${y + 3.2} ${c1x + 3.6} ${y + 5.2}C${c1x + 6} ${y + 5} ${c1x + 8} ${y + 6} ${c1x + 8} ${y + 7.4}Z" fill="${cloudBase}" fill-opacity="0.55" stroke="${cloudTop}" stroke-width="0.4" stroke-opacity="0.45"/>`)
        parts.push(`<path d="M${c2x - 10} ${y + 8.6}C${c2x - 10} ${y + 6.4} ${c2x - 6.8} ${y + 5.6} ${c2x - 4.4} ${y + 6.2}C${c2x - 2.4} ${y + 4.2} ${c2x + 3} ${y + 4.2} ${c2x + 4.8} ${y + 6.4}C${c2x + 7.4} ${y + 6} ${c2x + 9.4} ${y + 7.2} ${c2x + 9.4} ${y + 8.6}Z" fill="${cloudBase}" fill-opacity="0.58" stroke="${cloudTop}" stroke-width="0.4" stroke-opacity="0.45"/>`)
    }
    if (weather === "fog") {
        parts.push(`<rect x="${x}" y="${y + h * 0.42}" width="${w}" height="${h * 0.58}" fill="${palette.foreground}" fill-opacity="0.24"/>`)
        parts.push(`<line x1="${x + 4}" y1="${y + h * 0.62}" x2="${x + w - 4}" y2="${y + h * 0.62}" stroke="${palette.foreground}" stroke-opacity="0.35" stroke-width="1"/>`)
    }
    if (weather === "rain" || weather === "storm") {
        const drops = []
        for (let rx = x + 6; rx < x + w - 3; rx += 5.5)
            drops.push(`M${rx} ${y + 5.5}L${rx - 2.4} ${y + h - 2}`)
        parts.push(`<path d="${drops.join("")}" stroke="${palette.cyan}" stroke-width="0.65" stroke-opacity="0.68"/>`)
    }
    if (weather === "snow") {
        for (let sx = x + 5; sx < x + w - 4; sx += 5) {
            const sy = y + 4.5 + ((sx * 7) % (h - 7))
            parts.push(`<circle cx="${sx}" cy="${sy}" r="0.75" fill="${palette.foreground}" fill-opacity="0.88"/>`)
        }
    }
    if (weather === "storm") {
        const lx = x + w * 0.54
        parts.push(`<polyline points="${lx},${y + 5.5} ${lx - 2.2},${y + 9.5} ${lx + 0.6},${y + 9.8} ${lx - 1.6},${y + 14.2}" fill="none" stroke="${palette.yellow}" stroke-width="0.95"/>`)
    }

    parts.push(`<line x1="${x + w * 0.34}" y1="${y}" x2="${x + w * 0.34}" y2="${y + h}" stroke="${frameFill}" stroke-width="1.15"/>`)
    parts.push(`<line x1="${x + w * 0.66}" y1="${y}" x2="${x + w * 0.66}" y2="${y + h}" stroke="${frameFill}" stroke-width="1.15"/>`)
    parts.push(`<polygon points="${x + 3},${y + 1} ${x + 12},${y + 1} ${x + 6},${y + h - 1} ${x + 2},${y + h - 1}" fill="${palette.foreground}" fill-opacity="0.09"/>`)

    if (shutters) {
        parts.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${palette.darkBackground}" fill-opacity="0.68"/>`)
        for (let sy = y + 3; sy < y + h; sy += 3)
            parts.push(`<line x1="${x}" y1="${sy}" x2="${x + w}" y2="${sy}" stroke="${rim}" stroke-width="0.6" stroke-opacity="0.78"/>`)
    }
    parts.push(`</g>`)
    return parts.join("")
}

function room(palette, plan, artKey, stationAt, sky, meta) {
    if (artKey === cachedRoomKey) return cachedRoomUrl
    const {width: w, height: h, spine, halfCorridor} = plan
    const day = daylight(palette)
    const isNight = sky ? sky.isNight : !day
    const shutters = !!(meta && meta.shutters)
    const nightLamp = meta && typeof meta.nightLamp === "boolean" ? meta.nightLamp : isNight
    const projects = Math.max(1, Math.min(6, (meta && Number.isInteger(meta.projects)) ? meta.projects : 3))

    const deckBase = mix(palette.background, palette.darkBackground, day ? 0.06 : 0.25)
    const deckSeam = mix(deckBase, palette.foreground, day ? 0.1 : 0.07)
    const bulkhead = mix(palette.lightBackground, palette.selection, day ? 0.22 : 0.32)
    const bulkheadDark = mix(palette.darkBackground, palette.selection, 0.32)
    const rotunda = mix(palette.background, palette.blue, day ? 0.09 : 0.15)
    const loungeDeck = mix(palette.background, palette.magenta, day ? 0.06 : 0.1)
    const alloy = mix(palette.selection, palette.darkBackground, day ? 0.12 : 0.38)
    const alloyLight = mix(palette.selection, palette.foreground, 0.2)
    const alloyEdge = mix(palette.darkBackground, palette.selection, 0.26)
    const conduit = mix(palette.cyan, palette.accent, 0.45)

    const art = []
    art.push(`<defs>`
        + `<linearGradient id="bulk" x1="0" y1="0" x2="0" y2="1">`
        + `<stop offset="0%" stop-color="${bulkhead}"/><stop offset="100%" stop-color="${bulkheadDark}"/>`
        + `</linearGradient>`
        + `<radialGradient id="coreAura" cx="50%" cy="50%" r="50%">`
        + `<stop offset="0%" stop-color="${palette.accent}" stop-opacity="0.38"/>`
        + `<stop offset="55%" stop-color="${palette.cyan}" stop-opacity="0.14"/>`
        + `<stop offset="100%" stop-color="${palette.cyan}" stop-opacity="0"/>`
        + `</radialGradient>`
        + `<radialGradient id="lampGlow" cx="50%" cy="50%" r="50%">`
        + `<stop offset="0%" stop-color="${palette.yellow}" stop-opacity="0.34"/>`
        + `<stop offset="100%" stop-color="${palette.yellow}" stop-opacity="0"/>`
        + `</radialGradient>`
        + `</defs>`)

    art.push(`<rect x="0" y="0" width="${w}" height="${h}" fill="${deckBase}"/>`)
    art.push(`<rect x="${spine + halfCorridor}" y="22" width="${w - spine - halfCorridor}" height="${h - 22}" fill="${loungeDeck}"/>`)
    art.push(`<rect x="${spine - halfCorridor}" y="21" width="${halfCorridor * 2}" height="${h - 21}" fill="${rotunda}"/>`)

    const gridPaths = []
    for (let y = 34; y < h; y += 15) gridPaths.push(`M0 ${y}H${w}`)
    for (let x = 15; x < spine - halfCorridor; x += 28) gridPaths.push(`M${x} 22V${h}`)
    for (let x = spine + halfCorridor + 14; x < w; x += 26) gridPaths.push(`M${x} 22V${h}`)
    art.push(`<path d="${gridPaths.join("")}" stroke="${deckSeam}" stroke-width="0.45" stroke-opacity="0.68"/>`)

    const railL = spine - halfCorridor
    const railR = spine + halfCorridor
    art.push(`<line x1="${railL}" y1="22" x2="${railL}" y2="${h}" stroke="${alloyLight}" stroke-width="0.9"/>`)
    art.push(`<line x1="${railR}" y1="22" x2="${railR}" y2="${h}" stroke="${alloyLight}" stroke-width="0.9"/>`)
    art.push(`<line x1="${railL + 1.5}" y1="23" x2="${railL + 1.5}" y2="${h - 5}" stroke="${conduit}" stroke-width="0.55" stroke-opacity="0.46" stroke-dasharray="3 2"/>`)
    art.push(`<line x1="${railR - 1.5}" y1="23" x2="${railR - 1.5}" y2="${h - 5}" stroke="${conduit}" stroke-width="0.55" stroke-opacity="0.46" stroke-dasharray="3 2"/>`)

    art.push(`<rect x="0" y="0" width="${w}" height="22" fill="url(#bulk)"/>`)
    art.push(`<line x1="0" y1="22" x2="${w}" y2="22" stroke="${alloyLight}" stroke-width="1"/>`)
    art.push(`<line x1="0" y1="23.2" x2="${w}" y2="23.2" stroke="${palette.darkBackground}" stroke-width="0.9" stroke-opacity="0.55"/>`)

    const winProp = plan.props.find(p => p.id === "window") ?? plan.props[2]
    art.push(buildViewport(palette, winProp, sky, shutters))

    const rack = plan.rack
    art.push(`<rect x="${rack.x - 10}" y="${rack.y - 8.5}" width="20" height="17" rx="1.8" fill="${palette.darkBackground}" stroke="${alloyLight}" stroke-width="0.75"/>`)
    for (let row = 0; row < 4; row++) {
        const ry = rack.y - 6.6 + row * 3.6
        art.push(`<rect x="${rack.x - 8.4}" y="${ry}" width="16.8" height="2.4" rx="0.5" fill="${alloy}"/>`)
        art.push(`<rect x="${rack.x - 7}" y="${ry + 0.7}" width="6.4" height="0.95" rx="0.3" fill="${palette.muted}" fill-opacity="0.75"/>`)
        art.push(`<circle cx="${rack.x + 3.8}" cy="${ry + 1.2}" r="0.7" fill="${row % 2 === 0 ? palette.cyan : palette.green}"/>`)
        art.push(`<circle cx="${rack.x + 6.4}" cy="${ry + 1.2}" r="0.7" fill="${row === 1 ? palette.accent : palette.blue}"/>`)
    }
    art.push(`<path d="M${rack.x} ${rack.y + 8.5}V25.5L${spine - 5} 25.5L${spine - 5} ${plan.core.y - plan.core.r}" fill="none" stroke="${palette.cyan}" stroke-width="0.6" stroke-opacity="0.36"/>`)

    const board = plan.props.find(p => p.id === "board")
    if (board) {
        const bx = board.x - Math.floor(board.w / 2)
        const by = board.y - Math.floor(board.h / 2)
        art.push(`<rect x="${bx}" y="${by}" width="${board.w}" height="${board.h}" rx="1.8" fill="${palette.darkBackground}" stroke="${palette.accent}" stroke-width="0.7" stroke-opacity="0.8"/>`)
        art.push(`<rect x="${bx + 1.2}" y="${by + 1.2}" width="${board.w - 2.4}" height="${board.h - 2.4}" rx="0.9" fill="${mix(palette.darkBackground, palette.cyan, 0.16)}"/>`)
        art.push(`<line x1="${bx + 2.4}" y1="${by + 3.2}" x2="${bx + board.w - 2.4}" y2="${by + 3.2}" stroke="${palette.cyan}" stroke-width="0.55" stroke-opacity="0.6"/>`)
        const barColors = [palette.cyan, palette.claudeBrand, palette.accent, palette.green, palette.magenta, palette.yellow]
        for (let i = 0; i < projects; i++) {
            const col = i % 3
            const row = Math.floor(i / 3)
            const px = bx + 2.5 + col * 7.4
            const py = by + 4.4 + row * 5.2
            const c = barColors[i % barColors.length]
            art.push(`<rect x="${px}" y="${py}" width="6.2" height="4" rx="0.7" fill="${c}" fill-opacity="0.28" stroke="${c}" stroke-width="0.45"/>`)
            art.push(`<line x1="${px + 1}" y1="${py + 1.5}" x2="${px + 4.8}" y2="${py + 1.5}" stroke="${c}" stroke-width="0.8" stroke-linecap="round"/>`)
            art.push(`<line x1="${px + 1}" y1="${py + 2.9}" x2="${px + 3.4}" y2="${py + 2.9}" stroke="${palette.foreground}" stroke-width="0.55" stroke-opacity="0.7" stroke-linecap="round"/>`)
        }
    }

    const core = plan.core
    art.push(`<circle cx="${core.x}" cy="${core.y}" r="${core.r + 8}" fill="url(#coreAura)"/>`)
    art.push(`<circle cx="${core.x}" cy="${core.y}" r="${core.r + 0.8}" fill="${palette.darkBackground}" stroke="${alloyLight}" stroke-width="0.9"/>`)
    art.push(`<circle cx="${core.x}" cy="${core.y}" r="${core.r - 1.1}" fill="none" stroke="${palette.accent}" stroke-width="0.8" stroke-dasharray="2.5 1.8" stroke-opacity="0.88"/>`)
    art.push(`<circle cx="${core.x}" cy="${core.y}" r="${core.r - 3.6}" fill="${mix(palette.darkBackground, palette.cyan, 0.28)}" stroke="${palette.cyan}" stroke-width="0.65" stroke-opacity="0.85"/>`)
    art.push(`<circle cx="${core.x}" cy="${core.y}" r="2" fill="${palette.cyan}" fill-opacity="0.92"/>`)

    if (plan.mascotHome) {
        const mx = plan.mascotHome.x, my = plan.mascotHome.y - 3
        art.push(`<ellipse cx="${mx}" cy="${my}" rx="8.2" ry="4.4" fill="${mix(palette.darkBackground, palette.accent, 0.24)}" stroke="${palette.accent}" stroke-width="0.65" stroke-opacity="0.65"/>`)
        art.push(`<ellipse cx="${mx}" cy="${my}" rx="5.8" ry="2.8" fill="none" stroke="${palette.cyan}" stroke-width="0.45" stroke-opacity="0.45" stroke-dasharray="2 1.5"/>`)
    }

    const coffee = plan.props.find(p => p.id === "coffee")
    if (coffee) {
        const cx = coffee.x, cy = coffee.y
        art.push(`<rect x="${cx - 6.5}" y="${cy - 4.8}" width="13" height="9.6" rx="1.6" fill="${alloy}" stroke="${alloyLight}" stroke-width="0.65"/>`)
        art.push(`<rect x="${cx - 4.8}" y="${cy - 3.4}" width="9.6" height="5.4" rx="0.9" fill="${palette.darkBackground}"/>`)
        art.push(`<rect x="${cx - 3.6}" y="${cy - 2.4}" width="7.2" height="1.4" rx="0.4" fill="${palette.cyan}" fill-opacity="0.7"/>`)
        art.push(`<rect x="${cx - 1.4}" y="${cy - 0.4}" width="2.8" height="2" rx="0.5" fill="${palette.claudeBrand}"/>`)
        art.push(`<circle cx="${cx + 4.4}" cy="${cy + 3}" r="0.8" fill="${palette.green}"/>`)
    }
    const plant = plan.props.find(p => p.id === "plant")
    if (plant) {
        const px = plant.x, py = plant.y
        art.push(`<rect x="${px - 4.8}" y="${py + 1.6}" width="9.6" height="4.4" rx="1.2" fill="${alloy}" stroke="${alloyLight}" stroke-width="0.65"/>`)
        art.push(`<path d="M${px - 4.5} ${py + 1.8}A4.5 5.6 0 0 1 ${px + 4.5} ${py + 1.8}Z" fill="${mix(palette.darkBackground, palette.green, 0.26)}" stroke="${palette.cyan}" stroke-width="0.65" stroke-opacity="0.72"/>`)
        art.push(`<path d="M${px} ${py + 1.5}V${py - 2.4}M${px} ${py - 0.2}L${px - 2.8} ${py - 1.8}M${px} ${py - 0.8}L${px + 2.8} ${py - 2.5}" stroke="${palette.green}" stroke-width="1.15" stroke-linecap="round"/>`)
        art.push(`<circle cx="${px - 2.6}" cy="${py - 1.9}" r="1.5" fill="${palette.statusAvailable}" fill-opacity="0.9"/>`)
        art.push(`<circle cx="${px + 2.6}" cy="${py - 2.3}" r="1.6" fill="${palette.green}" fill-opacity="0.92"/>`)
        art.push(`<circle cx="${px}" cy="${py - 3.3}" r="1.4" fill="${palette.statusAvailable}"/>`)
    }
    const lamp = plan.props.find(p => p.id === "lamp")
    if (lamp) {
        const lx = lamp.x, ly = lamp.y
        if (nightLamp) art.push(`<circle cx="${lx}" cy="${ly}" r="14" fill="url(#lampGlow)"/>`)
        art.push(`<rect x="${lx - 3}" y="${ly + 2.4}" width="6" height="2" rx="0.7" fill="${alloy}"/>`)
        art.push(`<line x1="${lx}" y1="${ly - 2.6}" x2="${lx}" y2="${ly + 2.4}" stroke="${alloyLight}" stroke-width="1"/>`)
        art.push(`<polygon points="${lx - 3.8},${ly - 0.4} ${lx - 2.4},${ly - 4} ${lx + 2.4},${ly - 4} ${lx + 3.8},${ly - 0.4}" fill="${nightLamp ? palette.yellow : palette.muted}" fill-opacity="${nightLamp ? 0.94 : 0.48}" stroke="${alloyEdge}" stroke-width="0.5"/>`)
    }

    for (let slot = 0; slot < plan.capacity; slot++) {
        const spots = stationAt(plan, slot)
        const {desk, lounge, seat} = spots
        const x = desk.x
        const y = desk.y - 21
        art.push(`<rect x="${x - 12}" y="${y + 1.5}" width="24" height="19.5" rx="2.4" fill="${palette.darkBackground}" fill-opacity="0.18" stroke="${deckSeam}" stroke-width="0.45"/>`)
        art.push(`<path d="M${x - 11} ${y + 2}L${x - 8.8} ${y}H${x + 8.8}L${x + 11} ${y + 2}V${y + 9.5}L${x + 9.2} ${y + 11}H${x - 9.2}L${x - 11} ${y + 9.5}Z" fill="${alloy}" stroke="${alloyLight}" stroke-width="0.65"/>`)
        art.push(`<rect x="${x - 7.8}" y="${y + 7.2}" width="11.4" height="1.7" rx="0.5" fill="${palette.darkBackground}"/>`)
        art.push(`<line x1="${x - 6.8}" y1="${y + 8}" x2="${x + 2.8}" y2="${y + 8}" stroke="${palette.accent}" stroke-width="0.55" stroke-opacity="0.55"/>`)
        art.push(`<rect x="${x - 7.8}" y="${y - 1.6}" width="14" height="7.4" rx="1.2" fill="${palette.darkBackground}" stroke="${alloyLight}" stroke-width="0.65"/>`)
        art.push(`<rect x="${x - 6.6}" y="${y - 0.6}" width="11.6" height="5.4" rx="0.7" fill="${mix(palette.darkBackground, palette.blue, 0.18)}"/>`)
        art.push(`<circle cx="${x + 8}" cy="${y + 4.4}" r="0.9" fill="${palette.cyan}" fill-opacity="0.5"/>`)
        art.push(`<rect x="${x - 5.2}" y="${y + 13.2}" width="10.4" height="6.8" rx="2.4" fill="${alloyEdge}" stroke="${alloyLight}" stroke-width="0.55"/>`)
        art.push(`<rect x="${x - 3.8}" y="${y + 14.4}" width="7.6" height="4.4" rx="1.4" fill="${alloy}"/>`)

        const lx = lounge.x
        const ly = lounge.y
        if (seat === "table") {
            art.push(`<circle cx="${lx}" cy="${ly - 10}" r="7" fill="${alloy}" stroke="${alloyLight}" stroke-width="0.65"/>`)
            art.push(`<circle cx="${lx}" cy="${ly - 10}" r="4.5" fill="${palette.darkBackground}" stroke="${palette.cyan}" stroke-width="0.55" stroke-opacity="0.6"/>`)
            art.push(`<circle cx="${lx}" cy="${ly - 10}" r="1.5" fill="${palette.cyan}" fill-opacity="0.55"/>`)
        } else {
            art.push(`<rect x="${lx - 8.8}" y="${ly - 15}" width="17.6" height="12.5" rx="3.4" fill="${palette.darkBackground}" stroke="${alloyLight}" stroke-width="0.65"/>`)
            art.push(`<rect x="${lx - 7.3}" y="${ly - 13.6}" width="14.6" height="9.7" rx="2.4" fill="${mix(alloy, palette.blue, 0.25)}"/>`)
            art.push(`<rect x="${lx - 5.8}" y="${ly - 8.6}" width="11.6" height="4.2" rx="1.4" fill="${mix(alloyLight, palette.blue, 0.2)}"/>`)
            art.push(`<line x1="${lx - 5.2}" y1="${ly - 12.6}" x2="${lx + 5.2}" y2="${ly - 12.6}" stroke="${palette.magenta}" stroke-width="0.75" stroke-opacity="0.7"/>`)
        }
    }

    art.push(`<rect x="0" y="${h - 2.2}" width="${railL}" height="2.2" fill="${alloyEdge}"/>`)
    art.push(`<rect x="${railR}" y="${h - 2.2}" width="${w - railR}" height="2.2" fill="${alloyEdge}"/>`)
    art.push(`<rect x="${spine - 7.5}" y="${h - 4.2}" width="15" height="3.2" rx="0.9" fill="${palette.darkBackground}" stroke="${palette.accent}" stroke-width="0.7" stroke-opacity="0.82"/>`)
    art.push(`<path d="M${spine - 3} ${h - 2.2}L${spine} ${h - 3.4}L${spine + 3} ${h - 2.2}" fill="none" stroke="${palette.cyan}" stroke-width="0.75" stroke-linecap="round"/>`)

    cachedRoomUrl = svgUrl(w * 2, h * 2, art.join(""), `0 0 ${w} ${h}`)
    cachedRoomKey = artKey
    return cachedRoomUrl
}
