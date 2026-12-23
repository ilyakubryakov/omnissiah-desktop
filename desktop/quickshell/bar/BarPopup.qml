import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared
import "DockLogic.js" as Dock
import "PopupLogic.js" as Popup

PanelWindow {
    id: root
    required property Item anchorItem
    required property var barWindow
    property bool triggerHovered: false
    readonly property string barEdge: barWindow ? (barWindow.popupEdge || barWindow.edge || "") : ""
    property bool above: barEdge === "bottom"
    property bool compactMenu: false
    property bool islandSheet: false
    property bool notificationSheet: false
    readonly property int contentInset: compactMenu ? Shared.DesktopStyle.space2 : Shared.DesktopStyle.space4
    property int cardWidth: Shared.DesktopStyle.cardDefault
    property bool opened: false
    property bool pinned: false
    property var popupSection: null
    property bool yielding: false
    property bool retired: false
    readonly property bool interactive: opened && !yielding && !blocked
    readonly property var cardKeyboardFocus: interactive && pinned && focusOnPin
        ? (notificationSheet ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.OnDemand) : WlrKeyboardFocus.None
    readonly property bool catchesOutside: interactive && Popup.outsideCloses(root)
    property bool focusOnPin: true
    property bool catchBarClicks: false
    property bool suppressed: false
    property bool holding: false
    onHoldingChanged: { touch(); if (!holding && !engaged && !pinned && hoverOpens) leave.restart() }
    property bool hoverOpens: true
    property int idleClose: 0
    property real lastActivity: 0
    property Item triggerItem: anchorItem
    function touch() { lastActivity = Date.now() }
    property color tone: Colors.accent
    default property alias content: column.data
    readonly property bool engaged: triggerHovered || hover.hovered
    property real anchorX: 0
    property real anchorY: 0
    function anchorPosition(item) {
        const target = PopupState.panelAnchor(item || anchorItem)
        if (!target || !barWindow?.contentItem) return null
        const point = target.mapToItem(barWindow.contentItem, 0, 0)
        return Qt.point(point.x + target.width / 2, point.y + target.height / 2)
    }
    function place() {
        const point = anchorPosition()
        if (!point) return false
        anchorX = point.x
        anchorY = point.y
        return true
    }
    readonly property string sideEdge: Dock.isVertical(barEdge) ? barEdge : ""
    readonly property int screenWidth: screen ? screen.width : Shared.DesktopStyle.px(1920)
    readonly property int screenHeight: screen ? screen.height : Shared.DesktopStyle.px(1080)
    readonly property int cardGap: Shared.DesktopStyle.px(8)
    readonly property int sideOffset: sideEdge ? barClearance + Shared.DesktopStyle.px(6) : 0
    readonly property int leftInset: sideEdge ? 0 : ShellLayout.dockEdgeClearanceFor(screen?.name, "left")
    readonly property int rightInset: sideEdge ? 0 : ShellLayout.dockEdgeClearanceFor(screen?.name, "right")
    readonly property int fittedWidth: Math.min(cardWidth, sideEdge || leftInset || rightInset
        ? Math.max(cardGap, screenWidth - 2 * cardGap - sideOffset - leftInset - rightInset)
        : Math.max(Shared.DesktopStyle.px(200), screenWidth - 2 * cardGap))
    screen: barWindow ? barWindow.screen : null
    readonly property int barClearance: root.barWindow && root.barWindow.popupClearance !== undefined
        ? root.barWindow.popupClearance
        : (root.barWindow ? root.barWindow.height : PanelStyle.barHeight) + PanelStyle.outerGap
    readonly property int barDistance: barClearance + Shared.DesktopStyle.px(6)
    readonly property int viewTop: islandSheet ? 0 : sideEdge ? PanelStyle.topChromeHeight + cardGap : above ? cardGap : barDistance
    readonly property int viewBottom: screenHeight - (above && !sideEdge ? barDistance : cardGap)
    readonly property real barLeftX: barWindow
        ? (!barWindow.anchors.left && barWindow.anchors.right
            ? screenWidth - barWindow.width - (barWindow.margins?.right ?? 0)
            : (barWindow.margins?.left ?? 0))
        : 0
    readonly property int targetLeft: sideEdge === "left" ? sideOffset
        : sideEdge === "right" ? screenWidth - sideOffset - fittedWidth
        : Math.round(Dock.cardLeft(barLeftX + anchorX, fittedWidth,
            screenWidth, cardGap + leftInset, cardGap + rightInset))
    property var fromRect: null
    readonly property int paintMargin: Shared.DesktopStyle.px(2)
    readonly property int viewLeft: Math.max(0, Math.floor(fromRect ? Math.min(targetLeft, fromRect.x) : targetLeft) - paintMargin)
    readonly property int viewRight: Math.min(screenWidth, Math.ceil(fromRect
        ? Math.max(targetLeft + fittedWidth, fromRect.x + fromRect.width) : targetLeft + fittedWidth) + paintMargin)
    readonly property int surfaceTop: Math.max(0, viewTop - paintMargin)
    readonly property int surfaceBottom: Math.min(screenHeight, viewBottom + paintMargin)
    anchors { left: true; right: true; top: true; bottom: true }
    margins {
        left: root.viewLeft; right: root.screenWidth - root.viewRight
        top: root.surfaceTop; bottom: root.screenHeight - root.surfaceBottom
    }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-card"
    WlrLayershell.keyboardFocus: cardKeyboardFocus
    color: "transparent"
    visible: !blocked && !retired && (opened || body.opacity > 0)
    mask: Region {
        x: Math.floor(root.drawnRect.x - root.viewLeft)
        y: Math.floor(root.drawnRect.y - root.surfaceTop)
        width: root.interactive ? Math.ceil(root.drawnRect.x + root.drawnRect.width - root.viewLeft) - x : 0
        height: root.interactive ? Math.ceil(root.drawnRect.y + root.drawnRect.height - root.surfaceTop) - y : 0
    }

    readonly property bool blocked: Shared.StationMode.gaming || (root.screen
        ? (!root.notificationSheet && Dock.isMonitorFullscreen(Hypr.clients, Hypr.monitors, root.screen.name))
        : Shared.DesktopStyle.fullscreen)
    readonly property real contentHeight: Math.max(0,
        Math.min(viewBottom - viewTop, column.implicitHeight + 2 * contentInset))
    property real drawnHeight: contentHeight
    onContentHeightChanged: if (opened && !yielding) drawnHeight = contentHeight
    Behavior on drawnHeight {
        enabled: root.interactive
        NumberAnimation {
            duration: Shared.DesktopStyle.reflow
            easing.type: Easing.BezierSpline; easing.bezierCurve: Shared.DesktopStyle.easeOut
        }
    }
    readonly property real targetTop: sideEdge ? Dock.sidePopupTop(anchorY, drawnHeight, screenHeight, viewTop, cardGap)
        : above ? viewBottom - drawnHeight : viewTop
    readonly property real growX: sideEdge ? (sideEdge === "left" ? 0 : body.width)
        : Math.max(0, Math.min(body.width, barLeftX + anchorX - viewLeft - body.x))
    readonly property real growY: sideEdge ? Math.max(0, Math.min(body.height, anchorY - surfaceTop - body.y))
        : above ? body.height : 0
    readonly property rect drawnRect: Qt.rect(viewLeft + body.x + growX * (1 - grow.xScale),
        surfaceTop + body.y + growY * (1 - grow.yScale), body.width * grow.xScale, body.height * grow.yScale)
    property real morphProgress: 1
    property bool waitingForFrame: false
    property bool animateReveal: true
    function blend(from, to) { return from + (to - from) * morphProgress }
    NumberAnimation {
        id: morphRun
        target: root; property: "morphProgress"; to: 1
        duration: Shared.DesktopStyle.morph
        easing.type: Easing.BezierSpline; easing.bezierCurve: Shared.DesktopStyle.easeOut
    }
    function startMorph() {
        if (!waitingForFrame) return
        waitingForFrame = false
        morphFallback.stop()
        PopupState.finishHandoff(root)
        morphRun.start()
    }
    Connections {
        target: body.Window.window
        enabled: root.waitingForFrame
        function onFrameSwapped() { root.startMorph() }
    }
    Timer { id: morphFallback; interval: Shared.DesktopStyle.morph; onTriggered: root.startMorph() }

    function reveal(pin, positionAnchor) {
        if (blocked) return
        const point = anchorPosition(positionAnchor)
        if (!point) return
        const section = PopupState.section(root, PopupState.panelAnchor(positionAnchor || anchorItem))
        const from = PopupState.claim(root, pin || !hoverOpens, section)
        if (from === false) return
        anchorX = point.x
        anchorY = point.y
        enter.stop()
        leave.stop()
        popupSection = section
        if (!opened || yielding) {
            morphRun.stop()
            fromRect = from
            morphProgress = from ? 0 : 1
            waitingForFrame = !!from
            animateReveal = !from && !PopupState.instant
            drawnHeight = contentHeight
            retired = false
            yielding = false
        }
        pinned = pin
        opened = true
        if (waitingForFrame) morphFallback.restart()
        touch()
        if (pin && focusOnPin) Qt.callLater(() => {
            if (!root.interactive || !root.pinned) return
            if (column.children.length) column.children[0].forceActiveFocus()
            else body.forceActiveFocus()
        })
    }
    function dismiss() {
        if (waitingForFrame) {
            waitingForFrame = false
            morphFallback.stop()
            PopupState.finishHandoff(root)
        }
        morphRun.stop()
        enter.stop()
        leave.stop()
        if (!opened) return
        animateReveal = !retired && !blocked && !PopupState.instant
        pinned = false
        opened = false
        holding = false
        suppressed = triggerHovered
    }
    function retire() {
        retired = true
        dismiss()
        yielding = false
    }
    function resumeHandoff() {
        yielding = false
        drawnHeight = contentHeight
        if (fromRect && morphProgress < 1) morphRun.start()
    }
    Component.onDestruction: PopupState.forgotten(root)
    function togglePinned() { if (pinned) dismiss(); else reveal(true) }
    onEngagedChanged: {
        touch()
        if (engaged) {
            leave.stop()
            if (!blocked && Popup.hoverMayOpen(root)) enter.restart()
        } else {
            enter.stop()
            suppressed = false
            if (!pinned && hoverOpens) leave.restart()
        }
    }
    onBlockedChanged: if (blocked) retire()
    onYieldingChanged: if (yielding) {
        enter.stop(); leave.stop()
        waitingForFrame = false
        morphFallback.stop()
        morphRun.stop()
    }
    Connections {
        target: root.sideEdge && root.opened ? root.anchorItem : null
        function onYChanged() { root.place() }
    }
    Timer { id: enter; interval: 180; onTriggered: if (Popup.hoverMayOpen(root)) root.reveal(false) }
    Timer { id: leave; interval: 800; onTriggered: if (Popup.leaveCloses(root)) root.dismiss() }
    Timer { interval: 1000; repeat: true; running: root.opened && root.idleClose > 0; onTriggered: if (Popup.idleCloses(root, Date.now())) root.dismiss() }
    readonly property bool dockCatcher: (ShellLayout.isDock || ShellLayout.isBeos || ShellLayout.isPlasma) && !catchBarClicks
    Shared.ClickCatcher {
        active: root.catchesOutside && !root.dockCatcher
        topInset: root.catchBarClicks ? 0 : PanelStyle.topChromeHeight
        bottomInset: root.catchBarClicks ? 0 : PanelStyle.bottomChromeHeight
        leftInsetFor: root.catchBarClicks ? null : (name => ShellLayout.dockEdgeClearanceFor(name, "left"))
        rightInsetFor: root.catchBarClicks ? null : (name => ShellLayout.dockEdgeClearanceFor(name, "right"))
        onClicked: root.dismiss()
    }
    Variants {
        model: root.catchesOutside && root.dockCatcher
            ? Quickshell.screens : []
        PanelWindow {
            id: catcher
            required property var modelData
            readonly property var dockEntry: ShellLayout.dockClearances[modelData.name]
            readonly property var dockOwner: dockEntry?.owner
            readonly property var dockHole: dockOwner?.plasmaInput
                ? Dock.panelCatcherRect(dockOwner?.edge ?? dockEntry?.edge, width, height,
                    dockOwner?.width ?? 0, dockOwner?.height ?? 0, dockOwner.plasmaInput)
                : Dock.catcherInputRect(dockOwner?.edge ?? dockEntry?.edge, width, height,
                    margins.top, dockOwner?.width, dockOwner?.dockInput ?? dockOwner?.deskbarInput)
            screen: modelData
            color: "transparent"
            anchors { top: true; bottom: true; left: true; right: true }
            margins.top: Dock.topBarGeometry(ShellLayout.dockBarHeight, ShellLayout.dockBarStyle,
                n => Shared.DesktopStyle.px(n)).clearance * (ShellLayout.isDock ? 1 : 0)
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Top
            WlrLayershell.namespace: "oninix-click-catcher"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            mask: Region {
                intersection: Intersection.Subtract
                Region {
                    x: catcher.dockHole.x; y: catcher.dockHole.y
                    width: catcher.dockHole.width; height: catcher.dockHole.height
                }
            }
            MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onPressed: root.dismiss() }
        }
    }
    Rectangle {
        id: body
        x: (root.fromRect ? root.blend(root.fromRect.x, root.targetLeft) : root.targetLeft) - root.viewLeft
        y: (root.fromRect ? root.blend(root.fromRect.y, root.targetTop) : root.targetTop) - root.surfaceTop
        width: root.fromRect ? root.blend(root.fromRect.width, root.fittedWidth) : root.fittedWidth
        height: root.fromRect ? root.blend(root.fromRect.height, root.drawnHeight) : root.drawnHeight
        clip: true
        enabled: root.interactive
        radius: root.islandSheet ? ShellLayout.lagoonRadius : Shared.DesktopStyle.radiusWindow
        topLeftRadius: root.islandSheet ? 0 : radius
        topRightRadius: topLeftRadius
        readonly property color surfaceBase: ShellLayout.isLagoon ? ShellLayout.lagoonSurface : ShellLayout.blend(Colors.background, root.tone, ShellLayout.glassPopups ? 0.045 : 0.035)
        readonly property var glass: Colors.glass(surfaceBase, ShellLayout.isLagoon ? ShellLayout.lagoonOpacity : 0.86)
        color: ShellLayout.glassPopups
            ? Qt.rgba(surfaceBase.r, surfaceBase.g, surfaceBase.b, glass.alpha)
            : surfaceBase
        border.pixelAligned: false
        border.width: Shared.DesktopStyle.windowStroke(Screen.name, Screen.devicePixelRatio)
        border.color: ShellLayout.glassPopups ? glass.edge : Colors.windowOutline
        opacity: root.opened ? 1 : 0
        Behavior on opacity {
            id: fade
            enabled: root.animateReveal
            NumberAnimation {
                duration: fade.targetValue > 0 ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut
                easing.type: Easing.OutCubic
            }
        }
        transform: Scale {
            id: grow
            origin.x: root.growX; origin.y: root.growY
            property real factor: root.opened ? 1 : Shared.DesktopStyle.pressScale
            xScale: factor; yScale: factor
            Behavior on factor {
                id: scaleMotion
                enabled: root.animateReveal
                NumberAnimation {
                    duration: scaleMotion.targetValue === 1 ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Shared.DesktopStyle.easeOut
                }
            }
        }
        HoverHandler { id: hover; onPointChanged: root.touch() }
        Keys.onEscapePressed: root.dismiss()
        Keys.onPressed: event => { root.touch(); event.accepted = false }
        ColumnLayout {
            id: column
            x: root.contentInset; y: root.contentInset
            width: Math.max(0, root.fittedWidth - 2 * root.contentInset)
            spacing: root.compactMenu ? Shared.DesktopStyle.space1 : Shared.DesktopStyle.space3
        }
    }
}
