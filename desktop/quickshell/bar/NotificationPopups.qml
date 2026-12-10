pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared
import "NotificationLogic.js" as Logic
import "DockLogic.js" as Dock

PanelWindow {
    id: root
    readonly property var rows: NotificationService.cards
    readonly property var prefs: ShellPrefs.notificationPopups
    readonly property var edges: Logic.popupAnchors(prefs.placement)
    property string drawerOutput: ""
    property bool rolesWaited: false
    readonly property string rolesMode: Logic.popupRoles(Shared.Screens.rolesState,
        true, rolesWaited)
    Timer { interval: 3000; running: root.rolesMode === "wait"; onTriggered: root.rolesWaited = true }
    readonly property string targetOutput: Logic.popupOutput(prefs.screen, Shared.Screens.main ? Shared.Screens.main.name : "",
        (Hypr.monitors.find(m => m.focused) || {}).name || "", Quickshell.screens.map(s => s.name), "", rolesMode)
    readonly property bool atBottom: Logic.popupAtBottom(prefs.placement)
    readonly property bool newestLast: atBottom && prefs.order !== "top"
    readonly property var targetScreen: Quickshell.screens.find(s => s.name === targetOutput) || null
    property var placedOn: null
    function place() {
        placedOn = null
        Qt.callLater(() => { root.placedOn = root.targetScreen })
    }
    onTargetScreenChanged: place()
    readonly property bool fullscreen: Logic.fullscreenOn(Hypr.clients, Hypr.monitors.find(m => m.name === targetOutput))
    Binding { target: NotificationService; property: "fullscreen"; value: root.fullscreen }
    readonly property var visibleRows: Logic.popupRows(rows, fullscreen, prefs.placement, prefs.order)
    readonly property var suppressionState: ({
        gaming: NotificationService.popupGaming,
        dnd: NotificationService.dnd || NotificationService.modesHeld,
        fullscreen: root.fullscreen
    })

    property real nowTick: Date.now()

    property bool ready: false
    property bool expanded: false
    property string openDeck: ""
    property var cardData: Object.create(null)
    property var cardJson: Object.create(null)
    property var keyIndices: new Map()
    property var heights: Object.create(null)
    property var widths: Object.create(null)
    property var leaving: Object.create(null)
    property var departures: Object.create(null)
    property int leavingCount: 0
    property string arrivingKey: ""
    property real animationFloorHeight: 0

    readonly property real travel: Shared.DesktopStyle.px(24)
    readonly property int travelSign: atBottom ? 1 : -1
    property real t: 1
    property var was: Object.create(null)
    property real deckWasHeight: 0
    property int sceneDuration: Shared.DesktopStyle.toastIn
    property bool jumping: false

    ListModel { id: cardKeys }
    property var maskRegions: []
    property var regionByKey: new Map()
    property int maskBatchDepth: 0
    property bool maskDirty: false
    property bool maskFlushQueued: false
    property int maskRebuildCount: 0

    readonly property int leftDockInset: ShellLayout.dockEdgeClearanceFor(targetOutput, "left")
    readonly property int rightDockInset: ShellLayout.dockEdgeClearanceFor(targetOutput, "right")
    readonly property bool sideDock: leftDockInset > 0 || rightDockInset > 0
    readonly property bool clampCenter: sideDock && !edges.left && !edges.right && screen !== null
    readonly property int edgeGap: Shared.DesktopStyle.space2
    readonly property int maxWindowWidth: screen && sideDock
        ? Math.min(Shared.DesktopStyle.cardWide, Math.max(edgeGap, screen.width - leftDockInset - rightDockInset - 2 * edgeGap))
        : Shared.DesktopStyle.cardWide
    readonly property int maxWindowHeight: screen
        ? Math.max(Shared.DesktopStyle.px(160), screen.height - PanelStyle.topChromeHeight - PanelStyle.bottomChromeHeight - 2 * edgeGap)
        : Shared.DesktopStyle.px(700)

    property var layout: ({ decks: [], placements: Object.create(null), height: 0, width: 0 })
    property var placements: Object.create(null)

    function refreshLayout() {
        const nextLayout = Logic.deckLayout(visibleRows || [], {
            expanded: expanded,
            openDeck: openDeck,
            peek: Shared.DesktopStyle.px(Logic.DECK_PEEK),
            shrink: Logic.DECK_SHRINK,
            visibleCount: Logic.DECK_VISIBLE,
            gap: Shared.DesktopStyle.space2,
            deckGap: Shared.DesktopStyle.space3,
            atBottom: atBottom,
            order: prefs.order,
            defaultHeight: Shared.DesktopStyle.px(76),
            defaultWidth: Math.min(Shared.DesktopStyle.cardDefault, maxWindowWidth),
            heightOf: key => heights[key] || Shared.DesktopStyle.px(76),
            widthOf: key => Math.min(maxWindowWidth, widths[key] || Shared.DesktopStyle.cardDefault)
        })
        const nextPlacements = Object.create(null)
        const base = nextLayout.placements
        for (const k in base) nextPlacements[k] = base[k]
        for (const key in leaving) if (departures[key]) nextPlacements[key] = departures[key]
        layout = nextLayout
        placements = nextPlacements
    }

    readonly property real deckHeight: t >= 1 ? layout.height : deckWasHeight + (layout.height - deckWasHeight) * t

    function beginMaskBatch() {
        maskBatchDepth += 1
    }

    function endMaskBatch() {
        if (maskBatchDepth > 0) maskBatchDepth -= 1
        if (maskBatchDepth === 0 && maskDirty) flushMaskRegions()
    }

    function scheduleMaskRebuild() {
        maskDirty = true
        if (maskBatchDepth > 0 || maskFlushQueued) return
        maskFlushQueued = true
        Qt.callLater(flushMaskRegions)
    }

    function flushMaskRegions() {
        maskFlushQueued = false
        if (!maskDirty) return
        maskDirty = false
        const out = []
        regionByKey.forEach(reg => { if (reg) out.push(reg) })
        maskRegions = out
        maskRebuildCount += 1
    }

    function noteRegionAdded(item) {
        if (!item || !item.inputRegion) return
        regionByKey.set(item.cardKey, item.inputRegion)
        scheduleMaskRebuild()
    }

    function noteRegionRemoved(item) {
        if (!item) return
        if (regionByKey.get(item.cardKey) === item.inputRegion) {
            regionByKey.delete(item.cardKey)
        }
        scheduleMaskRebuild()
    }

    function appendCardKey(key) {
        if (keyIndices.has(key)) return
        const idx = cardKeys.count
        keyIndices.set(key, idx)
        arrivingKey = key
        cardKeys.append({ cardKey: key, rev: 1 })
        arrivingKey = ""
    }

    function removeCardKeys(removeSet) {
        const count = cardKeys.count
        if (count === 0) return
        let removeCount = 0
        for (let i = 0; i < count; i++) {
            if (removeSet[cardKeys.get(i).cardKey]) removeCount += 1
        }
        if (removeCount === 0) return
        beginMaskBatch()
        try {
            if (removeCount === count) {
                cardKeys.clear()
                keyIndices = new Map()
                regionByKey.clear()
                maskDirty = true
            } else {
                let i = count - 1
                while (i >= 0) {
                    if (!removeSet[cardKeys.get(i).cardKey]) {
                        i -= 1
                        continue
                    }
                    const runEnd = i
                    while (i > 0 && removeSet[cardKeys.get(i - 1).cardKey]) i -= 1
                    cardKeys.remove(i, runEnd - i + 1)
                    i -= 1
                }
                const map = new Map()
                for (let j = 0; j < cardKeys.count; j++) map.set(cardKeys.get(j).cardKey, j)
                keyIndices = map
            }
        } finally {
            endMaskBatch()
        }
    }

    function at(key) {
        return Logic.deckAt(was[key], placements[key], t)
    }

    function snapshot() {
        const snap = Object.create(null)
        for (const key in placements) {
            const cur = at(key)
            snap[key] = { y: cur.y, height: cur.height, width: cur.width, scale: cur.scale, opacity: cur.opacity }
        }
        return snap
    }

    function retarget(snap, deckNow, duration) {
        const dur = duration !== undefined ? duration : Shared.DesktopStyle.toastIn
        deckWasHeight = deckNow
        was = snap
        sceneDuration = dur
        refreshLayout()
        animationFloorHeight = Math.max(deckNow, layout.height)
        if (dur <= 0 || !Shared.DesktopStyle.motion) {
            sceneRun.stop()
            jumping = true
            t = 1
            jumping = false
            animationFloorHeight = 0
            finishLeaving()
            return
        }
        t = 0
        sceneRun.restart()
    }

    property bool resizeQueued: false

    function flushResize() {
        resizeQueued = false
        if (!ready) return
        const snap = snapshot()
        const deckNow = deckHeight
        retarget(snap, deckNow, expanded ? Shared.DesktopStyle.toastIn : Shared.DesktopStyle.toastOut)
    }

    function noteSize(key, w, h) {
        if (!(w > 0) || !(h > 0)) return
        const dw = Math.abs((widths[key] || 0) - w) >= 0.5
        const dh = Math.abs((heights[key] || 0) - h) >= 0.5
        if (!dw && !dh) return
        if (dw) widths[key] = w
        if (dh) heights[key] = h
        if (key === arrivingKey) return
        if (!resizeQueued) {
            resizeQueued = true
            Qt.callLater(flushResize)
        }
    }

    function enterDeck(deckKey) {
        collapseGrace.stop()
        if (expanded && openDeck === deckKey) return
        beginMaskBatch()
        try {
            const snap = snapshot()
            const deckNow = deckHeight
            let tuck = null
            const prevDecks = layout.decks || []
            for (let i = 0; i < prevDecks.length; i++) {
                if (prevDecks[i].key === deckKey && prevDecks[i].rows.length > 0) {
                    const lastVis = prevDecks[i].rows[Math.min(prevDecks[i].rows.length - 1, Logic.DECK_VISIBLE - 1)]
                    const lastKey = Logic.popupKey(lastVis)
                    const ref = snap[lastKey] || placements[lastKey]
                    if (ref) tuck = { y: ref.y, height: ref.height, width: ref.width, scale: ref.scale, opacity: 0 }
                    break
                }
            }
            expanded = true
            openDeck = deckKey
            refreshLayout()
            const nextPlacements = layout.placements
            let added = false
            const decks = layout.decks || []
            for (let i = 0; i < decks.length; i++) {
                if (decks[i].key !== deckKey) continue
                const items = decks[i].rows
                for (let r = 0; r < items.length; r++) {
                    const k = Logic.popupKey(items[r])
                    if (!keyIndices.has(k) && nextPlacements[k] && !nextPlacements[k].hidden) {
                        const pl = nextPlacements[k]
                        snap[k] = tuck
                            ? { y: tuck.y, height: tuck.height, width: tuck.width, scale: tuck.scale, opacity: 0 }
                            : { y: pl.y, height: pl.height, width: pl.width, scale: pl.scale, opacity: 0 }
                        appendCardKey(k)
                        added = true
                    }
                }
                break
            }
            if (added) refreshLayout()
            retarget(snap, deckNow, Shared.DesktopStyle.toastIn)
        } finally {
            endMaskBatch()
        }
    }

    function leaveDeck() {
        collapseGrace.restart()
    }

    function pointerEnteredSlot(deckKey, deckSize) {
        if (deckSize > 1) enterDeck(deckKey)
        else if (expanded && !collapseGrace.running) leaveDeck()
    }

    function pointerLeftSlot() {
        if (expanded) leaveDeck()
    }

    function collapseDecks() {
        if (!expanded) return
        beginMaskBatch()
        try {
            const snap = snapshot()
            const deckNow = deckHeight
            expanded = false
            openDeck = ""
            refreshLayout()
            pruneHiddenKeys()
            retarget(snap, deckNow, Shared.DesktopStyle.toastOut)
        } finally {
            endMaskBatch()
        }
    }

    function pruneHiddenKeys() {
        const toDrop = Object.create(null)
        let any = false
        const pl = placements
        for (let i = 0; i < cardKeys.count; i++) {
            const k = cardKeys.get(i).cardKey
            if (!leaving[k] && (!pl[k] || pl[k].hidden === true)) {
                toDrop[k] = true
                any = true
            }
        }
        if (any) removeCardKeys(toDrop)
    }

    function finishLeaving() {
        beginMaskBatch()
        try {
            const keys = Object.keys(leaving)
            if (keys.length) {
                const toDrop = Object.create(null)
                for (let i = 0; i < keys.length; i++) {
                    const key = keys[i]
                    toDrop[key] = true
                    delete cardData[key]
                    delete cardJson[key]
                    delete heights[key]
                    delete widths[key]
                }
                removeCardKeys(toDrop)
                leaving = Object.create(null)
                departures = Object.create(null)
                leavingCount = 0
                departureDeadline.stop()
                refreshLayout()
            }
            pruneHiddenKeys()
        } finally {
            endMaskBatch()
        }
    }

    function finishDeparted() {
        const now = Date.now()
        const keys = Object.keys(departures)
        let waiting = false
        let changed = false
        const toDrop = Object.create(null)
        const nextLeaving = Object.assign(Object.create(null), leaving)
        const nextDepartures = Object.assign(Object.create(null), departures)
        for (let i = 0; i < keys.length; i++) {
            const key = keys[i]
            if (nextDepartures[key].until <= now) {
                toDrop[key] = true
                delete cardData[key]
                delete cardJson[key]
                delete heights[key]
                delete widths[key]
                delete nextLeaving[key]
                delete nextDepartures[key]
                changed = true
            } else {
                waiting = true
            }
        }
        if (changed) {
            removeCardKeys(toDrop)
            leaving = nextLeaving
            departures = nextDepartures
            leavingCount = Object.keys(leaving).length
            refreshLayout()
        }
        if (waiting) departureDeadline.restart()
    }

    function syncRows() {
        beginMaskBatch()
        try {
            nowTick = Date.now()
            const incoming = visibleRows || []
            const nextByKey = Object.create(null)
            for (let i = 0; i < incoming.length; i++) {
                nextByKey[Logic.popupKey(incoming[i])] = incoming[i]
            }

            const snap = snapshot()
            const deckNow = deckHeight
            const arrived = []
            const arrivedSet = Object.create(null)
            const departed = []
            const dropImmediate = Object.create(null)
            let suppressedDropCount = 0
            let hiddenDropCount = 0
            let changedData = false

            const nextLeaving = Object.assign(Object.create(null), leaving)
            const nextDepartures = Object.assign(Object.create(null), departures)
            const remainingCount = incoming.length
            const sup = suppressionState

            const trackedKeys = Object.keys(cardData)
            for (let i = 0; i < trackedKeys.length; i++) {
                const key = trackedKeys[i]
                if (nextByKey[key]) continue
                const row = cardData[key]
                const suppressed = Logic.popupSuppressed(row, sup)
                const uninstantiated = !keyIndices.has(key)
                if (suppressed || uninstantiated) {
                    dropImmediate[key] = true
                    if (suppressed) suppressedDropCount += 1
                    else hiddenDropCount += 1
                    if (nextLeaving[key]) {
                        delete nextLeaving[key]
                        delete nextDepartures[key]
                    }
                } else if (!nextLeaving[key]) {
                    nextLeaving[key] = true
                    const from = snap[key] || placements[key] || { y: 0, height: Shared.DesktopStyle.px(76), width: Shared.DesktopStyle.cardDefault, scale: 1, opacity: 1 }
                    const oldPlace = placements[key]
                    nextDepartures[key] = {
                        y: from.y + travelSign * travel,
                        height: from.height,
                        width: from.width,
                        scale: from.scale,
                        opacity: 0,
                        z: 0,
                        front: remainingCount === 0,
                        hidden: oldPlace ? oldPlace.hidden === true : false,
                        leaving: true,
                        until: Date.now() + Math.max(1, Shared.DesktopStyle.toastOut)
                    }
                    departed.push(key)
                }
            }

            for (let i = 0; i < incoming.length; i++) {
                const row = incoming[i]
                const key = Logic.popupKey(row)
                const serialized = JSON.stringify(row)
                const existed = cardData[key] !== undefined
                if (nextLeaving[key]) {
                    delete nextLeaving[key]
                    delete nextDepartures[key]
                    changedData = true
                }
                if (!existed || cardJson[key] !== serialized) {
                    cardData[key] = row
                    cardJson[key] = serialized
                    const idx = keyIndices.get(key)
                    if (idx !== undefined) {
                        cardKeys.setProperty(idx, "rev", cardKeys.get(idx).rev + 1)
                    }
                    changedData = true
                }
                if (!existed) {
                    arrived.push(key)
                    arrivedSet[key] = true
                }
            }

            const dropCount = suppressedDropCount + hiddenDropCount
            if (dropCount > 0) {
                for (const key in dropImmediate) {
                    delete cardData[key]
                    delete cardJson[key]
                    delete heights[key]
                    delete widths[key]
                }
                removeCardKeys(dropImmediate)
            }

            leaving = nextLeaving
            departures = nextDepartures
            leavingCount = Object.keys(leaving).length
            if (leavingCount === 0) departureDeadline.stop()

            refreshLayout()
            if (expanded && openDeck !== "") {
                let stillMulti = false
                const decks = layout.decks || []
                for (let i = 0; i < decks.length; i++) {
                    if (decks[i].key === openDeck && decks[i].rows.length > 1) { stillMulti = true; break }
                }
                if (!stillMulti) {
                    expanded = false
                    openDeck = ""
                    refreshLayout()
                }
            }

            let addedDelegate = false
            const basePlacements = layout.placements
            for (let i = 0; i < incoming.length; i++) {
                const key = Logic.popupKey(incoming[i])
                const pl = basePlacements[key]
                if (pl && !pl.hidden && !keyIndices.has(key)) {
                    appendCardKey(key)
                    addedDelegate = true
                    if (!arrivedSet[key]) {
                        snap[key] = { y: pl.y, height: pl.height, width: pl.width, scale: pl.scale, opacity: 0 }
                    }
                }
            }
            pruneHiddenKeys()
            if (addedDelegate) refreshLayout()

            if (incoming.length === 0 && leavingCount === 0) {
                sceneRun.stop()
                departureDeadline.stop()
                collapseGrace.stop()
                animationFloorHeight = 0
                jumping = true
                t = 1
                jumping = false
                was = Object.create(null)
                expanded = false
                openDeck = ""
                pruneHiddenKeys()
                return
            }

            if (!arrived.length && !departed.length && dropCount === 0 && !changedData && !addedDelegate) return

            let visibleArrivedCount = 0
            const landingMap = placements
            for (let i = 0; i < arrived.length; i++) {
                const key = arrived[i]
                const land = landingMap[key]
                if (!land || land.hidden) continue
                visibleArrivedCount += 1
                snap[key] = {
                    y: land.y + travelSign * travel,
                    height: land.height,
                    width: land.width,
                    scale: land.scale,
                    opacity: 0
                }
            }

            if (visibleArrivedCount === 0 && departed.length === 0 && !addedDelegate) {
                if (suppressedDropCount > 0 && leavingCount === 0) {
                    retarget(snap, deckNow, 0)
                }
                return
            }

            if (visibleArrivedCount > 0 || departed.length > 0 || addedDelegate) {
                const dur = visibleArrivedCount > 0 ? Shared.DesktopStyle.toastIn : Shared.DesktopStyle.toastOut
                retarget(snap, deckNow, dur)
                if (departed.length > 0 && Shared.DesktopStyle.toastOut > 0 && !departureDeadline.running) {
                    departureDeadline.restart()
                }
            }
        } finally {
            endMaskBatch()
        }
    }

    onVisibleRowsChanged: if (ready) syncRows()
    onSuppressionStateChanged: if (ready) syncRows()
    onMaxWindowWidthChanged: if (ready) refreshLayout()
    onAtBottomChanged: {
        if (!ready) return
        const snap = snapshot()
        retarget(snap, deckHeight, Shared.DesktopStyle.toastIn)
    }

    NumberAnimation {
        id: sceneRun
        target: root
        property: "t"
        from: 0
        to: 1
        duration: Math.max(1, root.sceneDuration)
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Shared.DesktopStyle.easeOut
        onFinished: {
            root.animationFloorHeight = 0
            root.finishLeaving()
        }
    }

    Timer {
        id: collapseGrace
        interval: 120
        onTriggered: root.collapseDecks()
    }

    Timer {
        id: departureDeadline
        interval: Math.max(1, Shared.DesktopStyle.toastOut)
        onTriggered: root.finishDeparted()
    }

    screen: targetScreen
    visible: (visibleRows.length > 0 || leavingCount > 0) && !NotificationService.popupGaming && targetScreen !== null && placedOn === targetScreen && !Logic.popupHiddenByDrawer(drawerOutput, targetOutput)

    anchors {
        top: root.edges.top; bottom: root.edges.bottom
        left: root.edges.left || root.clampCenter; right: root.edges.right
    }
    margins {
        top: root.edges.top ? PanelStyle.topChromeHeight + root.edgeGap : 0
        bottom: root.edges.bottom ? PanelStyle.bottomChromeHeight + root.edgeGap : 0
        left: root.clampCenter ? Dock.cardLeft(root.screen.width / 2, root.implicitWidth, root.screen.width,
            root.leftDockInset + root.edgeGap, root.rightDockInset + root.edgeGap)
            : root.edges.left ? root.leftDockInset + root.edgeGap : 0
        right: root.edges.right ? root.rightDockInset + root.edgeGap : 0
    }
    implicitWidth: maxWindowWidth
    implicitHeight: Math.min(Math.max(Shared.DesktopStyle.px(1), Math.ceil(Math.max(root.layout.height, root.animationFloorHeight))), maxWindowHeight)
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    mask: Region { regions: root.maskRegions }
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-notification-popups"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    Component.onCompleted: {
        ready = true
        place()
        syncRows()
    }

    Flickable {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: Math.max(height, Math.ceil(root.deckHeight))
        boundsBehavior: Flickable.StopAtBounds
        property bool pinned: true
        property bool jump: false
        function toNewest() {
            if (!jump && !pinned) return
            jump = false
            contentY = Logic.popupNewestY(root.newestLast, contentHeight, height)
            pinned = true
        }
        function follow() { jump = true; Qt.callLater(toNewest) }
        onContentYChanged: {
            if (!jump) pinned = Logic.popupPinned(root.newestLast, contentY, contentHeight, height, Shared.DesktopStyle.space1)
        }
        onContentHeightChanged: Qt.callLater(toNewest)
        onHeightChanged: Qt.callLater(toNewest)
        Connections {
            target: root
            function onNewestLastChanged() { scroll.follow() }
            function onVisibleChanged() { if (root.visible) scroll.follow() }
        }

        Item {
            id: stage
            width: scroll.width
            height: scroll.contentHeight

            Repeater {
                id: cardRepeater
                model: cardKeys
                onItemAdded: (index, item) => root.noteRegionAdded(item)
                onItemRemoved: (index, item) => root.noteRegionRemoved(item)

                Item {
                    id: slot
                    required property string cardKey
                    required property int rev
                    readonly property var modelData: {
                        const _ = rev
                        return root.cardData[cardKey] || ({})
                    }
                    readonly property var place: root.placements[cardKey] || ({
                        y: 0, height: Shared.DesktopStyle.px(76), width: Shared.DesktopStyle.cardDefault,
                        scale: 1, opacity: 0, z: 0, front: true, hidden: true, deckKey: "", deckSize: 1
                    })
                    readonly property var cur: root.at(cardKey)
                    readonly property bool isLeaving: !!root.leaving[cardKey]
                    readonly property bool deckOpen: root.expanded && (root.openDeck === "" || root.openDeck === place.deckKey)
                    readonly property real cardW: Math.min(stage.width, cur.width > 0 ? cur.width : place.width)
                    readonly property bool maskActive: Logic.cardMaskActive(isLeaving, place.hidden, opacity)
                    readonly property var maskBox: maskActive
                        ? Logic.cardMaskRect(x, y - scroll.contentY, width, height, scale, root.newestLast, scroll.width, scroll.height)
                        : ({ x: 0, y: 0, width: 0, height: 0 })
                    readonly property Region inputRegion: slotRegion

                    x: Logic.toastX(root.prefs.placement, stage.width, cardW)
                    y: cur.y
                    z: place.z
                    width: cardW
                    height: cur.height > 0 ? cur.height : place.height
                    scale: cur.scale
                    opacity: place.hidden && !isLeaving ? 0 : cur.opacity
                    transformOrigin: root.newestLast ? Item.Bottom : Item.Top
                    enabled: maskActive

                    Region {
                        id: slotRegion
                        x: slot.maskBox.x
                        y: slot.maskBox.y
                        width: slot.maskBox.width
                        height: slot.maskBox.height
                    }

                    HoverHandler {
                        id: slotHover
                        onHoveredChanged: {
                            if (hovered) root.pointerEnteredSlot(slot.place.deckKey, slot.place.deckSize)
                            else root.pointerLeftSlot()
                        }
                    }

                    NotificationBody {
                        id: bodyCard
                        anchors.fill: parent
                        notification: slot.modelData
                        live: true
                        compact: true
                        popup: true
                        ids: Logic.popupIds(slot.modelData)
                        count: slot.modelData.count || 1
                        now: root.nowTick
                        obscured: !slot.deckOpen && !slot.place.front
                        instantFade: root.jumping
                        showActions: slot.deckOpen || slot.place.front
                        maxToastWidth: root.maxWindowWidth
                        baseToastWidth: Math.min(Shared.DesktopStyle.cardDefault, root.maxWindowWidth)
                        drawnWidth: slot.width
                        drawnHeight: slot.height

                        onTargetWidthChanged: root.noteSize(slot.cardKey, targetWidth, targetHeight)
                        onTargetHeightChanged: root.noteSize(slot.cardKey, targetWidth, targetHeight)
                        Component.onCompleted: root.noteSize(slot.cardKey, targetWidth, targetHeight)
                    }
                }
            }
        }
    }
}
