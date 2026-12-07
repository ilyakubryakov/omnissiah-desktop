import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../shared" as Shared
import "NotificationLogic.js" as Logic
import "DockLogic.js" as Dock

PanelWindow {
    id: root
    property var rows: []
    property string snapshot: ""
    property bool refreshQueued: false
    property bool markerReady: false
    readonly property var prefs: ShellPrefs.notificationPopups
    readonly property var edges: Logic.popupAnchors(prefs.placement)
    property string drawerOutput: ""
    property bool rolesWaited: false
    readonly property string rolesMode: Logic.popupRoles(Shared.Screens.rolesState,
        true, rolesWaited)
    Timer { interval: 3000; running: root.rolesMode === "wait"; onTriggered: root.rolesWaited = true }
    readonly property string targetOutput: Logic.popupOutput(prefs.screen, Shared.Screens.main ? Shared.Screens.main.name : "",
        (Hypr.monitors.find(m => m.focused) || {}).name || "", Quickshell.screens.map(s => s.name), "", rolesMode)
    readonly property bool newestLast: Logic.popupAtBottom(prefs.placement) && prefs.order !== "top"
    readonly property var targetScreen: Quickshell.screens.find(s => s.name === targetOutput) || null
    property var placedOn: null
    function place() {
        placedOn = null
        Qt.callLater(() => { root.placedOn = root.targetScreen })
    }
    onTargetScreenChanged: place()
    readonly property bool fullscreen: Logic.fullscreenOn(Hypr.clients, Hypr.monitors.find(m => m.name === targetOutput))
    readonly property string modeFlags: fullscreen ? "11" : "00"
    property string appliedModes: ""
    property int modeRevision: 0
    readonly property var visibleRows: Logic.popupRows(rows, fullscreen, prefs.placement, prefs.order)
    screen: targetScreen
    visible: visibleRows.length > 0 && targetScreen !== null && placedOn === targetScreen && !Logic.popupHiddenByDrawer(drawerOutput, targetOutput)
    readonly property int leftDockInset: ShellLayout.dockEdgeClearanceFor(targetOutput, "left")
    readonly property int rightDockInset: ShellLayout.dockEdgeClearanceFor(targetOutput, "right")
    readonly property bool sideDock: leftDockInset > 0 || rightDockInset > 0
    readonly property bool clampCenter: sideDock && !edges.left && !edges.right && screen !== null
    readonly property int edgeGap: Shared.DesktopStyle.px(8)
    anchors {
        top: root.edges.top; bottom: root.edges.bottom
        left: root.edges.left || root.clampCenter; right: root.edges.right
    }
    margins {
        top: root.edges.top ? PanelStyle.barHeight + PanelStyle.outerGap + Shared.DesktopStyle.px(8) : 0
        bottom: root.edges.bottom ? PanelStyle.barHeight + PanelStyle.outerGap + Shared.DesktopStyle.px(8) : 0
        left: root.clampCenter ? Dock.cardLeft(root.screen.width / 2, root.implicitWidth, root.screen.width,
            root.leftDockInset + root.edgeGap, root.rightDockInset + root.edgeGap)
            : root.edges.left ? root.leftDockInset + root.edgeGap : 0
        right: root.edges.right ? root.rightDockInset + root.edgeGap : 0
    }
    implicitWidth: screen && sideDock
        ? Math.min(Shared.DesktopStyle.cardDefault, Math.max(edgeGap, screen.width - leftDockInset - rightDockInset - 2 * edgeGap))
        : Shared.DesktopStyle.cardDefault
    implicitHeight: Math.min(cards.implicitHeight, screen ? screen.height - Shared.DesktopStyle.px(100) : Shared.DesktopStyle.px(700))
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-notification-popups"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    function syncModes() {
        if (modeUpdate.running || modeFlags === appliedModes) return
        modeUpdate.flags = modeFlags
        modeRevision++
        modeUpdate.running = true
    }
    onModeFlagsChanged: syncModes()
    Process {
        id: modeUpdate
        property string flags: ""
        command: [DesktopData.helper, "notification-fullscreen", flags]
        onExited: exitCode => {
            if (exitCode === 0) {
                root.appliedModes = flags
                root.refresh()
            }
            if (flags !== root.modeFlags) root.syncModes()
        }
    }

    function refresh() { if (!debounce.running) debounce.start() }
    Timer {
        id: debounce
        interval: 80
        onTriggered: {
            if (read.running) root.refreshQueued = true
            else {
                read.modeRevision = root.modeRevision
                read.running = true
            }
        }
    }
    FileView {
        id: marker
        path: Quickshell.env("XDG_RUNTIME_DIR") ? Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-mako-notify" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: { reload(); root.refresh() }
        onLoadFailed: root.markerReady = false
        onLoaded: {
            if (root.markerReady) return
            root.markerReady = true
            root.refresh()
        }
    }
    Component.onCompleted: { place(); refresh() }
    Timer {
        interval: root.rows.some(n => n.tier !== "critical" && n.tier !== "important") ? 2000 : 15000
        running: true; repeat: true; onTriggered: root.refresh()
    }
    Connections { target: DesktopData; function onActionDone(name) { root.refresh() } }
    Process {
        id: read
        property int modeRevision: 0
        command: [DesktopData.helper, "data", "notification-popups"]
        onExited: {
            if (!marker.loaded) marker.reload()
            if (root.refreshQueued) {
                root.refreshQueued = false
                root.refresh()
            }
        }
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const data = JSON.parse(text)
                    if (Array.isArray(data.modes) && read.modeRevision === root.modeRevision && !modeUpdate.running) {
                        root.appliedModes = (data.modes.includes("fullscreen-quiet") ? "1" : "0")
                            + (data.modes.includes("fullscreen-quiet-actions") ? "1" : "0")
                        root.syncModes()
                    }
                    const rows = data.current || []
                    const snapshot = JSON.stringify(rows)
                    if (root.snapshot !== snapshot) {
                        root.snapshot = snapshot
                        root.rows = rows
                    }
                } catch (e) { root.snapshot = ""; root.rows = [] }
            }
        }
    }
    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        property bool pinned: true
        property bool jump: false
        readonly property Flickable view: contentItem
        function toNewest() {
            if (!jump && !pinned) return
            jump = false
            view.contentY = Logic.popupNewestY(root.newestLast, view.contentHeight, view.height)
            pinned = true
        }
        function follow() { jump = true; Qt.callLater(toNewest) }
        Connections {
            target: scroll.view
            function onContentYChanged() {
                if (!scroll.jump) scroll.pinned = Logic.popupPinned(root.newestLast, scroll.view.contentY, scroll.view.contentHeight, scroll.view.height, Shared.DesktopStyle.px(4))
            }
            function onContentHeightChanged() { Qt.callLater(scroll.toNewest) }
            function onHeightChanged() { Qt.callLater(scroll.toNewest) }
        }
        Connections {
            target: root
            function onNewestLastChanged() { scroll.follow() }
            function onVisibleChanged() { if (root.visible) scroll.follow() }
        }
        ColumnLayout {
            id: cards
            width: parent.width
            spacing: Shared.DesktopStyle.space2
            Repeater {
                model: root.visibleRows
                NotificationBody {
                    required property var modelData
                    notification: modelData
                    live: true
                    compact: true
                    popup: true
                    ids: Logic.popupIds(modelData)
                    count: modelData.count || 1
                    onActionInvoked: root.refresh()
                }
            }
        }
    }
}
