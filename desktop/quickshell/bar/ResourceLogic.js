.pragma library

function gpu(text) {
    for (const line of String(text || "").trim().split("\n")) {
        const [name, rawTemperature, rawLoad, rawUsed, rawTotal] = line.split("|")
        if (!name || rawTotal === undefined) continue
        const parse = raw => raw.trim() !== "" && Number.isFinite(Number(raw)) ? Number(raw) : null
        const temp = parse(rawTemperature), load = parse(rawLoad), used = parse(rawUsed), total = parse(rawTotal)
        if (temp === null && load === null && !(total > 0)) continue
        return {name: name.trim(), temp, load, used, total, vramPct: total > 0 && used >= 0 && used !== null ? Math.min(100, 100 * used / total) : null}
    }
    return {}
}
