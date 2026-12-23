pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import "../shared" as Shared
import "DockLogic.js" as Dock

PanelWindow {
    id: dockWindow
    required property var modelData
    property var cal: null
    readonly property string edge: ShellLayout.dockPosition
    readonly property bool vertical: Dock.isVertical(edge)
    readonly property string role: Shared.Screens.main && modelData.name === Shared.Screens.main.name ? "primary" : "secondary"
    signal openPanel(string page)
    signal openCalendar()
    signal openTool(string tool)

    readonly property int totalSlotCount: 3 + pinnedKeys.length + extraKeys.length + (ShellLayout.dockShelf && !Shared.StationMode.gaming ? 1 : 0)
    readonly property real mainLength: vertical ? height : width
    readonly property real crossLength: vertical ? width : height
    readonly property real mainCenter: mainLength / 2
    readonly property int maxMainLength: vertical
        ? Dock.maxSideLength(mainLength, PanelStyle.topChromeHeight, Shared.DesktopStyle.px(24))
        : Math.max(0, width - Shared.DesktopStyle.px(24))
    readonly property int sizingLength: vertical ? maxMainLength : Math.max(Shared.DesktopStyle.px(360), maxMainLength)
    readonly property int desiredIconSize: Shared.DesktopStyle.px(ShellLayout.dockIconSize)
    readonly property int baseIconSize: Math.max(
        Shared.DesktopStyle.px(28),
        Math.min(desiredIconSize, Math.floor((sizingLength - Shared.DesktopStyle.px(84)) / Math.max(1, totalSlotCount)) - Shared.DesktopStyle.px(8))
    )
    readonly property int iconRasterSize: Dock.iconRasterSize(baseIconSize, screen ? screen.devicePixelRatio : 1)
    readonly property int capsuleMainPad: Shared.DesktopStyle.px(14)
    readonly property int capsuleCrossPad: Shared.DesktopStyle.px(5)
    readonly property int capsuleDepth: baseIconSize + capsuleCrossPad * 2 + Shared.DesktopStyle.px(5)
    readonly property int edgeGap: Shared.DesktopStyle.px(10)
    readonly property int popupClearance: capsuleDepth + edgeGap
    readonly property int hoverCeiling: Math.round(baseIconSize * 0.65) + Shared.DesktopStyle.px(38)
    readonly property int maxDockDepth: popupClearance + hoverCeiling
    readonly property int sideTipWidth: Shared.DesktopStyle.px(260)
    readonly property int revealDepth: Shared.DesktopStyle.px(4)
    readonly property int indicatorOverhang: Shared.DesktopStyle.px(4)
    readonly property int inputBloom: Math.round(baseIconSize * 0.52)
    readonly property bool reservesSpace: !fullscreen && ShellLayout.dockVisibility === "always"

    function main(x, y) { return Dock.mainAxis(vertical, x, y) }
    function cross(x, y) { return Dock.crossAxis(vertical, x, y) }
    function cellRect(item, depth, gap) {
        return Dock.edgeRect(edge, main(item.width, item.height) / 2, main(item.width, item.height),
            depth, gap, cross(item.width, item.height))
    }

    readonly property bool fullscreen: Dock.isMonitorFullscreen(Hypr.clients, Hypr.monitors, modelData ? modelData.name : "")
    readonly property bool covered: Dock.isCoveredByWindow(
        Hypr.clients, Hypr.monitors, modelData ? modelData.name : "", capsuleDepth, edgeGap, edge,
        Math.min(maxMainLength, slotMetrics.totalLength + 2 * capsuleMainPad))
    Timer {
        interval: 1500
        repeat: true
        running: ShellLayout.dockVisibility === "smart" && Shared.PowerState.desktopDpmsOn
            && Dock.geometryPollScreen(Hypr.clients, Hypr.monitors, Quickshell.screens, "")
                === dockWindow.modelData.name
        onTriggered: Hypr.refresh()
    }

    readonly property bool hasShelf: ShellLayout.dockShelf && !Shared.StationMode.gaming
    readonly property int baseCellLength: baseIconSize + Shared.DesktopStyle.px(6)
    readonly property int slotGap: Shared.DesktopStyle.px(2)
    readonly property int dividerLength: Shared.DesktopStyle.px(14)
    readonly property var slotMetrics: Dock.dockSlotMetrics(
        pinnedKeys.length, extraKeys.length, hasShelf, baseCellLength, slotGap, dividerLength, baseCellLength)
    readonly property real scrollOffset: main(dockViewport.contentX, dockViewport.contentY)
    readonly property real pointerInBase: Dock.pointerToBase(
        pointerScene, mainCenter, slotMetrics.totalLength, sizingLength - capsuleMainPad * 2, scrollOffset)
    readonly property bool magnifyActive: pointerInside && Shared.DesktopStyle.motion && !dragAppId && !windowsPopup.opened && !popupOpen

    property bool holdOpen: false
    property bool revealArmed: false
    property string dragAppId: ""
    property string dragSlotKey: ""
    property point dragPoint: Qt.point(-1e6, -1e6)
    property real pointerScene: -1e6
    property bool pointerInside: false
    property string clearanceScreen: ""

    readonly property bool popupOpen: !!PopupState.current && PopupState.current.opened && PopupState.current.barWindow === dockWindow
    readonly property bool immediateEngaged: dockHover.hovered || windowsPopup.opened || popupOpen || dragAppId !== "" || shelfChip.dragActive
    readonly property bool engaged: immediateEngaged || revealArmed
    onEngagedChanged: {
        if (engaged) {
            holdTimer.stop()
            holdOpen = true
        } else {
            holdTimer.restart()
        }
    }
    Connections {
        target: revealHover
        function onHoveredChanged() {
            if (revealHover.hovered) {
                if (dockWindow.dockShown) dockWindow.revealArmed = true
                else revealTimer.restart()
            } else {
                revealTimer.stop()
                dockWindow.revealArmed = false
            }
        }
    }
    onFullscreenChanged: if (fullscreen) {
        revealTimer.stop()
        revealArmed = false
    }
    Timer {
        id: revealTimer
        interval: 250
        onTriggered: if (revealHover.hovered && !dockWindow.fullscreen) dockWindow.revealArmed = true
    }
    Timer {
        id: holdTimer
        interval: 420
        onTriggered: dockWindow.holdOpen = false
    }

    readonly property bool dockShown: {
        if (fullscreen) return false
        if (ShellLayout.dockVisibility === "always") return true
        if (ShellLayout.dockVisibility === "autohide") return engaged || holdOpen
        return !covered || engaged || holdOpen
    }

    function syncClearance() {
        const name = modelData ? modelData.name : ""
        if (clearanceScreen && clearanceScreen !== name)
            ShellLayout.setDockClearance(clearanceScreen, dockWindow, 0)
        clearanceScreen = name
        if (name)
            ShellLayout.setDockClearance(name, dockWindow, dockShown ? edgeClearance : 0, edge)
    }
    readonly property int edgeClearance: popupClearance + (vertical ? inputBloom : 0)
    onDockShownChanged: syncClearance()
    onEdgeClearanceChanged: syncClearance()
    onEdgeChanged: {
        if (popupOpen) PopupState.close()
        syncClearance()
    }
    onScreenChanged: syncClearance()
    Component.onCompleted: {
        syncClearance()
        syncDockModel()
    }
    Component.onDestruction: if (clearanceScreen) ShellLayout.setDockClearance(clearanceScreen, dockWindow, 0)

    ListModel { id: pinnedTiles }
    ListModel { id: extraTiles }
    property var pinnedKeys: []
    property var extraKeys: []
    property var slotMap: ({})
    readonly property var dockModel: DockWindows.model
    function syncDockModel() {
        const model = dockModel
        const nextMap = {}
        const nextPinned = []
        const nextExtra = []
        for (let i = 0; i < model.pinned.length; i++) {
            const s = model.pinned[i]
            nextMap[s.key] = s
            nextPinned.push(s.key)
        }
        for (let i = 0; i < model.extra.length; i++) {
            const s = model.extra[i]
            nextMap[s.key] = s
            nextExtra.push(s.key)
        }
        if (dragSlotKey && (!nextMap[dragSlotKey]?.pinned || nextMap[dragSlotKey].appId !== dragAppId))
            cancelDrag()
        slotMap = nextMap
        const pinsChanged = Dock.syncKeys(pinnedTiles, nextPinned)
        const extrasChanged = Dock.syncKeys(extraTiles, nextExtra)
        if (pinsChanged) pinnedKeys = nextPinned
        if (extrasChanged) extraKeys = nextExtra
        if (pinsChanged || extrasChanged) Qt.callLater(scrollFocusedIntoView)
    }
    onDockModelChanged: syncDockModel()
    Connections {
        target: Hypr
        function onActiveChanged() { Qt.callLater(dockWindow.scrollFocusedIntoView) }
    }
    function cancelDrag() {
        dragSlotKey = ""
        dragAppId = ""
        dragPoint = Qt.point(-1e6, -1e6)
    }
    function agentToneColor(tone) {
        switch (tone) {
        case "claude": return Colors.claudeBrand
        case "green": return Colors.green
        case "cyan": return Colors.cyan
        case "blue": return Colors.blue
        case "yellow": return Colors.yellow
        case "accent": return Colors.accent
        default: return Colors.surfaceRaised
        }
    }
    function scrollDockBy(delta) {
        if (!dockViewport.overflow) return
        if (vertical) dockViewport.contentY = Dock.scrollOffset(dockViewport.contentY + delta, dockViewport.contentHeight, dockViewport.height)
        else dockViewport.contentX = Dock.scrollOffset(dockViewport.contentX + delta, dockViewport.contentWidth, dockViewport.width)
    }
    function scrollFocusedIntoView() {
        if (pointerInside || dragSlotKey || windowsPopup.opened || !dockViewport.overflow) return
        const active = Hypr.active
        if (!active || !active.address) return
        let group = ""
        let index = -1
        for (let i = 0; i < pinnedKeys.length; i++) {
            const s = slotMap[pinnedKeys[i]]
            if (!s) continue
            if (s.kind === "window" ? s.address === active.address : Dock.matchesApp(s.appId, active, AppIcons.apps)) {
                group = "pinned"; index = i; break
            }
        }
        if (index < 0) {
            for (let j = 0; j < extraKeys.length; j++) {
                const s = slotMap[extraKeys[j]]
                if (!s) continue
                if (s.kind === "window" ? s.address === active.address : Dock.matchesApp(s.appId, active, AppIcons.apps)) {
                    group = "extra"; index = j; break
                }
            }
        }
        if (index < 0) return
        const center = Dock.slotCenter(group, index, slotMetrics)
        const viewLen = vertical ? dockViewport.height : dockViewport.width
        const contentLen = vertical ? dockViewport.contentHeight : dockViewport.contentWidth
        const nextOffset = Dock.scrollIntoView(scrollOffset, center - baseCellLength / 2, baseCellLength, viewLen, contentLen)
        if (vertical) dockViewport.contentY = nextOffset
        else dockViewport.contentX = nextOffset
    }

    readonly property color dockSurface: ShellLayout.blend(ShellLayout.dockBarSurface, Colors.lightBackground, 0.14)
    readonly property color dockBorder: ShellLayout.blend(Colors.selection, Colors.foreground, 0.16)
    readonly property color dockHighlight: Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, 0.14)

    screen: modelData
    visible: !fullscreen
    anchors { top: dockWindow.vertical; bottom: true; left: dockWindow.edge !== "right"; right: dockWindow.edge !== "left" }
    implicitHeight: maxDockDepth
    implicitWidth: maxDockDepth + sideTipWidth
    exclusiveZone: vertical ? -1 : reservesSpace ? popupClearance : 0
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "oninix-dock"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    color: "transparent"

    PanelWindow {
        screen: dockWindow.modelData
        visible: dockWindow.vertical && dockWindow.reservesSpace
        anchors { top: true; bottom: true; left: dockWindow.edge === "left"; right: dockWindow.edge === "right" }
        implicitWidth: dockWindow.popupClearance
        exclusiveZone: dockWindow.popupClearance
        color: "transparent"
        mask: Region {}
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "oninix-dock-reservation"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    }

    readonly property Item dockInput: dockShown ? activeInputZone : null
    mask: Region {
        Region { item: dockWindow.dockInput }
        Region { item: !dockWindow.dockShown && !dockWindow.fullscreen ? revealStrip : null }
    }

    component SettledAnchor: Item {
        required property string slotGroup
        property int slotIndex: 0
        readonly property real along: Dock.settledSlot(dockWindow.mainCenter,
            dockWindow.maxMainLength - dockWindow.capsuleMainPad * 2, dockWindow.scrollOffset, slotGroup, slotIndex, dockWindow.slotMetrics)
        x: dockWindow.vertical ? 0 : along
        y: dockWindow.vertical ? along : dockWindow.height - dockWindow.popupClearance
        width: 0
        height: 0
    }
    SettledAnchor { id: shelfPopupAnchor; slotGroup: "shelf" }
    SettledAnchor {
        id: windowMenuAnchor
        slotGroup: dockWindow.popupTile ? dockWindow.popupTile.slotGroup : ""
        slotIndex: dockWindow.popupTile ? dockWindow.popupTile.slotIndex : 0
        onXChanged: if (!dockWindow.vertical && windowsPopup.opened) windowsPopup.place()
    }

    Item {
        id: revealStrip
        readonly property real length: Math.min(dockWindow.mainLength * 0.65,
            Math.max(Shared.DesktopStyle.px(320), capsule.length + Shared.DesktopStyle.px(80)),
            dockWindow.vertical ? dockWindow.mainLength - 2 * PanelStyle.topChromeHeight : dockWindow.mainLength)
        readonly property var rect: Dock.edgeRect(dockWindow.edge, dockWindow.mainCenter, Math.max(0, length),
            dockWindow.revealDepth, 0, dockWindow.crossLength)
        x: rect.x; y: rect.y; width: rect.width; height: rect.height
        HoverHandler { id: revealHover }
    }

    Item {
        id: activeInputZone
        readonly property real length: Math.min(
            dockWindow.mainLength - (dockWindow.vertical ? 2 * PanelStyle.topChromeHeight : Shared.DesktopStyle.px(16)),
            capsule.length + Shared.DesktopStyle.px(24))
        readonly property var rect: Dock.edgeRect(dockWindow.edge, dockWindow.mainCenter, Math.max(0, length),
            dockWindow.popupClearance + (dockWindow.pointerInside ? dockWindow.inputBloom : Shared.DesktopStyle.px(8)), 0, dockWindow.crossLength)
        x: rect.x; y: rect.y; width: rect.width; height: rect.height
    }

    Item {
        id: stage
        anchors.fill: parent
        layer.enabled: true
        opacity: dockWindow.dockShown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
        transform: Translate {
            readonly property int distance: dockWindow.dockShown ? 0 : dockWindow.popupClearance + Shared.DesktopStyle.px(12)
            x: dockWindow.vertical ? (dockWindow.edge === "left" ? -distance : distance) : 0
            y: dockWindow.vertical ? 0 : distance
            Behavior on x { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
        }

        Rectangle {
            id: capsule
            readonly property real length: Math.min(dockWindow.maxMainLength, dockLine.length + dockWindow.capsuleMainPad * 2)
            readonly property var rect: Dock.edgeRect(dockWindow.edge, dockWindow.mainCenter, length,
                dockWindow.capsuleDepth, dockWindow.edgeGap, dockWindow.crossLength)
            x: rect.x; y: rect.y; width: rect.width; height: rect.height
            readonly property real defaultCornerRadius: Math.min(Shared.DesktopStyle.radiusPanelSurface, dockWindow.capsuleDepth / 2)
            readonly property real cornerRadius: ShellLayout.isLagoon && ShellLayout.lagoon.dockRadius === undefined
                && !Shared.DesktopStyle.panelCornersSquare ? dockWindow.capsuleDepth / 2 : Dock.dockCapsuleRadius(
                ShellLayout.hasDockRadius ? ShellLayout.dockRadius : null,
                Shared.DesktopStyle.radiusPanelSurface, dockWindow.capsuleDepth)
            radius: cornerRadius
            color: Qt.rgba(dockWindow.dockSurface.r, dockWindow.dockSurface.g, dockWindow.dockSurface.b, ShellLayout.dockOpacity)
            border.width: 1
            border.color: Qt.rgba(dockWindow.dockBorder.r, dockWindow.dockBorder.g, dockWindow.dockBorder.b, 0.72)

            Rectangle {
                readonly property real inset: capsule.radius * 0.65
                x: !dockWindow.vertical ? inset : dockWindow.edge === "left" ? capsule.width - 2 : 1
                y: dockWindow.vertical ? inset : 1
                width: dockWindow.vertical ? 1 : Math.max(0, capsule.width - 2 * inset)
                height: dockWindow.vertical ? Math.max(0, capsule.height - 2 * inset) : 1
                color: dockWindow.dockHighlight
            }

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.RightButton
                onClicked: dockWindow.openPanel("panels")
            }
        }

        Item {
            id: dockStrip
            readonly property real length: Math.max(0, Math.min(capsule.length - dockWindow.capsuleMainPad * 2, dockLine.length))
            readonly property int gap: dockWindow.edgeGap + dockWindow.capsuleCrossPad - dockWindow.indicatorOverhang
            readonly property int depth: dockWindow.vertical ? Math.max(0, dockWindow.crossLength - gap)
                : dockWindow.baseIconSize + dockWindow.hoverCeiling + dockWindow.indicatorOverhang
            readonly property var rect: Dock.edgeRect(dockWindow.edge, dockWindow.mainCenter, length, depth, gap, dockWindow.crossLength)
            x: rect.x; y: rect.y; width: rect.width; height: rect.height

            HoverHandler {
                id: dockHover
                onHoveredChanged: {
                    dockWindow.pointerInside = hovered
                    if (!hovered) dockWindow.pointerScene = -1e6
                }
                onPointChanged: {
                    if (hovered) dockWindow.pointerScene = dockWindow.main(point.scenePosition.x, point.scenePosition.y)
                }
            }

            readonly property var dropSlot: computeDrop(dockWindow.dragPoint, dockWindow.scrollOffset)
            function computeDrop(scene, scrollOffset) {
                if (!dockWindow.dragAppId) return null
                const p = pinnedRow.mapFromItem(null, scene.x, scene.y)
                const along = dockWindow.main(p.x, p.y)
                const across = dockWindow.cross(p.x, p.y)
                if (across < -Shared.DesktopStyle.px(24) || across > dockWindow.baseIconSize + Shared.DesktopStyle.px(24)) return null
                if (along < -Shared.DesktopStyle.px(20) || along > pinnedRow.length + Shared.DesktopStyle.px(20)) return null
                const slots = []
                for (let i = 0; i < pinnedRepeater.count; i++) {
                    const item = pinnedRepeater.itemAt(i)
                    if (!item) continue
                    slots.push({ target: item.appId, start: dockWindow.main(item.x, item.y), length: item.length })
                }
                return Dock.pinnedDropSlot(along, Dock.groupPinnedSlots(slots))
            }

            function finishDrag() {
                const dragged = dockWindow.dragAppId
                const slot = dropSlot
                dockWindow.cancelDrag()
                if (dragged && slot && slot.target && slot.target !== dragged)
                    PinnedApps.move(dragged, slot.target, slot.after)
            }

            component DockLine: Grid {
                columns: dockWindow.vertical ? 1 : Math.max(1, visibleChildren.filter(item => item.width > 0 && item.height > 0).length)
                spacing: dockWindow.slotGap
                readonly property real length: dockWindow.main(implicitWidth, implicitHeight)
            }

            component DockCell: Item {
                required property string slotGroup
                property int slotIndex: 0
                readonly property real baseCenter: Dock.slotCenter(slotGroup, slotIndex, dockWindow.slotMetrics)
                readonly property real targetScale: dockWindow.magnifyActive
                    ? Dock.magnifyScale(dockWindow.pointerInBase - baseCenter, dockWindow.baseIconSize, ShellLayout.dockMagnify) : 1.0
                property real animScale: targetScale
                Behavior on animScale { NumberAnimation { duration: Shared.DesktopStyle.fast; easing.type: Easing.OutCubic } }
                readonly property int length: Math.round(dockWindow.baseIconSize * (1 + (animScale - 1) * 0.65)) + Shared.DesktopStyle.px(6)
                width: dockWindow.vertical ? dockWindow.baseIconSize : length
                height: dockWindow.vertical ? length : dockWindow.baseIconSize
            }

            component DockIconFrame: Item {
                required property real iconScale
                readonly property int inset: Dock.dockLift(iconScale, dockWindow.baseIconSize) + Shared.DesktopStyle.px(3)
                readonly property int hitDepth: width + inset
                readonly property var rect: Dock.edgeRect(dockWindow.edge,
                    dockWindow.main(parent.width, parent.height) / 2, width, width, inset, dockWindow.cross(parent.width, parent.height))
                width: Math.round(dockWindow.baseIconSize * iconScale)
                height: width
                x: rect.x; y: rect.y
                readonly property int glyphPx: Math.max(Shared.DesktopStyle.px(18), Math.round(width * 0.5))
            }

            component DockTooltip: Rectangle {
                id: tooltip
                required property Item icon
                required property string label
                readonly property int gap: Shared.DesktopStyle.px(8)
                readonly property int padding: Shared.DesktopStyle.px(16)
                x: Math.round(!dockWindow.vertical ? (parent.width - width) / 2
                    : dockWindow.edge === "left" ? icon.x + icon.width + gap : icon.x - width - gap)
                y: Math.round(dockWindow.vertical ? (parent.height - height) / 2 : icon.y - height - gap)
                width: Math.min(dockWindow.sideTipWidth, tooltipText.implicitWidth + padding)
                height: tooltipText.implicitHeight + Shared.DesktopStyle.px(8)
                radius: Shared.DesktopStyle.radiusControl
                color: Qt.rgba(Colors.background.r, Colors.background.g, Colors.background.b, 0.92)
                border.width: 1
                border.color: Colors.selection
                UiLabel {
                    id: tooltipText
                    anchors.centerIn: parent
                    width: tooltip.width - tooltip.padding
                    text: tooltip.label
                    font.pixelSize: Shared.DesktopStyle.px(12)
                    font.weight: Font.Medium
                    elide: Text.ElideRight
                }
            }

            component DockDivider: Item {
                width: dockWindow.vertical ? dockWindow.baseIconSize : dockWindow.dividerLength
                height: dockWindow.vertical ? dockWindow.dividerLength : dockWindow.baseIconSize
                Rectangle {
                    anchors.centerIn: parent
                    readonly property int length: Math.round(dockWindow.baseIconSize * 0.58)
                    width: dockWindow.vertical ? length : 1
                    height: dockWindow.vertical ? 1 : length
                    color: Colors.foreground
                    opacity: 0.18
                }
            }

            component DockUtility: DockCell {
                id: util
                required property string glyph
                required property string label
                property var themeIconNames: []
                property color glyphColor: Colors.accent
                property bool alert: false
                signal triggered()
                signal rightTriggered()

                readonly property string themeIcon: AppIcons.namedIcon(themeIconNames)
                readonly property bool useThemeIcon: ShellLayout.dockIconStyle === "theme" && themeIcon !== ""
                DockIconFrame {
                    id: utilVisual
                    iconScale: util.animScale

                    Rectangle {
                        anchors.fill: parent
                        radius: Dock.dockTileRadius(width, capsule.radius, capsule.defaultCornerRadius)
                        color: util.useThemeIcon
                            ? Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, utilMouse.pressed ? 0.18 : utilMouse.containsMouse ? 0.11 : 0)
                            : Qt.rgba(Colors.lightBackground.r, Colors.lightBackground.g, Colors.lightBackground.b, utilMouse.pressed ? 0.92 : utilMouse.containsMouse ? 0.85 : 0.62)
                        border.width: !util.useThemeIcon || utilMouse.containsMouse ? 1 : 0
                        border.color: utilMouse.containsMouse ? Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, 0.22)
                            : Qt.rgba(Colors.selection.r, Colors.selection.g, Colors.selection.b, 0.7)
                        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
                    }
                    TintedIcon {
                        visible: util.useThemeIcon
                        anchors.centerIn: parent
                        width: Math.round(parent.width * 0.84)
                        height: width
                        source: util.useThemeIcon ? util.themeIcon : ""
                        sourceSize: Qt.size(dockWindow.iconRasterSize, dockWindow.iconRasterSize)
                        tinted: IconTint.dock
                    }
                    UiIcon {
                        visible: !util.useThemeIcon
                        anchors.centerIn: parent
                        text: util.glyph
                        color: util.alert ? Colors.red : util.glyphColor
                        size: utilVisual.glyphPx
                    }
                    Rectangle {
                        visible: util.alert
                        anchors { top: parent.top; right: parent.right; margins: Shared.DesktopStyle.px(3) }
                        width: Shared.DesktopStyle.px(8); height: width; radius: width / 2
                        color: Colors.red
                        border.width: 1
                        border.color: Colors.background
                    }
                }

                DockTooltip {
                    visible: utilMouse.containsMouse && !dockWindow.dragAppId && !windowsPopup.opened
                    icon: utilVisual
                    label: util.label
                }

                Accessible.role: Accessible.Button
                Accessible.name: util.label
                Accessible.onPressAction: util.triggered()

                MouseArea {
                    id: utilMouse
                    readonly property var rect: dockWindow.cellRect(util, utilVisual.hitDepth, 0)
                    x: rect.x; y: rect.y; width: rect.width; height: rect.height
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    cursorShape: Qt.PointingHandCursor
                    onPressed: PopupState.barPressed(utilMouse)
                    onClicked: m => m.button === Qt.RightButton ? util.rightTriggered() : util.triggered()
                }
            }

            component DockAppTile: DockCell {
                id: tile
                required property string slotKey
                property bool pinned: true
                readonly property var slot: dockWindow.slotMap[slotKey] || null
                readonly property string appId: slot ? slot.appId : ""
                readonly property bool isWindow: !!slot && slot.kind === "window"
                readonly property string address: isWindow ? (slot.address || "") : ""
                readonly property var window: isWindow ? slot.window : null
                readonly property bool byClass: appId.startsWith("class:")
                readonly property var entry: AppIcons.apps[appId]
                readonly property string appClass: byClass ? appId.slice(6) : entry ? entry.startupClass || entry.name : appId
                readonly property string name: entry ? entry.name : byClass ? Dock.prettyClassName(appId.slice(6)) : appId
                readonly property string liveTitle: isWindow && window ? Hypr.title(window) : ""
                readonly property int running: isWindow ? (slot.minimized ? 0 : 1) : Minimized.visibleOf(appId).length
                readonly property int minimized: isWindow ? (slot.minimized ? 1 : 0) : Minimized.minimizedOf(appId).length
                readonly property bool focused: {
                    const a = Hypr.active
                    if (!a || !a.address) return false
                    if (isWindow) return a.address === address
                    return Dock.matchesApp(appId, a, AppIcons.apps)
                }
                readonly property bool attention: isWindow
                    ? (minimized > 0 && !!Minimized.urgent[address])
                    : (minimized > 0 && Minimized.isUrgent(appId))
                readonly property string badge: (!slot || slot.showBadge) ? Minimized.badge(appId) : ""
                readonly property string tag: slot ? (slot.tag || "") : ""
                readonly property string agentTone: slot ? (slot.agentTone || "") : ""
                readonly property string agentGlyph: slot ? (slot.agentGlyph || "") : ""
                readonly property color tagBg: agentTone !== ""
                    ? dockWindow.agentToneColor(agentTone)
                    : (focused ? Colors.accent : Colors.surfaceRaised)
                readonly property color tagFg: agentTone !== ""
                    ? Colors.best([Colors.background, Colors.bright, Colors.foreground], tagBg)
                    : (focused ? Colors.onAccent : Colors.foreground)
                readonly property string tooltipLabel: isWindow
                    ? Dock.windowLabel(name, liveTitle, slot.agentKey ? { key: slot.agentKey, name: slot.agentName } : null, minimized > 0)
                    : name
                readonly property string themeIcon: entry ? AppIcons.icon(entry) : AppIcons.classIcon(appClass)
                readonly property bool useThemeIcon: ShellLayout.dockIconStyle === "theme" && themeIcon !== ""
                readonly property bool hovered: tileMouse.containsMouse

                opacity: dockWindow.dragAppId === appId && appId !== "" ? 0.35 : 1

                Component.onDestruction: dockWindow.forgetTile(tile)

                DockIconFrame {
                    id: iconFrame
                    iconScale: tile.animScale

                    Rectangle {
                        anchors.fill: parent
                        radius: Dock.dockTileRadius(width, capsule.radius, capsule.defaultCornerRadius)
                        color: tile.useThemeIcon
                            ? Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, tileMouse.pressed ? 0.18 : tileMouse.containsMouse ? 0.11 : tile.focused ? 0.08 : 0)
                            : Qt.rgba(Colors.lightBackground.r, Colors.lightBackground.g, Colors.lightBackground.b, tileMouse.pressed ? 0.92 : tileMouse.containsMouse ? 0.85 : 0.62)
                        border.width: !tile.useThemeIcon || tile.focused || tileMouse.containsMouse ? 1 : 0
                        border.color: tile.focused ? Qt.rgba(Colors.accent.r, Colors.accent.g, Colors.accent.b, 0.72)
                            : tileMouse.containsMouse ? Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, 0.22)
                            : Qt.rgba(Colors.selection.r, Colors.selection.g, Colors.selection.b, 0.7)
                        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
                    }

                    TintedIcon {
                        visible: tile.useThemeIcon
                        anchors.centerIn: parent
                        width: Math.round(parent.width * 0.84)
                        height: width
                        source: tile.useThemeIcon ? tile.themeIcon : ""
                        sourceSize: Qt.size(dockWindow.iconRasterSize, dockWindow.iconRasterSize)
                        tinted: IconTint.dock
                        opacity: tile.minimized > 0 && tile.running === 0 ? 0.72 : 1.0
                    }

                    ApplicationIcon {
                        visible: !tile.useThemeIcon
                        anchors.centerIn: parent
                        appClass: tile.agentGlyph !== "" ? "" : tile.appClass
                        appId: tile.agentGlyph !== "" ? "" : (tile.entry ? tile.appId : "")
                        glyph: tile.agentGlyph !== "" ? tile.agentGlyph : Hypr.icon(tile.appClass)
                        iconSize: Math.max(Shared.DesktopStyle.px(18), Math.round(parent.width * 0.5))
                        glyphColor: tile.focused ? Colors.accent : Colors.foreground
                        opacity: tile.minimized > 0 && tile.running === 0 ? 0.72 : 1.0
                    }

                    Rectangle {
                        visible: tile.badge !== ""
                        anchors { right: parent.right; top: parent.top; rightMargin: -Shared.DesktopStyle.px(2); topMargin: -Shared.DesktopStyle.px(2) }
                        height: tile.badge === "dot" ? Shared.DesktopStyle.px(9) : Shared.DesktopStyle.px(16)
                        width: tile.badge === "dot" ? Shared.DesktopStyle.px(9) : Math.max(height, dockBadgeText.implicitWidth + Shared.DesktopStyle.px(8))
                        radius: height / 2
                        color: Colors.red
                        border.width: 1
                        border.color: Colors.background
                        Text {
                            id: dockBadgeText
                            visible: tile.badge !== "dot"
                            anchors.centerIn: parent
                            text: tile.badge
                            font.family: Colors.textFont
                            font.pixelSize: Shared.DesktopStyle.px(10)
                            font.bold: true
                            color: Colors.background
                        }
                    }

                    Rectangle {
                        visible: tile.tag !== ""
                        anchors { right: parent.right; bottom: parent.bottom; rightMargin: -Shared.DesktopStyle.px(2); bottomMargin: -Shared.DesktopStyle.px(2) }
                        height: Shared.DesktopStyle.px(15)
                        width: Math.max(height, dockTagText.implicitWidth + Shared.DesktopStyle.px(7))
                        radius: height / 2
                        color: tile.tagBg
                        border.width: 1
                        border.color: tile.agentTone !== "" || tile.focused ? Colors.background : Colors.selection
                        Text {
                            id: dockTagText
                            anchors.centerIn: parent
                            text: tile.tag
                            font.family: Colors.textFont
                            font.pixelSize: Shared.DesktopStyle.px(10)
                            font.bold: true
                            color: tile.tagFg
                        }
                    }
                }

                DockLine {
                    readonly property var rect: Dock.edgeRect(dockWindow.edge,
                        tile.length / 2, length, dockWindow.cross(implicitWidth, implicitHeight),
                        -dockWindow.indicatorOverhang, dockWindow.baseIconSize)
                    x: rect.x; y: rect.y
                    spacing: Shared.DesktopStyle.px(3)
                    visible: tile.running > 0 || tile.minimized > 0
                    Rectangle {
                        visible: tile.running > 0
                        property int length: tile.focused ? Shared.DesktopStyle.px(14) : Shared.DesktopStyle.px(6)
                        width: dockWindow.vertical ? Shared.DesktopStyle.px(3) : length
                        height: dockWindow.vertical ? length : Shared.DesktopStyle.px(3)
                        radius: Math.min(width, height) / 2
                        color: tile.focused ? Colors.accent : Colors.foreground
                        opacity: tile.focused ? 1 : 0.72
                        Behavior on length { NumberAnimation { duration: Shared.DesktopStyle.fast; easing.type: Easing.OutCubic } }
                    }
                    Repeater {
                        model: Math.min(3, tile.minimized)
                        Rectangle {
                            width: Shared.DesktopStyle.px(4); height: width; radius: width / 2
                            color: tile.attention ? Colors.yellow : Colors.muted
                        }
                    }
                }

                DockTooltip {
                    visible: tileMouse.containsMouse && !dockWindow.dragAppId && (tile.isWindow || tile.minimized === 0) && !windowsPopup.opened
                    icon: iconFrame
                    label: tile.tooltipLabel
                }

                Accessible.role: Accessible.Button
                Accessible.name: tile.tooltipLabel
                Accessible.onPressAction: tile.isWindow && tile.window ? Minimized.show(tile.window)
                    : tile.pinned ? PinnedApps.launch(tile.appId) : Minimized.activate(tile.appId)

                MouseArea {
                    id: tileMouse
                    readonly property var rect: dockWindow.cellRect(tile, iconFrame.hitDepth, 0)
                    x: rect.x; y: rect.y; width: rect.width; height: rect.height
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                    cursorShape: Qt.PointingHandCursor
                    onContainsMouseChanged: if (containsMouse) dockWindow.hoverTile(tile)
                    onPressed: PopupState.barPressed(tileMouse)
                    onClicked: m => {
                        if (m.button === Qt.RightButton) dockWindow.menuTile(tile)
                        else if (m.button === Qt.MiddleButton && tile.entry) PinnedApps.start(tile.appId)
                        else if (tile.isWindow && tile.window) Minimized.show(tile.window)
                        else if (tile.pinned) PinnedApps.launch(tile.appId)
                        else Minimized.activate(tile.appId)
                    }
                }

                DragHandler {
                    enabled: tile.pinned
                    target: null
                    dragThreshold: Shared.DesktopStyle.px(8)
                    acceptedButtons: Qt.LeftButton
                    cursorShape: Qt.ClosedHandCursor
                    onActiveChanged: {
                        if (active && tile.appId) {
                            PopupState.close()
                            dockWindow.dragSlotKey = tile.slotKey
                            dockWindow.dragAppId = tile.appId
                        } else if (dockWindow.dragSlotKey === tile.slotKey && tile.appId !== "") {
                            dockStrip.finishDrag()
                        }
                    }
                    onCentroidChanged: if (active) dockWindow.dragPoint = centroid.scenePosition
                }
            }

            Flickable {
                id: dockViewport
                anchors.fill: parent
                interactive: false
                readonly property bool overflow: dockLine.length > dockStrip.length
                clip: overflow
                boundsBehavior: Flickable.StopAtBounds
                contentWidth: dockWindow.vertical ? width : dockLine.length
                contentHeight: dockWindow.vertical ? dockLine.length : height

                function boundScroll() {
                    const x = Dock.scrollOffset(contentX, contentWidth, width)
                    const y = Dock.scrollOffset(contentY, contentHeight, height)
                    if (contentX !== x) contentX = x
                    if (contentY !== y) contentY = y
                }
                onContentXChanged: boundScroll()
                onContentYChanged: boundScroll()
                onContentWidthChanged: { boundScroll(); if (!dockWindow.vertical) Qt.callLater(dockWindow.scrollFocusedIntoView) }
                onContentHeightChanged: { boundScroll(); if (dockWindow.vertical) Qt.callLater(dockWindow.scrollFocusedIntoView) }
                onWidthChanged: boundScroll()
                onHeightChanged: boundScroll()
                WheelHandler {
                    enabled: dockViewport.overflow && !dockWindow.vertical
                    property: "contentX"; orientation: Qt.Horizontal; rotationScale: -28
                }
                WheelHandler {
                    enabled: dockViewport.overflow
                    property: dockWindow.vertical ? "contentY" : "contentX"
                    orientation: Qt.Vertical; rotationScale: -28
                }

                DockLine {
                    id: dockLine
                    readonly property var rect: Dock.edgeRect(dockWindow.edge,
                        Math.max(length, dockStrip.length) / 2, length, dockWindow.baseIconSize,
                        dockWindow.indicatorOverhang, dockStrip.depth)
                    x: rect.x; y: rect.y

                    DockUtility {
                        slotGroup: "left"; slotIndex: 0
                        glyph: "\u{F003B}"
                        themeIconNames: ["view-app-grid", "applications-all"]
                        label: "Applications"
                        onTriggered: dockWindow.openPanel("launchpad")
                        onRightTriggered: dockWindow.openPanel("apps")
                    }
                    DockUtility {
                        slotGroup: "left"; slotIndex: 1
                        glyph: "\u{F03EB}"
                        themeIconNames: ["accessories-notes", "knotes", "accessories-text-editor"]
                        label: MeetingsData.active ? "Meeting recording · " + MeetingsData.clock(MeetingsData.active.elapsed) : "Notebook"
                        alert: !!MeetingsData.active
                        onTriggered: dockWindow.openPanel("notebook")
                    }

                    DockDivider {}

                    Item {
                        id: pinnedContainer
                        visible: dockWindow.pinnedKeys.length > 0
                        width: visible ? pinnedRow.implicitWidth : 0
                        height: visible ? pinnedRow.implicitHeight : 0

                        DockLine {
                            id: pinnedRow
                            Repeater {
                                id: pinnedRepeater
                                model: pinnedTiles
                                DockAppTile {
                                    required property int index
                                    slotGroup: "pinned"
                                    slotIndex: index
                                    pinned: true
                                }
                            }
                        }

                        Rectangle {
                            visible: dockStrip.dropSlot !== null
                            readonly property real start: dockStrip.dropSlot ? Math.max(0, dockStrip.dropSlot.main - Shared.DesktopStyle.px(2)) : 0
                            x: dockWindow.vertical ? Shared.DesktopStyle.px(4) : start
                            y: dockWindow.vertical ? start : Shared.DesktopStyle.px(4)
                            width: dockWindow.vertical ? dockWindow.baseIconSize - Shared.DesktopStyle.px(8) : Shared.DesktopStyle.px(3)
                            height: dockWindow.vertical ? Shared.DesktopStyle.px(3) : dockWindow.baseIconSize - Shared.DesktopStyle.px(8)
                            radius: Math.min(Shared.DesktopStyle.radiusPanel, capsule.radius)
                            color: Colors.accent
                        }
                    }

                    DockDivider { visible: dockWindow.extraKeys.length > 0 }
                    Repeater {
                        model: extraTiles
                        DockAppTile {
                            required property int index
                            slotGroup: "extra"
                            slotIndex: index
                            pinned: false
                        }
                    }

                    DockDivider {}
                    DockCell {
                        id: shelfHost
                        slotGroup: "shelf"
                        visible: dockWindow.hasShelf
                        readonly property string themeIcon: AppIcons.namedIcon(["folder-bookmark", "folder-favorites", "folder"])
                        readonly property bool useThemeIcon: ShellLayout.dockIconStyle === "theme" && themeIcon !== ""
                        DockIconFrame {
                            id: shelfVisual
                            iconScale: shelfHost.animScale

                            Rectangle {
                                anchors.fill: parent
                                radius: Dock.dockTileRadius(width, capsule.radius, capsule.defaultCornerRadius)
                                color: shelfHost.useThemeIcon
                                    ? Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, shelfChip.dragActive ? 0.20 : shelfChip.hovered ? 0.11 : 0)
                                    : Qt.rgba(Colors.lightBackground.r, Colors.lightBackground.g, Colors.lightBackground.b, shelfChip.dragActive ? 0.92 : shelfChip.hovered ? 0.85 : 0.62)
                                border.width: !shelfHost.useThemeIcon || shelfChip.hovered || shelfChip.dragActive ? 1 : 0
                                border.color: shelfChip.dragActive ? Colors.accent
                                    : shelfChip.hovered ? Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, 0.22)
                                    : Qt.rgba(Colors.selection.r, Colors.selection.g, Colors.selection.b, 0.7)
                                Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
                            }

                            TintedIcon {
                                visible: shelfHost.useThemeIcon
                                anchors.centerIn: parent
                                width: Math.round(parent.width * 0.84)
                                height: width
                                source: shelfHost.useThemeIcon ? shelfHost.themeIcon : ""
                                sourceSize: Qt.size(dockWindow.iconRasterSize, dockWindow.iconRasterSize)
                                tinted: IconTint.dock
                            }
                            UiIcon {
                                visible: !shelfHost.useThemeIcon
                                anchors.centerIn: parent
                                text: "\u{F0C3F}"
                                color: shelfChip.dragActive ? Colors.accent : Colors.foreground
                                size: shelfVisual.glyphPx
                            }

                            Rectangle {
                                visible: shelfChip.itemCount > 0 || shelfChip.dragActive
                                anchors { top: parent.top; right: parent.right; topMargin: -Shared.DesktopStyle.px(1); rightMargin: -Shared.DesktopStyle.px(1) }
                                height: shelfChip.itemCount > 0 ? Shared.DesktopStyle.px(16) : Shared.DesktopStyle.px(9)
                                width: shelfChip.itemCount > 0 ? Math.max(height, shelfCountText.implicitWidth + Shared.DesktopStyle.px(8)) : height
                                radius: height / 2
                                color: Colors.accent
                                border.width: 1
                                border.color: Colors.background
                                Text {
                                    id: shelfCountText
                                    visible: shelfChip.itemCount > 0
                                    anchors.centerIn: parent
                                    text: String(shelfChip.itemCount)
                                    font.family: Colors.textFont
                                    font.pixelSize: Shared.DesktopStyle.px(10)
                                    font.bold: true
                                    color: Colors.background
                                }
                            }
                        }

                        ShelfChip {
                            id: shelfChip
                            readonly property var rect: dockWindow.cellRect(shelfHost, shelfVisual.hitDepth, 0)
                            x: rect.x; y: rect.y; width: rect.width; height: rect.height
                            customContent: true
                            popupAnchor: shelfPopupAnchor
                            barWindow: dockWindow
                        }

                        DockTooltip {
                            visible: shelfChip.hovered && !dockWindow.dragAppId && !shelfChip.popupOpen && !windowsPopup.opened
                            icon: shelfVisual
                            label: shelfChip.itemCount > 0 ? "Shelf · " + shelfChip.itemCount : "Shelf · Drop files"
                        }
                    }
                    DockUtility {
                        slotGroup: "overview"; slotIndex: 0
                        glyph: "\u{F056E}"
                        themeIconNames: ["multitasking-view", "preferences-system-windows", "preferences-desktop-activities"]
                        label: "Windows overview"
                        glyphColor: Colors.foreground
                        onTriggered: dockWindow.openTool("overview")
                    }
                }
            }
        }

        component DockScrollButton: Rectangle {
            id: scrollBtn
            required property bool forward
            readonly property bool canScroll: dockViewport.overflow && (forward
                ? dockWindow.scrollOffset < (dockLine.length - dockStrip.length) - 1
                : dockWindow.scrollOffset > 1)
            visible: canScroll
            width: Shared.DesktopStyle.px(22)
            height: width
            radius: width / 2
            x: dockWindow.vertical
                ? Math.round(capsule.x + (capsule.width - width) / 2)
                : Math.round(forward ? capsule.x + capsule.width - width - Shared.DesktopStyle.px(3) : capsule.x + Shared.DesktopStyle.px(3))
            y: dockWindow.vertical
                ? Math.round(forward ? capsule.y + capsule.height - height - Shared.DesktopStyle.px(3) : capsule.y + Shared.DesktopStyle.px(3))
                : Math.round(capsule.y + (capsule.height - height) / 2)
            color: Qt.rgba(Colors.surfaceRaised.r, Colors.surfaceRaised.g, Colors.surfaceRaised.b, scrollMouse.pressed ? 0.96 : scrollMouse.containsMouse ? 0.92 : 0.84)
            border.width: 1
            border.color: scrollMouse.containsMouse ? Colors.accent : Colors.selection
            UiIcon {
                anchors.centerIn: parent
                text: dockWindow.vertical ? (scrollBtn.forward ? "\u{F0140}" : "\u{F0143}") : (scrollBtn.forward ? "\u{F0142}" : "\u{F0141}")
                size: Shared.DesktopStyle.px(13)
                color: scrollMouse.containsMouse ? Colors.accent : Colors.foreground
            }
            Accessible.role: Accessible.Button
            Accessible.name: forward ? "Scroll dock forward" : "Scroll dock back"
            Accessible.onPressAction: dockWindow.scrollDockBy((forward ? 1 : -1) * Math.max(dockWindow.baseCellLength * 2, Math.round(dockStrip.length * 0.45)))
            MouseArea {
                id: scrollMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: dockWindow.scrollDockBy((scrollBtn.forward ? 1 : -1) * Math.max(dockWindow.baseCellLength * 2, Math.round(dockStrip.length * 0.45)))
            }
        }
        DockScrollButton { forward: false }
        DockScrollButton { forward: true }
    }

    property string popupApp: ""
    property string popupAddress: ""
    property string popupName: ""
    property bool popupPinned: false
    property bool popupEntry: false
    property Item popupTile: null
    function targetTile(tile) {
        popupApp = tile.appId
        popupAddress = tile.isWindow ? (tile.address || "") : ""
        popupName = tile.isWindow && tile.slot && tile.slot.agentName && tile.slot.agentKey !== "agent"
            ? (tile.name + " · " + tile.slot.agentName) : tile.name
        popupPinned = tile.pinned
        popupEntry = !!tile.entry
        popupTile = tile
    }
    function hoverTile(tile) {
        if (windowsPopup.pinned) return
        if (!tile.isWindow && tile.minimized > 0) targetTile(tile)
        else if (windowsPopup.opened) windowsPopup.dismiss()
    }
    function menuTile(tile) {
        const same = popupApp === tile.appId && (typeof popupAddress === "string" ? popupAddress : "") === (tile.address || "")
        if (windowsPopup.pinned && same) windowsPopup.dismiss()
        else { targetTile(tile); windowsPopup.reveal(true, windowMenuAnchor) }
    }
    function forgetTile(tile) {
        if (tile.pinned && dragSlotKey && dragSlotKey === tile.slotKey) cancelDrag()
        if (popupTile === tile) { popupTile = null; popupAddress = ""; windowsPopup.dismiss() }
    }

    BarPopup {
        id: windowsPopup
        readonly property var windows: dockWindow.popupApp ? Minimized.listOf(dockWindow.popupApp) : []
        readonly property bool isWindowTarget: dockWindow.popupAddress !== ""
        readonly property var targetWindow: isWindowTarget ? (windows.find(c => c.address === dockWindow.popupAddress) || null) : null
        readonly property var displayedWindows: isWindowTarget ? (targetWindow ? [targetWindow] : []) : windows
        function run(action) { dismiss(); action() }
        anchorItem: windowMenuAnchor
        barWindow: dockWindow
        cardWidth: Shared.DesktopStyle.cardNarrow
        triggerHovered: !!dockWindow.popupTile && !dockWindow.popupTile.isWindow && dockWindow.popupTile.minimized > 0 && dockWindow.popupTile.hovered && dockWindow.dragAppId === ""

        UiLabel {
            Layout.fillWidth: true
            text: dockWindow.popupName
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.px(12)
            elide: Text.ElideRight
        }
        UiLabel {
            visible: !windowsPopup.displayedWindows.length
            Layout.fillWidth: true
            text: "No open windows"
            color: Colors.muted
        }
        Repeater {
            model: windowsPopup.displayedWindows
            RowLayout {
                id: windowRow
                required property var modelData
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.px(6)
                UiButton {
                    Layout.fillWidth: true
                    text: Minimized.title(windowRow.modelData) + (Minimized.isMinimized(windowRow.modelData) ? "  · minimized" : "")
                    onClicked: windowsPopup.run(() => Minimized.show(windowRow.modelData))
                }
                UiButton {
                    glyph: "\u{F0156}"
                    Accessible.name: "Close " + Minimized.title(windowRow.modelData)
                    onClicked: Minimized.close(windowRow.modelData)
                }
            }
        }
        GridLayout {
            visible: windowsPopup.pinned
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Shared.DesktopStyle.px(6)
            rowSpacing: Shared.DesktopStyle.px(6)
            UiButton {
                visible: windowsPopup.isWindowTarget && !!windowsPopup.targetWindow && !Minimized.isMinimized(windowsPopup.targetWindow)
                Layout.fillWidth: true
                text: "Minimize"
                onClicked: windowsPopup.run(() => Minimized.minimize(windowsPopup.targetWindow))
            }
            UiButton {
                visible: windowsPopup.isWindowTarget && !!windowsPopup.targetWindow && Minimized.isMinimized(windowsPopup.targetWindow)
                Layout.fillWidth: true
                text: "Restore"
                onClicked: windowsPopup.run(() => Minimized.show(windowsPopup.targetWindow))
            }
            UiButton {
                visible: windowsPopup.isWindowTarget && !!windowsPopup.targetWindow
                Layout.fillWidth: true
                text: "Close"
                danger: true
                onClicked: windowsPopup.run(() => Minimized.close(windowsPopup.targetWindow))
            }
            UiButton {
                visible: dockWindow.popupEntry
                Layout.fillWidth: true
                text: "New window"
                onClicked: windowsPopup.run(() => PinnedApps.start(dockWindow.popupApp))
            }
            UiButton {
                visible: (!windowsPopup.isWindowTarget || windowsPopup.windows.length > 1)
                    && windowsPopup.windows.some(c => !Minimized.isMinimized(c))
                Layout.fillWidth: true
                text: "Minimize all"
                onClicked: windowsPopup.run(() => Minimized.minimizeApp(dockWindow.popupApp))
            }
            UiButton {
                visible: dockWindow.popupEntry
                Layout.fillWidth: true
                text: dockWindow.popupPinned ? "Remove from dock" : "Keep in dock"
                onClicked: windowsPopup.run(() => PinnedApps.toggle(dockWindow.popupApp))
            }
            UiButton {
                visible: windowsPopup.isWindowTarget ? windowsPopup.windows.length > 1 : windowsPopup.windows.length > 0
                Layout.fillWidth: true
                text: "Close all"
                danger: true
                onClicked: windowsPopup.run(() => Minimized.closeApp(dockWindow.popupApp))
            }
            UiButton {
                Layout.fillWidth: true
                text: "Apps & icons"
                onClicked: windowsPopup.run(() => PinnedApps.settingsRequested())
            }
        }
    }
}
