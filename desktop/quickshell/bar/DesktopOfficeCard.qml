pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared
import "OfficeScene.js" as Scene
import "OfficeSprites.js" as Sprites

Rectangle {
    id: root
    required property bool actionsEnabled
    required property bool editing
    required property int lockInset
    required property bool exposed
    required property var targetScreen
    required property rect cardBounds

    readonly property int inset: Shared.DesktopStyle.px(8)
    readonly property bool motionAllowed: visible && Shared.DesktopStyle.motion
        && DesktopData.controls.mode !== "game" && !OfficeData.stale
    readonly property bool animate: motionAllowed && exposed
    readonly property bool interactive: visible && actionsEnabled
    readonly property int agentCount: OfficeData.agents.length
    readonly property int waitingCount: OfficeData.agents.filter(agent => agent.state === "waiting").length
    readonly property int activeCount: OfficeData.agents.filter(agent => agent.state !== "idle" && agent.state !== "waiting").length
    readonly property string activeNet: {
        const hit = OfficeData.agents.find(agent => !!agent.net)
        return hit ? hit.net : ""
    }
    readonly property bool anyNetwork: activeNet !== ""
    readonly property int projectCount: {
        const set = new Set()
        for (const agent of OfficeData.agents) if (agent.label) set.add(agent.label)
        return Math.max(1, Math.min(6, set.size || 2))
    }

    property var layoutState: null
    property var plan: Scene.layout(168, 128, 0)
    property var lastPlan: null
    property var rows: []
    property var chat: null
    property var mascot: null
    property var episode: null
    property var activity: null
    property bool shuttersClosed: false
    property int lampOverride: -1
    property int cadence: 0
    property bool ambientMotion: false
    property bool effectsMotion: false
    property real pausedAt: 0
    property real walkAt: Date.now()
    property real sampledAt: walkAt
    property real effectAt: sampledAt
    property real ambientAt: 0
    property int ambientElapsed: 0
    property bool deskPhase: false
    property bool slowPhase: false
    property bool walkPhase: false
    property string selectedId: ""
    readonly property var selectedAgent: OfficeData.agents.find(agent => agent.id === selectedId) ?? null
    readonly property var selectedParent: selectedAgent?.parent
        ? OfficeData.agents.find(agent => agent.id === selectedAgent.parent) ?? null : null
    readonly property var selectedChildren: selectedAgent
        ? OfficeData.agents.filter(agent => agent.parent === selectedId) : []
    readonly property bool showDetails: interactive && selectedAgent !== null
    property string hoverId: ""
    property bool hintReady: false
    property real hintAt: 0
    readonly property var hoveredAgent: OfficeData.agents.find(agent => agent.id === hoverId) ?? null
    property var spritePalette: null
    property url floorArt: ""
    property string renderedArtKey: ""

    readonly property var palette: {
        const colors = {
            background: Colors.background, darkBackground: Colors.darkBackground,
            windowBackground: Colors.windowBackground, lightBackground: Colors.lightBackground,
            selection: Colors.selection, foreground: Colors.foreground, dim: Colors.dim,
            muted: Colors.muted, accent: Colors.accent, blue: Colors.blue, cyan: Colors.cyan,
            green: Colors.green, yellow: Colors.yellow, red: Colors.red, magenta: Colors.magenta,
            statusAvailable: Colors.statusAvailable, statusWarning: Colors.statusWarning,
            claudeBrand: Shared.Palette.claudeBrand
        }
        for (const role of Object.keys(colors)) colors[role] = String(colors[role])
        return colors
    }
    readonly property string paletteKey: JSON.stringify(palette)
    readonly property var sky: Scene.skyState(Shared.WeatherData.forecast, Shared.WeatherData.clock, Sprites.daylight(palette))
    readonly property string skyKey: sky.key
    readonly property bool isNightSky: sky.isNight
    readonly property bool lampLit: lampOverride < 0 ? isNightSky : lampOverride === 1
    readonly property bool coffeeBrewing: rows.some(row => row && row.goal === "coffee" && !row.walk)
    readonly property string propEffect: episode?.id ?? ""
    readonly property bool needsAnimation: Scene.needsAnimation(rows, chat, episode, sampledAt, activity, mascot)
    readonly property int captionGap: Shared.DesktopStyle.px(3)
    readonly property int captionFont: Math.max(Shared.DesktopStyle.px(7),
        Math.min(Shared.DesktopStyle.px(11), Math.round(plan.scale * Shared.DesktopStyle.px(5))))
    readonly property int captionHeight: captionFont + Shared.DesktopStyle.px(4)
    readonly property var positions: Scene.positionedRows(rows, walkAt)
    readonly property var mascotPos: Scene.mascotPosition(mascot, walkAt)
    readonly property var segments: Scene.connections(positions, activity, plan)
    readonly property var packets: segments.filter(segment => segment.until > sampledAt)
    readonly property var waitingPositions: positions.filter(position => position.row.agent.state === "waiting")
    readonly property var hudObstacle: [{
        x: Math.max(0, hudPill.x - deck.x - Shared.DesktopStyle.px(2)),
        y: Math.max(0, hudPill.y - deck.y - Shared.DesktopStyle.px(2)),
        width: hudPill.width + Shared.DesktopStyle.px(4),
        height: hudPill.height + Shared.DesktopStyle.px(4)
    }]
    readonly property var captions: Scene.captions(positions, activity, plan, selectedId || hoverId,
        sampledAt, captionFont, captionHeight, captionGap, Shared.DesktopStyle.px(156), hudObstacle)

    radius: Shared.DesktopStyle.radiusCard
    color: Colors.darkBackground
    clip: false

    function roleColor(role: string): color {
        switch (role) {
        case "claudeBrand": return Shared.Palette.claudeBrand
        case "blue": return Colors.blue
        case "cyan": return Colors.cyan
        case "magenta": return Colors.magenta
        case "green": return Colors.green
        case "yellow": return Colors.yellow
        case "red": return Colors.red
        default: return Colors.accent
        }
    }

    function stateTone(state: string): color {
        switch (state) {
        case "running": return Colors.green
        case "reading": return Colors.blue
        case "waiting": return Colors.statusWarning
        case "thinking": return Colors.magenta
        case "writing": return Colors.cyan
        default: return Colors.muted
        }
    }

    function refreshArt() {
        if (!visible || !layoutState) return
        const colorKey = paletteKey
        const meta = {shutters: shuttersClosed, nightLamp: lampLit, projects: projectCount}
        const key = [colorKey, plan.key, plan.capacity, sky.key, Number(shuttersClosed), Number(lampLit), projectCount].join("|")
        if (key === renderedArtKey) return
        const colors = palette
        floorArt = Sprites.room(colors, plan, key, Scene.station, sky, meta)
        if (spritePalette?.key !== colorKey) spritePalette = {colors, key: colorKey}
        renderedArtKey = key
    }

    function updateLayout(now: real) {
        const width = Math.max(1, Math.floor(sceneView.width))
        const height = Math.max(1, Math.floor(sceneView.height))
        layoutState = Scene.selectLayout(width, height, agentCount, layoutState, now)
        if (plan.key !== layoutState.plan.key) plan = layoutState.plan
        layoutUpgrade.stop()
        if (Number.isFinite(layoutState.upgradeAt)) {
            layoutUpgrade.interval = Math.max(1, Math.ceil(layoutState.upgradeAt - now))
            layoutUpgrade.start()
        }
    }

    function resizeScene() {
        if (editing || resizeDelay.running) resizeDelay.restart()
        else Qt.callLater(root.synchronize)
    }

    function refreshTiming(now: real) {
        deadlineTimer.stop()
        if (!animate) {
            cadence = 0
            ambientMotion = false
            effectsMotion = false
            return
        }
        const timing = Scene.schedule(rows, chat, episode, now, activity, mascot)
        cadence = timing.interval
        if (timing.ambient && !ambientMotion) ambientElapsed = 0
        ambientMotion = timing.ambient
        effectsMotion = timing.effects
        if (Number.isFinite(timing.deadline)) {
            deadlineTimer.interval = Math.max(20, Math.ceil(timing.deadline - now) + 12)
            deadlineTimer.start()
        }
    }

    function advance() {
        if (!animate) return
        const now = Date.now()
        walkAt = now
        sampledAt = now
        if (effectsMotion) effectAt = now
        if (episode && episode.end <= now) episode = null
        const result = Scene.advance(rows, plan, now, chat)
        rows = result.rows
        mascot = Scene.advanceMascot(mascot, rows, plan, now, true)
        if (result.chat && chat !== result.chat) {
            ambientAt = result.chat.start
            ambientElapsed = 0
        }
        chat = result.chat
        refreshTiming(now)
    }

    function synchronize() {
        if (!visible || sceneView.width <= 0 || sceneView.height <= 0) return
        const now = Date.now()
        if (!resizeDelay.running || !layoutState || plan.capacity < agentCount) updateLayout(now)
        const changedPlan = lastPlan?.key !== plan.key
        if (!motionAllowed) {
            rows = Scene.settle(rows, lastPlan ?? plan, now)
            mascot = Scene.settleMascot(mascot, plan)
            chat = null
            pausedAt = 0
            sampledAt = now
        } else if (animate && pausedAt) {
            const delay = Math.max(0, now - pausedAt)
            rows = Scene.pauseOffset(rows, delay)
            mascot = Scene.pauseMascot(mascot, delay)
            if (chat) {
                chat = Object.assign({}, chat, {start: chat.start + delay, end: chat.end + delay})
                ambientAt += delay
            }
            pausedAt = 0
        }
        const time = animate ? now : sampledAt
        activity = OfficeData.snapshot ? Scene.updateActivity(activity, OfficeData.agents, now, animate) : null
        if (animate) effectAt = now
        rows = Scene.place(rows, OfficeData.agents, plan, lastPlan, time, animate)
        mascot = Scene.advanceMascot(mascot, rows, plan, time, animate)
        lastPlan = plan
        if (changedPlan) chat = null
        if (animate) advance()
        else refreshTiming(time)
        refreshArt()
        if (selectedId && !selectedAgent) selectedId = ""
        if (hoverId && !hoveredAgent) clearHover()
    }

    function clearHover() {
        hoverId = ""
        hintReady = false
        hintDelay.stop()
    }

    function setHover(id: string, hovering: bool) {
        if (!hovering) {
            if (hoverId === id) clearHover()
            return
        }
        hoverId = id
        hintReady = false
        hintDelay.restart()
    }

    function activate(agent: var) {
        if (!interactive || showDetails || !agent) return
        clearHover()
        selectedId = agent.id
    }

    function goToTerminal(agent: var) {
        if (!interactive || agent?.kind !== "interactive" || !OfficeData.canOpenTerminal) return
        const id = agent.id
        selectedId = ""
        clearHover()
        Qt.callLater(() => { if (root.interactive) OfficeData.openAgent(id) })
    }

    function playProp(id: string) {
        if (!interactive || showDetails) return
        const now = Date.now()
        if (id === "window") {
            shuttersClosed = !shuttersClosed
            refreshArt()
        } else if (id === "lamp") {
            lampOverride = lampLit ? 0 : 1
            refreshArt()
        } else if (id === "coffee" && animate) {
            rows = Scene.summonCoffee(rows, plan, now)
        }
        if (!animate) return
        episode = {id, end: now + 1800}
        refreshTiming(now)
    }

    onInteractiveChanged: if (!interactive) { selectedId = ""; clearHover() }
    onAnimateChanged: {
        if (animate) Qt.callLater(root.synchronize)
        else {
            pausedAt = walkAt
            episode = null
            refreshTiming(sampledAt)
            Qt.callLater(root.synchronize)
        }
    }
    onMotionAllowedChanged: Qt.callLater(root.synchronize)
    onPaletteKeyChanged: Qt.callLater(root.refreshArt)
    onSkyKeyChanged: Qt.callLater(root.refreshArt)
    onIsNightSkyChanged: { lampOverride = -1; Qt.callLater(root.refreshArt) }
    onProjectCountChanged: Qt.callLater(root.refreshArt)
    onVisibleChanged: {
        activity = null
        if (visible) Qt.callLater(root.synchronize)
        else {
            layoutUpgrade.stop()
            resizeDelay.stop()
        }
    }
    Component.onCompleted: Qt.callLater(root.synchronize)
    Connections {
        target: OfficeData
        function onSnapshotChanged() {
            Qt.callLater(root.synchronize)
            if (root.hintReady) root.hintAt = Date.now()
        }
    }

    Timer {
        interval: Math.max(1, root.cadence)
        repeat: true
        running: root.animate && root.cadence > 0
        onTriggered: {
            const tick = root.cadence
            if (tick === 170) {
                root.walkAt = Date.now()
                root.walkPhase = !root.walkPhase
            }
            if (tick === 340 || (tick === 170 && !root.walkPhase)) root.deskPhase = !root.deskPhase
            if (root.ambientMotion) {
                root.ambientElapsed += tick
                if (root.ambientElapsed >= 500) {
                    root.ambientElapsed -= 500
                    if (root.chat) root.ambientAt += 500
                    if (root.effectsMotion) root.effectAt = Date.now()
                    root.slowPhase = !root.slowPhase
                }
            }
        }
    }
    Timer { id: deadlineTimer; onTriggered: Qt.callLater(root.advance) }
    Timer { id: layoutUpgrade; onTriggered: Qt.callLater(root.synchronize) }
    Timer { id: resizeDelay; interval: 150; onTriggered: Qt.callLater(root.synchronize) }
    Timer {
        id: hintDelay
        interval: 320
        onTriggered: {
            if (!root.interactive || !root.hoveredAgent || root.showDetails) return
            root.hintAt = Date.now()
            root.hintReady = true
        }
    }
    Timer {
        interval: 1000
        repeat: true
        running: root.hintReady && root.interactive && root.hoveredAgent !== null && !root.showDetails
        onTriggered: root.hintAt = Date.now()
    }

    Rectangle {
        id: cardMask
        anchors.fill: parent
        radius: root.radius
        visible: false
        layer.enabled: true
    }

    Item {
        id: sceneClip
        anchors.fill: parent
        layer.enabled: true
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: cardMask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 0.25
        }

        Item {
            id: sceneView
            anchors.fill: parent
            onWidthChanged: root.resizeScene()
            onHeightChanged: root.resizeScene()

            Rectangle { anchors.fill: parent; color: Colors.darkBackground }

            Image {
                x: Math.floor((sceneView.width - width) / 2)
                y: Math.floor((sceneView.height - height) / 2)
                width: root.plan.width * root.plan.scale
                height: root.plan.height * root.plan.scale
                sourceSize.width: Math.max(1, Math.round(width * 2))
                sourceSize.height: Math.max(1, Math.round(height * 2))
                source: root.floorArt
                smooth: true
            }

            Item {
                id: deck
                x: Math.floor((sceneView.width - width) / 2)
                y: Math.floor((sceneView.height - height) / 2)
                width: root.plan.width * root.plan.scale
                height: root.plan.height * root.plan.scale

                Item {
                    id: viewportHud
                    readonly property var win: root.plan.props.find(p => p.id === "window") ?? root.plan.props[2]
                    readonly property real unit: root.plan.scale
                    x: Math.round((win.x - win.w / 2) * unit)
                    y: Math.round(2 * unit)
                    width: Math.round(win.w * unit)
                    height: Math.round(win.h * unit)
                    clip: true

                    Repeater {
                        model: !root.shuttersClosed && root.animate
                            && ["snow", "rain", "storm", "clear"].includes(root.sky.weather)
                            && (root.sky.weather !== "clear" || root.sky.isNight) ? 5 : 0
                        Rectangle {
                            required property int index
                            readonly property bool shift: root.slowPhase
                            readonly property bool falling: root.sky.weather === "rain" || root.sky.weather === "storm"
                            x: Math.round(((0.14 + index * 0.18) + (shift ? (falling ? -0.04 : 0.02) : 0)) * viewportHud.width)
                            y: Math.round(((0.22 + ((index * 2 + (shift ? 1 : 0)) % 4) * 0.16)) * viewportHud.height)
                            width: falling ? Math.max(1, Math.round(viewportHud.unit * 0.6)) : Math.max(Shared.DesktopStyle.px(2), Math.round(viewportHud.unit * 0.9))
                            height: falling ? Math.max(Shared.DesktopStyle.px(4), Math.round(viewportHud.unit * 2.4)) : width
                            radius: width / 2
                            color: falling ? Colors.cyan : Colors.foreground
                            opacity: root.sky.weather === "clear" ? (shift === (index % 2 === 0) ? 0.9 : 0.25) : 0.78
                        }
                    }

                    Rectangle {
                        visible: !root.shuttersClosed && Weather.code >= 0 && viewportHud.width >= Shared.DesktopStyle.px(72)
                        anchors { right: parent.right; bottom: parent.bottom; margins: Shared.DesktopStyle.px(3) }
                        width: weatherReadout.implicitWidth + Shared.DesktopStyle.px(8)
                        height: weatherReadout.implicitHeight + Shared.DesktopStyle.px(2)
                        radius: height / 2
                        color: Qt.alpha(Colors.darkBackground, 0.56)
                        UiLabel {
                            id: weatherReadout
                            anchors.centerIn: parent
                            text: (Weather.now ? Weather.now + " " : "") + Weather.glyph(Weather.code, Weather.isDay)
                            font.family: Colors.iconFont
                            font.pixelSize: Shared.DesktopStyle.px(10)
                            color: Colors.foreground
                        }
                    }
                }

                Item {
                    id: holoCoreFx
                    readonly property real unit: root.plan.scale
                    readonly property color coreTone: root.waitingCount > 0 ? Colors.statusWarning
                        : root.activeCount > 0 ? Colors.cyan : Colors.accent
                    x: Math.round((root.plan.core.x - root.plan.core.r) * unit)
                    y: Math.round((root.plan.core.y - root.plan.core.r) * unit)
                    width: Math.round(root.plan.core.r * 2 * unit)
                    height: width
                    Image {
                        anchors.centerIn: parent
                        width: parent.width * (root.propEffect === "core" ? 2.4 : root.activeCount > 0 || root.waitingCount > 0 ? 1.85 : 1.35)
                        height: width
                        source: Sprites.glowOrb(String(holoCoreFx.coreTone))
                        opacity: root.propEffect === "core" ? 0.88
                            : root.waitingCount > 0 ? (root.slowPhase ? 0.85 : 0.45)
                            : root.activeCount > 0 ? (root.deskPhase ? 0.65 : 0.45) : 0.22
                        smooth: true
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width * (root.propEffect === "core" && root.slowPhase ? 1.55 : 0.92)
                        height: width
                        radius: width / 2
                        color: "transparent"
                        border.width: Math.max(1, Math.round(holoCoreFx.unit * 0.65))
                        border.color: holoCoreFx.coreTone
                        opacity: root.propEffect === "core" ? 0.92
                            : root.waitingCount > 0 ? (root.slowPhase ? 0.95 : 0.4)
                            : root.activeCount > 0 ? (root.deskPhase ? 0.78 : 0.45) : 0.28
                    }
                }

                Item {
                    visible: root.anyNetwork
                    readonly property real unit: root.plan.scale
                    x: Math.round((root.plan.rack.x - 10) * unit)
                    y: Math.round((root.plan.rack.y - 10) * unit)
                    width: Math.round(20 * unit)
                    height: width
                    Image {
                        anchors.fill: parent
                        source: Sprites.glowOrb(String(Colors.cyan))
                        opacity: root.slowPhase ? 0.78 : 0.38
                        smooth: true
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: Math.max(Shared.DesktopStyle.px(14), Math.round(8 * parent.unit))
                        height: width
                        radius: width / 2
                        color: Qt.alpha(Colors.darkBackground, 0.86)
                        border.width: 1
                        border.color: Colors.cyan
                        Image {
                            anchors.centerIn: parent
                            width: Math.round(parent.width * 0.68)
                            height: width
                            source: root.activeNet && root.spritePalette
                                ? Sprites.networkIcon(root.activeNet, root.spritePalette.colors.cyan) : ""
                            smooth: true
                        }
                    }
                }

                Canvas {
                    id: connections
                    anchors.fill: parent
                    readonly property string geometryKey: Scene.connectionKey(root.segments)
                    readonly property real unit: root.plan.scale
                    readonly property int strokeWidth: Shared.DesktopStyle.px(1)
                    readonly property color linkColor: Colors.accent
                    readonly property color networkColor: Colors.cyan
                    visible: geometryKey !== ""
                    onAvailableChanged: if (available && visible) requestPaint()
                    onGeometryKeyChanged: if (visible) requestPaint()
                    onVisibleChanged: if (visible) requestPaint()
                    onUnitChanged: if (visible) requestPaint()
                    onStrokeWidthChanged: if (visible) requestPaint()
                    onLinkColorChanged: if (visible) requestPaint()
                    onNetworkColorChanged: if (visible) requestPaint()
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        ctx.lineCap = "round"
                        ctx.lineJoin = "round"
                        for (const segment of root.segments) {
                            const pts = segment.path || [segment.from, segment.to]
                            const tone = segment.net ? networkColor : linkColor
                            ctx.globalAlpha = 0.22
                            ctx.strokeStyle = tone
                            ctx.lineWidth = strokeWidth * 3.2
                            ctx.setLineDash([])
                            ctx.beginPath()
                            ctx.moveTo(pts[0].x, pts[0].y)
                            for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y)
                            ctx.stroke()
                            ctx.globalAlpha = segment.net ? 0.72 : 0.82
                            ctx.lineWidth = Math.max(1, strokeWidth)
                            ctx.setLineDash(segment.net ? [3 * unit, 2 * unit] : [1.5 * unit, 2 * unit])
                            ctx.beginPath()
                            ctx.moveTo(pts[0].x, pts[0].y)
                            for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y)
                            ctx.stroke()
                            ctx.setLineDash([])
                            ctx.fillStyle = tone
                            ctx.globalAlpha = 0.85
                            for (const end of [pts[0], pts[pts.length - 1]]) {
                                ctx.beginPath()
                                ctx.arc(end.x, end.y, Math.max(1.5, unit * 0.9), 0, Math.PI * 2)
                                ctx.fill()
                            }
                        }
                    }
                }

                Repeater {
                    model: root.packets.length
                    Item {
                        id: packet
                        required property int index
                        readonly property var segment: root.packets[index]
                        readonly property real progress: segment ? Scene.packetProgress(segment.until, root.effectAt) : -1
                        readonly property var pt: segment && progress >= 0
                            ? Scene.pathPoint(segment.path || [segment.from, segment.to], progress) : null
                        readonly property int size: Shared.DesktopStyle.px(8)
                        visible: pt !== null
                        x: pt ? pt.x - size / 2 : 0
                        y: pt ? pt.y - size / 2 : 0
                        width: size
                        height: size
                        Image {
                            anchors.fill: parent
                            source: Sprites.glowOrb(String(packet.segment?.net ? Colors.cyan : Colors.accent))
                            smooth: true
                        }
                        Rectangle {
                            anchors.centerIn: parent
                            width: Math.max(Shared.DesktopStyle.px(3), Math.round(root.plan.scale * 1.4))
                            height: width
                            radius: width / 2
                            color: Colors.foreground
                        }
                    }
                }

                Repeater {
                    model: root.plan.props
                    Item {
                        id: prop
                        required property var modelData
                        readonly property real unit: root.plan.scale
                        readonly property string name: modelData.id
                        readonly property bool effect: root.propEffect === name || (name === "coffee" && root.coffeeBrewing)
                        x: Math.round((modelData.x - modelData.w / 2) * unit)
                        y: Math.round((modelData.y - modelData.h / 2) * unit)
                        width: Math.round(modelData.w * unit)
                        height: Math.round(modelData.h * unit)
                        Rectangle {
                            anchors.fill: parent
                            visible: propMouse.containsMouse
                            radius: name === "core" ? width / 2 : Shared.DesktopStyle.radiusControl
                            color: Qt.alpha(Colors.accent, 0.1)
                            border.width: 1
                            border.color: Qt.alpha(Colors.accent, 0.72)
                        }
                        Loader {
                            active: prop.effect && root.animate
                            anchors.fill: parent
                            sourceComponent: Item {
                                id: propEffectArt
                                Rectangle {
                                    visible: prop.name === "board" || prop.name === "window"
                                    x: Math.round((root.slowPhase ? 0.62 : 0.14) * parent.width)
                                    y: Shared.DesktopStyle.px(1)
                                    width: Math.max(Shared.DesktopStyle.px(2), Math.round(prop.unit * 1.5))
                                    height: Math.max(1, parent.height - Shared.DesktopStyle.px(2))
                                    color: Colors.cyan
                                    opacity: 0.72
                                }
                                Repeater {
                                    model: prop.name === "coffee" || prop.name === "plant" ? 3 : 0
                                    Rectangle {
                                        required property int index
                                        readonly property bool alt: root.slowPhase
                                        x: Math.round((0.26 + index * 0.22 + (alt ? 0.04 : -0.02)) * prop.width)
                                        y: Math.round((0.18 + ((index + (alt ? 1 : 0)) % 3) * 0.18) * prop.height)
                                        width: Math.max(Shared.DesktopStyle.px(2), Math.round(prop.unit * 1.1))
                                        height: prop.name === "coffee" ? Math.round(width * 1.8) : width
                                        radius: width / 2
                                        color: prop.name === "plant" ? Colors.cyan : Colors.foreground
                                        opacity: 0.8
                                    }
                                }
                            }
                        }
                        MouseArea {
                            id: propMouse
                            anchors.fill: parent
                            enabled: root.interactive && !root.showDetails
                                && (root.animate || prop.name === "window" || prop.name === "lamp")
                            hoverEnabled: enabled
                            cursorShape: Qt.PointingHandCursor
                            Accessible.role: Accessible.Button
                            Accessible.name: prop.modelData.label
                            Accessible.onPressAction: if (enabled) root.playProp(prop.name)
                            onClicked: root.playProp(prop.name)
                        }
                    }
                }

                Repeater {
                    model: root.rows.length
                    Item {
                        id: screenGlow
                        required property int index
                        readonly property var row: root.rows[index] ?? null
                        readonly property string stateName: row && row.goal === "desk" && !row.walk ? row.agent.state : ""
                        readonly property var desk: Scene.station(root.plan, index).desk
                        readonly property real unit: root.plan.scale
                        readonly property color tone: root.stateTone(stateName)
                        readonly property bool flicker: (stateName === "writing" || stateName === "running") && root.deskPhase
                        visible: ["writing", "reading", "running", "waiting", "thinking"].includes(stateName)
                        x: Math.round((desk.x - 6.3) * unit)
                        y: Math.round((desk.y - 21.6) * unit)
                        width: Math.round(11 * unit)
                        height: Math.round(5.4 * unit)

                        Image {
                            x: -parent.width * 0.8
                            y: -parent.height * 0.6
                            width: parent.width * 2.6
                            height: parent.height * 3.8
                            source: Sprites.glowOrb(String(screenGlow.tone))
                            opacity: screenGlow.stateName === "waiting"
                                ? (root.slowPhase ? 0.72 : 0.34) : (screenGlow.flicker ? 0.56 : 0.42)
                            smooth: true
                        }
                        Rectangle {
                            anchors.fill: parent
                            color: Qt.alpha(screenGlow.tone, 0.36)
                            border.width: 1
                            border.color: Qt.alpha(screenGlow.tone, 0.78)
                        }
                        Rectangle {
                            x: Math.round(screenGlow.unit * 1.1)
                            y: Math.round(screenGlow.unit * 1.1)
                            width: Math.round((screenGlow.flicker ? 6.6 : 4.4) * screenGlow.unit)
                            height: Math.max(1, Math.round(screenGlow.unit * 0.9))
                            radius: height / 2
                            color: screenGlow.stateName === "running" ? Colors.green : Colors.foreground
                        }
                        Rectangle {
                            x: Math.round(screenGlow.unit * 1.1)
                            y: Math.round(screenGlow.unit * 2.9)
                            width: Math.round((screenGlow.flicker ? 4.2 : 7.8) * screenGlow.unit)
                            height: Math.max(1, Math.round(screenGlow.unit * 0.9))
                            radius: height / 2
                            color: screenGlow.tone
                            opacity: 0.9
                        }
                    }
                }

                Item {
                    id: mascotItem
                    readonly property var pos: root.mascotPos
                    readonly property real unit: root.plan.scale
                    readonly property string pose: root.propEffect === "mascot" ? "happy"
                        : root.mascot?.walk ? (root.walkPhase ? "glideB" : "glideA")
                        : root.mascot?.goal === "watch" ? "sit" : "nap"
                    visible: pos !== null && root.spritePalette !== null
                    x: pos ? Math.round((pos.x - Sprites.mascotWidth / 2) * unit) : 0
                    y: pos ? Math.round((pos.y - Sprites.mascotHeight) * unit) : 0
                    z: 9 + (pos?.y ?? 0)
                    width: Math.round(Sprites.mascotWidth * unit)
                    height: Math.round(Sprites.mascotHeight * unit)

                    Image {
                        anchors.fill: parent
                        sourceSize.width: Math.max(1, Math.round(width * 2))
                        sourceSize.height: Math.max(1, Math.round(height * 2))
                        source: root.spritePalette
                            ? Sprites.mascot(root.spritePalette.colors, root.spritePalette.key, mascotItem.pose) : ""
                        smooth: true
                        transform: Scale {
                            origin.x: mascotItem.width / 2
                            xScale: root.mascot?.walk && (mascotItem.pos?.facing ?? 1) < 0 ? -1 : 1
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: root.interactive && root.animate && !root.showDetails
                        cursorShape: Qt.PointingHandCursor
                        Accessible.role: Accessible.Button
                        Accessible.name: "Pet bridge familiar"
                        Accessible.onPressAction: if (enabled) root.playProp("mascot")
                        onClicked: root.playProp("mascot")
                    }
                }

                Repeater {
                    model: root.rows.length
                    Loader {
                        id: seatLoader
                        required property int index
                        readonly property var row: root.rows[index] ?? null
                        readonly property var position: row?.walk ? Scene.walkPosition(row.walk, root.walkAt)
                            : row?.target ? ({x: row.target.x, y: row.target.y, facing: row.goal === "lounge" ? -1 : 1}) : null
                        readonly property real unit: root.plan.scale
                        active: row !== null
                        x: position ? Math.round((position.x - Sprites.width / 2) * unit) : 0
                        y: position ? Math.round((position.y - Sprites.height) * unit) : 0
                        z: 10 + (position?.y ?? 0)
                        sourceComponent: Item {
                            id: sprite
                            width: Math.round(Sprites.width * seatLoader.unit)
                            height: Math.round(Sprites.height * seatLoader.unit)
                            readonly property var row: seatLoader.row
                            readonly property var agent: row?.agent ?? null
                            readonly property bool headless: agent?.kind === "headless"
                            readonly property bool selected: root.selectedId !== "" && root.selectedId === agent?.id
                            readonly property bool hovered: root.hoverId !== "" && root.hoverId === agent?.id
                            readonly property bool waiting: agent?.state === "waiting"
                            readonly property bool finished: ((root.activity?.get(agent?.id)?.finishUntil ?? 0) > root.effectAt)
                            readonly property url strip: agent && root.spritePalette ? Sprites.strip(root.spritePalette.colors,
                                root.spritePalette.key, agent.character, agent.variant) : ""
                            readonly property string pose: {
                                if (!row) return "rest"
                                if (row.walk) return root.walkPhase ? "stepB" : "stepA"
                                if (row.agent.state === "idle") {
                                    const chat = root.chat?.ids.includes(row.agent.id) ? root.chat : null
                                    const frame = Scene.frame(row, false, false, chat ? root.ambientAt : root.sampledAt, chat)
                                    return frame === "rest" && row.goal === "lounge"
                                        && Scene.station(root.plan, seatLoader.index).seat === "table" ? "stand" : frame
                                }
                                if (row.agent.state === "waiting" && !root.motionAllowed) return "wait"
                                const phase = row.agent.state === "writing" ? root.deskPhase : root.slowPhase
                                return Scene.frame(row, false, phase, root.sampledAt, null)
                            }

                            Rectangle {
                                visible: sprite.waiting || sprite.finished
                                anchors.horizontalCenter: parent.horizontalCenter
                                y: Math.round(parent.height * 0.72)
                                width: Math.round(parent.width * (root.slowPhase ? 1.24 : 1.04))
                                height: Math.round(parent.height * 0.34)
                                radius: height / 2
                                color: Qt.alpha(sprite.waiting ? Colors.statusWarning : Colors.statusAvailable, 0.16)
                                border.width: Math.max(1, Math.round(seatLoader.unit * 0.65))
                                border.color: sprite.waiting ? Colors.statusWarning : Colors.statusAvailable
                                opacity: root.slowPhase ? 0.92 : 0.48
                            }

                            Rectangle {
                                visible: sprite.headless
                                anchors.horizontalCenter: parent.horizontalCenter
                                y: Math.round(parent.height * 0.82)
                                width: Math.round(parent.width * 0.92)
                                height: Math.round(parent.height * 0.2)
                                radius: height / 2
                                color: Qt.alpha(Colors.cyan, 0.22)
                                border.width: 1
                                border.color: Qt.alpha(Colors.cyan, 0.78)
                            }

                            Repeater {
                                model: sprite.row?.goal === "door" || seatLoader.unit < 1.2 ? 0 : sprite.agent?.subagents.length ?? 0
                                Item {
                                    id: droneOrbit
                                    required property int index
                                    readonly property int side: index % 2 === 0 ? -1 : 1
                                    readonly property int tier: Math.floor(index / 2)
                                    readonly property real bob: ((root.slowPhase ? 1 : -1) * (index % 2 ? 0.6 : -0.6))
                                    readonly property int dronePx: Math.max(Shared.DesktopStyle.px(8), Math.round(Sprites.droneSize * seatLoader.unit))
                                    x: Math.round(sprite.width / 2 + side * (Sprites.width * 0.56 + tier * 2.5) * seatLoader.unit - dronePx / 2)
                                    y: Math.round((3 + tier * 4.5 + bob) * seatLoader.unit)
                                    width: dronePx
                                    height: dronePx
                                    Image {
                                        anchors.fill: parent
                                        source: root.spritePalette
                                            ? Sprites.drone(root.spritePalette.colors, root.spritePalette.key,
                                                Sprites.identityRole(sprite.agent?.character)) : ""
                                        smooth: true
                                    }
                                }
                            }

                            Image {
                                anchors.fill: parent
                                source: sprite.strip
                                sourceClipRect: Sprites.frameRect(sprite.pose)
                                smooth: true
                                retainWhileLoading: true
                                opacity: sprite.headless ? 0.84 : 1
                                transform: Scale {
                                    origin.x: sprite.width / 2
                                    xScale: seatLoader.row?.walk && (seatLoader.position?.facing ?? 1) < 0 ? -1 : 1
                                }
                            }

                            Rectangle {
                                visible: sprite.headless
                                anchors.horizontalCenter: parent.horizontalCenter
                                y: Math.round((root.slowPhase ? 0.36 : 0.58) * parent.height)
                                width: Math.round(parent.width * 0.72)
                                height: Math.max(1, Math.round(seatLoader.unit * 0.6))
                                color: Colors.cyan
                                opacity: 0.45
                            }

                            Rectangle {
                                visible: sprite.selected || sprite.hovered
                                anchors.fill: parent
                                anchors.margins: -Shared.DesktopStyle.px(2)
                                radius: Shared.DesktopStyle.radiusSmall
                                color: Qt.alpha(Colors.accent, sprite.selected ? 0.14 : 0.08)
                                border.width: sprite.selected ? Shared.DesktopStyle.focusWidth : 1
                                border.color: Colors.accent
                            }

                            Rectangle {
                                visible: sprite.row?.coffeeReturn === true
                                x: Math.round(12.2 * seatLoader.unit)
                                y: Math.round(14 * seatLoader.unit)
                                width: Math.max(Shared.DesktopStyle.px(3), Math.round(2.2 * seatLoader.unit))
                                height: Math.max(Shared.DesktopStyle.px(4), Math.round(2.8 * seatLoader.unit))
                                radius: width / 2
                                color: Colors.cyan
                                border.width: 1
                                border.color: Colors.darkBackground
                            }

                            MouseArea {
                                id: agentMouse
                                anchors.fill: parent
                                enabled: root.interactive && sprite.agent !== null && sprite.row.goal !== "door" && !root.showDetails
                                acceptedButtons: Qt.NoButton
                                hoverEnabled: enabled
                                cursorShape: Qt.PointingHandCursor
                                Accessible.role: Accessible.Button
                                Accessible.name: sprite.agent ? Scene.agentLabel(sprite.agent) : ""
                                Accessible.description: sprite.agent ? Scene.stateName(sprite.agent.state) : ""
                                Accessible.onPressAction: if (enabled) root.activate(sprite.agent)
                                onEntered: if (sprite.agent) root.setHover(sprite.agent.id, true)
                                onExited: if (sprite.agent) root.setHover(sprite.agent.id, false)
                                TapHandler {
                                    property string pressId: ""
                                    property string firstTapId: ""
                                    gesturePolicy: TapHandler.ReleaseWithinBounds
                                    exclusiveSignals: TapHandler.SingleTap | TapHandler.DoubleTap
                                    onPressedChanged: if (pressed) pressId = sprite.agent?.id ?? ""
                                    onTapped: if (tapCount === 1) firstTapId = pressId
                                    onSingleTapped: if (agentMouse.enabled && firstTapId === sprite.agent?.id) root.activate(sprite.agent)
                                    onDoubleTapped: {
                                        if (!agentMouse.enabled || firstTapId !== pressId || pressId !== sprite.agent?.id) return
                                        if (sprite.agent.kind === "interactive" && OfficeData.canOpenTerminal)
                                            root.goToTerminal(sprite.agent)
                                        else root.activate(sprite.agent)
                                    }
                                }
                            }
                        }
                    }
                }

                Repeater {
                    model: root.captions.length
                    Item {
                        id: caption
                        required property int index
                        readonly property var info: root.captions[index]
                        x: info?.x ?? 0; y: info?.y ?? 0
                        width: info?.width ?? 0; height: info?.height ?? 0
                        z: root.plan.height + 20

                        Rectangle {
                            visible: caption.info?.detailHeight > 0
                            width: parent.width
                            height: root.captionHeight
                            radius: height / 2
                            color: Qt.alpha(Colors.darkBackground, 0.9)
                            border.color: Colors.accent
                            border.width: 1
                            UiLabel {
                                anchors.fill: parent
                                anchors.leftMargin: root.captionGap * 2
                                anchors.rightMargin: root.captionGap * 2
                                font.pixelSize: root.captionFont
                                verticalAlignment: Text.AlignVCenter
                                wrapMode: Text.NoWrap
                                elide: Text.ElideRight
                                text: caption.info?.detail ?? ""
                            }
                        }

                        Rectangle {
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.bottom: parent.bottom
                            width: caption.info?.labelWidth ?? 0
                            height: root.captionHeight
                            radius: height / 2
                            clip: true
                            color: Qt.alpha(Colors.darkBackground, 0.84)
                            border.width: 1
                            border.color: caption.info?.state === "waiting" ? Colors.statusWarning
                                : Qt.alpha(Colors.selection, 0.85)
                            opacity: caption.info?.opacity ?? 1

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: root.captionGap + Shared.DesktopStyle.px(1)
                                anchors.rightMargin: root.captionGap
                                spacing: root.captionGap

                                Rectangle {
                                    Layout.preferredWidth: Math.max(Shared.DesktopStyle.px(4), Math.round(root.captionFont * 0.5))
                                    Layout.preferredHeight: Layout.preferredWidth
                                    Layout.alignment: Qt.AlignVCenter
                                    radius: Layout.preferredWidth / 2
                                    color: root.roleColor(Sprites.identityRole(caption.info?.character))
                                }
                                UiLabel {
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Layout.alignment: Qt.AlignVCenter
                                    horizontalAlignment: caption.info?.status ? Text.AlignLeft : Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                    wrapMode: Text.NoWrap
                                    elide: Text.ElideRight
                                    font.pixelSize: root.captionFont
                                    text: caption.info?.name ?? ""
                                }
                                UiLabel {
                                    visible: !!(caption.info?.status)
                                    Layout.fillWidth: false
                                    Layout.maximumWidth: Math.max(Shared.DesktopStyle.px(24), Math.round(parent.width * 0.5))
                                    Layout.alignment: Qt.AlignVCenter
                                    verticalAlignment: Text.AlignVCenter
                                    wrapMode: Text.NoWrap
                                    elide: Text.ElideRight
                                    font.pixelSize: root.captionFont
                                    color: Colors.muted
                                    text: caption.info?.status ? ("· " + caption.info.status) : ""
                                }
                                Image {
                                    visible: !!caption.info?.net
                                    Layout.preferredWidth: root.captionFont
                                    Layout.preferredHeight: root.captionFont
                                    Layout.alignment: Qt.AlignVCenter
                                    source: caption.info?.net && root.spritePalette
                                        ? Sprites.networkIcon(caption.info.net, root.spritePalette.colors.cyan) : ""
                                    smooth: true
                                }
                                UiLabel {
                                    visible: !!caption.info?.bubble
                                    Layout.alignment: Qt.AlignVCenter
                                    text: caption.info?.bubble ?? ""
                                    color: Colors.statusAvailable
                                    font.pixelSize: root.captionFont
                                    font.bold: true
                                    opacity: Math.max(0, Math.min(1,
                                        ((root.activity?.get(caption.info?.id)?.finishUntil ?? 0) - root.effectAt) / 1200))
                                }
                            }
                        }
                    }
                }

                Repeater {
                    model: root.waitingPositions.length
                    Image {
                        required property int index
                        readonly property var at: root.waitingPositions[index]?.at
                        readonly property real unit: root.plan.scale
                        z: root.plan.height + 21
                        x: at ? Math.max(0, Math.min(deck.width - width, Math.round((at.x + 2) * unit))) : 0
                        y: at ? Math.max(0, Math.round((at.y - Sprites.height - 2) * unit)) : 0
                        width: Math.round(Sprites.waitBubbleWidth * unit)
                        height: Math.round(Sprites.waitBubbleHeight * unit)
                        source: root.spritePalette ? Sprites.waitingBubble(root.spritePalette.colors) : ""
                        smooth: true
                    }
                }
            }
        }

        Rectangle {
            id: hudPill
            anchors { bottom: parent.bottom; left: parent.left; margins: root.inset }
            readonly property int maxWidth: Math.max(Shared.DesktopStyle.px(96), Math.round(root.width * 0.46) - root.inset)
            width: Math.min(maxWidth, hudRow.implicitWidth + Shared.DesktopStyle.px(14))
            height: Shared.DesktopStyle.px(22)
            radius: height / 2
            color: Qt.alpha(Colors.darkBackground, 0.82)
            border.width: 1
            border.color: OfficeData.stale || OfficeData.openError || root.waitingCount > 0
                ? Qt.alpha(Colors.statusWarning, 0.85) : Qt.alpha(Colors.selection, 0.82)

            RowLayout {
                id: hudRow
                anchors.fill: parent
                anchors.leftMargin: Shared.DesktopStyle.px(7)
                anchors.rightMargin: Shared.DesktopStyle.px(7)
                spacing: Shared.DesktopStyle.px(5)

                Rectangle {
                    Layout.preferredWidth: Shared.DesktopStyle.px(6)
                    Layout.preferredHeight: Layout.preferredWidth
                    Layout.alignment: Qt.AlignVCenter
                    radius: Layout.preferredWidth / 2
                    color: OfficeData.stale || OfficeData.openError || root.waitingCount > 0 ? Colors.statusWarning
                        : root.activeCount > 0 ? Colors.statusAvailable : Colors.muted
                    opacity: root.waitingCount > 0 && root.animate ? (root.slowPhase ? 1 : 0.45) : 1
                }
                UiLabel {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    text: Scene.summaryText(OfficeData.agents, OfficeData.stale, !!OfficeData.snapshot, OfficeData.openError)
                    color: OfficeData.stale || OfficeData.openError || root.waitingCount > 0
                        ? Colors.statusWarning : Colors.foreground
                    font.pixelSize: Shared.DesktopStyle.px(10)
                    font.bold: root.waitingCount > 0
                    elide: Text.ElideRight
                    wrapMode: Text.NoWrap
                }
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: "transparent"
        border.width: 1
        border.color: root.waitingCount > 0 ? Qt.alpha(Colors.statusWarning, 0.7) : Colors.selection
    }

    Rectangle {
        visible: root.interactive && root.hintReady && root.hoveredAgent !== null && !root.showDetails
        z: 10
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: root.inset; bottomMargin: hudPill.height + root.inset * 2 }
        width: Math.min(root.width - 2 * root.inset, Shared.DesktopStyle.px(276))
        height: hint.implicitHeight + 2 * root.inset
        radius: Shared.DesktopStyle.radiusSmall
        color: Qt.alpha(Colors.darkBackground, 0.92)
        border.color: root.hoveredAgent ? root.stateTone(root.hoveredAgent.state) : Colors.selection
        border.width: 1
        Rectangle {
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: Shared.DesktopStyle.px(4) }
            width: Shared.DesktopStyle.px(3)
            radius: width / 2
            color: root.hoveredAgent ? root.roleColor(Sprites.identityRole(root.hoveredAgent.character)) : Colors.accent
        }
        UiLabel {
            id: hint
            x: root.inset + Shared.DesktopStyle.px(6); y: root.inset
            width: Math.max(1, parent.width - 2 * root.inset - Shared.DesktopStyle.px(6))
            maximumLineCount: 6
            elide: Text.ElideRight
            text: parent.visible ? Scene.hint(root.hoveredAgent, root.hintAt, OfficeData.canOpenTerminal) : ""
        }
    }

    Shared.ClickCatcher { active: root.showDetails; onClicked: root.selectedId = "" }
    PanelWindow {
        id: details
        screen: root.targetScreen
        visible: root.showDetails
        color: "transparent"
        anchors { top: true; left: true }
        margins {
            left: root.cardBounds.x + Math.max(0, Math.round((root.cardBounds.width - details.implicitWidth) / 2))
            top: root.cardBounds.y + Math.max(0, Math.round((root.cardBounds.height - details.implicitHeight) / 2))
        }
        implicitWidth: Math.max(1, Math.min(root.width - 2 * root.inset, Shared.DesktopStyle.px(300)))
        implicitHeight: Math.max(1, Math.min(root.height - 2 * root.inset, detailBody.preferredHeight))
        exclusiveZone: 0
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "oninix-agent-details"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
        onVisibleChanged: if (visible) {
            detailScroll.contentY = 0
            detailBody.forceActiveFocus()
        }
        Rectangle {
            id: detailBody
            readonly property int gap: Shared.DesktopStyle.px(6)
            readonly property int preferredHeight: 2 * root.inset + 2 * gap + detailHeader.implicitHeight
                + detailColumn.implicitHeight + detailAction.height
            anchors.fill: parent
            focus: true
            clip: true
            radius: Shared.DesktopStyle.radiusSmall
            color: Colors.darkBackground
            border.width: 1
            border.color: Colors.selection
            Keys.onEscapePressed: root.selectedId = ""
            RowLayout {
                id: detailHeader
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: root.inset }
                spacing: detailBody.gap
                Rectangle {
                    Layout.preferredWidth: Shared.DesktopStyle.px(28)
                    Layout.preferredHeight: Shared.DesktopStyle.px(28)
                    radius: Shared.DesktopStyle.radiusControl
                    color: Colors.lightBackground
                    border.width: 1
                    border.color: root.selectedAgent
                        ? root.roleColor(Sprites.identityRole(root.selectedAgent.character)) : Colors.selection
                    Image {
                        anchors.centerIn: parent
                        width: Shared.DesktopStyle.px(18)
                        height: Shared.DesktopStyle.px(26)
                        source: root.selectedAgent && root.spritePalette
                            ? Sprites.strip(root.spritePalette.colors, root.spritePalette.key,
                                root.selectedAgent.character, root.selectedAgent.variant) : ""
                        sourceClipRect: Sprites.frameRect("stand")
                        smooth: true
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.px(1)
                    UiLabel {
                        Layout.fillWidth: true
                        text: root.selectedAgent?.nickname ?? ""
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                        font.bold: true
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        text: root.selectedAgent ? Scene.agentTitle(root.selectedAgent) + " · " + Scene.stateName(root.selectedAgent.state) : ""
                        color: root.selectedAgent ? root.stateTone(root.selectedAgent.state) : Colors.muted
                        font.pixelSize: Shared.DesktopStyle.px(10)
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }
                }
                Button {
                    id: closeDetails
                    Layout.preferredWidth: Shared.DesktopStyle.px(24)
                    Layout.preferredHeight: Shared.DesktopStyle.px(24)
                    text: "×"
                    Accessible.name: "Close agent details"
                    onClicked: root.selectedId = ""
                    background: Rectangle {
                        radius: Shared.DesktopStyle.radiusControl
                        color: closeDetails.hovered ? Colors.selection : Colors.lightBackground
                    }
                    contentItem: UiLabel {
                        text: closeDetails.text
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
            Flickable {
                id: detailScroll
                anchors {
                    left: parent.left; right: parent.right; leftMargin: root.inset; rightMargin: root.inset
                    top: detailHeader.bottom; bottom: detailAction.top; topMargin: detailBody.gap; bottomMargin: detailBody.gap
                }
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                flickableDirection: Flickable.VerticalFlick
                contentWidth: width
                contentHeight: detailColumn.implicitHeight
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                ColumnLayout {
                    id: detailColumn
                    width: Math.max(1, detailScroll.width - detailBody.gap)
                    spacing: Shared.DesktopStyle.px(4)
                    UiLabel {
                        Layout.fillWidth: true
                        text: root.selectedAgent?.label ?? ""
                        font.bold: true
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: root.selectedAgent?.task ? "Task · " + root.selectedAgent.task : ""
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        color: Colors.muted
                        text: root.selectedAgent ? "Since "
                            + Qt.formatDateTime(new Date(root.selectedAgent.since * 1000), "MMM d, HH:mm:ss") : ""
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: root.selectedAgent?.detail ?? ""
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: root.selectedParent ? "Parent · " + Scene.agentLabel(root.selectedParent)
                            : root.selectedAgent?.parent ? "Parent · Outside the bridge" : ""
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: root.selectedChildren.length ? "Children · " + root.selectedChildren.map(Scene.agentLabel).join(", ") : ""
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: root.selectedAgent?.net ? "Uplink · " + Scene.targetName(root.selectedAgent.net) : ""
                        color: Colors.cyan
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: root.selectedAgent?.subagents?.length ? "Sub-agent drones\n"
                            + root.selectedAgent.subagents.map(helper => helper.kind + (helper.detail ? " · " + helper.detail : "")).join("\n") : ""
                    }
                }
            }
            Item {
                id: detailAction
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: root.inset }
                height: terminalButton.visible ? terminalButton.implicitHeight : headlessLabel.implicitHeight
                Button {
                    id: terminalButton
                    anchors.fill: parent
                    visible: root.selectedAgent?.kind === "interactive"
                    enabled: OfficeData.canOpenTerminal
                    text: "Go to terminal"
                    implicitHeight: Shared.DesktopStyle.px(30)
                    onClicked: root.goToTerminal(root.selectedAgent)
                    background: Rectangle {
                        color: terminalButton.hovered ? Colors.selection : Colors.lightBackground
                        radius: Shared.DesktopStyle.radiusControl
                        border.width: terminalButton.activeFocus ? Shared.DesktopStyle.focusWidth : 0
                        border.color: Colors.accent
                    }
                    contentItem: UiLabel {
                        text: terminalButton.text
                        color: terminalButton.enabled ? Colors.foreground : Colors.muted
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                UiLabel {
                    id: headlessLabel
                    anchors.fill: parent
                    visible: root.selectedAgent?.kind === "headless"
                    text: "Headless · Holographic projection"
                    color: Colors.muted
                }
            }
        }
    }
}
