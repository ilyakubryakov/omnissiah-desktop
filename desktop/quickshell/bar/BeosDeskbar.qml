pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import Quickshell.Services.Mpris
import Quickshell.Services.SystemTray
import "../shared" as Shared
import "CalendarLogic.js" as Calendar
import "DockLogic.js" as Dock
import "PlasmaLogic.js" as Plasma
import "BeosLogic.js" as Beos

PanelWindow {
    id: deskbarWindow
    required property var modelData
    property var cal: null
    signal openPanel(string page)
    signal openCalendar()
    signal openTool(string tool)

    readonly property string edge: ShellLayout.beosEdge
    readonly property bool vertical: Beos.isVertical(edge)
    readonly property bool mini: ShellLayout.beosMode === "mini"
    readonly property string role: Shared.Screens.main && modelData.name === Shared.Screens.main.name ? "primary" : "secondary"
    readonly property var geom: Beos.deskbarGeometry(
        ShellLayout.beosMode, edge, ShellLayout.beosWidth, ShellLayout.beosHeight,
        screen ? screen.height : Shared.DesktopStyle.px(1080), n => Shared.DesktopStyle.px(n))
    readonly property int barHeight: vertical ? Shared.DesktopStyle.px(32) : geom.height
    readonly property int wellChipSize: Shared.DesktopStyle.px(24)
    readonly property int popupClearance: geom.clearance
    readonly property int revealDepth: Shared.DesktopStyle.px(4)
    readonly property bool fullscreen: Dock.isMonitorFullscreen(Hypr.clients, Hypr.monitors, modelData ? modelData.name : "")
    readonly property bool reservesSpace: !fullscreen && !mini && ShellLayout.beosVisibility === "always"

    readonly property bool isLight: Colors.luminance(Colors.background) > 0.5
    readonly property bool beveled: ShellLayout.beosSurface === "bevel"
    readonly property color bevelDark: isLight
        ? Colors.mix(Colors.outline, Colors.shadow, 0.35)
        : Colors.mix(Colors.darkBackground, Colors.shadow, 0.85)
    readonly property color bevelSurface: {
        if (!beveled) return Colors.surface
        if (isLight) return Colors.mix(Colors.surface, Colors.darkBackground, 0.28)
        const base = Colors.mix(Colors.surface, Colors.surfaceRaised, 0.55)
        if (Colors.contrast(base, bevelDark) >= 1.32) return base
        for (let i = 1; i <= 24; i++) {
            const cand = Colors.mix(base, Colors.foreground, i * 0.005)
            if (Colors.contrast(cand, bevelDark) >= 1.32) return cand
        }
        return Colors.mix(base, Colors.foreground, 0.12)
    }
    readonly property color bevelLight: {
        if (isLight) return Qt.lighter(Colors.surface, 1.2)
        for (let i = 0; i <= 19; i++) {
            const cand = Colors.mix(bevelSurface, Colors.bright, Math.min(1.0, 0.25 + i * 0.04))
            if (Colors.contrast(cand, bevelSurface) >= 1.38) return cand
        }
        return Colors.mix(bevelSurface, Colors.bright, 1.0)
    }
    readonly property color wellFill: isLight
        ? Colors.mix(Colors.surface, Colors.darkBackground, 0.72)
        : Colors.mix(Colors.darkBackground, Colors.shadow, 0.40)
    readonly property color bevelMuted: Colors.firstLegible([Colors.muted, Colors.mix(Colors.muted, Colors.foreground, 0.5), Colors.foreground], bevelSurface)
    readonly property color wellMuted: Colors.firstLegible([Colors.muted, Colors.mix(Colors.muted, Colors.foreground, 0.5), Colors.foreground], wellFill)

    property bool holdOpen: false
    property bool revealArmed: false
    readonly property bool popupOpen: (!!PopupState.current && PopupState.current.opened && PopupState.current.barWindow === deskbarWindow) || beosMenu.opened || appActionMenu.open || shelfChip.dragActive || hShelfChip.dragActive
    readonly property bool engaged: barHover.hovered || popupOpen || revealArmed
    onEngagedChanged: {
        if (engaged) { holdTimer.stop(); holdOpen = true }
        else holdTimer.restart()
    }
    onFullscreenChanged: if (fullscreen) {
        revealTimer.stop()
        revealArmed = false
        beosMenu.close()
        appActionMenu.open = false
        PopupState.closeForScreen(modelData ? modelData.name : "")
    }
    Timer { id: revealTimer; interval: 220; onTriggered: if (revealHover.hovered && !deskbarWindow.fullscreen) deskbarWindow.revealArmed = true }
    Timer { id: holdTimer; interval: 380; onTriggered: deskbarWindow.holdOpen = false }
    Connections {
        target: revealHover
        function onHoveredChanged() {
            if (revealHover.hovered) {
                if (deskbarWindow.barShown) deskbarWindow.revealArmed = true
                else revealTimer.restart()
            } else {
                revealTimer.stop()
                deskbarWindow.revealArmed = false
            }
        }
    }
    readonly property bool barShown: {
        if (fullscreen) return false
        if (ShellLayout.beosVisibility === "always") return true
        return engaged || holdOpen
    }

    property string clearanceScreen: ""
    function syncClearance() {
        const name = modelData ? modelData.name : ""
        if (clearanceScreen && clearanceScreen !== name)
            ShellLayout.setDockClearance(clearanceScreen, deskbarWindow, 0)
        clearanceScreen = name
        if (name) {
            const clearanceEdge = (deskbarWindow.mini && deskbarWindow.vertical) ? "top" : edge
            const clearanceDepth = (deskbarWindow.mini && deskbarWindow.vertical) ? geom.height : popupClearance
            ShellLayout.setDockClearance(name, deskbarWindow, barShown ? clearanceDepth : 0, clearanceEdge)
        }
    }
    onBarShownChanged: syncClearance()
    onMiniChanged: syncClearance()
    onPopupClearanceChanged: syncClearance()
    onEdgeChanged: { if (popupOpen) { PopupState.close(); beosMenu.close() } syncClearance() }
    onScreenChanged: syncClearance()

    readonly property bool repWorkspaces: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "workspaces")
    readonly property bool repPulse: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "pulse")
    readonly property bool repQuotas: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "ai")
    readonly property bool repMedia: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "media")
    readonly property bool repMeeting: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "meeting")
    readonly property bool repCare: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "care")
    readonly property bool repWeather: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "weather")
    readonly property bool repShelf: !mini && vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "shelf")
    readonly property string doctorGlyph: ({
        ok: "\u{F1663}",
        warn: "\u{F04D9}",
        fail: "\u{F0BC6}",
        stale: "\u{F14C7}"
    })[DoctorData.level] || "\u{F14C7}"

    readonly property Item deskbarInput: deskbarWindow.barShown ? deskbarFrame : null

    onRepQuotasChanged: PanelBriefing.watch("ai", deskbarWindow, repQuotas)
    property bool sysCounted: false
    function syncSysUsers() {
        if (repPulse && !sysCounted) { Sys.users++; sysCounted = true }
        else if (!repPulse && sysCounted) { Sys.users--; sysCounted = false }
    }
    onRepPulseChanged: syncSysUsers()
    Component.onCompleted: {
        syncClearance()
        syncSysUsers()
        PanelBriefing.watch("ai", deskbarWindow, repQuotas)
    }
    Component.onDestruction: {
        if (sysCounted) { Sys.users--; sysCounted = false }
        PanelBriefing.watch("ai", deskbarWindow, false)
        if (clearanceScreen) ShellLayout.setDockClearance(clearanceScreen, deskbarWindow, 0)
    }

    property var expandedApps: ({})
    function toggleExpand(key, currentExpanded) {
        const next = Object.assign({}, expandedApps)
        next[key] = !currentExpanded
        expandedApps = next
    }
    readonly property var runningApps: Beos.buildRunningApps(
        Hypr.clients, AppIcons.apps, Hypr.active ? Hypr.active.address : "",
        ShellLayout.beosSort, expandedApps, ShellLayout.beosExpandNew)

    readonly property var rawHyprMon: Hypr.monitors.find(m => m.name === (modelData ? modelData.name : "")) || ({ x: 0, y: 0, width: 1920, height: 1080, scale: 1, transform: 0 })
    readonly property var hyprMon: {
        const m = rawHyprMon
        const s = m.scale && m.scale > 0 ? m.scale : 1
        const rot = (m.transform || 0) % 2 === 1
        const w = rot ? m.height : m.width
        const h = rot ? m.width : m.height
        return { x: m.x || 0, y: m.y || 0, width: w / s, height: h / s }
    }
    readonly property var screenWorkspaces: Hyprland.workspaces.values.filter(w => w.id > 0 && (!w.monitor || w.monitor.name === modelData.name))

    SystemClock { id: clock; precision: SystemClock.Minutes }
    readonly property var nextMeeting: {
        if (!cal || !cal.ready || cal.stale) return null
        return Calendar.today(cal.events, clock.date.getTime()).next
    }
    readonly property int meetingInMin: nextMeeting ? Math.max(0, Math.ceil((Date.parse(nextMeeting.start) - clock.date.getTime()) / 60000)) : 0
    readonly property var player: PanelBriefing.player

    property var menuApp: null
    property var menuWindow: null
    property Item menuAnchor: null

    function togglePinWindow(win) {
        if (!win || !win.address) return
        const addr = String(win.address)
        if (!/^0x[0-9a-f]+$/i.test(addr)) return
        Quickshell.execDetached(["hyprctl", "eval", "require(\"windowmode\").pin_window(\"address:" + addr + "\")"])
        Hypr.refresh()
    }

    function openReplicant(id) {
        if (id === "care") {
            carePopup.togglePinned()
        } else if (id === "pulse") {
            pulsePopup.togglePinned()
        } else if (id === "weather") {
            if (Weather.stale || Weather.checkedAt === 0) Weather.refresh()
            weatherPopup.togglePinned()
        } else if (id === "media") {
            beosMediaPopup.togglePinned()
        } else if (id === "tools") {
            beosToolsPopup.togglePinned()
        } else if (id === "clock") {
            wellClockPopup.togglePinned()
        } else if (id === "shelf") {
            DesktopData.shelfToggleRequested()
        }
    }

    screen: modelData
    visible: !fullscreen
    anchors {
        top: vertical || edge === "top"
        bottom: vertical || edge === "bottom"
        left: !vertical || edge === "left"
        right: !vertical || edge === "right"
    }
    implicitWidth: vertical ? geom.width : 0
    implicitHeight: vertical ? 0 : geom.height
    exclusiveZone: vertical ? -1 : (reservesSpace ? geom.height : 0)
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "oninix-beos-deskbar"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    color: "transparent"

    PanelWindow {
        screen: deskbarWindow.modelData
        visible: deskbarWindow.vertical && deskbarWindow.reservesSpace
        anchors { top: true; bottom: true; left: deskbarWindow.edge === "left"; right: deskbarWindow.edge === "right" }
        implicitWidth: deskbarWindow.geom.width
        exclusiveZone: deskbarWindow.geom.width
        color: "transparent"
        mask: Region {}
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "oninix-beos-reservation"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    }

    mask: Region {
        Region { item: deskbarWindow.barShown ? deskbarFrame : null }
        Region { item: !deskbarWindow.barShown && !deskbarWindow.fullscreen ? revealStrip : null }
    }

    Item {
        id: revealStrip
        x: deskbarWindow.edge === "right" ? parent.width - deskbarWindow.revealDepth : 0
        y: deskbarWindow.edge === "bottom" ? parent.height - deskbarWindow.revealDepth : 0
        width: deskbarWindow.vertical ? deskbarWindow.revealDepth : parent.width
        height: deskbarWindow.vertical ? parent.height : deskbarWindow.revealDepth
        HoverHandler { id: revealHover }
    }

    BeosMenu {
        id: beosMenu
        barWindow: deskbarWindow
        triggerItem: deskbarWindow.vertical && !deskbarWindow.mini ? menuButtonHit : miniMenuHit
        onOpenPanel: page => deskbarWindow.openPanel(page)
        onOpenTool: tool => deskbarWindow.openTool(tool)
        onOpenReplicant: id => deskbarWindow.openReplicant(id)
    }

    TrayMenu { id: sniMenu; barWindow: deskbarWindow; anchorItem: deskbarWindow.contentItem }

    Dropdown {
        id: appActionMenu
        anchorItem: deskbarWindow.menuAnchor
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardNarrow

        DropdownRow {
            header: true
            label: deskbarWindow.menuWindow
                ? (Hypr.title(deskbarWindow.menuWindow) || deskbarWindow.menuWindow["class"] || "Window")
                : (deskbarWindow.menuApp ? deskbarWindow.menuApp.name : "Application")
        }

        Repeater {
            model: !deskbarWindow.menuWindow && deskbarWindow.menuApp ? deskbarWindow.menuApp.windows : []
            DropdownRow {
                required property var modelData
                glyph: Minimized.isMinimized(modelData) ? "\u{F05B0}" : (modelData.pinned ? "\u{F0403}" : "\u{F05AF}")
                label: Hypr.title(modelData) || modelData["class"] || "Window"
                current: !!Hypr.active && Hypr.active.address === modelData.address
                onClicked: { Minimized.show(modelData); appActionMenu.open = false }
            }
        }

        DropdownRow {
            visible: !!deskbarWindow.menuWindow
            glyph: deskbarWindow.menuWindow && deskbarWindow.menuWindow.pinned ? "\u{F0404}" : "\u{F0403}"
            label: deskbarWindow.menuWindow && deskbarWindow.menuWindow.pinned ? "Unpin from all workspaces" : "Pin on all workspaces"
            onClicked: { deskbarWindow.togglePinWindow(deskbarWindow.menuWindow); appActionMenu.open = false }
        }
        DropdownRow {
            visible: !!deskbarWindow.menuWindow && !Minimized.isMinimized(deskbarWindow.menuWindow)
            glyph: "\u{F05B0}"
            label: "Hide / Minimize"
            onClicked: { Minimized.minimize(deskbarWindow.menuWindow); appActionMenu.open = false }
        }
        DropdownRow {
            visible: !!deskbarWindow.menuWindow
            glyph: "\u{F0156}"
            label: "Close Window"
            onClicked: { Minimized.close(deskbarWindow.menuWindow); appActionMenu.open = false }
        }

        DropdownRow {
            visible: !deskbarWindow.menuWindow && !!deskbarWindow.menuApp
            glyph: "\u{F05B0}"
            label: "Hide All"
            onClicked: {
                if (deskbarWindow.menuApp) {
                    for (let i = 0; i < deskbarWindow.menuApp.windows.length; i++)
                        Minimized.minimize(deskbarWindow.menuApp.windows[i])
                }
                appActionMenu.open = false
            }
        }
        DropdownRow {
            visible: !deskbarWindow.menuWindow && !!deskbarWindow.menuApp
            glyph: "\u{F0156}"
            label: "Close All"
            onClicked: {
                if (deskbarWindow.menuApp) {
                    for (let i = 0; i < deskbarWindow.menuApp.windows.length; i++)
                        Minimized.close(deskbarWindow.menuApp.windows[i])
                }
                appActionMenu.open = false
            }
        }
    }

    BarPopup {
        id: wellClockPopup
        anchorItem: deskbarWindow.vertical && !deskbarWindow.mini ? wellClockBtn : miniClockWell
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardWide
        onOpenedChanged: if (opened) beosCalCard.reset()
        RowLayout {
            Layout.fillWidth: true; spacing: Shared.DesktopStyle.space4
            CalendarCard { id: beosCalCard; Layout.fillWidth: true; cal: deskbarWindow.cal; onAccountsRequested: { wellClockPopup.dismiss(); deskbarWindow.openPanel("calendars") } }
            Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Colors.outline }
            AgendaCard { Layout.preferredWidth: Shared.DesktopStyle.px(210); Layout.alignment: Qt.AlignTop; cal: deskbarWindow.cal; onCalendarRequested: { wellClockPopup.dismiss(); deskbarWindow.openCalendar() } }
        }
    }

    BarPopup {
        id: pulsePopup
        anchorItem: deskbarWindow.vertical && !deskbarWindow.mini && deskbarWindow.repPulse ? pulseRep : (deskbarWindow.vertical && !deskbarWindow.mini ? menuButton : (!deskbarWindow.mini ? hToolsBtn : miniMenuBtn))
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardDefault
        ResourceCard { Layout.fillWidth: true }
    }

    BarPopup {
        id: beosMediaPopup
        anchorItem: deskbarWindow.vertical && !deskbarWindow.mini && deskbarWindow.repMedia ? mediaRep : (deskbarWindow.vertical && !deskbarWindow.mini ? menuButton : (!deskbarWindow.mini ? hToolsBtn : miniMenuBtn))
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardDefault
        MediaCard { Layout.fillWidth: true; player: deskbarWindow.player; active: beosMediaPopup.opened }
    }

    BarPopup {
        id: carePopup
        anchorItem: deskbarWindow.vertical && !deskbarWindow.mini && deskbarWindow.repCare ? careRep : (deskbarWindow.vertical && !deskbarWindow.mini ? menuButton : (!deskbarWindow.mini ? hCareBtn : miniMenuBtn))
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardDefault
        property string tab: "doctor"
        onOpenedChanged: {
            if (opened) {
                const docAlert = DoctorData.level === "fail" || DoctorData.level === "warn"
                const updAlert = Shared.UpdatesData.count > 0
                tab = docAlert ? "doctor" : updAlert ? "updates" : "doctor"
            }
        }

        Segmented {
            Layout.fillWidth: true
            model: [
                { id: "doctor", title: "Doctor" },
                { id: "updates", title: "Updates" }
            ]
            current: carePopup.tab
            onChosen: id => carePopup.tab = id
        }

        ScrollView {
            id: careScroll
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(careHost.implicitHeight, Shared.DesktopStyle.px(480))
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                id: careHost
                width: careScroll.availableWidth
                spacing: Shared.DesktopStyle.space2

                ColumnLayout {
                    visible: carePopup.tab === "doctor"
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.space2
                    CardHeader {
                        glyph: deskbarWindow.doctorGlyph; title: "OniNix Doctor"
                        note: DoctorData.known ? "Checked " + DoctorData.ago(DoctorData.clock - DoctorData.report.checked) : "Not checked yet"
                    }
                    Repeater {
                        model: DoctorData.rows
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                            Rectangle {
                                width: Shared.DesktopStyle.px(8); height: Shared.DesktopStyle.px(8); radius: width / 2
                                color: modelData.level === "fail" ? Colors.red : modelData.level === "warn" ? Colors.yellow : Colors.green
                            }
                            UiLabel { text: modelData.check; font.pixelSize: Shared.DesktopStyle.px(12); font.weight: Font.DemiBold; Layout.preferredWidth: Shared.DesktopStyle.px(84); wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight }
                            UiLabel { text: modelData.message; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: Shared.DesktopStyle.px(12); color: modelData.level === "ok" ? Colors.muted : Colors.foreground }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        UiButton { text: "Run check"; glyph: "\u{F0450}"; onClicked: Quickshell.execDetached(["oninix-doctor"]) }
                        Item { Layout.fillWidth: true }
                        UiButton { subtle: true; text: "System settings"; onClicked: { carePopup.dismiss(); deskbarWindow.openPanel("system") } }
                    }
                }

                UpdatesCard {
                    visible: carePopup.tab === "updates"
                    Layout.fillWidth: true
                    maxHeight: Shared.DesktopStyle.px(360)
                }

            }
        }
    }

    BarPopup {
        id: weatherPopup
        anchorItem: deskbarWindow.vertical && !deskbarWindow.mini && deskbarWindow.repWeather ? weatherRep : (deskbarWindow.vertical && !deskbarWindow.mini ? menuButton : (!deskbarWindow.mini ? hWeatherBtn : miniMenuBtn))
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardWide
        WeatherCard { Layout.fillWidth: true }
    }

    BarPopup {
        id: beosToolsPopup
        anchorItem: deskbarWindow.vertical && !deskbarWindow.mini ? beosToolsBtn : (!deskbarWindow.mini ? hToolsBtn : miniMenuBtn)
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardWide
        ToolsPanel {
            Layout.fillWidth: true
            opened: beosToolsPopup.opened
            heightLimit: Shared.DesktopStyle.px(480)
            onActionRequested: cmd => { beosToolsPopup.dismiss(); if (cmd) Quickshell.execDetached(cmd) }
        }
    }

    BarPopup {
        id: miniWinPopup
        anchorItem: miniWinBtn
        barWindow: deskbarWindow
        cardWidth: Shared.DesktopStyle.cardNarrow
        ScrollView {
            id: miniWinScroll
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(miniWinHost.implicitHeight, Shared.DesktopStyle.px(420))
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                id: miniWinHost
                width: miniWinScroll.availableWidth
                spacing: Shared.DesktopStyle.px(2)

                CardHeader { glyph: "\u{F056E}"; title: "Running applications"; note: String(deskbarWindow.runningApps.length) }
                UiLabel {
                    visible: deskbarWindow.runningApps.length === 0
                    Layout.fillWidth: true
                    text: "No running apps"
                    font.pixelSize: Shared.DesktopStyle.px(12)
                    color: Colors.muted
                    wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                }
                Repeater {
                    model: deskbarWindow.runningApps
                    Rectangle {
                        id: mwRow
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(28)
                        radius: 0
                        color: mwRow.modelData.active ? Colors.stateOn : mwHit.containsMouse ? Colors.stateHover : "transparent"
                        clip: true

                        RowLayout {
                            anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(6); rightMargin: Shared.DesktopStyle.px(6) }
                            spacing: Shared.DesktopStyle.px(6)
                            ApplicationIcon { appClass: mwRow.modelData.appClass; appId: mwRow.modelData.appId; iconSize: Shared.DesktopStyle.px(16) }
                            UiLabel {
                                Layout.fillWidth: true
                                text: mwRow.modelData.name
                                font.pixelSize: Shared.DesktopStyle.px(12)
                                font.weight: mwRow.modelData.active ? Font.DemiBold : Font.Normal
                                color: mwRow.modelData.active ? Colors.onText : Colors.foreground
                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                            }
                            UiLabel {
                                visible: mwRow.modelData.count > 1
                                text: String(mwRow.modelData.count)
                                font.pixelSize: Shared.DesktopStyle.px(10)
                                color: mwRow.modelData.active ? Colors.mutedOnState : Colors.muted
                                wrapMode: Text.NoWrap; maximumLineCount: 1
                            }
                        }
                        MouseArea {
                            id: mwHit
                            anchors.fill: parent; hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                            cursorShape: Qt.PointingHandCursor
                            onClicked: mouse => {
                                if (mouse.button === Qt.RightButton || mwRow.modelData.count > 1) {
                                    miniWinPopup.dismiss()
                                    deskbarWindow.menuApp = mwRow.modelData
                                    deskbarWindow.menuWindow = null
                                    deskbarWindow.menuAnchor = miniWinBtn
                                    appActionMenu.open = true
                                } else if (mouse.button === Qt.MiddleButton) {
                                    if (mwRow.modelData.windows.length > 0) Minimized.minimize(mwRow.modelData.windows[0])
                                } else if (mwRow.modelData.windows.length > 0) {
                                    miniWinPopup.dismiss()
                                    Minimized.show(mwRow.modelData.windows[0])
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    component EtchedGroove: Item {
        Layout.fillWidth: true
        Layout.fillHeight: false
        Layout.preferredHeight: Shared.DesktopStyle.px(6)
        Layout.maximumHeight: Shared.DesktopStyle.px(6)
        implicitHeight: Shared.DesktopStyle.px(6)
        Rectangle {
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
            height: 1; color: deskbarWindow.beveled ? deskbarWindow.bevelDark : Colors.outline
            opacity: 0.75
        }
        Rectangle {
            visible: deskbarWindow.beveled
            anchors { left: parent.left; right: parent.right; top: parent.verticalCenter; topMargin: 1 }
            height: 1; color: deskbarWindow.bevelLight; opacity: 0.40
        }
    }

    Item {
        id: barLayer
        anchors.fill: parent
        layer.enabled: true
        opacity: deskbarWindow.barShown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }

        transform: Translate {
            readonly property int shift: deskbarWindow.barShown ? 0 : deskbarWindow.popupClearance + Shared.DesktopStyle.px(8)
            x: deskbarWindow.vertical ? (deskbarWindow.edge === "left" ? -shift : shift) : 0
            y: deskbarWindow.vertical ? 0 : (deskbarWindow.edge === "top" ? -shift : shift)
            Behavior on x { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
        }

        readonly property int maxPanelHeight: deskbarWindow.height > 0 ? deskbarWindow.height : (deskbarWindow.screen ? deskbarWindow.screen.height : 1080)
        readonly property int nonAppsHeight: {
            const items = [topHeaderRow, statusWell, wsRep, pulseRep, quotaRep, mediaRep, meetRep, careWeatherRow, grooveTop, grooveBottom, bottomStrip]
            let sum = Shared.DesktopStyle.px(10)
            let visibleCount = 0
            for (let i = 0; i < items.length; i++) {
                if (items[i] && items[i].visible) {
                    sum += items[i].implicitHeight
                    visibleCount++
                }
            }
            return sum + visibleCount * Shared.DesktopStyle.px(4)
        }
        readonly property int availableAppsHeight: Math.max(Shared.DesktopStyle.px(48), maxPanelHeight - nonAppsHeight - Shared.DesktopStyle.px(4))
        readonly property int autoVerticalHeight: Math.min(
            maxPanelHeight,
            Math.max(Shared.DesktopStyle.px(220), nonAppsHeight + Math.min(Math.max(Shared.DesktopStyle.px(48), appsCol.implicitHeight), availableAppsHeight) + Shared.DesktopStyle.px(2)))

        Rectangle {
            id: deskbarFrame
            x: deskbarWindow.mini && deskbarWindow.edge === "right" ? Math.max(0, deskbarWindow.width - width) : 0
            y: deskbarWindow.mini && deskbarWindow.edge === "bottom" ? Math.max(0, deskbarWindow.height - height) : 0
            width: deskbarWindow.mini ? deskbarWindow.geom.width : deskbarWindow.width
            height: deskbarWindow.mini ? deskbarWindow.geom.height
                : (deskbarWindow.vertical && ShellLayout.beosHeight === "auto"
                    ? barLayer.autoVerticalHeight : deskbarWindow.height)
            radius: 0
            color: deskbarWindow.bevelSurface
            border.width: 1
            border.color: Colors.outline

            HoverHandler { id: barHover }

            Rectangle {
                visible: deskbarWindow.beveled
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 }
                height: 1; color: deskbarWindow.bevelLight; opacity: deskbarWindow.isLight ? 0.85 : 0.45
            }
            Rectangle {
                visible: deskbarWindow.beveled
                anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 }
                width: 1; color: deskbarWindow.bevelLight; opacity: deskbarWindow.isLight ? 0.75 : 0.38
            }
            Rectangle {
                visible: deskbarWindow.beveled
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 }
                height: 1; color: deskbarWindow.bevelDark; opacity: deskbarWindow.isLight ? 0.65 : 0.75
            }
            Rectangle {
                visible: deskbarWindow.beveled
                anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 1 }
                width: 1; color: deskbarWindow.bevelDark; opacity: deskbarWindow.isLight ? 0.65 : 0.75
            }

            MouseArea {
                id: emptyArea
                anchors.fill: parent
                acceptedButtons: Qt.AllButtons
                onPressed: PopupState.barPressed(emptyArea)
                onClicked: mouse => { if (mouse.button === Qt.RightButton) deskbarWindow.openPanel("panels") }
            }

            ColumnLayout {
                id: verticalCol
                visible: deskbarWindow.vertical && !deskbarWindow.mini
                anchors.fill: parent
                anchors.margins: Shared.DesktopStyle.px(5)
                spacing: Shared.DesktopStyle.px(4)
                clip: true

                RowLayout {
                    id: topHeaderRow
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(28)
                    spacing: Shared.DesktopStyle.px(3)

                    Rectangle {
                        id: menuButton
                        readonly property bool sunken: beosMenu.opened || menuButtonHit.pressed
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(28)
                        radius: 0
                        color: beosMenu.opened ? Colors.stateOn : menuButtonHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                        border.width: 1
                        border.color: beosMenu.opened ? Colors.accent : Colors.outline

                        Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: menuButton.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.65 }
                        Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: menuButton.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.55 }
                        Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: menuButton.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.65 }
                        Rectangle { visible: deskbarWindow.beveled; anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: menuButton.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.55 }

                        RowLayout {
                            anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(8); rightMargin: Shared.DesktopStyle.px(8) }
                            spacing: Shared.DesktopStyle.px(6)
                            Image {
                                source: "../assets/mechanicus.png"
                                Layout.preferredWidth: Shared.DesktopStyle.iconSmall
                                Layout.preferredHeight: Shared.DesktopStyle.iconSmall
                                fillMode: Image.PreserveAspectFit
                                Accessible.ignored: true
                            }
                            UiLabel {
                                Layout.fillWidth: true
                                text: "OniNix"
                                font.pixelSize: Shared.DesktopStyle.px(13)
                                font.weight: Font.DemiBold
                                color: beosMenu.opened ? Colors.onText : Colors.foreground
                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                            }
                            UiIcon {
                                text: deskbarWindow.edge === "right" ? "\u{F0141}" : "\u{F0142}"
                                size: Shared.DesktopStyle.px(13)
                                color: beosMenu.opened ? Colors.onText : deskbarWindow.bevelMuted
                            }
                        }

                        MouseArea {
                            id: menuButtonHit
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            onPressed: PopupState.barPressed(menuButtonHit)
                            onClicked: mouse => {
                                if (mouse.button === Qt.RightButton) deskbarWindow.openPanel("panels")
                                else beosMenu.toggle()
                            }
                        }
                    }

                    Rectangle {
                        id: launchpadBtn
                        readonly property bool sunken: launchpadBtnHit.pressed
                        Layout.preferredWidth: Shared.DesktopStyle.px(28)
                        implicitHeight: Shared.DesktopStyle.px(28)
                        radius: 0
                        color: launchpadBtnHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                        border.width: 1
                        border.color: launchpadBtnHit.containsMouse ? Colors.accent : Colors.outline
                        Accessible.role: Accessible.Button
                        Accessible.name: "Applications grid"
                        Accessible.onPressAction: { beosMenu.close(); deskbarWindow.openPanel("launchpad") }

                        Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: launchpadBtn.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.65 }
                        Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: launchpadBtn.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.55 }
                        Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: launchpadBtn.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.65 }
                        Rectangle { visible: deskbarWindow.beveled; anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: launchpadBtn.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.55 }

                        UiIcon {
                            anchors.centerIn: parent
                            text: "\u{F003B}"
                            size: Shared.DesktopStyle.px(15)
                            color: launchpadBtnHit.containsMouse ? Colors.accent : Colors.foreground
                        }
                        BarToolTip {
                            target: launchpadBtn
                            shown: launchpadBtnHit.containsMouse
                            text: "Applications grid"
                        }
                        MouseArea {
                            id: launchpadBtnHit
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onPressed: PopupState.barPressed(launchpadBtnHit)
                            onClicked: { beosMenu.close(); deskbarWindow.openPanel("launchpad") }
                        }
                    }
                }

                Rectangle {
                    id: statusWell
                    Layout.fillWidth: true
                    implicitHeight: wellCol.implicitHeight + Shared.DesktopStyle.px(10)
                    radius: 0
                    color: deskbarWindow.wellFill
                    border.width: 1
                    border.color: deskbarWindow.beveled ? deskbarWindow.bevelDark : Colors.outline

                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: deskbarWindow.bevelDark; opacity: 0.65 }
                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: deskbarWindow.bevelDark; opacity: 0.55 }
                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: deskbarWindow.bevelLight; opacity: 0.55 }
                    Rectangle { visible: deskbarWindow.beveled; anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: deskbarWindow.bevelLight; opacity: 0.45 }

                    ColumnLayout {
                        id: wellCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.px(5) }
                        spacing: Shared.DesktopStyle.px(4)

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Shared.DesktopStyle.px(4)

                            Rectangle {
                                id: wellClockBtn
                                Layout.fillWidth: true
                                implicitHeight: Shared.DesktopStyle.px(24)
                                radius: 0
                                color: wellClockPopup.opened ? Colors.stateOn : wellClockHit.containsMouse ? Colors.stateHover : "transparent"
                                clip: true

                                RowLayout {
                                    anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(4); rightMargin: Shared.DesktopStyle.px(4) }
                                    spacing: Shared.DesktopStyle.px(6)
                                    UiLabel {
                                        text: Qt.formatDateTime(clock.date, "HH:mm")
                                        font.pixelSize: Shared.DesktopStyle.px(13)
                                        font.weight: Font.DemiBold
                                        font.features: { "tnum": 1 }
                                        color: wellClockPopup.opened ? Colors.onText : Colors.foreground
                                        wrapMode: Text.NoWrap; maximumLineCount: 1
                                    }
                                    UiLabel {
                                        Layout.fillWidth: true
                                        text: Qt.formatDateTime(clock.date, "d MMM")
                                        font.pixelSize: Shared.DesktopStyle.px(11)
                                        color: wellClockPopup.opened ? Colors.mutedOnState : deskbarWindow.wellMuted
                                        wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                    }
                                }
                                MouseArea {
                                    id: wellClockHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onPressed: PopupState.barPressed(wellClockHit)
                                    onClicked: wellClockPopup.togglePinned()
                                }
                            }

                            Rectangle {
                                implicitWidth: Shared.DesktopStyle.px(28); implicitHeight: Shared.DesktopStyle.px(24)
                                radius: 0
                                color: kbdHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                                border.width: 1; border.color: Colors.outline
                                UiLabel {
                                    anchors.centerIn: parent
                                    text: Hypr.layout.toLowerCase().startsWith("russian") ? "ru" : "us"
                                    font.pixelSize: Shared.DesktopStyle.px(10)
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.NoWrap; maximumLineCount: 1
                                }
                                MouseArea {
                                    id: kbdHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: Hyprland.dispatch("hl.dsp.exec_cmd(\"hyprctl switchxkblayout all next\")")
                                }
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: Shared.DesktopStyle.px(2)

                            Repeater {
                                model: ["controls", "network", "volume", "microphone", "notifications", "capture", "recording", "awake", "battery"]
                                BarApplet {
                                    required property string modelData
                                    token: modelData
                                    bar: deskbarWindow
                                    visible: shown
                                }
                            }

                            Repeater {
                                model: SystemTray.items.values
                                Rectangle {
                                    id: wellSni
                                    required property var modelData
                                    readonly property string trayGlyph: {
                                        const k = ((modelData.id || "") + " " + (modelData.title || "") + " "
                                            + (modelData.tooltipTitle || "")).toLowerCase()
                                        const ic = ("" + (modelData.icon || "")).toLowerCase()
                                        if (k.includes("blueman")) {
                                            if (ic.includes("disabled")) return "\u{F00B2}"
                                            if (ic.includes("active")) return "\u{F00B1}"
                                            return "\u{F00AF}"
                                        }
                                        if (k.includes("nextcloud")) {
                                            if (ic.includes("state-sync")) return "\u{F12D6}"
                                            if (ic.includes("state-ok")) return "\u{F12CC}"
                                            if (ic.includes("state-offline")) return "\u{F0164}"
                                            if (ic.includes("state-pause")) return "\u{F0163}"
                                            if (ic.includes("state-error") || ic.includes("state-warning")) return "\u{F09E0}"
                                            return "\u{F015F}"
                                        }
                                        if (k.includes("kde connect")) return "\u{F011C}"
                                        const app = Hypr.icon(k)
                                        return app === Hypr.genericGlyph ? "" : app
                                    }
                                    readonly property color iconColor: wellSniHit.containsMouse ? Colors.bright : Colors.foreground
                                    width: Shared.DesktopStyle.px(24); height: Shared.DesktopStyle.px(24)
                                    radius: 0
                                    color: wellSniHit.containsMouse ? Colors.stateHover : "transparent"

                                    ApplicationIcon {
                                        id: wellSniSymbol
                                        visible: hasSymbol
                                        anchors.centerIn: parent
                                        appClass: wellSni.modelData.id || ""
                                        glyph: wellSni.trayGlyph
                                        glyphColor: wellSni.iconColor
                                        iconSize: Math.round(Shared.DesktopStyle.px(15) / foundScale)
                                    }
                                    TintedIcon {
                                        visible: !wellSniSymbol.hasSymbol
                                        anchors.centerIn: parent
                                        width: Shared.DesktopStyle.px(15); height: Shared.DesktopStyle.px(15)
                                        source: {
                                            const ic = "" + (wellSni.modelData.icon || "")
                                            if (ic === "") return ""
                                            if (ic.indexOf("/") < 0 && ic.indexOf(":") < 0)
                                                return Quickshell.iconPath(ic, "application-x-executable")
                                            return ic
                                        }
                                        sourceSize: Qt.size(Shared.DesktopStyle.px(32), Shared.DesktopStyle.px(32))
                                        tinted: true
                                        low: wellSni.iconColor
                                        high: wellSni.iconColor
                                    }
                                    BarToolTip {
                                        target: wellSni
                                        shown: wellSniHit.containsMouse && !sniMenu.open
                                        text: wellSni.modelData.tooltipTitle || wellSni.modelData.title || ""
                                    }
                                    MouseArea {
                                        id: wellSniHit; anchors.fill: parent; hoverEnabled: true
                                        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: mouse => {
                                            if (mouse.button === Qt.MiddleButton)
                                                wellSni.modelData.secondaryActivate()
                                            else if (mouse.button === Qt.RightButton && wellSni.modelData.hasMenu)
                                                sniMenu.show(wellSni.modelData, wellSni)
                                            else
                                                wellSni.modelData.activate()
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    id: wsRep
                    visible: deskbarWindow.repWorkspaces
                    Layout.fillWidth: true
                    implicitHeight: wsRepGrid.implicitHeight + Shared.DesktopStyle.px(8)
                    radius: 0
                    color: deskbarWindow.wellFill
                    border.width: 1
                    border.color: Colors.outline

                    GridLayout {
                        id: wsRepGrid
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.px(4) }
                        columns: 4
                        columnSpacing: Shared.DesktopStyle.px(3)
                        rowSpacing: Shared.DesktopStyle.px(3)

                        Repeater {
                            model: deskbarWindow.screenWorkspaces
                            Rectangle {
                                id: wsCell
                                required property var modelData
                                readonly property bool focused: !!Hyprland.focusedWorkspace && Hyprland.focusedWorkspace.id === modelData.id
                                readonly property var minis: Plasma.pagerWindows(
                                    Hypr.clients, modelData.id,
                                    deskbarWindow.hyprMon.x || 0, deskbarWindow.hyprMon.y || 0,
                                    deskbarWindow.hyprMon.width || 1920, deskbarWindow.hyprMon.height || 1080,
                                    width - Shared.DesktopStyle.px(4), height - Shared.DesktopStyle.px(4))

                                Layout.fillWidth: true
                                implicitHeight: Shared.DesktopStyle.px(24)
                                Layout.preferredHeight: implicitHeight
                                radius: 0
                                color: focused ? Qt.alpha(Colors.accent, 0.20) : wsCellHit.containsMouse ? Colors.stateHover : Colors.surface
                                border.width: 1
                                border.color: focused ? Colors.accent : Colors.outline

                                Item {
                                    anchors { fill: parent; margins: Shared.DesktopStyle.px(2) }
                                    clip: true
                                    Repeater {
                                        model: wsCell.minis
                                        Rectangle {
                                            required property var modelData
                                            x: modelData.x; y: modelData.y
                                            width: modelData.width; height: modelData.height
                                            color: Qt.alpha(wsCell.focused ? Colors.accent : Colors.foreground, 0.20)
                                            border.width: 1
                                            border.color: Qt.alpha(wsCell.focused ? Colors.bright : Colors.foreground, 0.35)
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.centerIn: parent
                                    z: 2
                                    implicitWidth: wsCellLbl.implicitWidth + Shared.DesktopStyle.px(6)
                                    implicitHeight: wsCellLbl.implicitHeight + Shared.DesktopStyle.px(2)
                                    radius: 0
                                    color: Qt.alpha(Colors.surface, 0.72)
                                    UiLabel {
                                        id: wsCellLbl
                                        anchors.centerIn: parent
                                        text: String(wsCell.modelData.id)
                                        font.pixelSize: Shared.DesktopStyle.px(10)
                                        font.weight: wsCell.focused ? Font.DemiBold : Font.Normal
                                        color: (wsCell.focused ? Colors.bright : Colors.foreground)
                                        wrapMode: Text.NoWrap; maximumLineCount: 1
                                    }
                                }

                                MouseArea {
                                    id: wsCellHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onPressed: PopupState.barPressed(wsCellHit)
                                    onClicked: Hyprland.dispatch("hl.dsp.focus({ workspace = \"" + wsCell.modelData.id + "\" })")
                                    onWheel: wheel => {
                                        const wss = deskbarWindow.screenWorkspaces
                                        if (!wss || wss.length === 0) return
                                        const curId = Hyprland.focusedWorkspace ? Hyprland.focusedWorkspace.id : wsCell.modelData.id
                                        let idx = -1
                                        for (let i = 0; i < wss.length; i++) {
                                            if (wss[i].id === curId) { idx = i; break }
                                        }
                                        const step = wheel.angleDelta.y < 0 ? 1 : -1
                                        const next = idx < 0 ? wss[0] : wss[(idx + step + wss.length) % wss.length]
                                        if (next) Hyprland.dispatch("hl.dsp.focus({ workspace = \"" + next.id + "\" })")
                                    }
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    id: pulseRep
                    visible: deskbarWindow.repPulse
                    Layout.fillWidth: true
                    implicitHeight: pulseCol.implicitHeight + Shared.DesktopStyle.px(8)
                    Layout.preferredHeight: implicitHeight
                    radius: 0
                    color: pulseHit.containsMouse ? Colors.stateHover : deskbarWindow.wellFill
                    border.width: 1; border.color: Colors.outline

                    Item {
                        anchors { fill: parent; margins: 1 }
                        clip: true
                        ColumnLayout {
                            id: pulseCol
                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.px(3) }
                            spacing: Shared.DesktopStyle.px(3)

                            component PulseBar: RowLayout {
                                property string tag: ""
                                property real pct: 0
                                property string rightText: ""
                                property color tone: Colors.accent
                                Layout.fillWidth: true; spacing: Shared.DesktopStyle.px(4)
                                UiLabel { text: tag; font.pixelSize: Shared.DesktopStyle.px(10); color: deskbarWindow.wellMuted; Layout.preferredWidth: Shared.DesktopStyle.px(28); wrapMode: Text.NoWrap; maximumLineCount: 1 }
                                Rectangle {
                                    Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.px(6); radius: 0
                                    color: Colors.surface; border.width: 1; border.color: Colors.outline
                                    Rectangle {
                                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 }
                                        width: Math.max(0, (parent.width - 2) * Math.max(0, Math.min(1, pct / 100)))
                                        color: tone
                                    }
                                }
                                UiLabel {
                                    text: rightText; font.pixelSize: Shared.DesktopStyle.px(10); font.features: { "tnum": 1 }
                                    color: Colors.foreground; Layout.preferredWidth: Shared.DesktopStyle.px(32); horizontalAlignment: Text.AlignRight
                                    wrapMode: Text.NoWrap; maximumLineCount: 1
                                }
                            }

                            PulseBar {
                                tag: "CPU"; pct: Math.max(0, Sys.cpu)
                                rightText: Sys.cpu >= 0 ? Sys.cpu + "%" : "--"
                                tone: Sys.temp >= 85 ? Colors.statusUrgent : Colors.accent
                            }
                            PulseBar {
                                tag: "RAM"; pct: Math.max(0, Sys.mem)
                                rightText: Sys.mem >= 0 ? Sys.mem + "%" : "--"
                                tone: Colors.cyan
                            }
                            PulseBar {
                                readonly property var gpu: Sys.gpu
                                visible: gpu.vramPct !== undefined && gpu.vramPct !== null
                                tag: "GPU"; pct: gpu.vramPct || 0
                                rightText: gpu.temp != null ? Math.round(gpu.temp) + "°" : "--"
                                tone: (gpu.temp || 0) >= 83 ? Colors.statusUrgent : Colors.magenta
                            }
                        }
                    }
                    MouseArea {
                        id: pulseHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(pulseHit)
                        onClicked: pulsePopup.togglePinned()
                    }
                }

                Rectangle {
                    id: quotaRep
                    visible: deskbarWindow.repQuotas
                    Layout.fillWidth: true
                    implicitHeight: quotaCol.implicitHeight + Shared.DesktopStyle.px(8)
                    Layout.preferredHeight: implicitHeight
                    radius: 0
                    color: quotaHit.containsMouse ? Colors.stateHover : deskbarWindow.wellFill
                    border.width: 1; border.color: Colors.outline

                    Item {
                        anchors { fill: parent; margins: 1 }
                        clip: true
                        ColumnLayout {
                            id: quotaCol
                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.px(3) }
                            spacing: Shared.DesktopStyle.px(2)

                            Repeater {
                                model: PanelBriefing.chipProviders
                                RowLayout {
                                    required property var modelData
                                    readonly property var pdata: PanelBriefing.provider(modelData.id)
                                    readonly property var limit: PanelBriefing.chipLimit(pdata, ShellPrefs.aiChip.window)
                                    readonly property real used: (!PanelBriefing.chipStale(pdata, limit) && limit) ? limit.usedPercent : -1
                                    Layout.fillWidth: true; spacing: Shared.DesktopStyle.px(4)
                                    UiIcon { text: modelData.glyph; size: Shared.DesktopStyle.px(12); color: Colors.accent }
                                    UiLabel { text: modelData.label; font.pixelSize: Shared.DesktopStyle.px(10); color: deskbarWindow.wellMuted; Layout.fillWidth: true; wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight }
                                    QuotaBlocks { fill: parent.used >= 0 ? parent.used / 100 : -1; side: Shared.DesktopStyle.px(7) }
                                    UiLabel { text: parent.used >= 0 ? Math.round(parent.used) + "%" : "--"; font.pixelSize: Shared.DesktopStyle.px(10); font.features: { "tnum": 1 }; Layout.preferredWidth: Shared.DesktopStyle.px(28); horizontalAlignment: Text.AlignRight; wrapMode: Text.NoWrap; maximumLineCount: 1 }
                                }
                            }
                        }
                    }
                    MouseArea {
                        id: quotaHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(quotaHit)
                        onClicked: deskbarWindow.openPanel("agents")
                    }
                }

                Rectangle {
                    id: mediaRep
                    visible: deskbarWindow.repMedia && !!deskbarWindow.player
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(32)
                    Layout.preferredHeight: implicitHeight
                    radius: 0
                    color: mediaRepHit.containsMouse ? Colors.stateHover : deskbarWindow.wellFill
                    border.width: 1; border.color: Colors.outline

                    Item {
                        anchors { fill: parent; margins: 1 }
                        clip: true
                        RowLayout {
                            anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(5); rightMargin: Shared.DesktopStyle.px(3) }
                            spacing: Shared.DesktopStyle.px(4)
                            UiIcon {
                                text: deskbarWindow.player && deskbarWindow.player.playbackState === MprisPlaybackState.Playing ? "\u{F03E4}" : "\u{F040A}"
                                size: Shared.DesktopStyle.px(14); color: Colors.accent
                            }
                            UiLabel {
                                Layout.fillWidth: true
                                text: deskbarWindow.player ? (deskbarWindow.player.trackTitle || "Media") : ""
                                font.pixelSize: Shared.DesktopStyle.px(11)
                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                            }
                            SpectrumBars {
                                visible: !!deskbarWindow.player && deskbarWindow.player.playbackState === MprisPlaybackState.Playing
                                implicitWidth: Shared.DesktopStyle.px(24); implicitHeight: Shared.DesktopStyle.px(14)
                            }
                        }
                    }
                    MouseArea {
                        id: mediaRepHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(mediaRepHit)
                        onClicked: beosMediaPopup.togglePinned()
                    }
                }

                Rectangle {
                    id: meetRep
                    visible: deskbarWindow.repMeeting && (!!MeetingsData.active || !!deskbarWindow.nextMeeting)
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(26)
                    Layout.preferredHeight: implicitHeight
                    radius: 0
                    color: meetHit.containsMouse ? Colors.stateHover : deskbarWindow.wellFill
                    border.width: 1; border.color: MeetingsData.active ? Colors.red : Colors.outline

                    Item {
                        anchors { fill: parent; margins: 1 }
                        clip: true
                        RowLayout {
                            anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(5); rightMargin: Shared.DesktopStyle.px(5) }
                            spacing: Shared.DesktopStyle.px(4)
                            UiIcon { text: MeetingsData.active ? "\u{F044A}" : "\u{F00F0}"; size: Shared.DesktopStyle.px(13); color: MeetingsData.active ? Colors.red : Colors.accent }
                            UiLabel {
                                Layout.fillWidth: true
                                text: MeetingsData.active
                                    ? ("Rec · " + MeetingsData.clock(MeetingsData.active.elapsed))
                                    : (deskbarWindow.nextMeeting ? deskbarWindow.nextMeeting.title : "")
                                font.pixelSize: Shared.DesktopStyle.px(11)
                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                            }
                            UiLabel {
                                visible: !MeetingsData.active && !!deskbarWindow.nextMeeting
                                text: deskbarWindow.meetingInMin + "m"
                                font.pixelSize: Shared.DesktopStyle.px(10); color: Colors.accent
                                wrapMode: Text.NoWrap; maximumLineCount: 1
                            }
                        }
                    }
                    MouseArea {
                        id: meetHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: deskbarWindow.openPanel("notebook")
                    }
                }

                RowLayout {
                    id: careWeatherRow
                    visible: deskbarWindow.repCare || deskbarWindow.repWeather
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.px(3)

                    Rectangle {
                        id: careRep
                        visible: deskbarWindow.repCare
                        readonly property bool bad: DoctorData.level === "fail"
                        readonly property bool warn: DoctorData.level === "warn" || Shared.UpdatesData.level === "due"
                        readonly property bool showDoctor: DoctorData.level !== "ok" || Shared.UpdatesData.count === 0
                        readonly property bool showUpdates: Shared.UpdatesData.count > 0
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(24)
                        Layout.preferredHeight: implicitHeight
                        radius: 0
                        color: careHit.containsMouse ? Colors.stateHover : deskbarWindow.wellFill
                        border.width: 1; border.color: bad ? Colors.red : warn ? Colors.yellow : Colors.outline
                        Item {
                            anchors { fill: parent; margins: 1 }
                            clip: true
                            RowLayout {
                                anchors.centerIn: parent
                                width: Math.min(implicitWidth, parent.width - Shared.DesktopStyle.px(4))
                                spacing: Shared.DesktopStyle.px(3)
                                UiIcon {
                                    visible: careRep.showDoctor
                                    text: deskbarWindow.doctorGlyph
                                    size: Shared.DesktopStyle.px(13)
                                    color: DoctorData.level === "fail" ? Colors.red : DoctorData.level === "warn" ? Colors.yellow : DoctorData.level === "ok" ? Colors.green : Colors.muted
                                }
                                UiLabel {
                                    visible: careRep.showDoctor && DoctorData.issues.length > 0
                                    text: String(DoctorData.issues.length)
                                    font.pixelSize: Shared.DesktopStyle.px(10)
                                    wrapMode: Text.NoWrap; maximumLineCount: 1
                                }
                                UiIcon {
                                    visible: careRep.showUpdates
                                    text: "\u{F06B0}"
                                    size: Shared.DesktopStyle.px(13)
                                    color: Shared.UpdatesData.level === "due" ? Colors.yellow : Colors.accent
                                }
                                UiLabel {
                                    visible: careRep.showUpdates
                                    text: String(Shared.UpdatesData.count)
                                    font.pixelSize: Shared.DesktopStyle.px(10)
                                    wrapMode: Text.NoWrap; maximumLineCount: 1
                                }
                                UiLabel {
                                    visible: !careRep.showUpdates && DoctorData.issues.length === 0
                                    text: "Care"
                                    font.pixelSize: Shared.DesktopStyle.px(10)
                                    wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                }
                            }
                        }
                        MouseArea {
                            id: careHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onPressed: PopupState.barPressed(careHit)
                            onClicked: carePopup.togglePinned()
                        }
                    }

                    Rectangle {
                        id: weatherRep
                        visible: deskbarWindow.repWeather
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(24)
                        Layout.preferredHeight: implicitHeight
                        radius: 0
                        color: weatherHit.containsMouse ? Colors.stateHover : deskbarWindow.wellFill
                        border.width: 1; border.color: Colors.outline
                        Item {
                            anchors { fill: parent; margins: 1 }
                            clip: true
                            RowLayout {
                                anchors.centerIn: parent
                                width: Math.min(implicitWidth, parent.width - Shared.DesktopStyle.px(4))
                                spacing: Shared.DesktopStyle.px(3)
                                UiIcon { text: Weather.glyph(Weather.code, Weather.isDay); size: Shared.DesktopStyle.px(13); color: Colors.accent }
                                UiLabel { text: Weather.now || "--"; font.pixelSize: Shared.DesktopStyle.px(10); wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight }
                            }
                        }
                        MouseArea {
                            id: weatherHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onPressed: PopupState.barPressed(weatherHit)
                            onClicked: { if (Weather.stale || Weather.checkedAt === 0) Weather.refresh(); weatherPopup.togglePinned() }
                        }
                    }

                }

                EtchedGroove { id: grooveTop }

                Flickable {
                    id: appsScroll
                    Layout.fillWidth: true
                    Layout.fillHeight: ShellLayout.beosHeight === "full"
                    Layout.minimumHeight: Shared.DesktopStyle.px(48)
                    Layout.preferredHeight: ShellLayout.beosHeight === "full"
                        ? 0
                        : Math.min(Math.max(Shared.DesktopStyle.px(48), appsCol.implicitHeight), barLayer.availableAppsHeight)
                    clip: true
                    contentWidth: width
                    contentHeight: appsCol.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    flickableDirection: Flickable.VerticalFlick
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    function clampScroll() {
                        const maxY = Math.max(0, contentHeight - height)
                        if (contentY > maxY) contentY = maxY
                    }
                    onContentHeightChanged: clampScroll()
                    onHeightChanged: clampScroll()

                    ColumnLayout {
                        id: appsCol
                        width: appsScroll.width
                        spacing: Shared.DesktopStyle.px(2)

                        UiLabel {
                            visible: deskbarWindow.runningApps.length === 0
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: "No running apps"
                            font.pixelSize: Shared.DesktopStyle.px(11)
                            color: deskbarWindow.bevelMuted
                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                        }

                        Repeater {
                            model: deskbarWindow.runningApps
                            ColumnLayout {
                                id: teamBlock
                                required property var modelData
                                readonly property bool isExpando: ShellLayout.beosWindowList === "expando"
                                readonly property bool showChildren: isExpando && modelData.expanded && modelData.count > 0
                                Layout.fillWidth: true
                                spacing: Shared.DesktopStyle.px(1)

                                Rectangle {
                                    id: teamRow
                                    readonly property bool sunken: teamBlock.modelData.active || teamHit.pressed
                                    Layout.fillWidth: true
                                    implicitHeight: Shared.DesktopStyle.px(26)
                                    radius: 0
                                    color: teamBlock.modelData.active ? Colors.stateOn
                                        : teamHit.containsMouse ? Colors.stateHover : "transparent"
                                    clip: true

                                    Rectangle { visible: deskbarWindow.beveled && (teamBlock.modelData.active || teamHit.containsMouse); anchors { left: parent.left; right: parent.right; top: parent.top } height: 1; color: teamRow.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.45 }
                                    Rectangle { visible: deskbarWindow.beveled && (teamBlock.modelData.active || teamHit.containsMouse); anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: teamRow.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.45 }

                                    Rectangle {
                                        visible: teamBlock.modelData.active
                                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: Shared.DesktopStyle.px(3); bottomMargin: Shared.DesktopStyle.px(3) }
                                        width: Shared.DesktopStyle.px(3)
                                        color: Colors.accent
                                    }

                                    RowLayout {
                                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(5); rightMargin: Shared.DesktopStyle.px(5) }
                                        spacing: Shared.DesktopStyle.px(4)

                                        Item {
                                            visible: teamBlock.isExpando
                                            Layout.preferredWidth: Shared.DesktopStyle.px(14)
                                            Layout.preferredHeight: Shared.DesktopStyle.px(20)
                                            UiIcon {
                                                anchors.centerIn: parent
                                                text: teamBlock.modelData.expanded ? "\u{F0140}" : "\u{F0142}"
                                                size: Shared.DesktopStyle.px(12)
                                                color: teamBlock.modelData.active ? Colors.onText : Colors.muted
                                            }
                                            MouseArea {
                                                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                                onClicked: deskbarWindow.toggleExpand(teamBlock.modelData.key, teamBlock.modelData.expanded)
                                            }
                                        }

                                        ApplicationIcon {
                                            appClass: teamBlock.modelData.appClass
                                            appId: teamBlock.modelData.appId
                                            iconSize: Shared.DesktopStyle.px(16)
                                            opacity: teamBlock.modelData.minimizedOnly ? 0.55 : 1.0
                                        }

                                        UiLabel {
                                            Layout.fillWidth: true
                                            text: teamBlock.modelData.name
                                            font.pixelSize: Shared.DesktopStyle.px(12)
                                            font.weight: teamBlock.modelData.active ? Font.DemiBold : Font.Normal
                                            font.italic: teamBlock.modelData.minimizedOnly
                                            color: teamBlock.modelData.active ? Colors.onText : teamBlock.modelData.minimizedOnly ? deskbarWindow.bevelMuted : Colors.foreground
                                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                        }

                                        UiLabel {
                                            visible: teamBlock.modelData.count > 1
                                            text: String(teamBlock.modelData.count)
                                            font.pixelSize: Shared.DesktopStyle.px(10)
                                            color: teamBlock.modelData.active ? Colors.mutedOnState : deskbarWindow.bevelMuted
                                            wrapMode: Text.NoWrap; maximumLineCount: 1
                                        }
                                    }

                                    MouseArea {
                                        id: teamHit
                                        anchors { fill: parent; leftMargin: teamBlock.isExpando ? Shared.DesktopStyle.px(18) : 0 }
                                        hoverEnabled: true
                                        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                                        cursorShape: Qt.PointingHandCursor
                                        onPressed: PopupState.barPressed(teamHit)
                                        onClicked: mouse => {
                                            if (mouse.button === Qt.RightButton || (!teamBlock.isExpando && teamBlock.modelData.count > 1 && mouse.button === Qt.LeftButton)) {
                                                deskbarWindow.menuApp = teamBlock.modelData
                                                deskbarWindow.menuWindow = null
                                                deskbarWindow.menuAnchor = teamRow
                                                appActionMenu.open = true
                                            } else if (mouse.button === Qt.MiddleButton) {
                                                if (teamBlock.modelData.windows.length > 0) Minimized.minimize(teamBlock.modelData.windows[0])
                                            } else {
                                                if (teamBlock.modelData.windows.length > 0) Minimized.show(teamBlock.modelData.windows[0])
                                            }
                                        }
                                    }
                                }

                                Repeater {
                                    model: teamBlock.showChildren ? teamBlock.modelData.windows : []
                                    Rectangle {
                                        id: childRow
                                        required property var modelData
                                        readonly property bool isActive: !!Hypr.active && Hypr.active.address === modelData.address
                                        readonly property bool isMin: Minimized.isMinimized(modelData)
                                        Layout.fillWidth: true
                                        implicitHeight: Shared.DesktopStyle.px(22)
                                        radius: 0
                                        color: isActive ? Qt.alpha(Colors.accent, 0.16) : childHit.containsMouse ? Colors.stateHover : "transparent"
                                        clip: true

                                        RowLayout {
                                            anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(24); rightMargin: Shared.DesktopStyle.px(6) }
                                            spacing: Shared.DesktopStyle.px(4)
                                            UiIcon {
                                                visible: !!childRow.modelData.pinned
                                                text: "\u{F0403}"; size: Shared.DesktopStyle.px(11); color: Colors.accent
                                            }
                                            UiLabel {
                                                Layout.fillWidth: true
                                                text: Hypr.title(childRow.modelData) || childRow.modelData["class"] || "Window"
                                                font.pixelSize: Shared.DesktopStyle.px(11)
                                                font.italic: childRow.isMin
                                                color: childRow.isActive ? Colors.bright : childRow.isMin ? deskbarWindow.bevelMuted : Colors.foreground
                                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                            }
                                            UiLabel {
                                                text: childRow.isMin ? "−" : (childRow.modelData.workspace ? String(childRow.modelData.workspace.id) : "")
                                                font.pixelSize: Shared.DesktopStyle.px(10)
                                                color: deskbarWindow.bevelMuted
                                                wrapMode: Text.NoWrap; maximumLineCount: 1
                                            }
                                        }

                                        MouseArea {
                                            id: childHit
                                            anchors.fill: parent; hoverEnabled: true
                                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                                            cursorShape: Qt.PointingHandCursor
                                            onPressed: PopupState.barPressed(childHit)
                                            onClicked: mouse => {
                                                if (mouse.button === Qt.RightButton) {
                                                    deskbarWindow.menuApp = teamBlock.modelData
                                                    deskbarWindow.menuWindow = childRow.modelData
                                                    deskbarWindow.menuAnchor = childRow
                                                    appActionMenu.open = true
                                                } else if (mouse.button === Qt.MiddleButton) {
                                                    Minimized.close(childRow.modelData)
                                                } else {
                                                    Minimized.show(childRow.modelData)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                EtchedGroove { id: grooveBottom }

                RowLayout {
                    id: bottomStrip
                    Layout.fillWidth: true
                    Layout.fillHeight: false
                    Layout.preferredHeight: Shared.DesktopStyle.px(32)
                    Layout.maximumHeight: Shared.DesktopStyle.px(32)
                    implicitHeight: Shared.DesktopStyle.px(32)
                    spacing: Shared.DesktopStyle.px(4)

                    ShelfChip {
                        id: shelfChip
                        barWindow: deskbarWindow
                        backgroundWatch: deskbarWindow.vertical && !deskbarWindow.mini
                        fallbackAnchor: beosToolsBtn
                        visible: !Shared.StationMode.gaming && deskbarWindow.repShelf
                        Layout.fillHeight: false
                        Layout.preferredHeight: Shared.DesktopStyle.px(28)
                        implicitHeight: Shared.DesktopStyle.px(28)
                        Layout.alignment: Qt.AlignVCenter
                    }
                    UiLabel {
                        visible: shelfChip.visible
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                        text: shelfChip.itemCount > 0 ? ("Shelf (" + shelfChip.itemCount + ")") : "Shelf · Drop files"
                        font.pixelSize: Shared.DesktopStyle.px(11)
                        color: shelfChip.dragActive ? Colors.accent : deskbarWindow.bevelMuted
                        wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                    }
                    Item {
                        visible: !shelfChip.visible
                        Layout.fillWidth: true
                        Layout.fillHeight: false
                    }
                    UiButton {
                        id: beosToolsBtn
                        Layout.alignment: Qt.AlignVCenter
                        subtle: true; size: "small"; glyph: "\u{F1064}"
                        Accessible.name: "Desktop tools"
                        onClicked: beosToolsPopup.togglePinned()
                    }
                }
            }

            RowLayout {
                visible: !deskbarWindow.vertical || deskbarWindow.mini
                anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(4); rightMargin: Shared.DesktopStyle.px(4) }
                spacing: Shared.DesktopStyle.px(4)
                clip: true

                Rectangle {
                    id: miniMenuBtn
                    readonly property bool sunken: beosMenu.opened || miniMenuHit.pressed
                    Layout.preferredWidth: deskbarWindow.mini ? Shared.DesktopStyle.px(70) : Shared.DesktopStyle.px(88)
                    Layout.preferredHeight: Shared.DesktopStyle.px(26)
                    radius: 0
                    color: beosMenu.opened ? Colors.stateOn : miniMenuHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                    border.width: 1; border.color: beosMenu.opened ? Colors.accent : Colors.outline

                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: miniMenuBtn.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.65 }
                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: miniMenuBtn.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.65 }

                    RowLayout {
                        anchors.centerIn: parent; spacing: Shared.DesktopStyle.px(4)
                        UiIcon { text: "\u{F032A}"; size: Shared.DesktopStyle.px(15); color: beosMenu.opened ? Colors.onText : Colors.accent }
                        UiLabel { text: "OniNix"; font.pixelSize: Shared.DesktopStyle.px(12); font.weight: Font.DemiBold; color: beosMenu.opened ? Colors.onText : Colors.foreground; wrapMode: Text.NoWrap; maximumLineCount: 1 }
                    }
                    MouseArea {
                        id: miniMenuHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        onPressed: PopupState.barPressed(miniMenuHit)
                        onClicked: mouse => {
                            if (mouse.button === Qt.RightButton) deskbarWindow.openPanel("panels")
                            else beosMenu.toggle()
                        }
                    }
                }

                Rectangle {
                    id: hLaunchpadBtn
                    readonly property bool sunken: hLaunchpadHit.pressed
                    Layout.preferredWidth: Shared.DesktopStyle.px(26)
                    Layout.preferredHeight: Shared.DesktopStyle.px(26)
                    radius: 0
                    color: hLaunchpadHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                    border.width: 1; border.color: hLaunchpadHit.containsMouse ? Colors.accent : Colors.outline
                    Accessible.role: Accessible.Button
                    Accessible.name: "Applications grid"
                    Accessible.onPressAction: { beosMenu.close(); deskbarWindow.openPanel("launchpad") }

                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: hLaunchpadBtn.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.65 }
                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: hLaunchpadBtn.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.65 }

                    UiIcon {
                        anchors.centerIn: parent
                        text: "\u{F003B}"
                        size: Shared.DesktopStyle.px(15)
                        color: hLaunchpadHit.containsMouse ? Colors.accent : Colors.foreground
                    }
                    BarToolTip {
                        target: hLaunchpadBtn
                        shown: hLaunchpadHit.containsMouse
                        text: "Applications grid"
                    }
                    MouseArea {
                        id: hLaunchpadHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(hLaunchpadHit)
                        onClicked: { beosMenu.close(); deskbarWindow.openPanel("launchpad") }
                    }
                }

                Rectangle {
                    id: miniWinBtn
                    visible: deskbarWindow.mini
                    readonly property bool sunken: miniWinPopup.opened || miniWinHit.pressed
                    readonly property int totalWindows: {
                        let n = 0
                        for (let i = 0; i < deskbarWindow.runningApps.length; i++) n += deskbarWindow.runningApps[i].count
                        return n
                    }
                    Layout.preferredWidth: miniWinRow.implicitWidth + Shared.DesktopStyle.px(10)
                    Layout.preferredHeight: Shared.DesktopStyle.px(26)
                    radius: 0
                    color: miniWinPopup.opened ? Colors.stateOn : miniWinHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                    border.width: 1; border.color: miniWinPopup.opened ? Colors.accent : Colors.outline

                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: miniWinBtn.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.55 }
                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: miniWinBtn.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.55 }

                    RowLayout {
                        id: miniWinRow
                        anchors.centerIn: parent
                        spacing: Shared.DesktopStyle.px(3)
                        UiIcon { text: "\u{F056E}"; size: Shared.DesktopStyle.px(13); color: miniWinPopup.opened ? Colors.onText : Colors.accent }
                        UiLabel {
                            text: String(miniWinBtn.totalWindows)
                            font.pixelSize: Shared.DesktopStyle.px(11)
                            font.weight: Font.DemiBold
                            font.features: { "tnum": 1 }
                            color: miniWinPopup.opened ? Colors.onText : Colors.foreground
                            wrapMode: Text.NoWrap; maximumLineCount: 1
                        }
                    }
                    BarToolTip { target: miniWinBtn; shown: miniWinHit.containsMouse && !miniWinPopup.opened; text: "Running windows (" + miniWinBtn.totalWindows + ")" }
                    MouseArea {
                        id: miniWinHit
                        anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(miniWinHit)
                        onClicked: miniWinPopup.togglePinned()
                    }
                }

                Flickable {
                    id: horizFlick
                    visible: !deskbarWindow.mini && !deskbarWindow.vertical
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: horizApps.implicitWidth
                    contentHeight: height
                    interactive: contentWidth > width
                    boundsBehavior: Flickable.StopAtBounds
                    flickableDirection: Flickable.HorizontalFlick

                    WheelHandler {
                        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                        onWheel: event => {
                            const maxX = Math.max(0, horizFlick.contentWidth - horizFlick.width)
                            if (maxX <= 0) return
                            const delta = event.angleDelta.y !== 0 ? event.angleDelta.y : event.angleDelta.x
                            horizFlick.contentX = Math.max(0, Math.min(maxX, horizFlick.contentX - delta))
                            event.accepted = true
                        }
                    }

                    RowLayout {
                        id: horizApps
                        height: parent.height
                        spacing: Shared.DesktopStyle.px(3)
                        Repeater {
                            model: deskbarWindow.runningApps
                            Rectangle {
                                id: hApp
                                required property var modelData
                                readonly property bool sunken: modelData.active || hAppHit.pressed
                                Layout.preferredWidth: Math.min(Shared.DesktopStyle.px(160), hAppRow.implicitWidth + Shared.DesktopStyle.px(14))
                                Layout.preferredHeight: Shared.DesktopStyle.px(26)
                                radius: 0
                                color: modelData.active ? Colors.stateOn : hAppHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                                border.width: 1; border.color: modelData.active ? Colors.accent : Colors.outline

                                Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: hApp.sunken ? deskbarWindow.bevelDark : deskbarWindow.bevelLight; opacity: 0.55 }
                                Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: hApp.sunken ? deskbarWindow.bevelLight : deskbarWindow.bevelDark; opacity: 0.55 }

                                Item {
                                    anchors { fill: parent; margins: 1 }
                                    clip: true
                                    RowLayout {
                                        id: hAppRow
                                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(5); rightMargin: Shared.DesktopStyle.px(5) }
                                        spacing: Shared.DesktopStyle.px(5)
                                        ApplicationIcon { appClass: hApp.modelData.appClass; appId: hApp.modelData.appId; iconSize: Shared.DesktopStyle.px(15); opacity: hApp.modelData.minimizedOnly ? 0.55 : 1.0 }
                                        UiLabel {
                                            Layout.fillWidth: true
                                            text: hApp.modelData.name
                                            font.pixelSize: Shared.DesktopStyle.px(12)
                                            font.weight: hApp.modelData.active ? Font.DemiBold : Font.Normal
                                            color: hApp.modelData.active ? Colors.onText : Colors.foreground
                                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                        }
                                        UiLabel {
                                            visible: hApp.modelData.count > 1
                                            text: String(hApp.modelData.count)
                                            font.pixelSize: Shared.DesktopStyle.px(10)
                                            color: hApp.modelData.active ? Colors.mutedOnState : Colors.muted
                                            wrapMode: Text.NoWrap; maximumLineCount: 1
                                        }
                                    }
                                }
                                MouseArea {
                                    id: hAppHit; anchors.fill: parent; hoverEnabled: true
                                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                                    cursorShape: Qt.PointingHandCursor
                                    onPressed: PopupState.barPressed(hAppHit)
                                    onClicked: mouse => {
                                        if (mouse.button === Qt.RightButton || (hApp.modelData.count > 1 && mouse.button === Qt.LeftButton)) {
                                            deskbarWindow.menuApp = hApp.modelData
                                            deskbarWindow.menuWindow = null
                                            deskbarWindow.menuAnchor = hApp
                                            appActionMenu.open = true
                                        } else if (mouse.button === Qt.MiddleButton) {
                                            if (hApp.modelData.windows.length > 0) Minimized.minimize(hApp.modelData.windows[0])
                                        } else if (hApp.modelData.windows.length > 0) {
                                            Minimized.show(hApp.modelData.windows[0])
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                Item { visible: deskbarWindow.mini; Layout.fillWidth: true }

                Rectangle {
                    visible: !deskbarWindow.mini && !deskbarWindow.vertical
                    implicitWidth: hWellRow.implicitWidth + Shared.DesktopStyle.px(8)
                    implicitHeight: Shared.DesktopStyle.px(26)
                    radius: 0
                    color: deskbarWindow.wellFill
                    border.width: 1; border.color: deskbarWindow.beveled ? deskbarWindow.bevelDark : Colors.outline

                    RowLayout {
                        id: hWellRow
                        anchors.centerIn: parent
                        spacing: Shared.DesktopStyle.px(2)

                        Repeater {
                            model: ["controls", "network", "volume", "microphone", "notifications", "capture", "recording", "awake", "battery"]
                            BarApplet {
                                required property string modelData
                                token: modelData
                                bar: deskbarWindow
                                visible: shown
                            }
                        }

                        Repeater {
                            model: SystemTray.items.values
                            Rectangle {
                                id: hSni
                                required property var modelData
                                readonly property string trayGlyph: {
                                    const k = ((modelData.id || "") + " " + (modelData.title || "") + " "
                                        + (modelData.tooltipTitle || "")).toLowerCase()
                                    const ic = ("" + (modelData.icon || "")).toLowerCase()
                                    if (k.includes("blueman")) {
                                        if (ic.includes("disabled")) return "\u{F00B2}"
                                        if (ic.includes("active")) return "\u{F00B1}"
                                        return "\u{F00AF}"
                                    }
                                    if (k.includes("nextcloud")) {
                                        if (ic.includes("state-sync")) return "\u{F12D6}"
                                        if (ic.includes("state-ok")) return "\u{F12CC}"
                                        if (ic.includes("state-offline")) return "\u{F0164}"
                                        if (ic.includes("state-pause")) return "\u{F0163}"
                                        if (ic.includes("state-error") || ic.includes("state-warning")) return "\u{F09E0}"
                                        return "\u{F015F}"
                                    }
                                    if (k.includes("kde connect")) return "\u{F011C}"
                                    const app = Hypr.icon(k)
                                    return app === Hypr.genericGlyph ? "" : app
                                }
                                readonly property color iconColor: hSniHit.containsMouse ? Colors.bright : Colors.foreground
                                implicitWidth: Shared.DesktopStyle.px(24); implicitHeight: Shared.DesktopStyle.px(24)
                                radius: 0
                                color: hSniHit.containsMouse ? Colors.stateHover : "transparent"

                                ApplicationIcon {
                                    id: hSniSymbol
                                    visible: hasSymbol
                                    anchors.centerIn: parent
                                    appClass: hSni.modelData.id || ""
                                    glyph: hSni.trayGlyph
                                    glyphColor: hSni.iconColor
                                    iconSize: Math.round(Shared.DesktopStyle.px(15) / foundScale)
                                }
                                TintedIcon {
                                    visible: !hSniSymbol.hasSymbol
                                    anchors.centerIn: parent
                                    width: Shared.DesktopStyle.px(15); height: Shared.DesktopStyle.px(15)
                                    source: {
                                        const ic = "" + (hSni.modelData.icon || "")
                                        if (ic === "") return ""
                                        if (ic.indexOf("/") < 0 && ic.indexOf(":") < 0)
                                            return Quickshell.iconPath(ic, "application-x-executable")
                                        return ic
                                    }
                                    sourceSize: Qt.size(Shared.DesktopStyle.px(32), Shared.DesktopStyle.px(32))
                                    tinted: true
                                    low: hSni.iconColor
                                    high: hSni.iconColor
                                }
                                BarToolTip {
                                    target: hSni
                                    shown: hSniHit.containsMouse && !sniMenu.open
                                    text: hSni.modelData.tooltipTitle || hSni.modelData.title || ""
                                }
                                MouseArea {
                                    id: hSniHit; anchors.fill: parent; hoverEnabled: true
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: mouse => {
                                        if (mouse.button === Qt.MiddleButton) hSni.modelData.secondaryActivate()
                                        else if (mouse.button === Qt.RightButton && hSni.modelData.hasMenu) sniMenu.show(hSni.modelData, hSni)
                                        else hSni.modelData.activate()
                                    }
                                }
                            }
                        }

                        Rectangle {
                            id: hCareBtn
                            visible: Beos.hasReplicant(ShellLayout.beosReplicants, "care")
                            readonly property bool docAlert: DoctorData.level === "fail" || DoctorData.level === "warn"
                            readonly property bool bad: DoctorData.level === "fail"
                            readonly property bool warn: DoctorData.level === "warn" || Shared.UpdatesData.level === "due"
                            implicitWidth: Shared.DesktopStyle.px(22); implicitHeight: Shared.DesktopStyle.px(22)
                            radius: 0; color: hCareHit.containsMouse ? Colors.stateHover : "transparent"
                            UiIcon {
                                anchors.centerIn: parent
                                text: (!hCareBtn.docAlert && Shared.UpdatesData.count > 0) ? "\u{F06B0}" : deskbarWindow.doctorGlyph
                                size: Shared.DesktopStyle.px(13)
                                color: hCareBtn.bad ? Colors.red : hCareBtn.warn ? Colors.yellow : Colors.green
                            }
                            BarToolTip {
                                target: hCareBtn
                                shown: hCareHit.containsMouse
                                text: DoctorData.issues.length > 0 && Shared.UpdatesData.count > 0
                                    ? ("Doctor (" + DoctorData.issues.length + ") · " + Shared.UpdatesData.count + " updates")
                                    : DoctorData.issues.length > 0
                                        ? ("Doctor: " + DoctorData.issues.length + (DoctorData.issues.length === 1 ? " issue" : " issues"))
                                        : Shared.UpdatesData.count > 0
                                            ? (Shared.UpdatesData.count + " updates waiting")
                                            : "Doctor & Updates"
                            }
                            MouseArea { id: hCareHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: PopupState.barPressed(hCareHit); onClicked: carePopup.togglePinned() }
                        }
                        Rectangle {
                            id: hWeatherBtn
                            visible: Beos.hasReplicant(ShellLayout.beosReplicants, "weather")
                            implicitWidth: Shared.DesktopStyle.px(22); implicitHeight: Shared.DesktopStyle.px(22)
                            radius: 0; color: hWeatherHit.containsMouse ? Colors.stateHover : "transparent"
                            UiIcon { anchors.centerIn: parent; text: Weather.glyph(Weather.code, Weather.isDay); size: Shared.DesktopStyle.px(13); color: Colors.accent }
                            BarToolTip { target: hWeatherBtn; shown: hWeatherHit.containsMouse; text: Weather.now ? ("Weather · " + Weather.now) : "Weather" }
                            MouseArea { id: hWeatherHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: PopupState.barPressed(hWeatherHit); onClicked: deskbarWindow.openReplicant("weather") }
                        }
                        Rectangle {
                            id: hToolsBtn
                            implicitWidth: Shared.DesktopStyle.px(22); implicitHeight: Shared.DesktopStyle.px(22)
                            radius: 0; color: hToolsHit.containsMouse ? Colors.stateHover : "transparent"
                            UiIcon { anchors.centerIn: parent; text: "\u{F1064}"; size: Shared.DesktopStyle.px(13); color: Colors.foreground }
                            BarToolTip { target: hToolsBtn; shown: hToolsHit.containsMouse; text: "Desktop tools" }
                            MouseArea { id: hToolsHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: PopupState.barPressed(hToolsHit); onClicked: beosToolsPopup.togglePinned() }
                        }
                    }
                }

                ShelfChip {
                    id: hShelfChip
                    barWindow: deskbarWindow
                    backgroundWatch: !deskbarWindow.vertical || deskbarWindow.mini
                    fallbackAnchor: miniClockWell
                    visible: !Shared.StationMode.gaming && (deskbarWindow.mini || (!deskbarWindow.vertical && Beos.hasReplicant(ShellLayout.beosReplicants, "shelf")))
                    Layout.fillHeight: false
                    Layout.preferredHeight: Shared.DesktopStyle.px(26)
                    Layout.alignment: Qt.AlignVCenter
                }

                Rectangle {
                    id: miniClockWell
                    implicitWidth: Shared.DesktopStyle.px(56); implicitHeight: Shared.DesktopStyle.px(26)
                    radius: 0
                    color: wellClockPopup.opened ? Colors.stateOn : miniClockHit.containsMouse ? Colors.stateHover : deskbarWindow.wellFill
                    border.width: 1; border.color: deskbarWindow.beveled ? deskbarWindow.bevelDark : Colors.outline

                    Rectangle { visible: deskbarWindow.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: deskbarWindow.bevelLight; opacity: 0.45 }

                    UiLabel {
                        anchors.centerIn: parent
                        text: Qt.formatDateTime(clock.date, "HH:mm")
                        font.pixelSize: Shared.DesktopStyle.px(12); font.weight: Font.DemiBold; font.features: { "tnum": 1 }
                        color: wellClockPopup.opened ? Colors.onText : Colors.foreground
                        wrapMode: Text.NoWrap; maximumLineCount: 1
                    }
                    MouseArea {
                        id: miniClockHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onPressed: PopupState.barPressed(miniClockHit)
                        onClicked: wellClockPopup.togglePinned()
                    }
                }
            }
        }
    }
}
