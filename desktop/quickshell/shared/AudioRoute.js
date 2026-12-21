.pragma library

function hardware(name) {
    return /^(alsa|bluez)_output\./.test(name)
}

function resolve(selected, links, nodes, config) {
    if (!selected || !selected.name || hardware(selected.name)) return selected
    const name = selected.name
    const peer = name.replace(/^effect_input\./, "effect_output.")
    const effects = name === "easyeffects_sink"
    const fallback = effects || name.startsWith("effect_input.") || name === "omarchy_speaker_tuning"
        ? null : selected
    const matches = []
    for (const link of links) {
        const out = link?.target
        const src = link?.source?.name
        if (!src || !out?.audio || !out.isSink || out.isStream || !hardware(out.name)) continue
        if (src === peer || src === name + ".output" || (effects && src.startsWith("ee_"))) {
            if (!matches.includes(out)) matches.push(out)
        }
    }
    if (matches.length === 1) return matches[0]
    if (matches.length === 0 && effects && /^useDefaultOutputDevice=false\s*$/m.test(config)) {
        const configured = /^outputDevice=([^\r\n]+)$/m.exec(config)
        if (configured && hardware(configured[1])) {
            return nodes.find(n => n?.audio && n.isSink && !n.isStream && n.name === configured[1]) || fallback
        }
    }
    return fallback
}
