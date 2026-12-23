.pragma library

function clamp(value, low, high) {
    return Math.max(low, Math.min(high, Math.round(value)))
}

function valid(rect) {
    return !!rect && [rect.x, rect.y, rect.width, rect.height].every(Number.isFinite)
        && rect.width > 0 && rect.height > 0
}

function fit(rect, area, minimum, maximum, aspect, heightInset) {
    if (aspect > 0) {
        const maxHeight = Math.min(maximum.height, area.height)
        const inset = Math.min(heightInset, maxHeight)
        const maxWidth = Math.floor(Math.min(maximum.width, area.width, (maxHeight - inset) * aspect))
        const minWidth = Math.min(maxWidth, Math.max(minimum.width, Math.ceil((minimum.height - inset) * aspect)))
        const w = clamp(rect.width, minWidth, maxWidth)
        const h = Math.round(w / aspect) + inset
        return {x: clamp(rect.x, 0, area.width - w), y: clamp(rect.y, 0, area.height - h), width: w, height: h}
    }
    const w = clamp(rect.width, Math.min(minimum.width, area.width), Math.min(maximum.width, area.width))
    const h = clamp(rect.height, Math.min(minimum.height, area.height), Math.min(maximum.height, area.height))
    return {x: clamp(rect.x, 0, area.width - w), y: clamp(rect.y, 0, area.height - h), width: w, height: h}
}

function edit(rect, dx, dy, resize, area, minimum, maximum) {
    if (!resize)
        return fit({x: rect.x + dx, y: rect.y + dy, width: rect.width, height: rect.height}, area, minimum, maximum)

    const room = {width: Math.max(0, area.width - rect.x), height: Math.max(0, area.height - rect.y)}
    const size = fit({x: 0, y: 0, width: rect.width + dx, height: rect.height + dy}, room, minimum, maximum)
    return {x: rect.x, y: rect.y, width: size.width, height: size.height}
}

function snap(rect, step, resize, area, minimum, maximum) {
    if (!(step > 0)) return rect
    const round = v => Math.round(v / step) * step
    if (!resize)
        return fit({x: round(rect.x), y: round(rect.y), width: rect.width, height: rect.height}, area, minimum, maximum)
    const right = round(rect.x + rect.width), bottom = round(rect.y + rect.height)
    const size = fit({x: 0, y: 0, width: right - rect.x, height: bottom - rect.y},
                     {width: Math.max(0, area.width - rect.x), height: Math.max(0, area.height - rect.y)}, minimum, maximum)
    return {x: rect.x, y: rect.y, width: size.width, height: size.height}
}

function resizeAspect(rect, horizontal, delta, step, area, minimum, maximum, aspect, inset) {
    const origin = horizontal ? rect.x : rect.y
    const end = origin + (horizontal ? rect.width : rect.height) + delta
    const length = (step > 0 ? Math.round(end / step) * step : end) - origin
    const width = horizontal ? length : (length - inset) * aspect
    const room = {width: area.width - rect.x, height: area.height - rect.y}
    const size = fit({x: 0, y: 0, width: width}, room, minimum, maximum, aspect, inset)
    return {x: rect.x, y: rect.y, width: size.width, height: size.height}
}

// Fill gaps between built-in cards and saved positions, starting at the top
// right. Try smaller cards as a set before giving up the desktop margins.
function widgetDefaults(area, inset, gap, occupied, ids, preferred, minimum) {
    if (!ids.length || !area.width || !area.height) return {}
    const placements = {}
    let placed = 0
    for (const fraction of [1, 0.5, 0, -1]) {
        const margin = fraction < 0 ? 0 : inset
        const space = fraction < 0 ? 0 : gap
        const width = Math.min(area.width, Math.round(minimum.width + Math.max(0, fraction) * (preferred.width - minimum.width)))
        const height = Math.min(area.height, Math.round(minimum.height + Math.max(0, fraction) * (preferred.height - minimum.height)))
        const taken = occupied.slice().sort((a, b) => b.x - a.x)
        const attempt = []
        for (const id of ids) {
            const rows = [margin].concat(taken.map(r => r.y + r.height + space)).sort((a, b) => a - b)
            let slot = null
            for (const y of rows) {
                if (y + height > area.height - margin) break
                let right = area.width - margin
                for (const r of taken) {
                    if (y + height + space <= r.y || r.y + r.height + space <= y) continue
                    if (right <= r.x - space || right - width >= r.x + r.width + space) continue
                    right = r.x - space
                }
                if (right - width < margin) continue
                slot = {x: right - width, y, width, height}
                break
            }
            if (!slot) break
            attempt.push(slot)
            taken.push(slot)
            taken.sort((a, b) => b.x - a.x)
        }
        if (attempt.length > placed) {
            attempt.forEach((rect, i) => placements[ids[i]] = rect)
            placed = attempt.length
        }
        if (placed === ids.length) return placements
    }
    const width = Math.min(area.width, minimum.width), height = Math.min(area.height, minimum.height)
    for (let i = placed; i < ids.length; ++i) {
        const step = (i - placed) * (gap + inset)
        placements[ids[i]] = {x: step % (area.width - width + 1), y: step % (area.height - height + 1), width, height}
    }
    return placements
}
