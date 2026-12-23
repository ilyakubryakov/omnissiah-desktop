pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import "../shared" as Shared
import "CalendarLogic.js" as Calendar
import "DesktopCardGeometry.js" as Geometry
import "OfficeScene.js" as Office
import "WidgetLogic.js" as Widgets

PanelWindow {
    id: root
    required property var screenTarget
    required property var cal
    property bool captureDesktop: false
    property var cutouts: []
    property bool unified: false
    property var toolSlots: null
    function selected(id) {
        if (toolSlots !== null) return !!toolSlots[id]
        if (id === "today") return ShellLayout.effectiveBaseCards.today !== false
        return !!ShellLayout.effectiveBaseCards[id]
    }
    signal menuRequested(point position)
    signal editWidgetRequested(string widgetId)

    readonly property rect todayRect: visible ? today.inputRect : Qt.rect(0, 0, 0, 0)
    readonly property rect visualizerRect: visible ? visualizer.inputRect : Qt.rect(0, 0, 0, 0)
    readonly property rect officeRect: visible && office.shown
        ? Qt.rect(office.geometry.x, office.geometry.y, office.width, office.height) : Qt.rect(0, 0, 0, 0)
    property var placedOn: null
    property bool officeNeedsAnimation: false
    readonly property bool officeSeparate: visible && officeSurface.placedOn === screenTarget && office.shown && office.locked
    readonly property var desktopMonitor: {
        const native = screenTarget ? Hyprland.monitorFor(screenTarget)?.lastIpcObject : null
        return Number.isInteger(native?.id) ? native
            : Hypr.monitors.find(monitor => monitor.name === screenTarget?.name) ?? null
    }
    readonly property var desktopClients: {
        if (!visible || (!office.shown && !visualizer.shown) || !desktopMonitor) return []
        const clients = Office.workspaceClients(desktopMonitor, Hypr.clients)
        if (!watchVisualizer && !clients.some(client => client.floating)) return clients
        const windows = new Map(Hyprland.toplevels.values.map(window => [Hypr.addressOf(window.address), window]))
        return Office.freshGeometry(clients, address => windows.get(address)?.lastIpcObject, watchVisualizer)
    }
    readonly property point desktopOffset: Qt.point(
        width < (screenTarget?.width ?? width) ? desktopMonitor?.reserved?.[0] ?? 0 : 0,
        height < (screenTarget?.height ?? height) ? desktopMonitor?.reserved?.[1] ?? 0 : 0)
    readonly property var desktopDpms: Hyprland.monitors.values.find(m => m.name === screenTarget?.name)?.lastIpcObject?.dpmsStatus
    readonly property bool feedExposed: screenTarget !== null && placedOn === screenTarget
        && !SessionLock.locked && Shared.PowerState.screenOn && desktopDpms !== false && desktopDpms !== 0
    readonly property bool desktopExposed: visible && feedExposed && !!desktopMonitor
    readonly property bool officeCovered: officeSeparate && Office.covered(desktopMonitor, desktopClients, officeRect, desktopOffset)
    readonly property bool watchOffice: officeSeparate && officeNeedsAnimation && Shared.DesktopStyle.motion
        && DesktopData.controls.mode !== "game" && !OfficeData.stale
    readonly property var visualizerOverlays: {
        if (!visualizer.shown) return []
        const higher = Office.above(cardStack, "visualizer")
        const above = officeSeparate ? [officeRect] : []
        for (const card of cards)
            if (card.visible && higher.includes(card.cardId) && !(card === office && officeSeparate)) above.push(card.inputRect)
        return Office.cardCovers(desktopMonitor, above, desktopOffset, Shared.DesktopStyle.radiusCard)
    }
    readonly property bool visualizerCovered: visualizer.shown && Office.covered(desktopMonitor,
        desktopClients.concat(visualizerOverlays), visualizerRect, desktopOffset)
    readonly property bool watchVisualizer: visible && visualizer.shown && MusicViz.playing && !Shared.StationMode.gaming
    readonly property bool visualizerSeen: desktopExposed && visualizer.shown && !visualizerCovered && !Shared.StationMode.gaming
    readonly property bool pollDesktopState: (watchOffice && !officeCovered) || (watchVisualizer && !visualizerCovered)
    readonly property bool officeOverlapsFloating: (watchOffice || officeCovered) && Office.floatingIntersects(
        desktopMonitor, desktopClients, officeRect, desktopOffset)
    readonly property bool pollFloatingGeometry: (watchOffice && officeOverlapsFloating)
        || (watchVisualizer && desktopClients.length > 0)
    readonly property bool pollOfficeCoverage: desktopExposed && officeCovered && officeOverlapsFloating
        && !pollFloatingGeometry

    property var cardStack: ["office", "visualizer", "today"]
    readonly property size workArea: Qt.size(width, height)
    readonly property int inset: Shared.DesktopStyle.px(24)
    readonly property int gap: Shared.DesktopStyle.px(16)
    readonly property int gridStep: Shared.DesktopStyle.px(24)
    property var widgetCards: []
    readonly property var cards: [today, office, visualizer].concat(widgetCards)
    readonly property var shownCards: cards.filter(card => card.shown)
    readonly property var movingCard: shownCards.find(card => card.editing) ?? null
    readonly property var defaultGeometries: {
        const availableWidth = Math.max(0, width - 2 * inset)
        const availableHeight = Math.max(0, height - 2 * inset)
        const rows = []
        let room = 0
        const builtIns = shownCards.filter(card => !widgetCards.includes(card))
        for (const card of builtIns) {
            if (room < card.minimumSize.width + gap || rows.length === 0) {
                rows.push([])
                room = availableWidth + gap
            }
            rows[rows.length - 1].push(card)
            room -= card.minimumSize.width + gap
        }
        const result = {}
        const heightLimit = Math.max(0, Math.floor((availableHeight - (rows.length - 1) * gap) / Math.max(rows.length, 1)))
        let y = inset
        for (const row of rows) {
            const total = row.reduce((sum, card) => sum + card.preferredWidth, gap * (row.length - 1))
            const minimum = row.reduce((sum, card) => sum + card.minimumSize.width, gap * (row.length - 1))
            const space = Math.min(1, Math.max(0, (availableWidth - minimum) / Math.max(1, total - minimum)))
            let right = width - inset
            let rowHeight = 0
            for (const card of row) {
                let w = Math.min(availableWidth, Math.floor(card.minimumSize.width + (card.preferredWidth - card.minimumSize.width) * space))
                let h = Math.max(card.minimumSize.height, Math.min(card.preferredHeight, heightLimit))
                if (card.aspectRatio > 0) {
                    w = Math.min(w, Math.floor((h - card.heightInset) * card.aspectRatio))
                    h = Math.round(w / card.aspectRatio) + card.heightInset
                }
                result[card.cardId] = Qt.rect(right - w, y, w, h)
                right -= w + gap
                rowHeight = Math.max(rowHeight, h)
            }
            y += rowHeight + gap
        }
        return result
    }

    screen: screenTarget
    visible: screenTarget !== null && placedOn === screenTarget && shownCards.length > 0
    onScreenTargetChanged: {
        placedOn = null
        Qt.callLater(root.placeOnScreen)
    }
    function placeOnScreen() { placedOn = screenTarget }
    Component.onCompleted: Qt.callLater(root.placeOnScreen)

    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusiveZone: 0
    WlrLayershell.layer: WlrLayer.Bottom
    WlrLayershell.namespace: "oninix-desktop-cards"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    readonly property bool editing: shownCards.some(card => !card.locked)
    mask: Region {
        Region {
            Region { item: root.editing || root.captureDesktop ? desktopArea : null }
            Region { regions: root.editing ? [] : root.widgetCards.map(card => card.inputRegion) }
            Region { item: today.visible && !root.editing ? today : null }
            Region { item: visualizer.visible && !root.editing ? visualizer : null }
            Region { item: office.visible && !root.editing && !root.officeSeparate ? office : null }
        }
        Region {
            intersection: Intersection.Subtract
            x: root.officeSeparate ? root.officeRect.x : 0
            y: root.officeSeparate ? root.officeRect.y : 0
            width: root.officeSeparate ? root.officeRect.width : 0
            height: root.officeSeparate ? root.officeRect.height : 0
        }
        Region { intersection: Intersection.Subtract; regions: root.movingCard ? [] : root.cutouts }
    }

    Item {
        id: grid
        anchors.fill: parent
        visible: opacity > 0
        opacity: root.movingCard ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.glide; easing.type: Easing.OutCubic } }
        Repeater {
            model: grid.visible ? Math.floor(root.width / root.gridStep) : 0
            Rectangle {
                required property int index
                x: (index + 1) * root.gridStep; width: 1; height: grid.height
                color: Colors.foreground; opacity: (index + 1) % 4 === 0 ? 0.16 : 0.06
            }
        }
        Repeater {
            model: grid.visible ? Math.floor(root.height / root.gridStep) : 0
            Rectangle {
                required property int index
                y: (index + 1) * root.gridStep; height: 1; width: grid.width
                color: Colors.foreground; opacity: (index + 1) % 4 === 0 ? 0.16 : 0.06
            }
        }
        Repeater {
            model: {
                const moving = root.movingCard
                if (!moving) return []
                const guides = []
                for (const other of root.shownCards) {
                    if (other === moving) continue
                    for (const a of [moving.x, moving.x + moving.width])
                        for (const b of [other.x, other.x + other.width]) if (a === b) guides.push({v: true, at: a})
                    for (const a of [moving.y, moving.y + moving.height])
                        for (const b of [other.y, other.y + other.height]) if (a === b) guides.push({v: false, at: a})
                }
                return guides
            }
            Rectangle {
                required property var modelData
                x: modelData.v ? modelData.at : 0; y: modelData.v ? 0 : modelData.at
                width: modelData.v ? Shared.DesktopStyle.px(2) : grid.width
                height: modelData.v ? grid.height : Shared.DesktopStyle.px(2)
                color: Colors.accent; opacity: 0.7
            }
        }
    }

    MouseArea {
        id: desktopArea
        anchors.fill: parent
        acceptedButtons: Qt.RightButton
        onPressed: mouse => root.menuRequested(Qt.point(mouse.x, mouse.y))
    }

    DesktopCardFrame {
        id: today
        visible: shown
        slot: root.toolSlots?.[cardId] ?? null
        gridStep: root.gridStep
        workArea: root.workArea
        defaultGeometry: root.defaultGeometries[cardId] ?? Qt.rect(0, 0, preferredWidth, preferredHeight)
        z: root.cardStack.indexOf(cardId) + 1
        onActivated: root.cardStack = Office.raised(root.cardStack, cardId)
        cardId: "today"
        readonly property bool shown: root.screenTarget !== null && (ShellPrefs.loaded || DesktopCardPrefs.loaded) && root.selected("today")
        readonly property int preferredWidth: Shared.DesktopStyle.px(392)
        readonly property int preferredHeight: Shared.DesktopStyle.px(384)
        minimumSize: Qt.size(Shared.DesktopStyle.px(304), Shared.DesktopStyle.px(256))
        maximumSize: Qt.size(Shared.DesktopStyle.px(880), Shared.DesktopStyle.px(960))
        sourceComponent: DesktopTodayCard {
            feed: Calendar.today(root.cal.events, root.cal.now * 1000)
            calendarReady: root.cal.ready
            calendarStale: root.cal.stale
            actionsEnabled: today.locked
            lockInset: today.lockInset
        }
    }
    DesktopCardFrame {
        id: office
        parent: root.officeSeparate ? officeSurface.contentItem : root.contentItem
        x: root.officeSeparate ? 0 : geometry.x
        y: root.officeSeparate ? 0 : geometry.y
        visible: shown
        slot: root.toolSlots?.[cardId] ?? null
        gridStep: root.gridStep
        workArea: root.workArea
        defaultGeometry: root.defaultGeometries[cardId] ?? Qt.rect(0, 0, preferredWidth, preferredHeight)
        z: root.cardStack.indexOf(cardId) + 1
        onActivated: root.cardStack = Office.raised(root.cardStack, cardId)
        cardId: "office"
        readonly property bool shown: root.screenTarget !== null && (ShellPrefs.loaded || DesktopCardPrefs.loaded) && root.selected("office")
        readonly property int preferredWidth: Shared.DesktopStyle.px(400)
        readonly property int preferredHeight: Shared.DesktopStyle.px(300)
        minimumSize: Qt.size(Shared.DesktopStyle.px(220), Shared.DesktopStyle.px(204))
        maximumSize: Qt.size(Shared.DesktopStyle.px(860), Shared.DesktopStyle.px(680))
        sourceComponent: DesktopOfficeCard {
            actionsEnabled: office.locked
            editing: office.editing
            lockInset: office.lockInset
            exposed: root.officeSeparate && root.desktopExposed && !root.officeCovered
            targetScreen: root.placedOn
            cardBounds: root.officeRect
            onNeedsAnimationChanged: root.officeNeedsAnimation = needsAnimation
            Component.onCompleted: root.officeNeedsAnimation = needsAnimation
        }
        HoverHandler { onHoveredChanged: if (hovered && root.watchOffice) root.refreshDesktopAtPointer() }
    }
    DesktopCardFrame {
        id: visualizer
        visible: shown
        slot: root.toolSlots?.[cardId] ?? null
        gridStep: root.gridStep
        workArea: root.workArea
        defaultGeometry: root.defaultGeometries[cardId] ?? Qt.rect(0, 0, preferredWidth, preferredHeight)
        z: root.cardStack.indexOf(cardId) + 1
        onActivated: root.cardStack = Office.raised(root.cardStack, cardId)
        cardId: "visualizer"
        removable: true
        removeLabel: "Unpin from desktop"
        onRemoveRequested: MusicViz.unpin()
        readonly property bool shown: root.screenTarget !== null && MusicViz.pinned && (root.toolSlots === null || root.selected("visualizer"))
        readonly property int preferredWidth: Shared.DesktopStyle.px(480)
        readonly property int preferredHeight: Shared.DesktopStyle.px(240)
        minimumSize: Qt.size(Shared.DesktopStyle.px(280), Shared.DesktopStyle.px(144))
        maximumSize: Qt.size(Shared.DesktopStyle.px(1920), Shared.DesktopStyle.px(960))
        sourceComponent: MusicVizView {
            card: true
            actionsEnabled: visualizer.locked
            seen: root.visualizerSeen
            onUnpinRequested: MusicViz.unpin()
        }
    }
    Binding { target: MusicViz; property: "cardSeen"; value: root.visualizerSeen }

    // Only membership changes recreate delegates. Editing a title or alert
    // threshold must not discard a card's raise order or an in-progress drag.
    readonly property string widgetKeys: screenTarget && ShellPrefs.loaded
        ? Widgets.customIds(ShellPrefs.widgetLibrary, "desktop").join(",") : ""
    readonly property size widgetPreferred: Qt.size(Shared.DesktopStyle.px(292), Shared.DesktopStyle.px(144))
    readonly property size widgetMinimum: Qt.size(Shared.DesktopStyle.px(212), Shared.DesktopStyle.px(106))
    readonly property size widgetMaximum: Qt.size(Shared.DesktopStyle.px(720), Shared.DesktopStyle.px(480))
    readonly property var widgetDefaults: {
        if (!widgetCards.length) return {}
        const occupied = [], unset = []
        // The unified grid reserves custom metric rectangles first.
        for (const card of (unified ? widgetCards : shownCards)) {
            const saved = card.savedGeometry
            if (widgetCards.includes(card) && !saved) unset.push(card.cardId)
            else occupied.push(Geometry.fit(saved ?? card.defaultGeometry, workArea,
                card.minimumSize, card.maximumSize, card.aspectRatio, card.heightInset))
        }
        return Geometry.widgetDefaults(workArea, inset, gap, occupied, unset, widgetPreferred, widgetMinimum)
    }
    Repeater {
        model: root.widgetKeys ? root.widgetKeys.split(",") : []
        onItemAdded: (index, card) => {
            root.widgetCards = root.widgetCards.concat([card])
            root.cardStack = root.cardStack.concat([card.cardId])
        }
        onItemRemoved: (index, card) => {
            root.widgetCards = root.widgetCards.filter(item => item !== card)
            root.cardStack = root.cardStack.filter(id => id !== card.cardId)
        }
        DesktopCardFrame {
            id: widget
            required property string modelData
            cardId: modelData
            readonly property var definition: ShellPrefs.widgetLibrary[cardId]
            readonly property bool shown: !!definition && !!root.screenTarget
            readonly property Region inputRegion: Region { item: widget.visible ? widget : null }
            visible: shown
            gridStep: root.gridStep
            workArea: root.workArea
            minimumSize: root.widgetMinimum
            maximumSize: root.widgetMaximum
            defaultGeometry: {
                const r = root.widgetDefaults[cardId]
                return r ? Qt.rect(r.x, r.y, r.width, r.height) : Qt.rect(0, 0, minimumSize.width, minimumSize.height)
            }
            z: root.cardStack.indexOf(cardId) + 1
            onActivated: root.cardStack = Office.raised(root.cardStack, cardId)
            sourceComponent: Rectangle {
                radius: Shared.DesktopStyle.radiusCard
                color: Colors.background
                border.width: Shared.DesktopStyle.stroke
                border.color: metric.critical ? Colors.statusUrgent : edit.containsMouse ? Colors.accent : Colors.selection
                clip: true
                WidgetMetric {
                    id: metric
                    anchors.fill: parent
                    anchors.margins: Shared.DesktopStyle.space3
                    anchors.rightMargin: widget.lockInset + Shared.DesktopStyle.space1
                    spec: widget.definition ?? ({})
                    critical: !!WidgetData.alerts[widget.cardId]
                }
                UiIcon {
                    anchors { right: parent.right; bottom: parent.bottom; margins: widget.controlMargin }
                    width: widget.controlSize
                    height: width
                    text: "\u{F03EB}"
                    color: edit.containsMouse ? Colors.accent : Colors.muted
                    visible: edit.enabled
                }
                MouseArea {
                    id: edit
                    anchors.fill: parent
                    enabled: widget.locked && !SessionLock.locked && !Shared.StationMode.gaming
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    Accessible.role: Accessible.Button
                    Accessible.name: "Edit " + (widget.definition?.name ?? "widget")
                    Accessible.onPressAction: if (enabled) root.editWidgetRequested(widget.cardId)
                    onClicked: root.editWidgetRequested(widget.cardId)
                }
            }
        }
    }

    PanelWindow {
        id: officeSurface
        readonly property var screenTarget: root.visible ? root.placedOn : null
        property var placedOn: null
        screen: screenTarget
        onScreenTargetChanged: {
            placedOn = null
            Qt.callLater(() => officeSurface.placedOn = officeSurface.screenTarget)
        }
        visible: root.officeSeparate && root.officeRect.width > 0 && root.officeRect.height > 0
        color: "transparent"
        anchors { top: true; left: true }
        margins { top: root.officeRect.y; left: root.officeRect.x }
        implicitWidth: root.officeRect.width
        implicitHeight: root.officeRect.height
        exclusiveZone: 0
        WlrLayershell.layer: WlrLayer.Bottom
        WlrLayershell.namespace: "oninix-agent-office"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onPressed: mouse => root.menuRequested(Qt.point(root.officeRect.x + mouse.x, root.officeRect.y + mouse.y))
        }
    }

    function refreshDesktopExposure() {
        Hyprland.refreshMonitors()
    }

    function refreshDesktopAtPointer() {
        if (!visible) return
        Hyprland.refreshToplevels()
    }

    Timer {
        interval: 3000
        repeat: true
        triggeredOnStart: true
        running: Shared.PowerState.screenOn && root.desktopExposed && (root.pollDesktopState || root.pollFloatingGeometry)
        onTriggered: {
            if (root.pollDesktopState) root.refreshDesktopExposure()
            if (root.pollFloatingGeometry) Hyprland.refreshToplevels()
        }
    }
    Timer {
        interval: 10000
        repeat: true
        triggeredOnStart: true
        running: Shared.PowerState.screenOn && root.visible && office.shown
            && (!root.desktopExposed || !root.pollDesktopState || root.pollOfficeCoverage)
        onTriggered: {
            if (!root.desktopExposed || !root.pollDesktopState) root.refreshDesktopExposure()
            if (root.pollOfficeCoverage) Hyprland.refreshToplevels()
        }
    }

    Binding { target: OfficeData; property: "enabled"; value: root.visible && office.shown }
    Binding { target: OfficeData; property: "exposed"; value: root.desktopExposed && !root.officeCovered }
}
