pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Notifications
import "../shared" as Shared
import "NotificationLogic.js" as Logic

Singleton {
    id: root
    property bool serve: false

    property var live: []
    property var history: []
    property var restored: []
    property int unread: 0
    property var rules: []
    property var suggestions: []
    property bool snapshotConfirmed: false
    readonly property bool storeReady: synced && snapshotConfirmed
    property bool degraded: false
    readonly property bool modesHeld: !modesKnown && !degraded
    onStoreReadyChanged: if (storeReady) degraded = false
    property bool wantSuggestions: false
    onWantSuggestionsChanged: if (wantSuggestions) refreshSoon()
    property bool dnd: false
    property real dndUntil: 0
    property bool gaming: false
    property var runtimeGaming: null
    readonly property bool popupGaming: !synced
        ? Shared.StationMode.gaming || (runtimeGaming ?? gaming) : gaming
    property bool fullscreen: false
    onModesHeldChanged: rearm()
    readonly property var snapshot: ({ current: live, history: storeReady ? history : [], unread: unread, rules: rules,
        suggestions: storeReady ? suggestions : [], historyUnavailable: !storeReady, degraded: degraded, owner: "" })
    property var readingWires: null
    onReadingWiresChanged: {
        if (readingWires) holdLimit.restart()
        else holdLimit.stop()
        rearm()
    }
    Timer { id: holdLimit; interval: 30000; onTriggered: root.readingWires = null }
    readonly property var cards: Logic.popupCards(Logic.duringRead(live, readingWires).concat(restored), { dnd: dnd || modesHeld, gaming: popupGaming })

    property var entries: ({})
    property string liveText: "[]"
    property real seenAt: 0

    property bool connected: false
    property bool synced: false
    property bool rulesKnown: false
    readonly property var deliveryRules: rulesKnown ? rules : Logic.DEFAULT_RULES
    property bool modesKnown: false
    property bool sending: false
    property string epoch: ""
    property string owner: ""
    onOwnerChanged: publish()
    property int retry: 0
    property int nextRequest: 1
    property int nextOperation: 1
    readonly property string generation: Date.now().toString(36) + "-" + Math.random().toString(36).slice(2)
    property var waiting: ({})
    property var pendingWrites: []
    property bool restoredOutbox: false
    property bool handshaking: false
    property bool reconcileNeeded: false
    property string databaseId: ""
    PersistentProperties {
        id: carry
        property string writes: "[]"
        property string timing: "{}"
        property string policy: ""
    }
    function ask(request, callback) {
        if (!connected) return false
        const id = nextRequest++
        waiting[id] = callback || (() => {})
        if (!stall.running) stall.start()
        backend.write(JSON.stringify(Object.assign({ id: id }, request)) + "\n")
        return true
    }
    function answered(line) {
        let data
        try { data = JSON.parse(line) } catch (e) { return }
        const callback = waiting[data.id]
        delete waiting[data.id]
        if (Object.keys(waiting).length) stall.restart()
        else stall.stop()
        if (data.error === "owner") owner = ""
        if (callback) callback(data.error ? null : data)
    }
    function setRules(next) {
        if (!Array.isArray(next)) return
        const changed = !rulesKnown || JSON.stringify(rules) !== JSON.stringify(next)
        if (!changed) return
        rules = next
        rulesKnown = true
        savePolicy()
        history = history.filter(row => Logic.deliveryTier(row, rules) !== "hidden")
        for (const entry of Object.values(entries)) {
            const tier = Logic.deliveryTier(entry.row, rules)
            if (entry.pending && entry.deliveryAt > 0) continue
            if (!entry.pending && entry.row.tier === tier) continue
            entry.rev++
            entry.dirtyAt = 0
            record(entry, true)
            deliver(entry, tier)
        }
    }
    function loadOutbox() {
        if (restoredOutbox) return
        restoredOutbox = true
        pendingWrites = JSON.parse(carry.writes)
    }
    function startBackend() {
        loadOutbox()
        if (carry.policy) {
            const saved = JSON.parse(carry.policy)
            databaseId = saved.database || ""
            setRules(saved.rules)
            applyModes(saved.modes)
        }
        backend.running = true
        scheduleDelivery()
    }
    function hello() {
        if (!connected || synced || handshaking) return
        handshaking = true
        ask({ op: "claim" }, claim => {
            if (!claim || !claim.key || !claim.owner) { root.handshaking = false; return }
            root.owner = claim.owner
            root.epoch = claim.key
            root.setRules(claim.rules)
            const live = Object.keys(root.entries).map(Number)
            for (const write of root.pendingWrites) {
                const wire = write.wire || write.note?.wire
                if (wire > 0 && !live.includes(wire)) live.push(wire)
            }
            root.ask({ op: "hello", key: claim.key, live: live }, data => {
                root.handshaking = false
                if (!data) return
                root.setRules(data.rules)
                if (!data.ready) { root.applyModes(data.modes); return }
                root.retry = 0
                const replaced = root.databaseId && root.databaseId !== data.database
                root.databaseId = data.database || ""
                if (replaced) {
                    root.modesKnown = false
                    root.restored = []
                    root.pendingWrites = root.pendingWrites.filter(item => item.op !== "hide" && item.op !== "clear")
                }
                if (replaced || root.reconcileNeeded) root.recoverOutbox(replaced)
                root.reconcileNeeded = false
                root.applyModes(data.modes)
                root.applySnapshot(data)
                root.snapshotConfirmed = root.pendingWrites.length === 0
                root.synced = true
                root.flush()
                root.readModes()
                root.publish()
            })
        })
    }
    function disconnected() {
        connected = false
        synced = false
        sending = false
        restoring = false
        handshaking = false
        stall.stop()
        waiting = ({})
        unavailable()
        if (!serve) return
        reconnect.interval = Math.min(30000, 1000 * Math.pow(2, retry))
        retry = Math.min(retry + 1, 5)
        reconnect.restart()
    }
    function unavailable() {
        snapshotConfirmed = false
        history = []
        suggestions = []
        publish()
    }
    Process {
        id: backend
        command: ["oninix-store", "serve"]
        stdinEnabled: true
        onStarted: { root.connected = true; root.hello() }
        onRunningChanged: if (!running && root.serve) root.disconnected()
        stdout: SplitParser { onRead: line => root.answered(line) }
        stderr: SplitParser { onRead: line => console.warn(line) }
    }
    onServeChanged: {
        if (serve) Qt.callLater(startBackend)
        else backend.running = false
    }
    Timer { id: reconnect; onTriggered: if (root.serve) backend.running = true }
    Timer { interval: 2000; repeat: true; running: root.connected && !root.synced; onTriggered: root.hello() }
    Timer {
        id: stall
        interval: 5000
        onTriggered: if (Object.keys(root.waiting).length) backend.running = false
    }
    Timer { id: writeRetry; interval: 1000; onTriggered: root.flush() }
    FileView {
        id: gamingFile
        path: root.serve ? Shared.StationMode.directory + "/notify-modes.json" : ""
        preload: root.serve
        watchChanges: root.serve
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            try {
                const state = JSON.parse(text())
                root.runtimeGaming = state && typeof state === "object" && !Array.isArray(state) ? state.gaming === true : null
            }
            catch (_) { root.runtimeGaming = null }
        }
        onLoadFailed: error => root.runtimeGaming = error === FileViewError.FileNotFound ? false : null
    }
    Timer {
        interval: 3000
        running: root.serve && !root.storeReady && !root.degraded
        onTriggered: {
            root.degraded = true
            for (const entry of Object.values(root.entries)) {
                if (entry.pending) root.deliver(entry, Logic.deliveryTier(entry.row, root.deliveryRules))
            }
        }
    }

    function makeWrite(request) {
        return Object.assign({ operation: generation + "-" + nextOperation++ }, request)
    }
    function recoverOutbox(replaced) {
        const first = {}, repairs = []
        for (const item of pendingWrites) {
            const wire = item.wire || item.note?.wire
            if (wire > 0 && !first[wire]) first[wire] = item.op
        }
        for (const entry of Object.values(entries)) {
            if (replaced) {
                entry.row.row = 0
                entry.row.id = Logic.uiId(0, entry.wire)
            }
            if (entry.row.row <= 0 && first[entry.wire] !== "arrive")
                repairs.push(makeWrite(arrivalRequest(entry, true)))
        }
        if (replaced && repairs.length + pendingWrites.length > 200)
            console.warn("Notification recovery limited to the bounded outbox")
        pendingWrites = repairs.concat(pendingWrites).slice(0, 200)
        carry.writes = JSON.stringify(pendingWrites)
    }
    function enqueue(request) {
        const item = makeWrite(request)
        loadOutbox()
        const writes = pendingWrites.slice()
        if (writes.length >= 200) {
            writes.splice(sending ? 1 : 0, 1)
            reconcileNeeded = true
            console.warn("Notification store outbox full; oldest pending write dropped")
            unavailable()
        }
        writes.push(item)
        pendingWrites = writes
        carry.writes = JSON.stringify(writes)
        flush()
    }
    Timer {
        interval: 400
        running: root.synced && root.snapshotConfirmed && root.pendingWrites.length > 0
        onTriggered: root.unavailable()
    }
    function flush() {
        if (!synced || sending || writeRetry.running) return
        if (!pendingWrites.length) {
            if (reconcileNeeded) {
                synced = false
                hello()
            } else refreshSoon()
            return
        }
        sending = true
        const item = pendingWrites[0]
        ask(item, data => {
            root.sending = false
            if (!data || !data.committed) {
                root.synced = false
                root.unavailable()
                writeRetry.restart()
                root.hello()
                return
            }
            root.pendingWrites = root.pendingWrites.slice(1)
            carry.writes = JSON.stringify(root.pendingWrites)
            if (item.op === "arrive") root.recorded(item, data)
            root.flush()
        })
    }

    function applySnapshot(data) {
        setRules(data.rules)
        const rows = (data.history || []).filter(n => n.tier !== "hidden" && Logic.deliveryTier(n, rules) !== "hidden").map(Logic.historyRow)
        if (JSON.stringify(rows) !== JSON.stringify(history)) history = rows
        unread = data.unread || 0
        if (JSON.stringify(data.suggestions || []) !== JSON.stringify(suggestions)) suggestions = data.suggestions || []
    }
    function refreshSoon() { if (!refresh.running) refresh.start() }
    Timer {
        id: refresh
        interval: 60
        onTriggered: if (root.synced && !root.pendingWrites.length) {
            const expected = root.nextOperation
            root.ask({ op: "snapshot", suggestions: root.wantSuggestions }, data => {
                if (!root.synced || root.pendingWrites.length || expected !== root.nextOperation) return
                if (data) {
                    root.applySnapshot(data)
                    root.snapshotConfirmed = true
                } else {
                    root.unavailable()
                    root.synced = false
                    root.hello()
                }
            })
        }
    }

    function read(n) {
        const actions = {}, list = n.actions
        for (let i = 0; i < list.length; i++) actions[list[i].identifier] = list[i].text
        const hints = n.hints || {}
        return {
            wire: n.id, app_name: n.appName, summary: n.summary, body: n.body,
            urgency: n.urgency === NotificationUrgency.Critical ? "critical" : n.urgency === NotificationUrgency.Low ? "low" : "normal",
            actions: actions, category: String(hints.category || ""), desktop_entry: n.desktopEntry,
            resident: n.resident === true || hints.resident === true, transient: n.transient === true || hints.transient === true,
            app_icon: n.appIcon, timeout: n.expireTimeout, live: true, row: 0, tier: "", time: 0, id: Logic.uiId(0, n.id)
        }
    }
    function adopt(n) {
        const wire = n.id, known = entries[wire]
        if (known && known.object === n) return
        const now = Date.now()
        const previous = n.lastGeneration ? JSON.parse(carry.timing)[wire] : null
        const entry = {
            object: n, wire: wire, row: read(n), pending: true, since: previous?.since || now,
            received: previous?.received || now, knownReceived: !!previous, deliveryAt: now + (modesKnown ? 400 : 2000),
            held: previous?.held === true, shownSince: previous?.shownSince || 0,
            freshDelivery: !previous, clockStarted: previous?.clockStarted === true,
            fullscreenAtArrival: previous?.fullscreenAtArrival ?? fullscreen, residentInvoked: previous?.residentInvoked === true,
            expiresAt: 0, drop: false, rev: 1, dirtyAt: 0, carried: n.lastGeneration === true,
            actionsObserved: [], touchQueued: false
        }
        entries[wire] = entry
        n.closed.connect(reason => root.closed(wire, n, reason))
        const touch = () => root.touched(wire, n)
        n.summaryChanged.connect(touch); n.bodyChanged.connect(touch); n.actionsChanged.connect(touch)
        n.urgencyChanged.connect(touch); n.appNameChanged.connect(touch); n.expireTimeoutChanged.connect(touch)
        n.hintsChanged.connect(touch)
        if (n.appIconChanged) n.appIconChanged.connect(touch)
        if (n.desktopEntryChanged) n.desktopEntryChanged.connect(touch)
        observeActionLabels(entry)
        if (entry.row.urgency === "critical") deliver(entry, "critical")
        else if (degraded) deliver(entry, Logic.deliveryTier(entry.row, deliveryRules))
        record(entry)
        scheduleDelivery()
    }
    function observeActionLabels(entry) {
        const list = entry.object.actions
        for (let i = 0; i < list.length; i++) {
            const action = list[i]
            if (!action.textChanged || entry.actionsObserved.includes(action)) continue
            entry.actionsObserved.push(action)
            action.textChanged.connect(() => root.touched(entry.wire, entry.object))
        }
        entry.actionsObserved = entry.actionsObserved.filter(action => action !== null)
    }
    function arrivalRequest(entry, reclassifying = false) {
        const note = Object.assign({}, entry.row)
        if (!entry.carried || entry.knownReceived) note.received_ms = entry.received
        return { op: "arrive", note: note, carried: entry.carried || reclassifying, rev: entry.rev }
    }
    function record(entry, reclassifying = false) {
        enqueue(arrivalRequest(entry, reclassifying))
        entry.carried = false
    }
    function recorded(item, data) {
        const entry = entries[item.note.wire]
        if (!entry || !item.operation.startsWith(generation + "-")) return
        if (data.row > 0 && !entry.row.transient) entry.row.row = data.row
        entry.row.id = Logic.uiId(entry.row.row, entry.wire)
        if (entry.rev !== item.rev) { publish(); return }
        if (item.carried && data.received_ms > 0) entry.received = data.received_ms
        deliver(entry, data.tier)
    }
    function deliver(entry, tier) {
        if (entry.freshDelivery) {
            entry.shownSince = Date.now()
            entry.freshDelivery = false
        }
        entry.pending = false
        entry.deliveryAt = 0
        entry.row.tier = tier
        entry.row.time = Math.floor(entry.received / 1000)
        arm(entry)
        publish()
        scheduleDelivery()
    }
    function scheduleDelivery() {
        let next = Infinity
        for (const entry of Object.values(entries)) {
            if (entry.deliveryAt > 0) next = Math.min(next, entry.deliveryAt)
            if (entry.dirtyAt > 0) next = Math.min(next, entry.dirtyAt)
        }
        if (!isFinite(next)) { delivery.stop(); return }
        delivery.interval = Math.max(1, next - Date.now())
        delivery.restart()
    }
    Timer {
        id: delivery
        onTriggered: {
            const now = Date.now()
            for (const entry of Object.values(root.entries)) {
                if (entry.dirtyAt > 0 && entry.dirtyAt <= now) {
                    entry.dirtyAt = 0
                    root.record(entry)
                }
                if (entry.deliveryAt > 0 && entry.deliveryAt <= now) {
                    entry.deliveryAt = 0
                    if (root.rulesKnown || root.degraded) root.deliver(entry, Logic.deliveryTier(entry.row, root.deliveryRules))
                }
            }
            root.scheduleDelivery()
        }
    }
    function rearm() {
        for (const entry of Object.values(entries)) if (!entry.pending) arm(entry)
    }
    function arm(entry) {
        const ttl = Logic.arrival(entry.row, entry.fullscreenAtArrival)
        const reading = readingWires && !popupGaming && !dnd && !fullscreen
            && Logic.duringRead([entry.row], readingWires).length === 0
        const hold = ttl > 0 && (modesHeld || reading) && !entry.clockStarted
        if (entry.held && !hold) entry.shownSince = Date.now()
        entry.held = hold
        entry.expiresAt = ttl > 0 && !hold && !entry.residentInvoked ? Math.max(entry.received, entry.shownSince) + ttl : 0
        if (entry.expiresAt > 0) entry.clockStarted = true
        const timing = JSON.parse(carry.timing)
        timing[entry.wire] = { since: entry.since, received: entry.received, held: hold, shownSince: entry.shownSince,
            fullscreenAtArrival: entry.fullscreenAtArrival, residentInvoked: entry.residentInvoked, clockStarted: entry.clockStarted }
        carry.timing = JSON.stringify(timing)
        if (ttl < 0 || (entry.expiresAt > 0 && entry.expiresAt <= Date.now())) {
            const rev = entry.rev
            Qt.callLater(() => {
                if (root.entries[entry.wire] === entry && entry.rev === rev
                    && (Logic.arrival(entry.row, entry.fullscreenAtArrival) < 0
                        || (entry.expiresAt > 0 && entry.expiresAt <= Date.now())))
                    entry.object.expire()
            })
        }
        schedule()
    }
    function touched(wire, object) {
        const entry = entries[wire]
        if (!entry || entry.object !== object || entry.touchQueued) return
        entry.touchQueued = true
        Qt.callLater(() => {
            if (root.entries[wire] !== entry) return
            entry.touchQueued = false
            entry.rev++
            entry.received = Date.now()
            entry.knownReceived = true
            entry.freshDelivery = true
            entry.clockStarted = false
            entry.fullscreenAtArrival = root.fullscreen
            const old = entry.row
            entry.row = Object.assign(root.read(entry.object), { row: old.row, tier: old.tier, id: old.id })
            if (entry.row.transient) {
                entry.row.row = 0
                entry.row.id = Logic.uiId(0, wire)
            }
            if (!entry.row.resident) entry.residentInvoked = false
            root.observeActionLabels(entry)
            if (entry.row.urgency === "critical") root.deliver(entry, "critical")
            else if (root.rulesKnown || root.degraded) root.deliver(entry, Logic.deliveryTier(entry.row, root.deliveryRules))
            else { entry.pending = true; entry.deliveryAt = entry.received + 400; root.publish() }
            if (!entry.dirtyAt) entry.dirtyAt = entry.received + 200
            root.scheduleDelivery()
        })
    }
    function closed(wire, object, reason) {
        const entry = entries[wire]
        if (!entry || (object && entry.object !== object)) return
        delete entries[wire]
        const timing = JSON.parse(carry.timing)
        delete timing[wire]
        carry.timing = JSON.stringify(timing)
        if (entry.touchQueued) {
            const old = entry.row
            entry.rev++
            entry.received = Date.now()
            entry.row = Object.assign(read(entry.object), { row: old.row, tier: old.tier, id: old.id })
            if (rulesKnown) entry.row.tier = Logic.deliveryTier(entry.row, rules)
            record(entry)
        } else if (entry.dirtyAt > 0) record(entry)
        if (!entry.row.transient) enqueue({ op: "close", wire: wire, hide: entry.drop || entry.row.tier === "hidden",
            reason: reason === NotificationCloseReason.Expired ? "expired"
                : reason === NotificationCloseReason.Dismissed ? "dismissed"
                : reason === NotificationCloseReason.CloseRequested ? "closed" : "unknown" })
        publish()
        schedule()
        scheduleDelivery()
    }
    function publish() {
        const rows = []
        let fresh = 0
        for (const wire of Object.keys(entries)) {
            const entry = entries[wire]
            if (entry.pending || entry.row.tier === "hidden") continue
            rows.push(Object.assign({}, entry.row, { owner: owner }))
            if (entry.row.tier !== "quiet" && entry.since > seenAt) fresh++
        }
        rows.sort((a, b) => b.id - a.id)
        const text = JSON.stringify(rows)
        if (text !== liveText) {
            liveText = text
            live = rows
        }
        if (!storeReady) unread = fresh
    }

    function schedule() {
        let next = dndUntil > 0 ? dndUntil * 1000 : 0
        const consider = at => { if (at > 0 && (next === 0 || at < next)) next = at }
        for (const wire of Object.keys(entries)) consider(entries[wire].expiresAt)
        for (const row of restored) consider(row.expiresAt)
        if (next === 0) {
            expiry.stop()
            return
        }
        expiry.interval = Math.max(1, Math.min(3600000, next - Date.now()))
        expiry.restart()
    }
    Timer {
        id: expiry
        onTriggered: {
            const now = Date.now()
            for (const wire of Object.keys(root.entries)) {
                const entry = root.entries[wire]
                if (entry && entry.expiresAt > 0 && entry.expiresAt <= now) entry.object.expire()
            }
            if (root.restored.some(row => row.expiresAt <= now)) root.restored = root.restored.filter(row => row.expiresAt > now)
            if (root.dndUntil > 0 && root.dndUntil * 1000 <= now) { root.dnd = false; root.dndUntil = 0 }
            root.schedule()
        }
    }

    function entryOf(id) {
        const wanted = Number(id)
        for (const wire of Object.keys(entries))
            if (entries[wire].row.id === wanted) return entries[wire]
        return null
    }
    function invokeEntry(entry, key) {
        if (!entry) return false
        let action = null
        const list = entry.object.actions
        for (let i = 0; i < list.length; i++) if (list[i].identifier === key) action = list[i]
        if (!action) return false
        if (entry.object.transient !== true && entry.object.hints?.transient !== true)
            enqueue({ op: "action", wire: entry.wire, key: key })
        if (entry.object.resident === true || entry.object.hints?.resident === true) {
            entry.residentInvoked = true
            arm(entry)
        }
        action.invoke()
        return true
    }
    function dismissEntry(entry, keepHistory) {
        if (!entry) return false
        entry.drop = !keepHistory
        entry.object.dismiss()
        return true
    }
    function hideRows(rows) {
        const stored = rows.filter(row => row > 0 && row < Logic.UNSTORED)
        if (storeReady && stored.length) enqueue({ op: "hide", rows: stored })
    }
    function invoke(id, key) { return invokeEntry(entryOf(id), key) }
    function dismiss(ids, keepHistory) {
        const wanted = (ids || []).map(Number), gone = []
        for (const id of wanted) {
            const entry = entryOf(id)
            if (entry) dismissEntry(entry, keepHistory)
            else if (!keepHistory) gone.push(id)
        }
        if (restored.some(row => wanted.includes(row.id))) restored = restored.filter(row => !wanted.includes(row.id))
        hideRows(gone)
    }
    function open(id, keepHistory) {
        const entry = entryOf(id)
        if (!entry) {
            dismiss([id], keepHistory)
            return
        }
        const resident = entry.object.resident === true || entry.object.hints?.resident === true
        if (!resident) entry.drop = !keepHistory
        if (Object.prototype.hasOwnProperty.call(entry.row.actions, "default")) invokeEntry(entry, "default")
        if (!resident && entries[entry.wire] === entry) dismissEntry(entry, keepHistory)
    }
    function dismissAll(keepHistory) {
        for (const wire of Object.keys(entries)) dismissEntry(entries[wire], keepHistory)
        if (restored.length) restored = []
    }
    function clear() {
        if (!storeReady) return
        dismissAll(false)
        enqueue({ op: "clear" })
    }
    function markSeen() {
        seenAt = Date.now()
        enqueue({ op: "seen" })
        publish()
    }
    property bool restoring: false
    function restore() {
        const shown = restored.map(row => row.row)
        if (restoring || !storeReady || !history.some(row => row.tier !== "quiet" && !shown.includes(row.row))) return false
        restoring = true
        ask({ op: "restore", exclude: shown }, data => {
            root.restoring = false
            if (!data || !data.row || !root.storeReady) return
            root.restored = root.restored.concat([Object.assign(Logic.historyRow(data.row),
                { restored: true, actions: {}, expiresAt: Date.now() + Logic.DEFAULT_TIMEOUT })])
            root.schedule()
        })
        return true
    }
    property real modesRevision: 0
    property real gamingRevision: 0
    property bool gamingKnown: false
    function applyModes(modes) {
        if (!modes) return
        if (modes.dndAvailable !== false && (!modesKnown || (modes.revision || 0) >= modesRevision)) {
            modesRevision = modes.revision || 0
            dnd = modes["do-not-disturb"] === true
            dndUntil = dnd && modes.until > 0 ? modes.until : 0
            modesKnown = true
        }
        if (modes.gamingAvailable !== false && (!gamingKnown || (modes.gamingRevision || 0) >= gamingRevision)) {
            gamingRevision = modes.gamingRevision || 0
            gaming = modes.gaming === true
            gamingKnown = true
        }
        savePolicy()
        schedule()
    }
    function savePolicy() {
        carry.policy = JSON.stringify({ rules: rulesKnown ? rules : null, database: databaseId, modes: {
            "do-not-disturb": dnd, until: dndUntil, gaming: gaming, dndAvailable: modesKnown,
            gamingAvailable: gamingKnown, revision: modesRevision, gamingRevision: gamingRevision
        } })
    }
    function readModes() {
        if (!synced) { if (serve) gamingFile.reload(); return }
        ask({ op: "modes" }, data => { if (data) root.applyModes(data) })
    }
    Timer { interval: 30000; repeat: true; running: root.synced; onTriggered: root.readModes() }
    function reloadRules() {
        ask({ op: "classify", items: [] }, data => {
            if (!data) return
            root.setRules(data.rules)
            root.refreshSoon()
        })
    }

    Loader {
        active: root.serve
        sourceComponent: Item {
            IpcHandler {
                target: "notify"
                function list(): string {
                    return JSON.stringify(root.live.map(row => Object.assign({}, row, { owner: root.owner, epoch: root.epoch })))
                }
                function dismiss(id: int, history: string, owner: string): string {
                    if (!root.owner || owner !== root.owner) return "gone"
                    return root.dismissEntry(root.entries[id] || null, history !== "drop") ? "ok" : "gone"
                }
                function dismissAll(history: string): string { root.dismissAll(history !== "drop"); return "ok" }
                function invoke(id: int, key: string, owner: string): string {
                    if (!root.owner || owner !== root.owner) return "gone"
                    return root.invokeEntry(root.entries[id] || null, key) ? "ok" : "gone"
                }
                function restore(): string { return root.restore() ? "ok" : "none" }
                function modes(): string { return Logic.modeNames(root.dnd, root.popupGaming, root.fullscreen).join("\n") }
                function mode(): string { root.readModes(); return root.synced ? "ok" : "pending" }
                function reloadRules(): void { root.reloadRules() }
                function changed(): void { root.refreshSoon() }
            }
            NotificationServer {
                id: server
                keepOnReload: true
                actionsSupported: true
                bodySupported: true
                bodyMarkupSupported: true
                bodyHyperlinksSupported: false
                bodyImagesSupported: false
                imageSupported: false
                actionIconsSupported: false
                inlineReplySupported: false
                persistenceSupported: false
                onNotification: notification => {
                    notification.tracked = true
                    root.adopt(notification)
                }
            }
            Instantiator {
                model: server.trackedNotifications
                delegate: QtObject {
                    required property var modelData
                    property int wire: 0
                    Component.onCompleted: wire = modelData.id
                }
                onObjectAdded: (index, object) => root.adopt(object.modelData)
                onObjectRemoved: (index, object) => root.closed(object.wire, null, -1)
            }
        }
    }
}
