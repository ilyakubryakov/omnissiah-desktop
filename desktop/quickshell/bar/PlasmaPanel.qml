pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import Quickshell.Services.Mpris
import "../shared" as Shared
import "DockLogic.js" as Dock
import "PlasmaLogic.js" as Plasma

PanelWindow {
    id: plasmaWindow
    required property var modelData
    property var cal: null
    signal openPanel(string page)
    signal openCalendar()
    signal openTool(string tool)

    readonly property string edge: ShellLayout.plasmaEdge
    readonly property bool vertical: Plasma.isVertical(edge)
    readonly property string role: Shared.Screens.main && modelData.name === Shared.Screens.main.name ? "primary" : "secondary"
    readonly property var geom: Plasma.panelGeometry(ShellLayout.plasmaHeight, ShellLayout.plasmaFloating, edge, n => Shared.DesktopStyle.px(n))
    readonly property int barHeight: geom.thickness
    readonly property int popupClearance: geom.clearance
    readonly property int revealDepth: Shared.DesktopStyle.px(4)
    readonly property bool fullscreen: Dock.isMonitorFullscreen(Hypr.clients, Hypr.monitors, modelData ? modelData.name : "")
    readonly property bool reservesSpace: !fullscreen && ShellLayout.plasmaVisibility === "always"
    readonly property int activeReservation: (ShellLayout.plasmaFloating && ShellLayout.plasmaDeFloat && panelContext.expanded) ? geom.thickness : popupClearance

    PanelContext {
        id: panelContext
        screenName: plasmaWindow.screen ? plasmaWindow.screen.name : ""
        adaptiveEnabled: ShellLayout.plasmaFloating && ShellLayout.plasmaDeFloat
    }
    readonly property real deFloatProgress: ShellLayout.plasmaFloating && ShellLayout.plasmaDeFloat ? panelContext.progress : (ShellLayout.plasmaFloating ? 0 : 1)

    readonly property bool covered: ShellLayout.plasmaVisibility === "dodge" && Dock.isCoveredByWindow(
        Hypr.clients, Hypr.monitors, modelData ? modelData.name : "", geom.thickness, geom.floatGap, edge,
        vertical ? panelLayer.frameGeom.height : 0,
        !vertical && ShellLayout.plasmaWidth === "fit" ? panelLayer.frameGeom.width : 0)
    property bool holdOpen: false
    property bool revealArmed: false
    readonly property bool popupOpen: (!!PopupState.current && PopupState.current.opened && PopupState.current.barWindow === plasmaWindow) || kickoff.opened || taskMenu.open || shelfChip.dragActive
    readonly property bool engaged: panelHover.hovered || popupOpen || revealArmed
    onEngagedChanged: {
        if (engaged) { holdTimer.stop(); holdOpen = true }
        else holdTimer.restart()
    }
    onFullscreenChanged: if (fullscreen) {
        revealTimer.stop()
        revealArmed = false
        kickoff.close()
        taskMenu.open = false
        PopupState.closeForScreen(modelData ? modelData.name : "")
    }
    Timer { id: revealTimer; interval: 220; onTriggered: if (revealHover.hovered && !plasmaWindow.fullscreen) plasmaWindow.revealArmed = true }
    Timer { id: holdTimer; interval: 380; onTriggered: plasmaWindow.holdOpen = false }
    Connections {
        target: revealHover
        function onHoveredChanged() {
            if (revealHover.hovered) {
                if (plasmaWindow.panelShown) plasmaWindow.revealArmed = true
                else revealTimer.restart()
            } else {
                revealTimer.stop()
                plasmaWindow.revealArmed = false
            }
        }
    }
    readonly property bool panelShown: {
        if (fullscreen) return false
        if (ShellLayout.plasmaVisibility === "always") return true
        if (ShellLayout.plasmaVisibility === "autohide") return engaged || holdOpen
        return !covered || engaged || holdOpen
    }

    property string clearanceScreen: ""
    function syncClearance() {
        const name = modelData ? modelData.name : ""
        if (clearanceScreen && clearanceScreen !== name)
            ShellLayout.setDockClearance(clearanceScreen, plasmaWindow, 0)
        clearanceScreen = name
        if (name)
            ShellLayout.setDockClearance(name, plasmaWindow, panelShown ? activeReservation : 0, edge)
    }
    onPanelShownChanged: syncClearance()
    onPopupClearanceChanged: syncClearance()
    onActiveReservationChanged: syncClearance()
    onEdgeChanged: { if (popupOpen) { PopupState.close(); kickoff.close() } syncClearance() }
    onScreenChanged: syncClearance()
    Component.onCompleted: {
        syncClearance()
        syncTaskModel()
    }
    Component.onDestruction: {
        if (clearanceScreen) ShellLayout.setDockClearance(clearanceScreen, plasmaWindow, 0)
    }

    readonly property var hyprMon: Hypr.monitors.find(m => m.name === (modelData ? modelData.name : "")) || ({ x: 0, y: 0, width: 1920, height: 1080, scale: 1, transform: 0 })
    readonly property real monScale: hyprMon.scale > 0 ? hyprMon.scale : 1
    readonly property bool monRotated: ((hyprMon.transform || 0) % 2) !== 0
    readonly property real monLogicalW: (monRotated ? (hyprMon.height || 1080) : (hyprMon.width || 1920)) / monScale
    readonly property real monLogicalH: (monRotated ? (hyprMon.width || 1920) : (hyprMon.height || 1080)) / monScale
    readonly property var screenWorkspaces: Hyprland.workspaces.values.filter(w => w.id > 0 && (!w.monitor || w.monitor.name === modelData.name))

    readonly property var rawTaskList: Plasma.buildTasks(
        Hypr.clients, PinnedApps.visibleIds, AppIcons.apps,
        "", ShellLayout.plasmaGroupTasks)
    property var taskWindowsByKey: ({})
    ListModel { id: taskModel }
    function syncTaskModel() {
        const built = rawTaskList || []
        const winMap = ({})
        for (let i = 0; i < built.length; i++) {
            const t = built[i]
            winMap[t.key] = t.windows || []
            let allMin = t.count > 0
            for (let j = 0; j < (t.windows || []).length; j++) {
                if (!Minimized.isMinimized(t.windows[j])) { allMin = false; break }
            }
            const row = {
                key: t.key,
                appId: t.appId || "",
                appClass: t.appClass || "",
                name: t.name || "",
                count: t.count || 0,
                minimizedOnly: allMin
            }
            let found = -1
            for (let k = i; k < taskModel.count; k++) {
                if (taskModel.get(k).key === t.key) { found = k; break }
            }
            if (found === -1) {
                taskModel.insert(i, row)
            } else {
                if (found !== i) taskModel.move(found, i, 1)
                const cur = taskModel.get(i)
                if (cur.appId !== row.appId) taskModel.setProperty(i, "appId", row.appId)
                if (cur.appClass !== row.appClass) taskModel.setProperty(i, "appClass", row.appClass)
                if (cur.name !== row.name) taskModel.setProperty(i, "name", row.name)
                if (cur.count !== row.count) taskModel.setProperty(i, "count", row.count)
                if (cur.minimizedOnly !== row.minimizedOnly) taskModel.setProperty(i, "minimizedOnly", row.minimizedOnly)
            }
        }
        while (taskModel.count > built.length) taskModel.remove(taskModel.count - 1)
        taskWindowsByKey = winMap
    }
    onRawTaskListChanged: syncTaskModel()
    readonly property Item plasmaInput: panelShown ? panelFrame : null
    readonly property int kickoffAnchorX: Math.round(panelFrame.x + kickoffBtn.x)

    readonly property var player: PanelBriefing.player
    readonly property var attentionMap: ({
        notifications: DesktopData.unreadCount > 0,
        notebook: !!MeetingsData.active,
        doctor: DoctorData.level === "fail" || DoctorData.level === "warn",
        updates: Shared.UpdatesData.level === "due",
        media: !!player && player.playbackState === MprisPlaybackState.Playing,
        shelf: shelfChip.itemCount > 0 || shelfChip.dragActive,
    })
    readonly property var trayPartition: Plasma.partitionTray(ShellLayout.effectivePlasmaTrayInline, attentionMap)
    function inlineHas(id) { return !WidgetData.alerts[id] && trayPartition.inline.includes(id) }

    readonly property real panelAlpha: ShellLayout.plasmaOpacity + (1 - ShellLayout.plasmaOpacity) * deFloatProgress
    readonly property color panelBase: ShellLayout.blend(Colors.surface, panelContext.appBackground, deFloatProgress)
    readonly property color panelBorder: Colors.mix(Colors.outline, Colors.foreground, 0.16)

    property var hoverTask: null
    property Item hoverAnchor: null
    property bool hoverTaskHovered: false
    readonly property var liveHoverWindows: hoverTask ? (taskWindowsByKey[hoverTask.key] || []) : []
    readonly property int liveHoverCount: liveHoverWindows.length
    onLiveHoverCountChanged: if (taskPreviewPopup.opened && hoverTask && liveHoverCount === 0) taskPreviewPopup.dismiss()
    property var menuTask: null
    property Item menuAnchor: null

    function taskEntry(task) {
        if (!task) return null
        if (task.appId && AppIcons.apps[task.appId]) return AppIcons.apps[task.appId]
        const cls = (task.appClass || "").toLowerCase()
        return AppIcons.byClass[cls] || null
    }
    function activateTask(task) {
        if (!task) return
        if (task.count === 0) {
            const e = taskEntry(task)
            if (e) e.execute()
            return
        }
        if (task.count === 1) {
            const c = task.windows[0]
            if (task.active) {
                if (ShellLayout.plasmaClickActive === "minimize" && !Minimized.isMinimized(c))
                    Minimized.minimize(c)
                else if (ShellLayout.plasmaClickActive !== "none")
                    Minimized.show(c)
            } else {
                Minimized.show(c)
            }
            return
        }
        if (task.active) {
            if (ShellLayout.plasmaClickActive === "none") return
            const idx = task.windows.findIndex(w => Hypr.active && w.address === Hypr.active.address)
            const next = task.windows[(idx + 1) % task.windows.length]
            if (next) Minimized.show(next)
        } else {
            Minimized.show(task.windows[0])
        }
    }
    function middleClickTask(task) {
        if (!task) return
        if (ShellLayout.plasmaMiddleClick === "close") {
            if (task.windows.length > 0) Minimized.close(task.windows[0])
        } else {
            const e = taskEntry(task)
            if (e) e.execute()
        }
    }
    function togglePinWindow(win) {
        if (!win || !win.address) return
        const addr = String(win.address)
        if (!/^0x[0-9a-f]+$/i.test(addr)) return
        Quickshell.execDetached(["hyprctl", "eval", "require(\"windowmode\").pin_window(\"address:" + addr + "\")"])
        Hypr.refresh()
    }

    SystemClock { id: clock; precision: SystemClock.Minutes }

    screen: modelData
    visible: !fullscreen
    anchors {
        top: vertical || edge === "top"
        bottom: vertical || edge === "bottom"
        left: !vertical || edge === "left"
        right: !vertical || edge === "right"
    }
    implicitHeight: vertical ? 0 : popupClearance
    implicitWidth: vertical ? popupClearance : 0
    exclusiveZone: vertical ? -1 : (reservesSpace ? activeReservation : 0)
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "oninix-plasma-panel"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    color: "transparent"

    PanelWindow {
        screen: plasmaWindow.modelData
        visible: plasmaWindow.vertical && plasmaWindow.reservesSpace
        anchors { top: true; bottom: true; left: plasmaWindow.edge === "left"; right: plasmaWindow.edge === "right" }
        implicitWidth: plasmaWindow.activeReservation
        exclusiveZone: plasmaWindow.activeReservation
        color: "transparent"
        mask: Region {}
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "oninix-plasma-reservation"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    }

    mask: Region {
        Region { item: plasmaWindow.panelShown ? panelFrame : null }
        Region { item: !plasmaWindow.panelShown && !plasmaWindow.fullscreen ? revealStrip : null }
    }

    Item {
        id: revealStrip
        x: plasmaWindow.edge === "right" ? parent.width - plasmaWindow.revealDepth : 0
        y: plasmaWindow.edge === "bottom" ? parent.height - plasmaWindow.revealDepth : 0
        width: plasmaWindow.vertical ? plasmaWindow.revealDepth : parent.width
        height: plasmaWindow.vertical ? parent.height : plasmaWindow.revealDepth
        HoverHandler { id: revealHover }
    }

    KickoffPopup {
        id: kickoff
        barWindow: plasmaWindow
        triggerItem: kickoffMouse
        onOpenPanel: page => plasmaWindow.openPanel(page)
        onOpenTool: tool => plasmaWindow.openTool(tool)
    }

    BarPopup {
        id: taskPreviewPopup
        anchorItem: plasmaWindow.hoverAnchor
        barWindow: plasmaWindow
        above: plasmaWindow.edge === "bottom"
        cardWidth: Shared.DesktopStyle.px(320)
        triggerHovered: (!!plasmaWindow.hoverAnchor && plasmaWindow.hoverTaskHovered) || previewHoverKeep.hovered

        HoverHandler { id: previewHoverKeep }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2

            RowLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space2
                ApplicationIcon {
                    appClass: plasmaWindow.hoverTask ? plasmaWindow.hoverTask.appClass : ""
                    appId: plasmaWindow.hoverTask ? plasmaWindow.hoverTask.appId : ""
                    iconSize: Shared.DesktopStyle.px(18)
                }
                UiLabel {
                    Layout.fillWidth: true
                    text: plasmaWindow.hoverTask ? plasmaWindow.hoverTask.name : ""
                    font.pixelSize: Shared.DesktopStyle.px(13)
                    font.weight: Font.DemiBold
                    wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                }
                UiLabel {
                    visible: !!plasmaWindow.hoverTask && plasmaWindow.liveHoverCount > 0
                    text: plasmaWindow.hoverTask ? plasmaWindow.liveHoverCount + (plasmaWindow.liveHoverCount === 1 ? " window" : " windows") : ""
                    font.pixelSize: Shared.DesktopStyle.px(11)
                    color: Colors.muted
                    wrapMode: Text.NoWrap; maximumLineCount: 1
                }
            }

            Repeater {
                model: plasmaWindow.liveHoverWindows
                Rectangle {
                    id: winCard
                    required property var modelData
                    readonly property bool isActive: Hypr.active && Hypr.active.address === modelData.address
                    readonly property bool isMin: Minimized.isMinimized(modelData)
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(38)
                    radius: Shared.DesktopStyle.radiusControl
                    color: isActive ? Colors.stateOn : winHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                    border.width: 1
                    border.color: isActive ? Colors.accent : Colors.outline
                    clip: true

                    RowLayout {
                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space1 }
                        spacing: Shared.DesktopStyle.space2

                        UiIcon {
                            visible: !!winCard.modelData.pinned
                            text: "\u{F0403}"
                            size: Shared.DesktopStyle.px(12)
                            color: Colors.accent
                        }
                        UiLabel {
                            Layout.fillWidth: true
                            text: Hypr.title(winCard.modelData) || winCard.modelData["class"] || "Window"
                            font.pixelSize: Shared.DesktopStyle.px(12)
                            font.italic: winCard.isMin
                            color: winCard.isMin ? Colors.muted : Colors.foreground
                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                        }
                        UiLabel {
                            text: winCard.isMin ? "Min" : ("WS " + (winCard.modelData.workspace ? winCard.modelData.workspace.id : "?"))
                            font.pixelSize: Shared.DesktopStyle.px(10)
                            color: Colors.muted
                            wrapMode: Text.NoWrap; maximumLineCount: 1
                        }
                        UiButton {
                            subtle: true; size: "small"; glyph: "\u{F0156}"
                            Accessible.name: "Close window"
                            onClicked: { Minimized.close(winCard.modelData); taskPreviewPopup.dismiss() }
                        }
                    }

                    MouseArea {
                        id: winHit
                        anchors { fill: parent; rightMargin: Shared.DesktopStyle.px(30) }
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { Minimized.show(winCard.modelData); taskPreviewPopup.dismiss() }
                    }
                }
            }
        }
    }

    Dropdown {
        id: taskMenu
        anchorItem: plasmaWindow.menuAnchor
        barWindow: plasmaWindow
        cardWidth: Shared.DesktopStyle.cardNarrow

        readonly property var firstWin: plasmaWindow.menuTask && plasmaWindow.menuTask.windows.length > 0 ? plasmaWindow.menuTask.windows[0] : null
        readonly property bool isPinnedApp: !!plasmaWindow.menuTask && !!plasmaWindow.menuTask.appId && PinnedApps.contains(plasmaWindow.menuTask.appId)

        DropdownRow { header: true; label: plasmaWindow.menuTask ? plasmaWindow.menuTask.name : "Task" }
        DropdownRow {
            visible: !!taskMenu.firstWin
            glyph: taskMenu.firstWin && taskMenu.firstWin.pinned ? "\u{F0404}" : "\u{F0403}"
            label: taskMenu.firstWin && taskMenu.firstWin.pinned ? "Unpin from all workspaces" : "Pin on all workspaces"
            onClicked: { plasmaWindow.togglePinWindow(taskMenu.firstWin); taskMenu.open = false }
        }
        DropdownRow {
            visible: !!taskMenu.firstWin && !Minimized.isMinimized(taskMenu.firstWin)
            glyph: "\u{F05B0}"
            label: "Minimize"
            onClicked: { Minimized.minimize(taskMenu.firstWin); taskMenu.open = false }
        }
        DropdownRow {
            visible: !!plasmaWindow.taskEntry(plasmaWindow.menuTask)
            glyph: "\u{F0415}"
            label: "Start new instance"
            onClicked: {
                const e = plasmaWindow.taskEntry(plasmaWindow.menuTask)
                taskMenu.open = false
                if (e) e.execute()
            }
        }
        DropdownRow {
            visible: !!plasmaWindow.menuTask && !!plasmaWindow.menuTask.appId
            glyph: taskMenu.isPinnedApp ? "\u{F0404}" : "\u{F0403}"
            label: taskMenu.isPinnedApp ? "Unpin from Task Manager" : "Pin to Task Manager"
            onClicked: {
                PinnedApps.toggle(plasmaWindow.menuTask.appId)
                taskMenu.open = false
            }
        }
        DropdownRow {
            visible: !!plasmaWindow.menuTask && plasmaWindow.menuTask.count > 0
            glyph: "\u{F0156}"
            label: plasmaWindow.menuTask && plasmaWindow.menuTask.count > 1 ? "Close all windows" : "Close"
            onClicked: {
                if (plasmaWindow.menuTask) {
                    for (let i = 0; i < plasmaWindow.menuTask.windows.length; i++)
                        Minimized.close(plasmaWindow.menuTask.windows[i])
                }
                taskMenu.open = false
            }
        }
    }

    Item {
        id: panelLayer
        anchors.fill: parent
        layer.enabled: true
        opacity: plasmaWindow.panelShown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }

        transform: Translate {
            readonly property int shift: plasmaWindow.panelShown ? 0 : plasmaWindow.popupClearance + Shared.DesktopStyle.px(10)
            x: plasmaWindow.vertical ? (plasmaWindow.edge === "left" ? -shift : shift) : 0
            y: plasmaWindow.vertical ? 0 : (plasmaWindow.edge === "top" ? -shift : shift)
            Behavior on x { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
        }

        readonly property var frameGeom: Plasma.frameRect(
            plasmaWindow.width, plasmaWindow.height, plasmaWindow.edge,
            ShellLayout.plasmaFloating, ShellLayout.plasmaWidth,
            plasmaWindow.vertical ? mainFlow.implicitHeight + Shared.DesktopStyle.px(16) : mainFlow.implicitWidth + Shared.DesktopStyle.px(16),
            plasmaWindow.deFloatProgress, plasmaWindow.geom,
            Math.min(Shared.DesktopStyle.radiusControl, Shared.DesktopStyle.px(8)),
            Shared.DesktopStyle.panelBackgroundsSquare)

        Rectangle {
            id: panelFrame
            x: panelLayer.frameGeom.x
            y: panelLayer.frameGeom.y
            width: panelLayer.frameGeom.width
            height: panelLayer.frameGeom.height
            radius: panelLayer.frameGeom.radius
            color: Qt.alpha(plasmaWindow.panelBase, plasmaWindow.panelAlpha)
            border.width: 1
            border.color: ShellLayout.plasmaFloating && plasmaWindow.panelAlpha < 0.99
                ? Colors.glass(plasmaWindow.panelBase, plasmaWindow.panelAlpha).edge
                : Qt.alpha(plasmaWindow.panelBorder, ShellLayout.plasmaFloating ? (0.72 - 0.35 * plasmaWindow.deFloatProgress) : 0.45)

            HoverHandler { id: panelHover }

            MouseArea {
                id: emptyPanel
                anchors.fill: parent
                acceptedButtons: Qt.AllButtons
                onPressed: PopupState.barPressed(emptyPanel)
                onClicked: mouse => { if (mouse.button === Qt.RightButton) plasmaWindow.openPanel("panels") }
            }

            GridLayout {
                id: mainFlow
                anchors {
                    fill: parent
                    leftMargin: plasmaWindow.vertical ? 0 : Shared.DesktopStyle.px(8)
                    rightMargin: plasmaWindow.vertical ? 0 : Shared.DesktopStyle.px(8)
                    topMargin: plasmaWindow.vertical ? Shared.DesktopStyle.px(8) : 0
                    bottomMargin: plasmaWindow.vertical ? Shared.DesktopStyle.px(8) : 0
                }
                flow: plasmaWindow.vertical ? GridLayout.TopToBottom : GridLayout.LeftToRight
                columns: plasmaWindow.vertical ? 1 : -1
                rows: plasmaWindow.vertical ? -1 : 1
                columnSpacing: Shared.DesktopStyle.px(4)
                rowSpacing: Shared.DesktopStyle.px(4)

                Rectangle {
                    id: kickoffBtn
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    Layout.preferredWidth: plasmaWindow.vertical ? plasmaWindow.barHeight - Shared.DesktopStyle.px(8) : Shared.DesktopStyle.px(36)
                    Layout.preferredHeight: plasmaWindow.vertical ? Shared.DesktopStyle.px(36) : plasmaWindow.barHeight - Shared.DesktopStyle.px(8)
                    radius: Shared.DesktopStyle.radiusPanelControl
                    color: kickoff.opened ? Colors.stateOn : kickoffMouse.containsMouse ? Colors.stateHover : "transparent"
                    border.width: 1
                    border.color: kickoff.opened ? Colors.accent : "transparent"

                    UiIcon {
                        anchors.centerIn: parent
                        visible: ShellLayout.plasmaLauncher === "launchpad"
                        text: "\u{F003B}"
                        size: Shared.DesktopStyle.px(20)
                        color: kickoff.opened ? Colors.onText : Colors.accent
                    }
                    BrandEmblem {
                        anchors.centerIn: parent
                        visible: ShellLayout.plasmaLauncher !== "launchpad"
                        size: Shared.DesktopStyle.px(20)
                        color: kickoff.opened ? Colors.onText : Colors.accent
                    }
                    MouseArea {
                        id: kickoffMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(kickoffMouse)
                        onClicked: mouse => {
                            if (mouse.button === Qt.RightButton) plasmaWindow.openPanel("panels")
                            else if (ShellLayout.plasmaLauncher === "launchpad") plasmaWindow.openPanel("launchpad")
                            else kickoff.toggle()
                        }
                    }
                }

                GridLayout {
                    id: pagerGrid
                    Layout.fillWidth: plasmaWindow.vertical
                    Layout.leftMargin: plasmaWindow.vertical ? Shared.DesktopStyle.px(3) : 0
                    Layout.rightMargin: Layout.leftMargin
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    columns: plasmaWindow.vertical ? 1 : Math.max(1, plasmaWindow.screenWorkspaces.length)
                    columnSpacing: Shared.DesktopStyle.px(3)
                    rowSpacing: Shared.DesktopStyle.px(3)

                    Repeater {
                        model: plasmaWindow.screenWorkspaces
                        Rectangle {
                            id: wsTile
                            required property var modelData
                            readonly property bool focused: !!Hyprland.focusedWorkspace && Hyprland.focusedWorkspace.id === modelData.id
                            readonly property var miniWins: Plasma.pagerWindows(
                                Hypr.clients, modelData.id,
                                plasmaWindow.hyprMon.x || 0, plasmaWindow.hyprMon.y || 0,
                                plasmaWindow.monLogicalW, plasmaWindow.monLogicalH,
                                width - Shared.DesktopStyle.px(4), height - Shared.DesktopStyle.px(4))

                            Layout.fillWidth: plasmaWindow.vertical
                            Layout.preferredWidth: plasmaWindow.vertical ? plasmaWindow.barHeight - Shared.DesktopStyle.px(6) : Shared.DesktopStyle.px(38)
                            Layout.preferredHeight: plasmaWindow.vertical ? Shared.DesktopStyle.px(24) : Math.max(Shared.DesktopStyle.px(24), plasmaWindow.barHeight - Shared.DesktopStyle.px(12))
                            radius: Shared.DesktopStyle.radiusPanel
                            color: focused ? Qt.alpha(Colors.accent, 0.22) : wsTileHit.containsMouse ? Colors.stateHover : Qt.alpha(Colors.background, 0.45)
                            border.width: 1
                            border.color: focused ? Colors.accent : Colors.outline
                            clip: true

                            Item {
                                anchors { fill: parent; margins: Shared.DesktopStyle.px(2) }
                                Repeater {
                                    model: wsTile.miniWins
                                    Rectangle {
                                        required property var modelData
                                        x: modelData.x; y: modelData.y
                                        width: modelData.width; height: modelData.height
                                        radius: Shared.DesktopStyle.gapHair
                                        color: Qt.alpha(wsTile.focused ? Colors.accent : Colors.foreground, 0.20)
                                        border.width: 1
                                        border.color: Qt.alpha(wsTile.focused ? Colors.bright : Colors.foreground, 0.35)
                                    }
                                }
                            }

                            Rectangle {
                                anchors.centerIn: parent
                                z: 2
                                implicitWidth: wsNumLbl.implicitWidth + Shared.DesktopStyle.px(6)
                                implicitHeight: wsNumLbl.implicitHeight + Shared.DesktopStyle.px(2)
                                radius: Shared.DesktopStyle.radiusPanel
                                color: Qt.alpha(Colors.surface, 0.72)
                                UiLabel {
                                    id: wsNumLbl
                                    anchors.centerIn: parent
                                    text: String(wsTile.modelData.id)
                                    font.pixelSize: Shared.DesktopStyle.px(10)
                                    font.weight: wsTile.focused ? Font.DemiBold : Font.Normal
                                    color: (wsTile.focused ? Colors.bright : Colors.foreground)
                                    wrapMode: Text.NoWrap; maximumLineCount: 1
                                }
                            }

                            MouseArea {
                                id: wsTileHit
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onPressed: PopupState.barPressed(wsTileHit)
                                onClicked: Hyprland.dispatch("hl.dsp.focus({ workspace = \"" + wsTile.modelData.id + "\" })")
                                onWheel: wheel => {
                                    const dir = wheel.angleDelta.y > 0 ? "-1" : "+1"
                                    Hyprland.dispatch("hl.dsp.focus({ workspace = \"r" + dir + "\" })")
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    id: windowModeBtn
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    Layout.preferredWidth: plasmaWindow.vertical ? plasmaWindow.barHeight - Shared.DesktopStyle.px(6) : Shared.DesktopStyle.px(32)
                    Layout.preferredHeight: plasmaWindow.vertical ? Shared.DesktopStyle.px(28) : Math.max(Shared.DesktopStyle.px(26), plasmaWindow.barHeight - Shared.DesktopStyle.px(10))
                    radius: Shared.DesktopStyle.radiusPanelControl
                    color: WindowMode.floating ? Colors.stateOn : windowModeHit.containsMouse ? Colors.stateHover : "transparent"
                    border.width: 1
                    border.color: WindowMode.floating ? Colors.accent : (windowModeHit.containsMouse ? Colors.outline : "transparent")
                    Accessible.role: Accessible.Button
                    Accessible.name: WindowMode.floating ? "Desktop mode: Floating" : "Desktop mode: Tiling"
                    Accessible.onPressAction: DesktopData.act("window-mode", ["toggle"])

                    UiIcon {
                        anchors.centerIn: parent
                        text: WindowMode.floating ? "\u{F0137}" : "\u{F0574}"
                        size: Shared.DesktopStyle.px(16)
                        color: WindowMode.floating ? Colors.onText : Colors.foreground
                    }
                    BarToolTip {
                        target: windowModeBtn
                        shown: windowModeHit.containsMouse
                        text: WindowMode.floating ? "Desktop mode: Floating · click to tile" : "Desktop mode: Tiling · click to float"
                    }
                    MouseArea {
                        id: windowModeHit
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(windowModeHit)
                        onClicked: DesktopData.act("window-mode", ["toggle"])
                    }
                }

                Rectangle {
                    Layout.preferredWidth: plasmaWindow.vertical ? Shared.DesktopStyle.px(22) : 1
                    Layout.preferredHeight: plasmaWindow.vertical ? 1 : Shared.DesktopStyle.px(20)
                    Layout.alignment: Qt.AlignCenter
                    color: Colors.outline
                    opacity: 0.7
                }

                Flickable {
                    id: taskViewport
                    Layout.fillWidth: !plasmaWindow.vertical
                    Layout.fillHeight: plasmaWindow.vertical
                    Layout.minimumWidth: 0
                    Layout.minimumHeight: 0
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    Layout.preferredWidth: plasmaWindow.vertical
                        ? plasmaWindow.barHeight - 2
                        : (ShellLayout.plasmaWidth === "fit" ? taskFlow.implicitWidth : 0)
                    Layout.preferredHeight: plasmaWindow.vertical
                        ? (ShellLayout.plasmaWidth === "fit" ? taskFlow.implicitHeight : 0)
                        : plasmaWindow.barHeight - 2
                    clip: true
                    interactive: false
                    contentWidth: taskFlow.implicitWidth
                    contentHeight: taskFlow.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds

                    WheelHandler {
                        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                        orientation: Qt.Horizontal | Qt.Vertical
                        onWheel: event => {
                            const maxScroll = plasmaWindow.vertical
                                ? Math.max(0, taskViewport.contentHeight - taskViewport.height)
                                : Math.max(0, taskViewport.contentWidth - taskViewport.width)
                            if (maxScroll <= 0) return
                            const delta = event.angleDelta.y !== 0 ? event.angleDelta.y : event.angleDelta.x
                            if (plasmaWindow.vertical)
                                taskViewport.contentY = Math.max(0, Math.min(maxScroll, taskViewport.contentY - delta))
                            else
                                taskViewport.contentX = Math.max(0, Math.min(maxScroll, taskViewport.contentX - delta))
                            event.accepted = true
                        }
                    }

                    GridLayout {
                        id: taskFlow
                        height: plasmaWindow.vertical ? implicitHeight : taskViewport.height
                        width: plasmaWindow.vertical ? taskViewport.width : implicitWidth
                        flow: plasmaWindow.vertical ? GridLayout.TopToBottom : GridLayout.LeftToRight
                        columns: plasmaWindow.vertical ? 1 : -1
                        rows: plasmaWindow.vertical ? -1 : 1
                        columnSpacing: Shared.DesktopStyle.px(3)
                        rowSpacing: Shared.DesktopStyle.px(3)

                        Repeater {
                            model: taskModel
                            Rectangle {
                                id: taskBtn
                                required property string key
                                required property string appId
                                required property string appClass
                                required property string name
                                required property int count
                                required property bool minimizedOnly
                                readonly property var windows: plasmaWindow.taskWindowsByKey[key] || []
                                readonly property bool iconsOnly: plasmaWindow.vertical || ShellLayout.plasmaTasks === "icons-only"
                                readonly property bool running: count > 0
                                readonly property bool active: {
                                    const addr = Hypr.active ? Hypr.active.address : ""
                                    if (!addr) return false
                                    for (let i = 0; i < windows.length; i++) {
                                        if (windows[i] && windows[i].address === addr) return true
                                    }
                                    return false
                                }
                                readonly property var leadWin: {
                                    const addr = Hypr.active ? Hypr.active.address : ""
                                    for (let i = 0; i < windows.length; i++) {
                                        if (windows[i] && windows[i].address === addr) return windows[i]
                                    }
                                    return windows.length > 0 ? windows[0] : null
                                }
                                readonly property string liveTitle: leadWin ? (Hypr.title(leadWin) || leadWin["class"] || name) : name
                                readonly property var taskData: ({
                                    key: key, appId: appId, appClass: appClass, name: name,
                                    count: count, minimizedOnly: minimizedOnly, windows: windows, active: active
                                })
                                readonly property string badgeText: appId ? Minimized.badge(appId) : ""
                                readonly property bool hasBadge: badgeText !== ""
                                readonly property string displayTitle: running ? Plasma.cleanTitle(liveTitle, name) : name
                                readonly property int squareSide: Math.max(Shared.DesktopStyle.px(30), taskViewport.height)
                                readonly property var appEntry: appId && AppIcons.apps[appId]
                                    ? AppIcons.apps[appId]
                                    : (appClass ? (AppIcons.byClass[(appClass || "").toLowerCase()] || null) : null)
                                readonly property string rawThemeIcon: appEntry ? AppIcons.icon(appEntry) : AppIcons.classIcon(appClass)
                                readonly property string themeIcon: rawThemeIcon && !rawThemeIcon.includes("application-x-executable") ? rawThemeIcon : ""
                                readonly property bool hasThemeIcon: themeIcon !== ""

                                TextMetrics {
                                    id: taskTitleMeasure
                                    font.family: Colors.textFont
                                    font.pixelSize: Shared.DesktopStyle.px(12)
                                    font.weight: taskBtn.active ? Font.DemiBold : Font.Normal
                                    text: taskBtn.displayTitle
                                }

                                Layout.preferredWidth: plasmaWindow.vertical ? taskViewport.width
                                    : ((iconsOnly || !running) ? squareSide
                                        : Math.min(Shared.DesktopStyle.px(200), Math.max(Shared.DesktopStyle.px(104), Math.ceil(taskTitleMeasure.advanceWidth) + Shared.DesktopStyle.px(46) + (count > 1 ? Shared.DesktopStyle.px(24) : 0))))
                                Layout.preferredHeight: plasmaWindow.vertical ? taskViewport.width : taskViewport.height
                                Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                                radius: Shared.DesktopStyle.radiusPanelControl
                                clip: true
                                color: iconsOnly
                                    ? (active ? Qt.alpha(Colors.accent, 0.14) : taskMouse.containsMouse ? Colors.stateHover : running ? Qt.alpha(Colors.surfaceRaised, 0.30) : "transparent")
                                    : (active ? Colors.surfaceRaised : taskMouse.containsMouse ? Colors.stateHover : "transparent")
                                border.width: 1
                                border.color: iconsOnly
                                    ? (active ? Qt.alpha(Colors.accent, 0.38) : (taskMouse.containsMouse ? Colors.outline : "transparent"))
                                    : (active ? Colors.outline : (taskMouse.containsMouse ? Colors.outline : "transparent"))
                                Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }

                                Rectangle {
                                    visible: taskBtn.running && !plasmaWindow.vertical
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    y: plasmaWindow.edge === "bottom" ? 0 : Math.max(0, parent.height - height)
                                    width: taskBtn.active ? Math.max(0, parent.width - Shared.DesktopStyle.px(12)) : Shared.DesktopStyle.px(14)
                                    height: taskBtn.active ? Shared.DesktopStyle.px(3) : Shared.DesktopStyle.px(2)
                                    color: taskBtn.active ? Colors.accent
                                        : taskBtn.minimizedOnly ? Colors.dim : Colors.muted
                                }
                                Rectangle {
                                    visible: taskBtn.running && plasmaWindow.vertical
                                    anchors.verticalCenter: parent.verticalCenter
                                    x: plasmaWindow.edge === "left" ? Math.max(0, parent.width - width) : 0
                                    width: taskBtn.active ? Shared.DesktopStyle.px(3) : Shared.DesktopStyle.px(2)
                                    height: taskBtn.active ? Math.max(0, parent.height - Shared.DesktopStyle.px(12)) : Shared.DesktopStyle.px(14)
                                    color: taskBtn.active ? Colors.accent
                                        : taskBtn.minimizedOnly ? Colors.dim : Colors.muted
                                }

                                RowLayout {
                                    anchors {
                                        fill: parent
                                        leftMargin: (taskBtn.iconsOnly || !taskBtn.running) ? 0 : Shared.DesktopStyle.px(10)
                                        rightMargin: (taskBtn.iconsOnly || !taskBtn.running) ? 0 : Shared.DesktopStyle.px(10)
                                    }
                                    spacing: Shared.DesktopStyle.px(6)

                                    Item {
                                        Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                                        Layout.preferredWidth: taskBtn.iconsOnly ? Shared.DesktopStyle.px(26) : Shared.DesktopStyle.px(20)
                                        Layout.preferredHeight: taskBtn.iconsOnly ? Shared.DesktopStyle.px(26) : Shared.DesktopStyle.px(20)

                                        TintedIcon {
                                            visible: taskBtn.hasThemeIcon
                                            anchors.centerIn: parent
                                            width: parent.width
                                            height: parent.height
                                            source: taskBtn.hasThemeIcon ? taskBtn.themeIcon : ""
                                            sourceSize: Qt.size(Shared.DesktopStyle.px(48), Shared.DesktopStyle.px(48))
                                            tinted: IconTint.panel
                                            opacity: taskBtn.minimizedOnly ? 0.55 : 1.0
                                        }
                                        ApplicationIcon {
                                            visible: !taskBtn.hasThemeIcon
                                            anchors.centerIn: parent
                                            appClass: taskBtn.appClass
                                            appId: taskBtn.appId
                                            iconSize: taskBtn.iconsOnly ? Shared.DesktopStyle.px(24) : Shared.DesktopStyle.px(18)
                                            opacity: taskBtn.minimizedOnly ? 0.55 : 1.0
                                        }
                                        Rectangle {
                                            visible: taskBtn.badgeText === "dot"
                                            anchors { top: parent.top; right: parent.right; margins: -Shared.DesktopStyle.px(2) }
                                            width: Shared.DesktopStyle.px(7); height: Shared.DesktopStyle.px(7); radius: width / 2
                                            color: Colors.accent
                                            border.width: 1; border.color: Colors.surface
                                        }
                                        Rectangle {
                                            visible: taskBtn.hasBadge && taskBtn.badgeText !== "dot"
                                            anchors { top: parent.top; right: parent.right; margins: -Shared.DesktopStyle.px(3) }
                                            implicitWidth: Math.max(Shared.DesktopStyle.px(14), badgeCountLbl.implicitWidth + Shared.DesktopStyle.px(4))
                                            implicitHeight: Shared.DesktopStyle.px(14)
                                            radius: height / 2
                                            color: Colors.accent
                                            UiLabel {
                                                id: badgeCountLbl
                                                anchors.centerIn: parent
                                                text: taskBtn.badgeText
                                                font.pixelSize: Shared.DesktopStyle.px(10)
                                                font.weight: Font.DemiBold
                                                color: Colors.onAccent
                                                wrapMode: Text.NoWrap; maximumLineCount: 1
                                            }
                                        }
                                    }

                                    UiLabel {
                                        visible: !taskBtn.iconsOnly && taskBtn.running
                                        Layout.fillWidth: true
                                        Layout.alignment: Qt.AlignVCenter
                                        text: taskBtn.displayTitle
                                        font.pixelSize: Shared.DesktopStyle.px(12)
                                        font.weight: taskBtn.active ? Font.DemiBold : Font.Normal
                                        font.italic: taskBtn.minimizedOnly
                                        color: taskBtn.active ? Colors.bright : taskBtn.minimizedOnly ? Colors.muted : Colors.foreground
                                        wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                    }

                                    Rectangle {
                                        id: countPill
                                        visible: !taskBtn.iconsOnly && taskBtn.running && taskBtn.count > 1
                                        Layout.alignment: Qt.AlignVCenter
                                        implicitWidth: countTxt.implicitWidth + Shared.DesktopStyle.px(8)
                                        implicitHeight: Shared.DesktopStyle.px(16)
                                        radius: Shared.DesktopStyle.radiusPanel
                                        color: Colors.surfaceRaised
                                        border.width: 1
                                        border.color: Colors.outline
                                        UiLabel {
                                            id: countTxt
                                            anchors.centerIn: parent
                                            text: String(taskBtn.count)
                                            font.pixelSize: Shared.DesktopStyle.px(10)
                                            color: Colors.muted
                                            wrapMode: Text.NoWrap; maximumLineCount: 1
                                        }
                                    }
                                }

                                Timer {
                                    id: previewDelay
                                    interval: 340
                                    onTriggered: {
                                        if (taskMouse.containsMouse && taskBtn.running && !taskMenu.open) {
                                            plasmaWindow.hoverTask = taskBtn.taskData
                                            plasmaWindow.hoverAnchor = taskBtn
                                            plasmaWindow.hoverTaskHovered = true
                                            taskPreviewPopup.reveal(false)
                                        }
                                    }
                                }

                                MouseArea {
                                    id: taskMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                                    cursorShape: Qt.PointingHandCursor
                                    onEntered: {
                                        plasmaWindow.hoverTaskHovered = (taskBtn.running && plasmaWindow.hoverAnchor === taskBtn)
                                        if (taskBtn.running) previewDelay.restart()
                                    }
                                    onExited: {
                                        previewDelay.stop()
                                        if (plasmaWindow.hoverAnchor === taskBtn) plasmaWindow.hoverTaskHovered = false
                                    }
                                    onPressed: PopupState.barPressed(taskMouse)
                                    onClicked: mouse => {
                                        previewDelay.stop()
                                        taskPreviewPopup.dismiss()
                                        if (mouse.button === Qt.MiddleButton) {
                                            plasmaWindow.middleClickTask(taskBtn.taskData)
                                        } else if (mouse.button === Qt.RightButton) {
                                            plasmaWindow.menuTask = taskBtn.taskData
                                            plasmaWindow.menuAnchor = taskBtn
                                            taskMenu.open = true
                                        } else {
                                            plasmaWindow.activateTask(taskBtn.taskData)
                                        }
                                    }
                                }
                                Component.onDestruction: if (plasmaWindow.hoverAnchor === taskBtn) {
                                    previewDelay.stop()
                                    plasmaWindow.hoverTaskHovered = false
                                    taskPreviewPopup.dismiss()
                                }
                            }
                        }
                    }
                }

                readonly property int span: plasmaWindow.vertical ? plasmaWindow.height : plasmaWindow.width
                Flickable {
                    id: extraViewport
                    readonly property int limit: Math.max(0, Math.min(Math.floor(mainFlow.span * 0.27),
                        mainFlow.span - statusStrip.extent - Shared.DesktopStyle.px(400)))
                    Layout.alignment: Qt.AlignCenter
                    Layout.preferredWidth: plasmaWindow.vertical ? plasmaWindow.barHeight : Math.min(contentWidth, limit)
                    Layout.preferredHeight: plasmaWindow.vertical ? Math.min(contentHeight, limit) : plasmaWindow.barHeight
                    contentWidth: extras.implicitWidth
                    contentHeight: extras.implicitHeight
                    function clampScroll() {
                        contentX = plasmaWindow.vertical ? 0 : Math.max(0, Math.min(contentX, contentWidth - width))
                        contentY = plasmaWindow.vertical ? Math.max(0, Math.min(contentY, contentHeight - height)) : 0
                    }
                    onContentWidthChanged: Qt.callLater(clampScroll)
                    onContentHeightChanged: Qt.callLater(clampScroll)
                    onWidthChanged: Qt.callLater(clampScroll)
                    onHeightChanged: Qt.callLater(clampScroll)
                    Connections {
                        target: plasmaWindow
                        function onVerticalChanged() { extraViewport.cancelFlick(); extraViewport.contentX = extraViewport.contentY = 0 }
                    }
                    clip: true
                    interactive: plasmaWindow.vertical ? contentHeight > height : contentWidth > width
                    boundsBehavior: Flickable.StopAtBounds
                    WheelHandler {
                        enabled: extraViewport.interactive && !plasmaWindow.vertical
                        onWheel: event => {
                            extraViewport.contentX = Math.max(0, Math.min(extraViewport.contentWidth - extraViewport.width,
                                extraViewport.contentX - event.angleDelta.y * 0.4))
                        }
                    }
                    GridLayout {
                        id: extras
                        width: plasmaWindow.vertical ? extraViewport.width : implicitWidth
                        height: plasmaWindow.vertical ? implicitHeight : extraViewport.height
                        flow: plasmaWindow.vertical ? GridLayout.TopToBottom : GridLayout.LeftToRight
                        columns: plasmaWindow.vertical ? 1 : -1
                        rows: plasmaWindow.vertical ? -1 : 1
                        columnSpacing: Shared.DesktopStyle.px(2)
                        rowSpacing: Shared.DesktopStyle.px(2)

                        ShelfChip {
                            id: shelfChip
                            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                            barWindow: plasmaWindow
                            backgroundWatch: true
                            fallbackAnchor: trayExpandBtn
                            visible: !Shared.StationMode.gaming && plasmaWindow.inlineHas("shelf")
                        }

                        Seg {
                            id: mediaInline
                            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                            visible: !!plasmaWindow.player && plasmaWindow.inlineHas("media")
                            glyph: plasmaWindow.player && plasmaWindow.player.playbackState === MprisPlaybackState.Playing ? "\u{F03E4}" : "\u{F040A}"
                            label: plasmaWindow.vertical ? "" : (plasmaWindow.player ? (plasmaWindow.player.trackTitle || "Media") : "")
                            maximumLabelWidth: Shared.DesktopStyle.px(160)
                            tint: Colors.accent
                            onClicked: mediaInlinePopup.togglePinned()
                            BarPopup {
                                id: mediaInlinePopup
                                anchorItem: mediaInline
                                barWindow: plasmaWindow
                                above: plasmaWindow.edge === "bottom"
                                cardWidth: Shared.DesktopStyle.cardDefault
                                MediaCard { Layout.fillWidth: true; player: plasmaWindow.player; active: mediaInlinePopup.opened }
                            }
                        }

                        Loader {
                            active: plasmaWindow.inlineHas("ai")
                            visible: active
                            Layout.fillHeight: !plasmaWindow.vertical
                            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                            sourceComponent: IdleBriefing { barWindow: plasmaWindow }
                        }

                        Loader {
                            active: plasmaWindow.inlineHas("tools")
                            visible: active
                            Layout.fillHeight: !plasmaWindow.vertical
                            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                            sourceComponent: StatusChip {
                                id: toolsInlineChip
                                glyph: "\u{F1064}"
                                Accessible.name: "Tools"
                                onClicked: toolsInlinePopup.togglePinned()
                                BarToolTip { target: toolsInlineChip; shown: toolsInlineChip.hovered && !toolsInlinePopup.opened; text: "Tools" }
                                BarPopup {
                                    id: toolsInlinePopup
                                    anchorItem: toolsInlineChip
                                    barWindow: plasmaWindow
                                    above: plasmaWindow.edge === "bottom"
                                    cardWidth: Shared.DesktopStyle.cardWide
                                    ToolsPanel {
                                        Layout.fillWidth: true
                                        opened: toolsInlinePopup.opened
                                        heightLimit: Math.max(0, (toolsInlinePopup.screen ? toolsInlinePopup.screen.height : Shared.DesktopStyle.px(720)) - plasmaWindow.popupClearance - Shared.DesktopStyle.px(50))
                                        onActionRequested: cmd => { toolsInlinePopup.dismiss(); if (cmd) Qt.callLater(() => Quickshell.execDetached(cmd)) }
                                    }
                                }
                            }
                        }

                        Loader {
                            active: plasmaWindow.inlineHas("resources")
                            visible: active
                            Layout.fillHeight: !plasmaWindow.vertical
                            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                            sourceComponent: StatusChip {
                                id: resInlineChip
                                Component.onCompleted: Sys.users++
                                Component.onDestruction: Sys.users--
                                glyph: "\u{F0EE0}"
                                value: plasmaWindow.vertical ? "" : ((Sys.cpu < 0 ? "--" : Sys.cpu + "%") + " · " + (Sys.mem < 0 ? "--" : Sys.mem + "%"))
                                tint: Sys.temp >= 85 ? Colors.statusUrgent : Colors.foreground
                                Accessible.name: "Resources, CPU " + Sys.cpu + "%, memory " + Sys.mem + "%"
                                onClicked: resInlinePopup.togglePinned()
                                BarPopup {
                                    id: resInlinePopup
                                    anchorItem: resInlineChip
                                    barWindow: plasmaWindow
                                    above: plasmaWindow.edge === "bottom"
                                    cardWidth: Shared.DesktopStyle.cardDefault
                                    triggerHovered: resInlineChip.hovered
                                    ResourceCard { Layout.fillWidth: true }
                                }
                            }
                        }

                        Loader {
                            active: plasmaWindow.inlineHas("weather")
                            visible: active
                            Layout.fillHeight: !plasmaWindow.vertical
                            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                            sourceComponent: WeatherChips { barWindow: plasmaWindow; quiet: true }
                        }
                    }
                }

                GridLayout {
                    id: trayCluster
                    Layout.alignment: Qt.AlignCenter
                    flow: plasmaWindow.vertical ? GridLayout.TopToBottom : GridLayout.LeftToRight
                    columns: plasmaWindow.vertical ? 1 : -1
                    rows: plasmaWindow.vertical ? -1 : 1
                    columnSpacing: Shared.DesktopStyle.px(2)
                    rowSpacing: Shared.DesktopStyle.px(2)

                    WidgetStrip {
                        id: statusStrip
                        style: "plasma"
                        bar: plasmaWindow
                        vertical: plasmaWindow.vertical
                        attention: plasmaWindow.attentionMap
                        budget: Math.floor(mainFlow.span * 0.34)
                        Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    }

                    Seg {
                        Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                        glyph: "\u{F030C}"
                        label: plasmaWindow.vertical ? "" : (Hypr.layout.toLowerCase().startsWith("russian") ? "ru" : "us")
                        onClicked: Hyprland.dispatch("hl.dsp.exec_cmd(\"hyprctl switchxkblayout all next\")")
                    }

                    Seg {
                        id: trayExpandBtn
                        Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                        glyph: plasmaWindow.edge === "top" ? "\u{F0140}" : plasmaWindow.edge === "left" ? "\u{F0142}" : "\u{F0143}"
                        tint: trayPopup.opened ? Colors.accent : Colors.foreground
                        toolTip: trayPopup.opened ? "" : "Status & Notifications (desktop tools)"
                        onClicked: trayPopup.togglePinned()

                        PlasmaTrayPopup {
                            id: trayPopup
                            anchorItem: trayExpandBtn
                            barWindow: plasmaWindow
                            above: plasmaWindow.edge === "bottom"
                            cal: plasmaWindow.cal
                            onOpenPanel: page => plasmaWindow.openPanel(page)
                            onOpenTool: tool => plasmaWindow.openTool(tool)
                        }
                    }
                }

                Rectangle {
                    Layout.preferredWidth: plasmaWindow.vertical ? Shared.DesktopStyle.px(22) : 1
                    Layout.preferredHeight: plasmaWindow.vertical ? 1 : Shared.DesktopStyle.px(20)
                    Layout.alignment: Qt.AlignCenter
                    color: Colors.outline
                    opacity: 0.7
                }

                Rectangle {
                    id: clockBtn
                    readonly property bool ultraCompact: plasmaWindow.vertical && plasmaWindow.barHeight <= Shared.DesktopStyle.px(36)
                    readonly property bool compactClock: plasmaWindow.vertical || plasmaWindow.barHeight < Shared.DesktopStyle.px(38)
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    Layout.preferredWidth: plasmaWindow.vertical ? (clockBtn.ultraCompact ? plasmaWindow.barHeight - Shared.DesktopStyle.px(2) : plasmaWindow.barHeight - Shared.DesktopStyle.px(4)) : Math.max(Shared.DesktopStyle.px(68), clockCol.implicitWidth + Shared.DesktopStyle.px(14))
                    Layout.preferredHeight: plasmaWindow.vertical ? Shared.DesktopStyle.px(38) : plasmaWindow.barHeight - Shared.DesktopStyle.px(4)
                    radius: Shared.DesktopStyle.radiusPanelControl
                    clip: true
                    color: clockPopup.opened ? Colors.stateOn : clockMouse.containsMouse ? Colors.stateHover : "transparent"

                    ColumnLayout {
                        id: clockCol
                        anchors.centerIn: parent
                        spacing: 0
                        UiLabel {
                            Layout.alignment: Qt.AlignHCenter
                            text: ShellLayout.plasmaClockLines === "one" && !plasmaWindow.vertical
                                ? Qt.formatDateTime(clock.date, "HH:mm · d MMM")
                                : Qt.formatDateTime(clock.date, "HH:mm")
                            font.pixelSize: clockBtn.ultraCompact ? Shared.DesktopStyle.px(10) : (clockBtn.compactClock ? Shared.DesktopStyle.px(11) : Shared.DesktopStyle.px(13))
                            font.weight: Font.DemiBold
                            font.features: { "tnum": 1 }
                            color: clockPopup.opened ? Colors.onText : Colors.foreground
                            wrapMode: Text.NoWrap; maximumLineCount: 1
                        }
                        UiLabel {
                            visible: ShellLayout.plasmaClockLines === "two" || plasmaWindow.vertical
                            Layout.alignment: Qt.AlignHCenter
                            text: Qt.formatDateTime(clock.date, clockBtn.ultraCompact ? "dd.MM" : "d MMM")
                            font.pixelSize: Shared.DesktopStyle.px(10)
                            color: clockPopup.opened ? Colors.mutedOnState : Colors.muted
                            wrapMode: Text.NoWrap; maximumLineCount: 1
                        }
                    }

                    MouseArea {
                        id: clockMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(clockMouse)
                        onClicked: clockPopup.togglePinned()
                    }

                    BarPopup {
                        id: clockPopup
                        anchorItem: clockBtn
                        barWindow: plasmaWindow
                        above: plasmaWindow.edge === "bottom"
                        cardWidth: Shared.DesktopStyle.cardWide
                        onOpenedChanged: if (opened) calCard.reset()
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Shared.DesktopStyle.space4
                            CalendarCard {
                                id: calCard
                                Layout.fillWidth: true
                                cal: plasmaWindow.cal
                                onAccountsRequested: { clockPopup.dismiss(); plasmaWindow.openPanel("calendars") }
                            }
                            Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Colors.outline }
                            AgendaCard {
                                Layout.preferredWidth: Shared.DesktopStyle.px(220)
                                Layout.alignment: Qt.AlignTop
                                cal: plasmaWindow.cal
                                onCalendarRequested: { clockPopup.dismiss(); plasmaWindow.openCalendar() }
                            }
                        }
                    }
                }

                Rectangle {
                    id: peekBtn
                    visible: ShellLayout.plasmaPeek
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    Layout.preferredWidth: plasmaWindow.barHeight - Shared.DesktopStyle.px(8)
                    Layout.preferredHeight: plasmaWindow.barHeight - Shared.DesktopStyle.px(8)
                    radius: Shared.DesktopStyle.radiusPanelControl
                    color: peekMouse.containsMouse ? Colors.stateHover : "transparent"

                    UiIcon {
                        anchors.centerIn: parent
                        text: "\u{F01DF}"
                        size: Shared.DesktopStyle.px(16)
                        color: peekMouse.containsMouse ? Colors.accent : Colors.muted
                    }

                    MouseArea {
                        id: peekMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(peekMouse)
                        onClicked: { Quickshell.execDetached(["hyprctl", "eval", "require(\"minimize\").toggle_desktop()"]); Hypr.refresh() }
                    }
                }
            }
        }
    }
}
