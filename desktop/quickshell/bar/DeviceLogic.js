.pragma library

function nodeFor(nodes, key) {
    return nodes.find(n => n && n.id === key.id && n.name === key.name) || null
}

function audioLabel(node) {
    const original = node.description || node.name || "Audio device"
    const short = original.replace(/^.* HD Audio /, "")
        .replace(/^(?:sof[-_]soundwire|Built-in Audio)\s*[:\-]?\s+/i, "")
        .replace(/\s+(Input|Output)$/i, "").trim()
    return short || original
}

function btList(adapter) {
    if (!adapter?.enabled) return []
    const rows = adapter.devices.values.filter(d => d && d.address && (d.paired || d.connected || d.deviceName))
        .map(d => ({key: adapter.adapterId + "/" + d.address, address: d.address,
            name: d.deviceName || d.name || d.address, paired: d.paired, connected: d.connected,
            pairing: d.pairing, icon: d.icon, battery: d.battery, batteryAvailable: d.batteryAvailable}))
    for (const row of rows)
        row.label = row.name + (rows.some(o => o.key !== row.key && o.name === row.name)
            ? " · " + row.address.slice(-5) : "")
    return rows.sort((a, b) => a.label.localeCompare(b.label) || a.key.localeCompare(b.key))
}

function btDevice(adapter, row) {
    if (!adapter?.enabled || !row) return null
    return adapter.devices.values.find(d => d && adapter.adapterId + "/" + d.address === row.key &&
        d.connected === row.connected && d.paired === row.paired && !d.pairing) || null
}

function btDone(action, row) {
    if (!row) return action === "forget"
    if (action === "forget") return !row.connected && !row.paired
    if (action === "pair") return row.paired && !row.pairing
    return action === "connect" ? row.connected : !row.connected
}

function headset(nodes, address) {
    const token = address.toLowerCase().replace(/:/g, "_")
    return nodes.find(n => n?.audio && !n.isStream && n.isSink &&
        (n.name || "").toLowerCase().replace(/:/g, "_").startsWith("bluez_output." + token + ".")) || null
}

function quickModes(d) {
    if (!d.modes.length) return []
    const best = d.modes[0]
    const modes = d.modes.filter(m => m.height >= 1080 &&
        Math.abs((m.width / m.height) / (best.width / best.height) - 1) < 0.01).slice(0, 5)
    const current = d.modes.find(m => m.width === d.width && m.height === d.height)
    if (current && !modes.includes(current)) {
        if (modes.length === 5) modes.pop()
        modes.push(current)
    }
    return modes
}

function displayName(d) {
    if (/^(eDP|LVDS|DSI)(-|$)/i.test(d.name)) return "Built-in Display"
    const model = /^(?:0x[0-9a-f]+|[0-9]+)$/i.test(d.model) ? "" : d.model
    return [d.make, model].filter(Boolean).join(" ").trim() || d.name
}
