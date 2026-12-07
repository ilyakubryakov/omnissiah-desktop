.pragma library

function workspaceClients(monitor, clients) {
    if (!monitor) return []
    const active = monitor.activeWorkspace?.id
    const special = monitor.specialWorkspace?.id
    return clients.filter(client => client.mapped !== false && !client.hidden && !client.minimized
        && ((client.monitor === monitor.id && (client.pinned || client.workspace?.id === active))
            || (special && client.workspace?.id === special)))
}
function freshGeometry(clients, geometryOf, everyWindow) {
    if (!everyWindow && !clients.some(client => client.floating)) return clients
    return clients.map(client => {
        if (!everyWindow && !client.floating) return client
        const geometry = geometryOf(client.address)
        return Array.isArray(geometry?.at) && Array.isArray(geometry.size) && geometry.workspace?.id === client.workspace?.id
            && geometry.monitor === client.monitor
            ? Object.assign({}, client, {at: geometry.at, size: geometry.size}) : client
    })
}

function floatingIntersects(monitor, clients, rect, offset) {
    if (!monitor || rect.width <= 0 || rect.height <= 0) return false
    const x = monitor.x + offset.x + rect.x
    const y = monitor.y + offset.y + rect.y
    return clients.some(client => client.floating && client.at?.length === 2 && client.size?.length === 2
        && client.at[0] < x + rect.width && client.at[0] + client.size[0] > x
        && client.at[1] < y + rect.height && client.at[1] + client.size[1] > y)
}

function covered(monitor, clients, rect, offset) {
    if (!monitor || rect.width <= 0 || rect.height <= 0) return false
    const x = monitor.x + offset.x + rect.x
    const y = monitor.y + offset.y + rect.y
    let uncovered = [[x, y, x + rect.width, y + rect.height]]
    const rounded = []
    for (const client of clients) {
        if (client.fullscreen >= 2) return true
        const at = client.at
        const size = client.size
        if (at?.length !== 2 || size?.length !== 2) continue
        const radius = Math.max(0, Math.min(client.radius || 0, size[0] / 2, size[1] / 2))
        const parts = radius > 0
            ? [[at[0] + radius, at[1], size[0] - 2 * radius, size[1]], [at[0], at[1] + radius, size[0], size[1] - 2 * radius]]
            : [[at[0], at[1], size[0], size[1]]]
        if (radius > 0) rounded.push({left: at[0], top: at[1], right: at[0] + size[0], bottom: at[1] + size[1], radius})
        for (const [left, top, width, height] of parts) {
            const right = left + width
            const bottom = top + height
            const next = []
            for (const area of uncovered) {
                const [x1, y1, x2, y2] = area
                const l = Math.max(x1, left), t = Math.max(y1, top)
                const r = Math.min(x2, right), b = Math.min(y2, bottom)
                if (!(l < r && t < b)) {
                    next.push(area)
                    continue
                }
                if (y1 < t) next.push([x1, y1, x2, t])
                if (b < y2) next.push([x1, b, x2, y2])
                if (x1 < l) next.push([x1, t, l, b])
                if (r < x2) next.push([r, t, x2, b])
            }
            if (!next.length) return true
            uncovered = next
        }
    }
    return rounded.length > 0 && uncovered.every(([x1, y1, x2, y2]) => rounded.some(shape =>
        [[x1, y1], [x2, y1], [x1, y2], [x2, y2]].every(([px, py]) => insideRounded(shape, px, py))))
}

function insideRounded(shape, px, py) {
    if (px < shape.left || px > shape.right || py < shape.top || py > shape.bottom) return false
    const cx = Math.max(shape.left + shape.radius, Math.min(shape.right - shape.radius, px))
    const cy = Math.max(shape.top + shape.radius, Math.min(shape.bottom - shape.radius, py))
    return (px - cx) * (px - cx) + (py - cy) * (py - cy) <= shape.radius * shape.radius
}
function cardCovers(monitor, rects, offset, radius) {
    if (!monitor) return []
    const covers = []
    radius = Math.max(0, radius || 0)
    for (const rect of rects) {
        if (!rect || !(rect.width > 0 && rect.height > 0)) continue
        covers.push({at: [monitor.x + offset.x + rect.x, monitor.y + offset.y + rect.y],
            size: [rect.width, rect.height], radius})
    }
    return covers
}
function raised(stack, id) {
    return stack.indexOf(id) < 0 || stack[stack.length - 1] === id ? stack : stack.filter(card => card !== id).concat([id])
}

function above(stack, id) {
    const at = stack.indexOf(id)
    return at < 0 ? [] : stack.slice(at + 1)
}
