pragma Singleton
import QtQuick
import Quickshell
import "../shared" as Shared

Singleton {
    readonly property color background: Shared.Palette.background
    readonly property color windowBackground: Shared.Palette.windowBackground
    readonly property color darkBackground: Shared.Palette.darkBackground
    readonly property color lightBackground: Shared.Palette.lightBackground
    readonly property color selection: Shared.Palette.selection
    readonly property color foreground: Shared.Palette.foreground
    readonly property color dim: Shared.Palette.dim
    readonly property color muted: Shared.Palette.muted
    readonly property color bright: Shared.Palette.bright
    readonly property color accent: Shared.Palette.accent
    readonly property color claudeBrand: Shared.Palette.claudeBrand
    readonly property color statusWarning: Shared.Palette.statusWarning
    readonly property color statusAvailable: Shared.Palette.statusAvailable
    readonly property color statusUrgent: Shared.Palette.statusUrgent
    readonly property color red: Shared.Palette.red
    readonly property color green: Shared.Palette.green
    readonly property color yellow: Shared.Palette.yellow
    readonly property color blue: Shared.Palette.blue
    readonly property color magenta: Shared.Palette.magenta
    readonly property color cyan: Shared.Palette.cyan
    readonly property color shadow: Shared.Palette.shadow
    readonly property string textFont: Shared.Palette.textFont
    readonly property string iconFont: Shared.Palette.iconFont
    readonly property int fontSize: Shared.Palette.fontSize

    function mix(a, b, t) { return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, 1) }
    function luminance(c) {
        const f = v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
        return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b)
    }
    function contrast(a, b) {
        const x = luminance(a), y = luminance(b)
        return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
    }
    readonly property color surface: background
    readonly property color surfaceRaised: lightBackground
    readonly property color outline: selection
    readonly property color windowOutline: outlineOn([surface, surfaceRaised])
    function worstContrast(edge, grounds) { return grounds.reduce((low, ground) => Math.min(low, contrast(edge, ground)), 99) }
    function outlineOn(grounds) {
        const worst = edge => worstContrast(edge, grounds)
        const candidates = []
        for (let step = 0; step <= 10; step++) candidates.push(mix(outline, foreground, step / 10))
        candidates.push(bright, background, darkBackground)
        for (let i = 0; i <= 10; i++) if (worst(candidates[i]) >= 3) return candidates[i]
        return candidates.reduce((pick, edge) => worst(edge) > worst(pick) ? edge : pick)
    }
    function glassGrounds(base, alpha) {
        const black = Qt.color("black"), white = Qt.color("white")
        return [mix(black, base, alpha), mix(white, base, alpha)]
    }
    function glass(base, wanted) {
        const steps = [wanted, 0.9, 0.94, 0.97, 1].filter(alpha => alpha >= wanted)
        for (let i = 0; i < steps.length; i++) {
            const grounds = glassGrounds(base, steps[i]), edge = outlineOn(grounds)
            if (worstContrast(edge, grounds) >= 3 || i === steps.length - 1) return {alpha: steps[i], edge: edge}
        }
    }
    readonly property color stateHover: Qt.alpha(foreground, 0.05)
    readonly property color statePressed: Qt.alpha(foreground, 0.09)
    function over(layer, ground) { return mix(ground, Qt.rgba(layer.r, layer.g, layer.b, 1), layer.a) }
    function best(candidates, under) {
        return candidates.reduce((pick, c) => contrast(c, under) > contrast(pick, under) ? c : pick)
    }
    readonly property color stateOn: {
        let share = 0.16
        while (share < 0.36 && contrast(mix(surfaceRaised, accent, share), surfaceRaised) < 1.25) share += 0.04
        return mix(surfaceRaised, accent, share)
    }
    readonly property color onText: contrast(accent, stateOn) >= 4.5 ? accent : best([bright, foreground, accent], stateOn)
    readonly property color mutedOnState: firstLegible([muted, mix(muted, foreground, 0.5), foreground, bright], stateOn)
    readonly property color controlFill: Qt.alpha(foreground, 0.08)
    readonly property color controlOnCard: mix(surfaceRaised, foreground, 0.08)
    readonly property color controlHoverOnCard: over(stateHover, controlOnCard)
    readonly property color controlPressedOnCard: over(statePressed, controlOnCard)
    readonly property color dangerText: {
        const steps = [red, mix(red, foreground, 0.3), mix(red, foreground, 0.55), mix(red, foreground, 0.8), foreground, bright]
        const grounds = [surface, surfaceRaised, controlOnCard, controlHoverOnCard, controlPressedOnCard,
                         over(statePressed, surface), over(statePressed, surfaceRaised)]
        for (let i = 0; i < steps.length; i++) {
            let reads = true
            for (let g = 0; g < grounds.length; g++) if (contrast(steps[i], grounds[g]) < 4.5) reads = false
            if (reads) return steps[i]
        }
        return best(steps, controlPressedOnCard)
    }
    readonly property color warnText: {
        const steps = [yellow, mix(yellow, foreground, 0.3), mix(yellow, foreground, 0.55), mix(yellow, foreground, 0.8), foreground, bright]
        const grounds = [surface, surfaceRaised]
        for (let i = 0; i < steps.length; i++) {
            let reads = true
            for (let g = 0; g < grounds.length; g++) if (contrast(steps[i], grounds[g]) < 4.5) reads = false
            if (reads) return steps[i]
        }
        return best(steps, surfaceRaised)
    }
    function firstLegible(candidates, under) {
        for (let i = 0; i < candidates.length; i++) if (contrast(candidates[i], under) >= 4.5) return candidates[i]
        return best(candidates, under)
    }
    readonly property color onAccent: best([background, bright, foreground], accent)
}
