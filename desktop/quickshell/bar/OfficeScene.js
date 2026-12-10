.pragma library

var sleepAfter = 600000
var busyStates = ["writing", "reading", "running", "thinking"]
var states = busyStates.concat(["waiting", "idle"])
var characters = ["agy", "claude", "codex", "opencode"]
var agentTitles = {
    agy: "Antigravity",
    claude: "Claude",
    codex: "Codex",
    opencode: "OpenCode"
}
var rowTop = 38
var rowHeight = 30
var layoutUpgradeDelay = 5000
var waitPeriod = 30000
var waitDuration = 4000
var packetDuration = 2200
var packetCooldown = 10000
var finishDuration = 2600
var mascotWait = 12000
var mascotStay = 24000
var mascotCooldown = 90000

var names = {
    agy: ["Aether", "Astra", "Caelum", "Helios", "Kestrel", "Lyra", "Orion", "Pulsar", "Quasar", "Solis", "Vega", "Zenith"],
    claude: ["Ash", "Ari", "Ember", "Fern", "Fig", "Moss", "Pip", "Rue", "Sage", "Wren", "Nox", "Lark"],
    codex: ["Bit", "Byte", "Chip", "Dex", "Echo", "Hex", "Iris", "Juno", "Neo", "Nova", "Flux", "Zed"],
    opencode: ["Anvil", "Cinder", "Flint", "Forge", "Gears", "Kilo", "Loom", "Node", "Onyx", "Quarry", "Rivet", "Spark"]
}
var targets = {
    web: "Web", github: "GitHub", git: "Git", ssh: "SSH", k8s: "Kubernetes",
    slack: "Slack", mail: "Mail", calendar: "Calendar", drive: "Drive",
    docs: "Docs", jira: "Jira", linear: "Linear", notion: "Notion", datadog: "Datadog",
    pagerduty: "PagerDuty", service: "External service"
}

function nameHash(agent) {
    let seed = 2166136261
    for (let index = 0; index < agent.id.length; index++)
        seed = Math.imul(seed ^ agent.id.charCodeAt(index), 16777619)
    return seed >>> 0
}

function assignNicknames(agents) {
    for (const character of characters) {
        const pool = names[character]
        const group = agents.filter(agent => agent.character === character)
            .sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0)
        const used = new Set()
        group.forEach((agent, index) => {
            if (used.size === pool.length) used.clear()
            let slot = nameHash(agent) % pool.length
            while (used.has(slot)) slot = (slot + 1) % pool.length
            used.add(slot)
            const round = Math.floor(index / pool.length) + 1
            agent.nickname = pool[slot] + (round > 1 ? " " + round : "")
        })
    }
}

function targetName(net) { return net ? targets[net] : "" }

function agentTitle(agent) {
    if (!agent) return ""
    return agent.agentName || agentTitles[agent.character] || agentTitles[agent.agent] || "Agent"
}

function agentLabel(agent) { return agent.nickname + " · " + agent.label }

function snapshot(line) {
    try {
        const data = JSON.parse(line)
        if (data?.version !== 1 || !Number.isFinite(data.at) || !Array.isArray(data.agents)) return null
        const seen = new Set()
        const agents = []
        for (const row of data.agents) {
            if (!row || typeof row.id !== "string" || !row.id || seen.has(row.id)
                    || !["headless", "interactive"].includes(row.kind) || typeof row.label !== "string") continue
            const agent = characters.includes(row.agent) ? row.agent : "claude"
            const character = characters.includes(row.character) ? row.character : agent
            const agentName = typeof row.agentName === "string" && row.agentName.trim()
                ? row.agentName.trim() : (agentTitles[character] || agentTitles[agent])
            agents.push({
                id: row.id, agent, agentName, character,
                variant: Number.isInteger(row.variant) && row.variant >= 0 && row.variant < 6 ? row.variant : 0,
                kind: row.kind, label: row.label, task: typeof row.task === "string" ? row.task : null,
                state: states.includes(row.state) ? row.state : "thinking",
                detail: typeof row.detail === "string" ? row.detail : "",
                since: Number.isFinite(row.since) ? row.since : data.at,
                tmux: typeof row.tmux === "string" ? row.tmux : null,
                parent: typeof row.parent === "string" && row.parent && row.parent !== row.id ? row.parent : null,
                net: typeof row.net === "string" && Object.prototype.hasOwnProperty.call(targets, row.net) ? row.net : null,
                subagents: Array.isArray(row.subagents) ? row.subagents
                    .filter(helper => typeof helper?.kind === "string" && helper.kind.trim())
                    .slice(0, 6).map(helper => ({kind: helper.kind, detail: typeof helper.detail === "string" ? helper.detail : ""})) : []
            })
            seen.add(row.id)
        }
        assignNicknames(agents)
        return {version: 1, at: data.at, agents}
    } catch (_) {
        return null
    }
}

function parseMinutes(iso) {
    if (typeof iso !== "string") return -1
    const match = iso.match(/T(\d{2}):(\d{2})/)
    return match ? Number(match[1]) * 60 + Number(match[2]) : -1
}

function weatherKind(code) {
    if (typeof code !== "number" || !Number.isFinite(code) || code < 0) return "clear"
    if (code === 0) return "clear"
    if (code <= 3) return "cloudy"
    if (code <= 48) return "fog"
    if (code <= 67 || (code >= 80 && code <= 82)) return "rain"
    if (code <= 77 || code === 85 || code === 86) return "snow"
    return "storm"
}

function skyState(forecast, clockMs, daylightFallback) {
    const current = forecast && typeof forecast === "object" ? forecast.current : null
    const daily = forecast && Array.isArray(forecast.daily) ? forecast.daily[0] : null
    const weather = current && Number.isFinite(current.code) ? weatherKind(current.code) : "clear"
    let mins = -1
    if (Number.isFinite(clockMs) && clockMs > 0) {
        const dt = new Date(clockMs)
        mins = dt.getHours() * 60 + dt.getMinutes()
    } else if (current && typeof current.time === "string") {
        mins = parseMinutes(current.time)
    }
    const rise = parseMinutes(daily?.sunrise)
    const set = parseMinutes(daily?.sunset)
    let phase = daylightFallback ? "day" : "night"
    if (mins >= 0) {
        if (rise >= 0 && set > rise) {
            if (Math.abs(mins - rise) <= 45) phase = "dawn"
            else if (Math.abs(mins - set) <= 45) phase = "dusk"
            else phase = mins > rise && mins < set ? "day" : "night"
        } else if (current && (current.day === 0 || current.day === 1)) {
            if (current.day === 1) phase = mins < 480 ? "dawn" : mins > 1080 ? "dusk" : "day"
            else phase = "night"
        } else {
            if (mins >= 345 && mins < 435) phase = "dawn"
            else if (mins >= 435 && mins < 1125) phase = "day"
            else if (mins >= 1125 && mins < 1215) phase = "dusk"
            else phase = "night"
        }
    }
    return {phase, weather, isNight: phase === "night", key: phase + ":" + weather}
}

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

function floorPlan(width, height) {
    const spine = Math.floor(width * 0.52)
    const halfCorridor = 13
    const leftEdge = 3
    const rightEdge = 3
    const leftSpan = spine - halfCorridor - leftEdge
    const rightSpan = width - (spine + halfCorridor) - rightEdge
    const columns = Math.max(0, Math.min(Math.floor(leftSpan / 30), Math.floor(rightSpan / 26)))
    const rows = Math.max(0, Math.floor((height - rowTop - 4) / rowHeight))
    return {width, height, spine, halfCorridor, columns, rows, capacity: columns * rows}
}

function layout(width, height, count) {
    const availableWidth = Math.max(1, Math.floor(width))
    const availableHeight = Math.max(1, Math.floor(height))
    let scale = Math.max(1, Math.floor(Math.min(availableWidth / 168, availableHeight / 128) * 4) / 4)
    let plan = floorPlan(Math.floor(availableWidth / scale), Math.floor(availableHeight / scale))
    while (scale > 1 && plan.capacity < count) {
        scale = Math.max(1, Math.round((scale - 0.25) * 4) / 4)
        plan = floorPlan(Math.floor(availableWidth / scale), Math.floor(availableHeight / scale))
    }
    if (plan.capacity < count || plan.capacity === 0) {
        const zoom = Math.sqrt(Math.max(count, 1) / Math.max(plan.capacity, 1))
        scale = Math.min(1, 1 / zoom, availableWidth / 116, availableHeight / 104)
        do {
            plan = floorPlan(Math.floor(availableWidth / scale), Math.floor(availableHeight / scale))
            if (plan.capacity >= Math.max(1, count)) break
            scale *= 0.85
        } while (true)
    }
    plan.scale = scale
    plan.key = [plan.width, plan.height, scale].join(":")
    plan.door = {x: plan.spine, y: plan.height - 3}
    const coreY = Math.floor(rowTop + (plan.height - rowTop - 12) * 0.34)
    plan.core = {x: plan.spine, y: coreY, r: 9}
    const windowW = Math.max(44, Math.min(72, Math.floor(plan.width * 0.38)))
    const winLeft = plan.spine - Math.floor(windowW / 2)
    const winRight = plan.spine + Math.floor(windowW / 2)
    plan.rack = {x: Math.max(16, Math.floor(winLeft * 0.5)), y: 12}
    const boardX = Math.min(plan.width - 18, Math.floor(winRight + (plan.width - winRight) * 0.5))
    const coffeeX = Math.min(plan.width - 26, plan.spine + plan.halfCorridor + 11)
    const plantX = plan.width - 11
    const lampX = Math.max(11, plan.spine - plan.halfCorridor - 9)
    plan.coffee = {x: coffeeX, y: 39, lane: 39}
    const mascotY = Math.min(plan.height - 14, coreY + 26)
    plan.mascotHome = {x: plan.spine, y: mascotY, lane: mascotY}
    plan.props = [
        {id: "coffee", label: "Synthesizer", x: coffeeX, y: 30, w: 14, h: 11},
        {id: "plant", label: "Bio-dome flora", x: plantX, y: 30, w: 13, h: 13},
        {id: "window", label: "Orbital viewport", x: plan.spine, y: 11, w: windowW, h: 18},
        {id: "lamp", label: "Bridge sconce", x: lampX, y: 30, w: 11, h: 11},
        {id: "core", label: "Holo-core", x: plan.core.x, y: plan.core.y, w: 20, h: 20},
        {id: "board", label: "Tactical ops board", x: boardX, y: 12, w: 26, h: 16}
    ]
    return plan
}

function selectLayout(width, height, count, previous, time) {
    const desired = layout(width, height, count)
    const current = previous?.plan
    if (!current || previous.width !== width || previous.height !== height || current.capacity < count)
        return {width, height, plan: desired, upgradeKey: "", upgradeAt: Infinity}
    if (desired.scale <= current.scale || count >= desired.capacity)
        return {width, height, plan: current, upgradeKey: "", upgradeAt: Infinity}
    const upgradeAt = previous.upgradeKey === desired.key ? previous.upgradeAt : time + layoutUpgradeDelay
    if (time >= upgradeAt)
        return {width, height, plan: desired, upgradeKey: "", upgradeAt: Infinity}
    return {width, height, plan: current, upgradeKey: desired.key, upgradeAt}
}

function station(plan, slot) {
    const column = slot % plan.columns
    const row = Math.floor(slot / plan.columns)
    const lane = rowTop + (row + 1) * rowHeight - 3
    const leftEdge = 3
    const rightStart = plan.spine + plan.halfCorridor
    const deskWidth = (plan.spine - plan.halfCorridor - leftEdge) / plan.columns
    const loungeWidth = (plan.width - rightStart - 3) / plan.columns
    const x = Math.floor(leftEdge + deskWidth * (column + 0.5))
    const loungeX = Math.floor(rightStart + loungeWidth * (column + 0.5))
    return {
        desk: {x, y: lane - 4, lane},
        lounge: {x: loungeX, y: lane - 4, lane},
        visit: {x: Math.min(plan.spine - plan.halfCorridor - 2, x + 10), y: lane + 2, lane},
        mascotSpot: {x: Math.max(6, x - 9), y: lane + 1, lane},
        seat: (column + row) % 3 === 2 ? "table" : "pod",
        row, column
    }
}

function point(x, y) { return {x, y} }

function spineBand(plan) {
    const top = plan.core ? plan.core.y - plan.core.r - 4 : Infinity
    const bottom = plan.mascotHome ? plan.mascotHome.y + 4
        : (plan.core ? plan.core.y + plan.core.r + 4 : -Infinity)
    return {top, bottom}
}

function clearCrossingY(plan, preferredY) {
    const band = spineBand(plan)
    if (preferredY <= band.top || preferredY >= band.bottom) return preferredY
    const above = Math.max(rowTop + 1, band.top - 1)
    const below = Math.min(plan.height - 5, band.bottom + 2)
    return Math.abs(preferredY - above) <= Math.abs(preferredY - below) ? above : below
}

function route(plan, from, to) {
    if (from.x === to.x && from.y === to.y) return [from]
    const startLane = from.lane ?? from.y
    const endLane = to.lane ?? to.y
    const leftX = plan.spine - (plan.halfCorridor - 2)
    const rightX = plan.spine + (plan.halfCorridor - 2)
    const fromSide = from.x < plan.spine ? -1 : from.x > plan.spine ? 1 : 0
    const toSide = to.x < plan.spine ? -1 : to.x > plan.spine ? 1 : 0
    const crossesSpine = fromSide !== toSide

    if (!crossesSpine && fromSide !== 0) {
        if (startLane === endLane)
            return [from, point(from.x, startLane), point(to.x, endLane), to]
        const corridorX = fromSide < 0 ? leftX : rightX
        return [from, point(from.x, startLane), point(corridorX, startLane),
            point(corridorX, endLane), point(to.x, endLane), to]
    }

    if (fromSide === 0 || toSide === 0) {
        const side = fromSide !== 0 ? fromSide : (toSide !== 0 ? toSide : -1)
        const corridorX = side < 0 ? leftX : rightX
        if (fromSide === 0) {
            return [from, point(corridorX, startLane), point(corridorX, endLane),
                point(to.x, endLane), to]
        }
        const safeEndY = clearCrossingY(plan, endLane)
        return [from, point(from.x, startLane), point(corridorX, startLane),
            point(corridorX, safeEndY), point(to.x, safeEndY), to]
    }

    const startCorridor = fromSide < 0 ? leftX : rightX
    const endCorridor = toSide < 0 ? leftX : rightX
    const band = spineBand(plan)
    let crossY = clearCrossingY(plan, Math.round((startLane + endLane) / 2))
    if (startLane <= band.top || startLane >= band.bottom) crossY = startLane
    else if (endLane <= band.top || endLane >= band.bottom) crossY = endLane
    return [from, point(from.x, startLane), point(startCorridor, startLane),
        point(startCorridor, crossY), point(endCorridor, crossY),
        point(endCorridor, endLane), point(to.x, endLane), to]
}

function distance(from, to) { return Math.abs(from.x - to.x) + Math.abs(from.y - to.y) }

function walkPosition(walk, time) {
    const travelled = Math.max(0, (time - walk.start) * walk.speed)
    let remaining = travelled
    let lastFacing = 1
    for (let index = 1; index < walk.points.length; index++) {
        const from = walk.points[index - 1]
        const to = walk.points[index]
        if (to.x !== from.x) lastFacing = to.x > from.x ? 1 : -1
        const length = distance(from, to)
        if (remaining < length) return {
            x: Math.round(from.x + (to.x - from.x) * remaining / length),
            y: Math.round(from.y + (to.y - from.y) * remaining / length),
            facing: lastFacing,
            segment: index
        }
        remaining -= length
    }
    const to = walk.points[walk.points.length - 1]
    return {x: to.x, y: to.y, facing: lastFacing, segment: walk.points.length}
}

function move(row, goal, target, plan, time, animate) {
    let path = route(plan, row.target, target)
    if (animate && row.walk && time < row.walk.end) {
        const at = walkPosition(row.walk, time)
        const back = row.walk.points.slice(0, at.segment).reverse()
        path = route(plan, back[back.length - 1], target)
        while (back.length > 1 && path.length > 1 && distance(back[back.length - 2], path[1]) === 0) {
            back.pop()
            path.shift()
        }
        path = [point(at.x, at.y)].concat(back.slice(0, -1), path)
    }
    path = path.filter((step, index) => index === 0 || distance(step, path[index - 1]) !== 0)
    const length = path.reduce((sum, step, index) => index ? sum + distance(path[index - 1], step) : sum, 0)
    const speed = Math.max(0.045, length / 3400)
    return Object.assign({}, row, {goal, target, due: Infinity, coffeeReturn: false, walk: animate && length > 0
        ? {points: path, speed, start: time, end: time + length / speed} : null})
}

function place(previous, agents, plan, previousPlan, time, animate) {
    const remaining = new Map(agents.map(agent => [agent.id, agent]))
    const rows = []
    const samePlan = previousPlan?.key === plan.key
    const leavingBudget = Math.max(0, plan.capacity - agents.length)
    let exiting = 0
    for (let slot = 0; slot < Math.min(previous.length, plan.capacity); slot++) {
        const old = previous[slot]
        if (!old) continue
        const agent = remaining.get(old.agent.id)
        if (agent) {
            const spots = station(plan, slot)
            remaining.delete(agent.id)
            const current = Object.assign({}, old, {agent, slot})
            if (old.agent.state !== "idle" && agent.state === "idle") {
                current.chatted = false
                current.visited = false
            }
            if (!samePlan) {
                const resting = agent.state === "idle" && old.goal === "lounge"
                rows[slot] = move(current, resting ? "lounge" : "desk", resting ? spots.lounge : spots.desk, plan, time, false)
            } else if (old.goal === "door" || (agent.state !== "idle" && old.goal !== "desk"
                    && backToDesk(agent, time))) {
                rows[slot] = move(current, "desk", spots.desk, plan, time, animate)
            } else {
                rows[slot] = current
            }
        } else if (samePlan && animate && exiting < leavingBudget) {
            if (old.goal === "door" && (!old.walk || old.walk.end <= time)) continue
            rows[slot] = old.goal === "door" ? old : move(old, "door", plan.door, plan, time, true)
            exiting++
        }
    }
    let slot = 0
    for (const agent of remaining.values()) {
        while (rows[slot]) slot++
        const desk = station(plan, slot).desk
        const row = {agent, slot, goal: "door", target: plan.door, walk: null, due: Infinity,
            chatted: false, visited: false}
        rows[slot] = move(row, "desk", desk, plan, time, animate)
    }
    return rows
}

var idleBreak = 90000
var breakCooldown = 600000
var busyGrace = 8000
function idleAt(row) {
    return Math.max(row.agent.since * 1000 + idleBreak, (row.lastBreak ?? -Infinity) + breakCooldown)
        + (row.slot % 12) * 390
}
function backToDesk(agent, time) {
    return agent.state === "waiting" || time - agent.since * 1000 >= busyGrace
}

function pauseOffset(rows, delay) {
    return rows.map(row => {
        if (row?.walk) return Object.assign({}, row, {
            walk: Object.assign({}, row.walk, {start: row.walk.start + delay, end: row.walk.end + delay})
        })
        if (row && Number.isFinite(row.due)) return Object.assign({}, row, {due: row.due + delay})
        return row
    })
}

function resume(row, time) {
    if (!row.walk || row.walk.end > time) return row
    return finishWalk(row, time)
}

function finishWalk(row, time) {
    if (row.goal === "door") return null
    const due = row.goal === "coffee" ? time + 1700 : row.goal === "visit" ? time + 2600 : Infinity
    return Object.assign({}, row, {walk: null, due})
}

function settle(rows, plan, time) {
    return rows.map(row => {
        if (!row || row.goal === "door") return null
        if (row.agent.state === "idle" && ["coffee", "visit"].includes(row.goal))
            return move(row, "lounge", station(plan, row.slot).lounge, plan, time, false)
        return row.walk ? finishWalk(row, time) : row
    })
}

function summonCoffee(previous, plan, time) {
    const coffeeBusy = previous.some(row => row && row.goal === "coffee")
    if (coffeeBusy) return previous
    const candidate = previous.find(row => row && !row.walk && row.agent.state === "idle"
        && (row.goal === "lounge" || row.goal === "desk"))
    if (!candidate) return previous
    return previous.map(row => row === candidate
        ? move(Object.assign({}, row, {lastBreak: time}), "coffee", plan.coffee, plan, time, true)
        : row)
}

function advance(previous, plan, time, chat) {
    const rows = previous.map(row => row ? resume(row, time) : null)
    const busy = rows.find(row => row && !row.walk && row.goal === "desk" && row.agent.state !== "idle"
        && row.agent.state !== "waiting")
    let coffeeBusy = rows.some(row => row && row.goal === "coffee" && (row.walk || row.due > time))
    for (const row of rows) {
        if (row && !row.walk && row.agent.state !== "idle" && !["desk", "door"].includes(row.goal)
                && backToDesk(row.agent, time)) {
            rows[row.slot] = move(row, "desk", station(plan, row.slot).desk, plan, time, true)
            continue
        }
        if (!row || row.walk || row.agent.state !== "idle" || row.goal === "door") continue
        const spots = station(plan, row.slot)
        if (row.goal === "desk" && idleAt(row) <= time && !coffeeBusy) {
            rows[row.slot] = move(Object.assign({}, row, {lastBreak: time}), "coffee", plan.coffee, plan, time, true)
            coffeeBusy = true
        } else if (["coffee", "visit"].includes(row.goal) && row.due <= time) {
            const returning = move(row, "lounge", spots.lounge, plan, time, true)
            if (row.goal === "coffee") returning.coffeeReturn = true
            rows[row.slot] = returning
        }
    }
    if (chat && (chat.end <= time || chat.ids.some(id => !rows.some(row => row && row.agent.id === id
            && row.goal === "lounge" && !row.walk)))) chat = null
    if (!chat) {
        for (const row of rows) {
            if (!canChat(row, time)) continue
            const peer = rows[row.slot + 1]
            if (!canChat(peer, time) || station(plan, peer.slot).column === 0) continue
            rows[row.slot] = Object.assign({}, row, {chatted: true})
            rows[peer.slot] = Object.assign({}, peer, {chatted: true})
            chat = {ids: [row.agent.id, peer.agent.id], start: time, end: time + 3000}
            break
        }
    }
    return {rows, chat}
}

function canChat(row, time) {
    return row && row.goal === "lounge" && !row.walk && !row.chatted
        && time < row.agent.since * 1000 + sleepAfter
}

function createMascot(plan) {
    return {
        goal: "home",
        target: plan.mascotHome,
        walk: null,
        due: Infinity,
        lastTrip: -Infinity,
        watchId: "",
        planKey: plan.key
    }
}

function pauseMascot(mascot, delay) {
    if (!mascot) return null
    const shifted = Object.assign({}, mascot, {
        lastTrip: Number.isFinite(mascot.lastTrip) ? mascot.lastTrip + delay : mascot.lastTrip
    })
    if (mascot.walk) return Object.assign(shifted, {
        walk: Object.assign({}, mascot.walk, {start: mascot.walk.start + delay, end: mascot.walk.end + delay})
    })
    if (Number.isFinite(mascot.due)) return Object.assign(shifted, {due: mascot.due + delay})
    return shifted
}

function settleMascot(mascot, plan) {
    const base = mascot ?? createMascot(plan)
    return Object.assign({}, base, {
        goal: "home", target: plan.mascotHome, walk: null, due: Infinity, watchId: "", planKey: plan.key
    })
}

function advanceMascot(previous, rows, plan, time, animate) {
    let mascot = previous && previous.planKey === plan.key ? previous
        : Object.assign(createMascot(plan), previous ? {lastTrip: previous.lastTrip} : {})
    if (!animate) return settleMascot(mascot, plan)
    if (mascot.walk && mascot.walk.end <= time) {
        const due = mascot.goal === "watch" ? time + mascotStay : Infinity
        mascot = Object.assign({}, mascot, {walk: null, due})
    }
    if (mascot.walk) return mascot
    if (mascot.goal === "watch") {
        const stillBusy = rows.some(row => row && row.agent.id === mascot.watchId
            && row.goal === "desk" && !row.walk && busyStates.includes(row.agent.state))
        if (!stillBusy || mascot.due <= time) {
            return move(Object.assign({}, mascot, {watchId: ""}), "home", plan.mascotHome, plan, time, true)
        }
        return mascot
    }
    if (time - mascot.lastTrip >= mascotCooldown) {
        const target = rows.find(row => row && !row.walk && row.goal === "desk"
            && (row.agent.state === "thinking" || row.agent.state === "writing")
            && time - row.agent.since * 1000 >= mascotWait)
        if (target) {
            const spot = station(plan, target.slot).mascotSpot
            return move(Object.assign({}, mascot, {lastTrip: time, watchId: target.agent.id}),
                "watch", spot, plan, time, true)
        }
    }
    return mascot
}

function mascotDeadline(mascot, rows, time) {
    if (!mascot) return Infinity
    if (mascot.walk) return mascot.walk.end
    if (mascot.goal === "watch") return mascot.due
    let next = Infinity
    for (const row of rows) {
        if (!row || row.walk || row.goal !== "desk") continue
        if (row.agent.state !== "thinking" && row.agent.state !== "writing") continue
        const readyAt = Math.max(row.agent.since * 1000 + mascotWait, mascot.lastTrip + mascotCooldown)
        if (readyAt > time) next = Math.min(next, readyAt)
    }
    return next
}

function mascotPosition(mascot, time) {
    if (!mascot) return null
    return mascot.walk ? walkPosition(mascot.walk, time)
        : {x: mascot.target.x, y: mascot.target.y, facing: mascot.goal === "watch" ? 1 : -1}
}

function waitingAge(row, time) { return Math.max(0, time - row.agent.since * 1000) % waitPeriod }

function stateChanged(before, after) {
    return before?.state !== after.state
}

function updateActivity(previous, agents, time, animate) {
    const byId = new Map(agents.map(agent => [agent.id, agent]))
    const entries = new Map()
    for (const agent of agents) {
        const old = previous?.get(agent.id)
        const parent = byId.get(agent.parent)
        const sameLink = parent && old?.parent === parent.id
        const activeLink = parent && (agent.state !== "idle" || parent.state !== "idle")
        const entry = {agent, parent: parent?.id ?? null, messageUntil: 0, packetUntil: 0, finishUntil: 0,
            lastPacketAt: old?.lastPacketAt ?? -Infinity}
        if (animate && previous) {
            const canSend = time - entry.lastPacketAt >= packetCooldown
            if (activeLink) {
                if (sameLink && old.messageUntil > time) entry.messageUntil = old.messageUntil
                else if (canSend && (!sameLink || stateChanged(old?.agent, agent)
                        || stateChanged(previous.get(parent.id)?.agent, parent))) entry.messageUntil = time + packetDuration
            }
            if (agent.net) {
                const sameTarget = old?.agent.net === agent.net
                if (sameTarget && old.packetUntil > time) entry.packetUntil = old.packetUntil
                else if (canSend && (!sameTarget || stateChanged(old?.agent, agent))) entry.packetUntil = time + packetDuration
            }
            if (entry.messageUntil === time + packetDuration || entry.packetUntil === time + packetDuration)
                entry.lastPacketAt = time
            if (agent.state === "idle" && old) {
                if (old.agent.state === "idle") entry.finishUntil = old.finishUntil
                else if (busyStates.includes(old.agent.state)) entry.finishUntil = time + finishDuration
            }
        }
        entries.set(agent.id, entry)
    }
    return entries
}

function activityDeadline(activity, time) {
    let next = Infinity
    if (activity) for (const entry of activity.values()) {
        for (const end of [entry.messageUntil, entry.packetUntil, entry.finishUntil]) {
            if (end > time) next = Math.min(next, end)
        }
    }
    return next
}

function packetProgress(end, time) {
    return end > time ? Math.max(0, 1 - (end - time) / packetDuration) : -1
}

function conduitPath(from, to) {
    const dx = to.x - from.x
    const dy = to.y - from.y
    const adx = Math.abs(dx)
    const ady = Math.abs(dy)
    if (adx < 2 || ady < 2) return [from, to]
    const diag = Math.min(adx, ady)
    const elbow = adx >= ady
        ? point(from.x + Math.sign(dx) * (adx - diag), from.y)
        : point(from.x, from.y + Math.sign(dy) * (ady - diag))
    return [from, elbow, to]
}

function pathPoint(points, progress) {
    if (!points || !points.length) return point(0, 0)
    if (points.length === 1 || progress <= 0) return points[0]
    if (progress >= 1) return points[points.length - 1]
    const lengths = []
    let total = 0
    for (let i = 1; i < points.length; i++) {
        const len = Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y)
        lengths.push(len)
        total += len
    }
    if (total <= 0) return points[0]
    let target = progress * total
    for (let i = 0; i < lengths.length; i++) {
        if (target <= lengths[i] || i === lengths.length - 1) {
            const frac = lengths[i] > 0 ? target / lengths[i] : 0
            const a = points[i], b = points[i + 1]
            return point(Math.round(a.x + (b.x - a.x) * frac), Math.round(a.y + (b.y - a.y) * frac))
        }
        target -= lengths[i]
    }
    return points[points.length - 1]
}

function connections(positions, activity, plan) {
    if (!activity?.size) return []
    const scale = plan.scale
    const rounded = (x, y) => point(Math.round(x * scale), Math.round(y * scale))
    const points = new Map(positions.map(({row, at}) => [row.agent.id, rounded(at.x, at.y - 10)]))
    const rack = rounded(plan.rack.x, plan.rack.y)
    const segments = []
    for (const [id, from] of points) {
        const entry = activity.get(id)
        if (!entry) continue
        const parent = points.get(entry.parent)
        if (parent) {
            const path = conduitPath(parent, from)
            segments.push({from: parent, to: from, path, net: false, until: entry.messageUntil})
        }
        if (entry.agent.net) {
            const path = conduitPath(from, rack)
            segments.push({from, to: rack, path, net: true, until: entry.packetUntil})
        }
    }
    return segments
}

function connectionKey(segments) {
    return segments.map(({from, to, net}) => [from.x, from.y, to.x, to.y, Number(net)].join(":")).join("|")
}

function positionedRows(rows, time) {
    const positions = []
    for (const row of rows) {
        if (row && row.goal !== "door") {
            const at = row.walk ? walkPosition(row.walk, time)
                : {x: row.target.x, y: row.target.y, facing: row.goal === "lounge" ? -1 : 1}
            positions.push({row, at})
        }
    }
    return positions
}

function captions(positions, activity, plan, highlight, time, font, height, gap, activityWidth, reserved) {
    const width = plan.width * plan.scale
    const sceneHeight = plan.height * plan.scale
    const obstacles = Array.isArray(reserved) ? reserved.filter(r => r && r.width > 0 && r.height > 0) : []
    const labels = []
    function priority(agent) {
        if (agent.id === highlight) return 2
        return Number(agent.state === "waiting" || !!agent.net || activity?.get(agent.id)?.finishUntil > time)
    }
    const ordered = positions.slice().sort((a, b) => priority(b.row.agent) - priority(a.row.agent)
        || b.at.y - a.at.y || a.row.slot - b.row.slot)
    for (const {row, at} of ordered) {
        const {agent} = row
        const focused = agent.id === highlight
        const name = agent.nickname
        const status = stateName(agent.state)
        const bubble = (activity?.get(agent.id)?.finishUntil ?? 0) > time ? "✓" : ""
        const detail = focused ? agent.detail || status : ""
        const dotWidth = Math.max(4, Math.round(font * 0.6))
        const icons = dotWidth + (agent.net ? height : 0) + (bubble ? height : 0)
        const headX = Math.round(at.x * plan.scale)
        const feetY = Math.round((at.y + 1) * plan.scale)
        const headY = Math.round((at.y - 25) * plan.scale)
        const detailWidth = detail ? Math.min(width, activityWidth, Math.ceil(detail.length * font * 0.68) + 4 * gap) : 0
        const detailHeight = detail ? height + gap : 0
        const blockHeight = height + detailHeight
        const idealBelow = feetY
        const idealAbove = Math.max(0, headY - blockHeight - gap)
        const candidates = [idealBelow, idealAbove, Math.max(0, idealAbove - blockHeight - gap)]
        function overlapsAny(x, y, w, h) {
            return labels.some(other =>
                    x < other.x + other.width && x + w > other.x
                    && y < other.y + other.height && y + h > other.y)
                || obstacles.some(box =>
                    x < box.x + box.width && x + w > box.x
                    && y < box.y + box.height && y + h > box.y)
        }
        function placeLabel(text, showStatus, opacity, slots) {
            const combined = showStatus ? (text + " · " + status) : text
            const labelWidth = Math.min(Math.ceil(combined.length * font * 0.68) + 4 * gap + icons, width)
            const blockWidth = Math.max(labelWidth, detailWidth)
            const x = Math.max(0, Math.min(width - blockWidth, headX - Math.floor(blockWidth / 2)))
            for (const y of slots) {
                if (y < 0 || y + blockHeight > sceneHeight || overlapsAny(x, y, blockWidth, blockHeight)) continue
                labels.push({id: agent.id, character: agent.character, state: agent.state,
                    x, y, width: blockWidth, height: blockHeight, labelWidth,
                    detailHeight, name: text, status: showStatus ? status : "", opacity, bubble, net: agent.net, detail})
                return true
            }
            return false
        }
        if (focused) {
            const wantStatus = Boolean(agent.detail)
            if (!(wantStatus && placeLabel(name, true, 1, [idealBelow, idealAbove]))
                && !placeLabel(name, false, 1, [idealBelow, idealAbove])) {
                const clampedY = Math.max(0, Math.min(sceneHeight - blockHeight, idealAbove))
                placeLabel(name, false, 1, [clampedY])
            }
        } else if (!placeLabel(name, true, 1, candidates) && !placeLabel(name, false, 1, candidates)) {
            placeLabel(name.charAt(0), false, 0.68, candidates)
        }
    }
    return labels
}

function needsAnimation(rows, chat, episode, time, activity, mascot) {
    return chat !== null || episode !== null || Number.isFinite(activityDeadline(activity, time))
        || (mascot?.walk != null)
        || rows.some(row => row && (row.walk || row.goal === "coffee" || row.goal === "visit"
            || (row.agent.state === "idle" && row.goal === "desk")
            || ["writing", "running", "thinking"].includes(row.agent.state)
            || (row.agent.state === "waiting" && waitingAge(row, time) < waitDuration)))
}

function schedule(rows, chat, episode, time, activity, mascot) {
    const nextEffect = activityDeadline(activity, time)
    let deadline = Math.min(chat?.end ?? Infinity, nextEffect, mascotDeadline(mascot, rows, time))
    let moving = !!(mascot && mascot.walk)
    let desk = false
    const effects = Number.isFinite(nextEffect)
    let ambient = !!chat || !!episode || effects
    const coffeeBusy = rows.some(row => row && row.goal === "coffee")
    const visiting = rows.some(row => row && row.goal === "visit")
    const busy = rows.some(row => row && !row.walk && row.goal === "desk" && row.agent.state !== "idle"
        && row.agent.state !== "waiting")
    for (const row of rows) {
        if (!row) continue
        if (row.walk) {
            moving = true
            deadline = Math.min(deadline, row.walk.end)
            continue
        }
        if (row.agent.state !== "idle") {
            if (row.goal !== "desk") deadline = Math.min(deadline, row.agent.since * 1000 + busyGrace)
            desk = desk || row.agent.state === "writing" || row.agent.state === "running"
            if (row.agent.state === "thinking") ambient = true
            if (row.agent.state === "waiting") {
                const age = waitingAge(row, time)
                const waving = age < waitDuration
                ambient = ambient || waving
                deadline = Math.min(deadline, time + (waving ? waitDuration : waitPeriod) - age)
            }
            continue
        }
        deadline = Math.min(deadline, row.due)
        if (row.goal === "desk" && !coffeeBusy) deadline = Math.min(deadline, idleAt(row))
        if (row.goal === "coffee") ambient = true
        if (row.goal === "lounge") {
            const sleep = row.agent.since * 1000 + sleepAfter
            if (sleep > time) deadline = Math.min(deadline, sleep)
        }
    }
    return {interval: moving ? 170 : desk ? 340 : ambient ? 500 : 0, ambient, effects,
        deadline: Math.min(deadline, episode?.end ?? Infinity)}
}

function frame(row, walkPhase, deskPhase, time, chat) {
    if (row.walk) return walkPhase ? "stepB" : "stepA"
    const phase = deskPhase ? "B" : "A"
    switch (row.agent.state) {
    case "writing": return "type" + phase
    case "reading": return "read"
    case "running": return "run"
    case "thinking": return "think" + phase
    case "waiting": return waitingAge(row, time) < waitDuration ? "wait" + phase : "wait"
    default:
        if (row.goal === "coffee") return "coffee"
        if (row.goal === "visit") return "stand"
        if (row.goal === "lounge" && time >= row.agent.since * 1000 + sleepAfter) return "sleep"
        if (row.goal === "lounge" && chat?.ids[Math.floor(Math.max(0, time - chat.start) / 500) % 2] === row.agent.id)
            return "chat"
        return "rest"
    }
}

function stateName(state) { return state.charAt(0).toUpperCase() + state.slice(1) }

function elapsed(since, now) {
    const seconds = Math.max(0, Math.floor(now / 1000 - since))
    if (seconds < 60) return seconds + "s"
    if (seconds < 3600) return Math.floor(seconds / 60) + "m"
    if (seconds < 86400) return Math.floor(seconds / 3600) + "h"
    return Math.floor(seconds / 86400) + "d"
}

function hint(agent, now, canOpenTerminal) {
    return [agentLabel(agent), agentTitle(agent) + (agent.task ? " · " + agent.task : ""),
        stateName(agent.state) + " · " + elapsed(agent.since, now), agent.detail,
        agent.kind === "interactive" && canOpenTerminal ? "Click for details · Double-click for terminal" : "Click for details"]
        .filter(Boolean).join("\n")
}

function summaryText(agents, stale, snapshotReady, openError) {
    if (openError) return openError
    if (stale) return "Feed offline"
    if (!snapshotReady) return "Connecting…"
    if (!agents || !agents.length) return "Bridge standby"
    let waiting = 0, working = 0
    for (const agent of agents) {
        if (agent.state === "waiting") waiting++
        else if (agent.state !== "idle") working++
    }
    const parts = []
    if (waiting > 0) parts.push(waiting + " waiting")
    if (working > 0) parts.push(working + " active")
    const idle = agents.length - waiting - working
    if (!parts.length) return idle === 1 ? "1 docked" : idle + " docked"
    if (idle > 0 && parts.length === 1) parts.push(idle + " idle")
    return parts.join(" · ")
}
