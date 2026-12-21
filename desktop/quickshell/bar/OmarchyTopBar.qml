pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import Quickshell.Services.Mpris
import "../shared" as Shared
import "CalendarLogic.js" as Logic
import "DockLogic.js" as Dock
import "MusicVizLogic.js" as Viz

PanelWindow {
    id: topBar
    required property var modelData
    property var cal: null
    readonly property string edge: "top"
    readonly property string role: Shared.Screens.main && modelData.name === Shared.Screens.main.name ? "primary" : "secondary"
    readonly property bool editing: false
    signal openPanel(string page)
    signal openCalendar()

    readonly property var barGeometry: Dock.topBarGeometry(ShellLayout.dockBarHeight, ShellLayout.dockBarStyle,
        n => Shared.DesktopStyle.px(n))
    readonly property int barHeight: barGeometry.height
    readonly property bool floating: ShellLayout.dockBarStyle === "floating"
    readonly property int topGap: barGeometry.gap
    readonly property int sideInsetBase: floating ? Shared.DesktopStyle.px(10) : 0
    readonly property int popupClearance: barGeometry.clearance
    readonly property string telemetry: Dock.telemetryMode(width, ShellLayout.dockTelemetry)
    readonly property bool compactTelemetry: telemetry === "compact"

    PanelContext { id: panelContext; screenName: topBar.screen ? topBar.screen.name : ""; adaptiveEnabled: ShellLayout.dockAdaptiveBar }
    readonly property real expandProgress: panelContext.progress
    readonly property real currentSideInset: sideInsetBase * (1 - expandProgress)
    readonly property real currentTopGap: topGap * (1 - expandProgress)
    readonly property real currentRadius: floating && !Shared.DesktopStyle.panelBackgroundsSquare ? Math.min(Shared.DesktopStyle.px(14), barHeight / 2) * (1 - expandProgress) : 0
    readonly property real currentAlpha: ShellLayout.dockBarOpacity + (1 - ShellLayout.dockBarOpacity) * expandProgress

    property color desktopBase: ShellLayout.dockBarSurface
    Behavior on desktopBase { ColorAnimation { duration: panelContext.duration } }
    readonly property color barSurface: ShellLayout.blend(desktopBase, panelContext.appBackground, expandProgress)
    readonly property color barBorder: ShellLayout.blend(Colors.selection, Colors.foreground, 0.14)

    readonly property var player: PanelBriefing.player
    readonly property bool showMedia: Viz.trackChipShown(player !== null,
        player !== null && player.playbackState === MprisPlaybackState.Playing, centerMediaPopup.opened)
    onShowMediaChanged: if (!showMedia) centerMediaPopup.dismiss()
    onPlayerChanged: if (!player) centerMediaPopup.dismiss()
    property double now: Date.now()
    Timer {
        interval: 30000
        running: Shared.PowerState.screenOn
        repeat: true
        property bool wasRunning: false
        Component.onCompleted: wasRunning = running
        onRunningChanged: {
            if (running && !wasRunning) topBar.now = Date.now()
            wasRunning = running
        }
        onTriggered: topBar.now = Date.now()
    }
    readonly property var meeting: {
        if (!cal || !cal.ready || cal.stale) return null
        const today = Logic.onDay(cal.events, new Date(now)).filter(event => !event.a)
        return Logic.upcoming(today, now, 1)[0] || null
    }
    readonly property int meetingIn: meeting ? Math.ceil((Date.parse(meeting.s) - now) / 60000) : 0

    screen: modelData
    visible: true
    anchors { top: true; left: true; right: true }
    implicitHeight: popupClearance
    exclusiveZone: popupClearance
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "oninix-omarchy-bar"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    color: "transparent"
    mask: Region { item: barFrame }

    Item {
        id: barLayer
        anchors.fill: parent
        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software
    }

    Item {
        id: barFrame
        parent: barLayer
        x: topBar.currentSideInset
        y: topBar.currentTopGap
        width: Math.max(0, topBar.width - 2 * topBar.currentSideInset)
        height: topBar.popupClearance - y

        Rectangle {
            id: backdrop
            anchors.fill: parent
            radius: topBar.currentRadius
            color: Qt.rgba(topBar.barSurface.r, topBar.barSurface.g, topBar.barSurface.b, topBar.currentAlpha)
            border.width: topBar.floating && topBar.expandProgress < 0.95 ? 1 : 0
            border.color: Qt.rgba(topBar.barBorder.r, topBar.barBorder.g, topBar.barBorder.b, 0.65 * (1 - topBar.expandProgress))

            Rectangle {
                visible: !topBar.floating || topBar.expandProgress >= 0.95
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: 1
                color: Colors.selection
                opacity: 0.45
            }

            MouseArea {
                id: emptyBar
                anchors.fill: parent
                acceptedButtons: Qt.AllButtons
                onPressed: PopupState.barPressed(emptyBar)
                onClicked: m => { if (m.button === Qt.RightButton) topBar.openPanel("panels") }
            }
        }

        RowLayout {
            id: leftZone
            anchors { left: parent.left; leftMargin: Shared.DesktopStyle.px(8); top: parent.top; bottom: parent.bottom }
            readonly property real maxLeftWidth: Math.max(Shared.DesktopStyle.px(180), centerZone.x - Shared.DesktopStyle.px(20))
            width: Math.min(implicitWidth, maxLeftWidth)
            spacing: Shared.DesktopStyle.px(6)
            clip: true

            Flickable {
                id: wsHost
                Layout.fillHeight: true
                implicitWidth: Math.min(contentWidth, Math.max(Shared.DesktopStyle.px(120), leftZone.maxLeftWidth * 0.6))
                clip: true
                interactive: false
                boundsBehavior: Flickable.StopAtBounds
                contentWidth: wsRow.implicitWidth + Shared.DesktopStyle.px(8)
                contentHeight: height
                onContentXChanged: {
                    const bounded = Math.max(0, Math.min(contentX, Math.max(0, contentWidth - width)))
                    if (contentX !== bounded) contentX = bounded
                }

                WheelHandler {
                    onWheel: event => {
                        if (wsHost.contentWidth > wsHost.width) {
                            wsHost.contentX = Math.max(0, Math.min(wsHost.contentX - event.angleDelta.y * 0.4, wsHost.contentWidth - wsHost.width))
                        } else if (event.angleDelta.y > 0) {
                            Hyprland.dispatch("hl.dsp.focus({ workspace = \"r-1\" })")
                        } else if (event.angleDelta.y < 0) {
                            Hyprland.dispatch("hl.dsp.focus({ workspace = \"r+1\" })")
                        }
                    }
                }

                RowLayout {
                    id: wsRow
                    y: 0
                    height: wsHost.height
                    spacing: Shared.DesktopStyle.px(2)

                    Repeater {
                        model: Hyprland.workspaces.values.filter(w => w.id > 0 && (!w.monitor || w.monitor.name === topBar.modelData.name))
                        Item {
                            id: ws
                            required property var modelData
                            readonly property bool focused: !!Hyprland.focusedWorkspace && Hyprland.focusedWorkspace.id === modelData.id
                            readonly property string tiledLayout: modelData.lastIpcObject?.tiledLayout || ""
                            readonly property string layoutMark: ({dwindle: "D", master: "M", scrolling: "S", monocle: "1"})[tiledLayout] || ""
                            implicitWidth: Math.max(Shared.DesktopStyle.px(30), wsInner.implicitWidth + Shared.DesktopStyle.px(14))
                            Layout.fillHeight: true

                            Accessible.role: Accessible.Button
                            Accessible.name: "Workspace " + modelData.id
                                + (focused && tiledLayout ? ", " + tiledLayout + " layout" : "")
                            Accessible.onPressAction: Hyprland.dispatch("hl.dsp.focus({ workspace = \"" + ws.modelData.id + "\" })")

                            Rectangle {
                                anchors { fill: parent; topMargin: Shared.DesktopStyle.px(4); bottomMargin: Shared.DesktopStyle.px(4) }
                                radius: Math.min(Shared.DesktopStyle.radiusPanelControl, height / 2)
                                color: Qt.rgba(Colors.accent.r, Colors.accent.g, Colors.accent.b, ws.focused ? 0.22 : wsMouse.containsMouse ? 0.10 : 0)
                                border.width: 1
                                border.color: Qt.rgba(Colors.accent.r, Colors.accent.g, Colors.accent.b, ws.focused ? 0.60 : wsMouse.containsMouse ? 0.25 : 0)
                                Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast; easing.type: Easing.OutCubic } }
                                Behavior on border.color { ColorAnimation { duration: Shared.DesktopStyle.fast; easing.type: Easing.OutCubic } }
                            }

                            RowLayout {
                                id: wsInner
                                anchors.centerIn: parent
                                spacing: Shared.DesktopStyle.px(5)
                                UiLabel {
                                    text: ws.modelData.id + ":"
                                    font.pixelSize: Shared.DesktopStyle.px(12)
                                    font.weight: ws.focused ? Font.DemiBold : Font.Normal
                                    color: ws.focused ? Colors.accent : Colors.muted
                                }
                                UiLabel { visible: ws.focused && ws.layoutMark !== ""; text: ws.layoutMark; font.pixelSize: Shared.DesktopStyle.px(10); color: Colors.dim }
                                Repeater {
                                    model: Hypr.classesOn(ws.modelData.id).length ? Hypr.classesOn(ws.modelData.id) : [""]
                                    ApplicationIcon {
                                        required property string modelData
                                        appClass: modelData
                                        iconSize: Math.round(Math.max(Shared.DesktopStyle.iconSmall, Colors.fontSize + Shared.DesktopStyle.gapHair) / foundScale)
                                        glyphColor: ws.focused ? Colors.foreground : Colors.muted
                                        opacity: ws.focused ? 1 : 0.78
                                    }
                                }
                            }

                            MouseArea {
                                id: wsMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onPressed: PopupState.barPressed(wsMouse)
                                onClicked: Hyprland.dispatch("hl.dsp.focus({ workspace = \"" + ws.modelData.id + "\" })")
                            }
                        }
                    }
                }
            }

            Rectangle { implicitWidth: 1; implicitHeight: Shared.DesktopStyle.px(14); color: Colors.selection; opacity: 0.7 }

            Seg {
                visible: !!AppIcons.apps["folio"]
                glyph: "\u{F024B}"
                toolTip: "Files"
                onClicked: PinnedApps.launch("folio")
            }

            StatusChip {
                id: toolsChip
                glyph: "\u{F1064}"
                Accessible.name: "Tools"
                onClicked: toolsPopup.togglePinned()
                BarToolTip { target: toolsChip; shown: toolsChip.hovered && !toolsPopup.opened; text: "Tools" }
                BarPopup {
                    id: toolsPopup
                    anchorItem: toolsChip
                    barWindow: topBar
                    cardWidth: Shared.DesktopStyle.cardWide
                    catchBarClicks: true
                    ToolsPanel {
                        Layout.fillWidth: true
                        opened: toolsPopup.opened
                        heightLimit: Math.max(0, (toolsPopup.screen ? toolsPopup.screen.height : Shared.DesktopStyle.px(720)) - topBar.popupClearance - Shared.DesktopStyle.px(50))
                        onActionRequested: command => {
                            toolsPopup.dismiss()
                            if (command) Qt.callLater(() => Quickshell.execDetached(command))
                        }
                    }
                }
            }

            Seg {
                glyph: WindowMode.floating ? "\u{F0137}" : "\u{F0574}"
                Accessible.name: WindowMode.floating ? "Desktop mode: Floating" : "Desktop mode: Tiling"
                tint: WindowMode.floating ? Colors.accent : Colors.foreground
                toolTip: WindowMode.floating ? "Desktop mode: Floating · click to tile" : "Desktop mode: Tiling · click to float"
                onClicked: WindowMode.toggleWorkspace()
            }

            readonly property var activeWin: Hypr.active
            readonly property bool hasWin: !!activeWin && activeWin.address !== undefined
            readonly property bool winTabbed: hasWin && activeWin.grouped && activeWin.grouped.length > 1
            readonly property bool winFloating: hasWin && activeWin.floating

            Seg {
                visible: leftZone.hasWin && label !== ""
                maximumLabelWidth: topBar.compactTelemetry ? Shared.DesktopStyle.px(140) : Shared.DesktopStyle.px(240)
                label: leftZone.hasWin ? (leftZone.activeWin.title || leftZone.activeWin.class || "") : ""
                toolTip: leftZone.hasWin ? leftZone.activeWin.class + " · " + leftZone.activeWin.title : ""
                tint: Colors.muted
            }
            Seg {
                visible: !WindowMode.floating && !topBar.compactTelemetry && leftZone.hasWin
                toolTip: leftZone.winTabbed ? "Ungroup active window" : "Group active window"
                glyph: "\u{F04E9}"
                tint: leftZone.winTabbed ? Colors.accent : Colors.dim
                onClicked: Hyprland.dispatch("hl.dsp.group.toggle()")
            }
            Seg {
                visible: !WindowMode.floating && !topBar.compactTelemetry && leftZone.hasWin
                toolTip: "Toggle tile split direction"
                glyph: "\u{F056D}"
                tint: leftZone.hasWin && !leftZone.winTabbed && !leftZone.winFloating ? Colors.accent : Colors.dim
                onClicked: Hyprland.dispatch("hl.dsp.layout(\"togglesplit\")")
            }
            Seg {
                visible: !topBar.compactTelemetry && leftZone.hasWin
                toolTip: leftZone.winFloating ? "Tile active window" : "Float active window"
                glyph: "\u{F05B2}"
                tint: leftZone.winFloating ? Colors.accent : Colors.dim
                onClicked: WindowMode.toggleWindow()
            }
        }

        RowLayout {
            id: centerZone
            anchors.centerIn: parent
            height: parent.height
            spacing: Shared.DesktopStyle.px(6)

            Seg {
                id: centerClock
                label: Qt.formatDateTime(centerSystemClock.date, ShellPrefs.clockFormat)
                onClicked: centerCalPopup.togglePinned()
                onRightClicked: ShellPrefs.nextClock()
                SystemClock { id: centerSystemClock; precision: ShellPrefs.clockFormat.includes("ss") ? SystemClock.Seconds : SystemClock.Minutes }
                BarPopup {
                    id: centerCalPopup
                    anchorItem: centerClock
                    barWindow: topBar
                    triggerHovered: centerClock.hovered
                    cardWidth: Shared.DesktopStyle.cardDefault
                    onOpenedChanged: if (opened) centerCalBody.reset()
                    CalendarCard {
                        id: centerCalBody
                        Layout.fillWidth: true
                        cal: topBar.cal
                        onAccountsRequested: { PopupState.close(); topBar.openPanel("calendars") }
                    }
                }
            }

            Rectangle {
                visible: topBar.showMedia || topBar.meeting !== null
                implicitWidth: 1
                implicitHeight: Shared.DesktopStyle.px(12)
                color: Colors.selection
            }

            Seg {
                id: centerTrack
                visible: topBar.showMedia
                maximumLabelWidth: Shared.DesktopStyle.px(topBar.compactTelemetry ? 130 : 210)
                readonly property bool paused: topBar.player && topBar.player.playbackState === MprisPlaybackState.Paused
                glyph: paused ? "\u{F03E4}" : "\u{F075A}"
                tint: paused ? Colors.muted : Colors.accent
                label: topBar.player ? [topBar.player.trackArtist, topBar.player.trackTitle].filter(s => s).join(" - ") : ""
                onClicked: centerMediaPopup.togglePinned()
                onMiddleClicked: if (topBar.player && topBar.player.canTogglePlaying) topBar.player.togglePlaying()
                BarPopup {
                    id: centerMediaPopup
                    anchorItem: centerTrack
                    barWindow: topBar
                    triggerHovered: centerTrack.hovered
                    tone: Colors.accent
                    MediaCard { Layout.fillWidth: true; player: topBar.player; active: centerMediaPopup.opened }
                }
            }

            SpectrumBars {
                visible: topBar.showMedia
                tone: Colors.accent
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: centerMediaPopup.togglePinned() }
            }

            Seg {
                visible: topBar.showMedia && MusicViz.available
                glyph: "\u{F147D}"
                toolTip: "Music visualizer"
                onClicked: MusicViz.toggle()
            }

            Seg {
                id: centerMeeting
                readonly property string when: topBar.meetingIn <= 0 ? "Now"
                    : topBar.meetingIn <= 60 ? "in " + topBar.meetingIn + " min"
                    : topBar.meeting ? Qt.formatTime(new Date(Date.parse(topBar.meeting.s)), "HH:mm") : ""
                visible: topBar.meeting !== null
                maximumLabelWidth: Shared.DesktopStyle.px(topBar.compactTelemetry ? 110 : 180)
                glyph: "\u{F00F0}"
                label: !topBar.meeting ? "" : topBar.meeting.t ? when + " · " + topBar.meeting.t.replace(/\s+/g, " ") : when
                tint: topBar.meetingIn <= 0 && topBar.meetingIn > -5 ? Colors.red
                    : topBar.meetingIn > 0 && topBar.meetingIn <= 10 ? Colors.accent
                    : topBar.meetingIn <= 0 ? Colors.dim : Colors.foreground
                onClicked: centerMeetingPopup.togglePinned()
                BarPopup {
                    id: centerMeetingPopup
                    anchorItem: centerMeeting
                    barWindow: topBar
                    triggerHovered: centerMeeting.hovered
                    cardWidth: Shared.DesktopStyle.cardDefault
                    tone: Colors.cyan
                    AgendaCard {
                        Layout.fillWidth: true
                        cal: topBar.cal
                        onCalendarRequested: { centerMeetingPopup.dismiss(); topBar.openCalendar() }
                    }
                }
            }
        }

        RowLayout {
            id: rightZone
            anchors { right: parent.right; rightMargin: Shared.DesktopStyle.px(4); top: parent.top; bottom: parent.bottom }
            readonly property real maxRightWidth: Math.max(Shared.DesktopStyle.px(220), barFrame.width - (centerZone.x + centerZone.width) - Shared.DesktopStyle.px(20))
            width: Math.min(rightScrollRow.implicitWidth + rightPinned.implicitWidth + Shared.DesktopStyle.px(8), maxRightWidth)
            spacing: Shared.DesktopStyle.px(4)

            Flickable {
                id: rightScroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                interactive: false
                boundsBehavior: Flickable.StopAtBounds
                contentWidth: rightScrollRow.implicitWidth
                contentHeight: height
                property real fromEnd: 0
                property bool holding: false
                function hold() {
                    holding = true
                    contentX = Math.max(0, Math.max(0, contentWidth - width) - fromEnd)
                    holding = false
                }
                onContentWidthChanged: hold()
                onWidthChanged: hold()
                onContentXChanged: {
                    const last = Math.max(0, contentWidth - width)
                    const bounded = Math.max(0, Math.min(contentX, last))
                    if (contentX !== bounded) contentX = bounded
                    else if (!holding) fromEnd = last - contentX
                }
                WheelHandler { enabled: rightScroll.contentWidth > rightScroll.width; property: "contentX"; orientation: Qt.Horizontal; rotationScale: -28 }
                WheelHandler { enabled: rightScroll.contentWidth > rightScroll.width; property: "contentX"; orientation: Qt.Vertical; rotationScale: -28 }

                RowLayout {
                    id: rightScrollRow
                    height: rightScroll.height
                    spacing: Shared.DesktopStyle.px(4)

            Loader {
                active: topBar.telemetry !== "quiet"
                visible: active
                Layout.fillHeight: true
                sourceComponent: BarSystem { barWindow: topBar }
            }

            Loader {
                active: topBar.telemetry === "quiet"
                visible: active
                Layout.fillHeight: true
                sourceComponent: RowLayout {
                    spacing: Shared.DesktopStyle.px(6)
                    BarCluster {
                        id: careCluster
                        quiet: true
                        BarSystem { barWindow: topBar; quiet: true; expanded: careCluster.expanded }
                    }
                    IdleBriefing { barWindow: topBar; quiet: true; availableWidth: topBar.width * 0.3 }
                    BarMetrics { barWindow: topBar; cal: topBar.cal; quiet: true; includeCare: false; includeAi: false; includeWeather: true; includeSessionEnd: false; availableWidth: topBar.width * 0.4 }
                }
            }

            Loader {
                active: topBar.telemetry === "full"
                visible: active
                Layout.fillHeight: true
                sourceComponent: RowLayout {
                    spacing: Shared.DesktopStyle.px(6)
                    IdleBriefing { barWindow: topBar; availableWidth: topBar.width * 0.3 }
                    BarMetrics { barWindow: topBar; cal: topBar.cal; includeCare: false; includeAi: false; includeWeather: true; includeSessionEnd: false; availableWidth: topBar.width * 0.4 }
                }
            }

            Loader {
                active: topBar.compactTelemetry
                visible: active
                Layout.fillHeight: true
                sourceComponent: RowLayout {
                    spacing: Shared.DesktopStyle.px(4)
                    Component.onCompleted: Sys.users++
                    Component.onDestruction: Sys.users--

                    StatusChip {
                        id: compactSysChip
                        readonly property string alertLevel: DoctorData.level === "fail" ? "bad" : DoctorData.level === "warn" ? "warn" : ""
                        glyph: "\u{F0EE0}"
                        value: (Sys.cpu < 0 ? "--" : Sys.cpu + "%") + " · " + (Sys.mem < 0 ? "--" : Sys.mem + "%")
                        badge: alertLevel === "bad" ? Colors.red : alertLevel === "warn" ? Colors.yellow : "transparent"
                        Accessible.name: "System telemetry"
                        onClicked: telemetryPopup.togglePinned()

                        BarPopup {
                            id: telemetryPopup
                            anchorItem: compactSysChip
                            barWindow: topBar
                            triggerHovered: compactSysChip.hovered
                            cardWidth: Shared.DesktopStyle.cardDefault
                            Flickable {
                                id: telemetryScroll
                                Layout.fillWidth: true
                                implicitHeight: Math.min(contentHeight, Math.max(0,
                                    (topBar.screen ? topBar.screen.height : Shared.DesktopStyle.px(720))
                                    - topBar.popupClearance - Shared.DesktopStyle.px(50)))
                                clip: true
                                contentWidth: width
                                contentHeight: telemetryBody.implicitHeight
                                boundsBehavior: Flickable.StopAtBounds
                                flickableDirection: Flickable.VerticalFlick
                                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                                ColumnLayout {
                                    id: telemetryBody
                                    width: Math.max(0, telemetryScroll.width - Shared.DesktopStyle.px(8))
                                    spacing: Shared.DesktopStyle.cardSpacing
                                    ResourceCard { Layout.fillWidth: true }
                                    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Colors.selection }
                                }
                            }
                        }
                    }

                    IdleBriefing { barWindow: topBar; availableWidth: Shared.DesktopStyle.px(220) }

                    Seg {
                        id: compactWeather
                        glyph: Weather.glyph(Weather.code, Weather.isDay)
                        label: Weather.now || "--"
                        onClicked: compactWeatherPopup.togglePinned()
                        BarPopup {
                            id: compactWeatherPopup
                            anchorItem: compactWeather
                            barWindow: topBar
                            triggerHovered: compactWeather.hovered
                            cardWidth: Shared.DesktopStyle.cardWide
                            onOpenedChanged: if (opened && (Weather.stale || Weather.checkedAt === 0 || Weather.error !== "")) Weather.refresh()
                            WeatherCard { Layout.fillWidth: true }
                        }
                    }
                }
            }

            Rectangle { implicitWidth: 1; implicitHeight: Shared.DesktopStyle.px(14); color: Colors.selection; opacity: 0.7 }

            Repeater {
                model: ["tray", "network", "battery", "recording", "awake", "capture", "microphone", "notifications", "volume"]
                BarApplet {
                    id: applet
                    required property string modelData
                    token: modelData
                    bar: topBar
                    visible: shown
                    Layout.fillHeight: true
                }
            }
                }
            }

            RowLayout {
                id: rightPinned
                Layout.fillHeight: true
                spacing: Shared.DesktopStyle.px(4)

                BarApplet {
                    token: "controls"
                    bar: topBar
                    Layout.fillHeight: true
                }

                Seg {
                    glyph: "\u{F030C}"
                    label: Hypr.layout.toLowerCase().startsWith("russian") ? "ru" : "us"
                    onClicked: Hyprland.dispatch("hl.dsp.exec_cmd(\"hyprctl switchxkblayout all next\")")
                }
                Seg {
                    id: topPowerSeg
                    glyph: "\u{F0425}"
                    toolTip: topPowerPopup.opened ? "" : "Lock, sleep, restart or shut down"
                    onClicked: topPowerPopup.togglePinned()
                    BarPopup {
                        id: topPowerPopup
                        anchorItem: topPowerSeg
                        barWindow: topBar
                        cardWidth: Shared.DesktopStyle.cardDefault
                        PowerMenu { Layout.fillWidth: true; active: topPowerPopup.opened; onDone: topPowerPopup.dismiss() }
                    }
                }
            }
        }
    }
}
