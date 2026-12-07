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
    property bool above: barWindow && barWindow.edge === "bottom"
    property int cardWidth: Shared.DesktopStyle.cardDefault
    property bool opened: false
    property bool pinned: false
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
    function place(item) {
        const target = item || anchorItem
        if (!target || !barWindow || !barWindow.contentItem) return false
        const point = target.mapToItem(barWindow.contentItem, 0, 0)
        anchorX = point.x + target.width / 2
        anchorY = point.y + target.height / 2
        return true
    }
    readonly property string sideEdge: barWindow && Dock.isVertical(barWindow.edge) ? barWindow.edge : ""
    readonly property int screenWidth: screen ? screen.width : Shared.DesktopStyle.px(1920)
    readonly property int screenHeight: screen ? screen.height : Shared.DesktopStyle.px(1080)
    readonly property int cardGap: Shared.DesktopStyle.px(8)
    readonly property int sideOffset: sideEdge ? barClearance + Shared.DesktopStyle.px(6) : 0
    readonly property int leftInset: sideEdge ? 0 : ShellLayout.dockEdgeClearanceFor(screen?.name, "left")
    readonly property int rightInset: sideEdge ? 0 : ShellLayout.dockEdgeClearanceFor(screen?.name, "right")
    readonly property int fittedWidth: Math.min(cardWidth, sideEdge || leftInset || rightInset
        ? Math.max(cardGap, screenWidth - 2 * cardGap - sideOffset - leftInset - rightInset)
        : Math.max(Shared.DesktopStyle.px(200), screenWidth - 2 * cardGap))
    screen: barWindow.screen
    anchors {
        left: root.sideEdge !== "right"; right: root.sideEdge === "right"
        top: !root.above || root.sideEdge !== ""; bottom: root.above && root.sideEdge === ""
    }
    readonly property int barClearance: root.barWindow && root.barWindow.popupClearance !== undefined
        ? root.barWindow.popupClearance
        : (root.barWindow ? root.barWindow.height : PanelStyle.barHeight) + PanelStyle.outerGap
    margins {
        left: root.sideEdge ? (root.sideEdge === "left" ? root.sideOffset : 0)
            : Dock.cardLeft(root.barWindow.margins.left + root.anchorX, root.fittedWidth,
                root.screenWidth, root.cardGap + root.leftInset, root.cardGap + root.rightInset)
        right: root.sideEdge === "right" ? root.sideOffset : 0
        top: root.sideEdge ? Dock.sidePopupTop(root.anchorY, root.implicitHeight, root.screenHeight,
            PanelStyle.topChromeHeight + root.cardGap, root.cardGap)
            : root.above ? 0 : root.barClearance + Shared.DesktopStyle.px(6)
        bottom: !root.sideEdge && root.above ? root.barClearance + Shared.DesktopStyle.px(6) : 0
    }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-card"
    WlrLayershell.keyboardFocus: pinned && focusOnPin ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    implicitWidth: fittedWidth
    implicitHeight: column.implicitHeight + 2 * Shared.DesktopStyle.space4
    color: "transparent"
    visible: opened || conceal.running

    readonly property bool screenFullscreen: root.screen
        ? Dock.isMonitorFullscreen(Hypr.clients, Hypr.monitors, root.screen.name)
        : Shared.DesktopStyle.fullscreen
    function reveal(pin, positionAnchor) {
        if (screenFullscreen || !place(positionAnchor) || !PopupState.claim(root, pin || !hoverOpens)) return
        enter.stop()
        leave.stop()
        conceal.stop()
        pinned = pin
        opened = true
        touch()
        if (pin && focusOnPin) Qt.callLater(() => {
            if (!root.pinned) return
            if (column.children.length) column.children[0].forceActiveFocus()
            else body.forceActiveFocus()
        })
    }
    function dismiss() {
        enter.stop()
        leave.stop()
        pinned = false
        holding = false
        opened = false
        suppressed = triggerHovered
    }
    function retire() {
        dismiss()
        conceal.stop()
    }
    Component.onDestruction: if (PopupState.current === root) PopupState.current = null
    function togglePinned() { if (pinned) dismiss(); else reveal(true) }
    onOpenedChanged: if (!opened) conceal.restart()
    onEngagedChanged: {
        touch()
        if (engaged) {
            leave.stop()
            if (Popup.hoverMayOpen(root)) enter.restart()
        } else {
            enter.stop()
            suppressed = false
            if (!pinned && hoverOpens) leave.restart()
        }
    }
    onScreenFullscreenChanged: if (screenFullscreen) root.dismiss()
    Connections {
        target: root.sideEdge && root.opened ? root.anchorItem : null
        function onYChanged() { root.place() }
    }
    Timer { id: enter; interval: 180; onTriggered: if (Popup.hoverMayOpen(root)) root.reveal(false) }
    Timer { id: leave; interval: 800; onTriggered: if (Popup.leaveCloses(root)) root.dismiss() }
    Timer { interval: 1000; repeat: true; running: root.opened && root.idleClose > 0; onTriggered: if (Popup.idleCloses(root, Date.now())) root.dismiss() }
    Timer { id: conceal; interval: Shared.DesktopStyle.slow }
    readonly property bool dockCatcher: ShellLayout.isDock && !catchBarClicks
    Shared.ClickCatcher {
        active: Popup.outsideCloses(root) && !root.dockCatcher
        topInset: root.catchBarClicks ? 0 : PanelStyle.topChromeHeight
        bottomInset: root.catchBarClicks ? 0 : PanelStyle.bottomChromeHeight
        onClicked: root.dismiss()
    }
    Variants {
        model: Popup.outsideCloses(root) && root.dockCatcher ? Quickshell.screens : []
        PanelWindow {
            id: catcher
            required property var modelData
            readonly property var dockEntry: ShellLayout.dockClearances[modelData.name]
            readonly property var dockOwner: dockEntry?.owner
            readonly property var dockHole: Dock.catcherInputRect(dockEntry?.edge, width, height,
                margins.top, dockOwner?.width, dockOwner?.dockInput)
            screen: modelData
            color: "transparent"
            anchors { top: true; bottom: true; left: true; right: true }
            margins.top: Dock.topBarGeometry(ShellLayout.dockBarHeight, ShellLayout.dockBarStyle,
                n => Shared.DesktopStyle.px(n)).clearance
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
        anchors.fill: parent
        radius: Shared.DesktopStyle.radiusWindow
        readonly property color surfaceBase: ShellLayout.blend(Colors.background, root.tone, ShellLayout.glassPopups ? 0.045 : 0.035)
        readonly property var glass: Colors.glass(surfaceBase, 0.86)
        color: ShellLayout.glassPopups
            ? Qt.rgba(surfaceBase.r, surfaceBase.g, surfaceBase.b, glass.alpha)
            : surfaceBase
        border.width: Shared.DesktopStyle.stroke
        border.color: ShellLayout.glassPopups ? glass.edge : Colors.windowOutline
        opacity: root.opened ? 1 : 0
        transform: Translate {
            readonly property int distance: root.opened ? 0 : Shared.DesktopStyle.px(12)
            x: root.sideEdge === "left" ? -distance : root.sideEdge === "right" ? distance : 0
            y: root.sideEdge ? 0 : root.above ? distance : -distance
            Behavior on x { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
        }
        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
        HoverHandler { id: hover; onPointChanged: root.touch() }
        Keys.onEscapePressed: root.dismiss()
        Keys.onPressed: event => { root.touch(); event.accepted = false }
        ColumnLayout {
            id: column
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.space4 }
            spacing: Shared.DesktopStyle.space3
        }
    }
}
