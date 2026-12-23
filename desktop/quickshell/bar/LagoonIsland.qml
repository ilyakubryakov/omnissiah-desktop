pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import Quickshell.Services.Mpris
import "../shared" as Shared
import "DockLogic.js" as Dock
import "PanelInput.js" as Input
import "WidgetLogic.js" as Widgets

PanelWindow {
    id: island
    required property var modelData
    property var cal: null
    property var cards: null
    signal openPanel(string page)
    readonly property bool notificationsOpen: drawer.interactive && pages.page === "notifications"
    property bool requestingNotifications: false
    function showNotifications() {
        if (!visible || Shared.StationMode.gaming) return
        DesktopData.error = ""
        const wasOpen = drawer.opened
        requestingNotifications = true
        if (!drawer.interactive) drawer.reveal(true)
        if (drawer.interactive) {
            if (wasOpen) DesktopData.refresh()
            pages.page = "notifications"
        }
        requestingNotifications = false
    }
    function hideNotifications() { if (drawer.opened && pages.page === "notifications") drawer.dismiss() }
    onNotificationsOpenChanged: if (notificationsOpen) Qt.callLater(() => {
        if (island.notificationsOpen) pages.forceActiveFocus()
    })
    readonly property string edge: "top"
    readonly property bool editing: false
    readonly property bool vertical: false
    readonly property string role: screen === Shared.Screens.main ? "primary" : "secondary"
    readonly property int barHeight: ShellLayout.dockBarHeight
    readonly property color barSurface: ShellLayout.lagoonSurface
    readonly property bool floating: ShellLayout.lagoon.island === "pill"
    readonly property int popupClearance: PanelStyle.topChromeHeight
    readonly property var player: PanelBriefing.player
    readonly property string face: ShellLayout.lagoon.face
    readonly property bool quiet: face === "quiet"
    readonly property bool playing: player?.playbackState === MprisPlaybackState.Playing
    readonly property var battery: DesktopData.controls.laptop?.battery
    readonly property bool mic: !!Shared.AudioState.input && !Shared.AudioState.input.muted
    readonly property var monitor: Hyprland.monitors.values.find(m => m.name === modelData?.name)
    readonly property int workspace: monitor?.activeWorkspace?.id ?? 0
    readonly property bool fullscreen: Dock.isMonitorFullscreen(Hypr.clients, Hypr.monitors, modelData?.name ?? "")
    // Width is a minimum. A bounded set of favorites can extend the capsule
    // without squeezing its clock or the privacy indicators.
    readonly property var plan: Widgets.plan("lagoon", ShellPrefs.widgetLayouts.lagoon,
        ShellPrefs.placed, [], ShellPrefs.widgetLibrary)
    readonly property var favorites: plan.order.filter(id => plan.pins.includes(id)
        && plan.modes[id] !== "hidden" && !Widgets.protectedItem(id)).slice(0,
            width < Shared.DesktopStyle.px(800) ? 1 : 3)
    readonly property bool critical: Object.keys(WidgetData.alerts).length > 0
    property var placedOn: null
    function place() { placedOn = modelData }
    onModelDataChanged: { placedOn = null; Qt.callLater(island.place) }
    Component.onCompleted: Qt.callLater(island.place)
    screen: modelData
    visible: !!modelData && placedOn === modelData
    anchors { top: true; left: true; right: true }
    implicitHeight: popupClearance
    exclusiveZone: popupClearance
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "oninix-lagoon-island"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    color: "transparent"
    mask: Region { item: capsule }

    readonly property bool primary: visible && screen === Shared.Screens.main && !fullscreen && !Shared.StationMode.gaming
    property bool registered: false
    onPrimaryChanged: {
        if (primary !== registered) {
            registered = primary
            ControlCenterState.chips += primary ? 1 : -1
        }
    }
    Component.onDestruction: if (registered) ControlCenterState.chips--
    Connections {
        target: ControlCenterState
        function onToggleRequested() { if (island.primary) drawer.togglePinned() }
    }
    SystemClock { id: clock; enabled: Shared.PowerState.screenOn; precision: ShellPrefs.compactTime.includes("ss") ? SystemClock.Seconds : SystemClock.Minutes }

    Rectangle {
        id: capsule
        height: ShellLayout.dockBarHeight
        y: island.height - height
        readonly property int inset: Shared.DesktopStyle.space3
        width: Math.min(island.width, Math.max(Shared.DesktopStyle.px(ShellLayout.lagoon.width), row.implicitWidth + inset * 2))
        x: ShellLayout.lagoon.align === "left" ? inset : ShellLayout.lagoon.align === "right"
            ? island.width - width - inset : Math.round((island.width - width) / 2)
        radius: Math.min(height / 2, ShellLayout.lagoonRadius)
        topLeftRadius: island.floating ? radius : 0
        topRightRadius: topLeftRadius
        color: Qt.alpha(ShellLayout.lagoonSurface, ShellLayout.lagoonOpacity)
        border.width: 1
        border.color: Qt.alpha(Colors.foreground, pointer.containsMouse ? 0.26 : 0.10)
        Accessible.role: Accessible.Button
        Accessible.name: "Control Center · " + time.text + " · Super+Ctrl+C"
        Accessible.onPressAction: drawer.togglePinned()
        onXChanged: if (drawer.opened) drawer.place()
        MouseArea {
            id: pointer
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
            onClicked: mouse => {
                if (mouse.button === Qt.RightButton) island.openPanel("island")
                else if (mouse.button === Qt.MiddleButton) {
                    if (island.player?.canTogglePlaying) island.player.togglePlaying()
                } else drawer.togglePinned()
            }
            property real remainder: 0
            onWheel: event => {
                const move = Input.wheel(remainder, event.angleDelta.y)
                remainder = move.remainder
                const audio = Shared.AudioState.output
                if (audio && Number.isFinite(audio.volume) && move.step)
                    audio.volume = Math.min(1, Math.max(0, audio.volume + move.step * 0.05))
            }
        }
        RowLayout {
            id: row
            anchors { fill: parent; leftMargin: capsule.inset; rightMargin: capsule.inset }
            spacing: Shared.DesktopStyle.space2
            LagoonClip {
                visible: !island.quiet
                Layout.preferredWidth: Shared.DesktopStyle.px(26)
                Layout.preferredHeight: Layout.preferredWidth
                radius: Shared.DesktopStyle.radiusBadge
                color: Qt.alpha(Colors.accent, 0.16)
                Image {
                    id: cover
                    anchors.fill: parent
                    source: island.player?.trackArtUrl ?? ""
                    asynchronous: true
                    sourceSize: Qt.size(Shared.DesktopStyle.px(56), Shared.DesktopStyle.px(56))
                    fillMode: Image.PreserveAspectCrop
                    opacity: island.playing ? 1 : 0.62
                }
                UiLabel {
                    visible: cover.status !== Image.Ready
                    anchors.centerIn: parent
                    text: island.workspace > 0 ? String(island.workspace) : "L"
                    color: Colors.accent
                    font.weight: Font.DemiBold
                }
            }
            UiLabel {
                id: time
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: island.face === "day" ? Qt.formatDateTime(clock.date, "ddd d · HH:mm")
                    : Qt.formatDateTime(clock.date, ShellPrefs.compactTime)
                font.features: { "tnum": 1 }
                font.pixelSize: Shared.DesktopStyle.px(16)
            }
            UiLabel {
                visible: island.face === "music" && !!island.player
                Layout.preferredWidth: Shared.DesktopStyle.px(120)
                text: island.player?.trackTitle || island.player?.identity || ""
                font.pixelSize: Shared.DesktopStyle.textSmall
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                color: Colors.accent
            }
            UiButton {
                visible: (island.cards?.pages.length ?? 0) > 1
                text: visible ? (island.cards.page + 1) + "/" + island.cards.pages.length : ""
                size: "small"
                Accessible.name: "Next desktop widget page " + text
                onClicked: island.cards.page = (island.cards.page + 1) % island.cards.pages.length
            }
            UiIcon { visible: island.critical; text: "\u{F0026}"; color: Colors.statusUrgent }
            UiIcon { visible: StatusState.recording; text: "\u{F0667}"; color: Colors.statusUrgent }
            UiIcon { visible: DesktopData.webcamActive; text: "\u{F0100}"; color: Colors.statusWarning }
            UiIcon { visible: island.mic; text: "\u{F036C}"; color: Colors.accent }
            UiIcon { visible: StatusState.awake; text: "\u{F0176}"; color: Colors.accent }
            Repeater {
                model: island.favorites
                WidgetFace {
                    required property string modelData
                    bar: island
                    token: modelData
                    compact: island.plan.modes[token] !== "expanded"
                    trayLimit: Shared.DesktopStyle.px(100)
                    Layout.fillHeight: true
                    Layout.maximumWidth: Shared.DesktopStyle.px(118)
                    clip: true
                }
            }
            Rectangle {
                visible: !island.quiet && (!island.favorites.includes("battery") || !Number.isFinite(island.battery?.percent))
                implicitWidth: Math.max(Shared.DesktopStyle.px(32), level.implicitWidth + Shared.DesktopStyle.space3)
                implicitHeight: Shared.DesktopStyle.px(19)
                radius: height / 2
                color: island.battery?.percent < 15 ? Colors.statusWarning : Colors.foreground
                UiLabel {
                    id: level
                    anchors.centerIn: parent
                    color: Colors.background
                    text: Number.isFinite(island.battery?.percent) ? String(Math.round(island.battery.percent))
                        : Weather.now || Qt.formatDateTime(clock.date, "ddd")
                    font.pixelSize: Shared.DesktopStyle.textSmall
                    font.weight: Font.DemiBold
                }
            }
            Row {
                visible: !island.quiet && island.playing
                spacing: Shared.DesktopStyle.gapHair
                Repeater {
                    model: !island.quiet && Shared.PowerState.screenOn && island.playing && !island.fullscreen && !Shared.StationMode.gaming ? 5 : 0
                    Rectangle {
                        required property int index
                        anchors.verticalCenter: parent.verticalCenter
                        width: Shared.DesktopStyle.px(3)
                        height: Shared.DesktopStyle.px(4 + (Shared.DesktopStyle.motion ? (Spectrum.levels[index * 3] || 0) * 0.13 : [2, 6, 10, 4, 7][index]))
                        radius: width / 2
                        color: Colors.accent
                    }
                }
            }
            UiIcon { visible: !island.quiet && !island.playing; text: "\u{F062E}"; color: DesktopData.unreadCount ? Colors.accent : Colors.foreground }
        }
    }

    BarPopup {
        id: drawer
        anchorItem: capsule
        barWindow: island
        islandSheet: true
        notificationSheet: island.requestingNotifications || pages.page === "notifications"
        catchBarClicks: true
        cardWidth: Shared.DesktopStyle.px(456)
        onOpenedChanged: {
            if (opened) {
                pages.page = island.requestingNotifications ? "notifications" : ShellLayout.lagoon.start
                DesktopData.refresh()
            } else pages.page = "controls"
        }
        ColumnLayout {
            id: pages
            property string page: "controls"
            onPageChanged: scroll.contentItem.contentY = 0
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space3
            RowLayout {
                id: menu
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space1
                Repeater {
                    model: [
                        ["overview", "Overview", "\u{F00DF}"],
                        ["controls", "Control Center", "\u{F062E}"],
                        ["widgets", "Widgets", "\u{F072C}"],
                        ["media", "Now playing", "\u{F075A}"],
                        ["calendar", "Calendar", "\u{F00ED}"],
                        ["weather", "Weather", "\u{F0595}"],
                        ["workspaces", "Workspaces", "\u{F056E}"],
                        ["notebook", "Notebook", "\u{F039A}"],
                        ["cards", "Desktop widgets", "\u{F03D8}"],
                        ["panels", "Desktop settings", "\u{F0493}"]
                    ]
                    UiButton {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredHeight: Shared.DesktopStyle.px(40)
                        glyph: modelData[2]
                        subtle: true
                        selected: pages.page === modelData[0]
                        Accessible.name: modelData[1]
                        ToolTip.text: modelData[1]
                        ToolTip.visible: hovered
                        onClicked: {
                            const id = modelData[0]
                            if (id === "cards" || id === "panels" || id === "notebook") island.openPanel(id)
                            else pages.page = id
                        }
                    }
                }
            }
            RowLayout {
                id: inboxHeader
                visible: pages.page === "notifications"
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space1
                UiButton {
                    glyph: "\u{F0141}"
                    subtle: true
                    Accessible.name: "Back to controls"
                    onClicked: island.fullscreen ? drawer.dismiss() : pages.page = "controls"
                }
                UiLabel {
                    Layout.fillWidth: true
                    text: "Notifications"
                    font.pixelSize: Shared.DesktopStyle.textTitle
                    font.weight: Font.DemiBold
                }
                UiButton {
                    glyph: "\u{F0493}"
                    subtle: true
                    Accessible.name: "Notification settings"
                    onClicked: { drawer.dismiss(); DesktopData.notificationSettingsRequested("") }
                }
                UiButton {
                    glyph: "\u{F0156}"
                    subtle: true
                    Accessible.name: "Close notifications"
                    onClicked: drawer.dismiss()
                }
            }
            ScrollView {
                id: scroll
                Layout.fillWidth: true
                readonly property real room: Math.max(0, drawer.viewBottom - drawer.viewTop
                    - 2 * drawer.contentInset - menu.implicitHeight - pages.spacing
                    - (inboxHeader.visible ? inboxHeader.implicitHeight + pages.spacing : 0))
                Layout.preferredHeight: Math.min(contentHeight, room, inboxHeader.visible ? Shared.DesktopStyle.px(580) : room)
                contentWidth: availableWidth
                contentHeight: pages.page === "widgets" ? shelf.implicitHeight : body.implicitHeight
                clip: true
                Item {
                    width: scroll.availableWidth
                    height: scroll.contentHeight
                    Loader {
                        id: body
                        width: parent.width
                        active: drawer.opened && pages.page !== "widgets"
                        sourceComponent: pages.page === "notifications" ? inboxPage
                            : pages.page === "overview" ? overviewPage : pages.page === "calendar" ? calendarPage : pages.page === "weather" ? weatherPage
                            : pages.page === "media" ? mediaPage : pages.page === "workspaces" ? workspacesPage : controlsPage
                    }
                    // Native popups belong to their widget. Preserve their owners through handoff.
                    Loader {
                        id: shelf
                        width: parent.width
                        visible: pages.page === "widgets"
                        property bool visited: false
                        onVisibleChanged: if (visible) visited = true
                        active: visible || visited
                        Timer {
                            interval: 600
                            running: shelf.visited && !shelf.visible && !PopupState.current?.opened
                            onTriggered: shelf.visited = false
                        }
                        sourceComponent: LagoonShelf { bar: island; anchorItem: capsule }
                    }
                }
            }
        }
    }
    Component {
        id: inboxPage
        NotificationCenter {
            active: island.notificationsOpen
            onActionInvoked: drawer.dismiss()
            onSettingsRequested: target => { drawer.dismiss(); DesktopData.notificationSettingsRequested(target) }
        }
    }
    Component {
        id: overviewPage
        ColumnLayout {
            spacing: Shared.DesktopStyle.space2
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Shared.DesktopStyle.space2
                rowSpacing: Shared.DesktopStyle.space2
                Repeater {
                    model: [["day", "weather"], ["vitals", "system"], ["clock", "calendar"], ["upnext", "calendar"]]
                    UiButton {
                        id: shortcut
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.preferredHeight: Math.max(0, (scroll.availableWidth - Shared.DesktopStyle.space2) / 2)
                        Accessible.name: "Open " + modelData[1]
                        onClicked: {
                            if (modelData[1] === "system") island.openPanel("system")
                            else pages.page = modelData[1]
                        }
                        LagoonCard {
                            anchors.fill: parent
                            anchors.margins: Shared.DesktopStyle.focusWidth
                            kind: shortcut.modelData[0]
                            cal: island.cal
                            draft: ShellLayout.lagoon
                            tint: ShellLayout.lagoonSurface
                            enabled: false
                        }
                    }
                }
            }
            MediaCard { visible: !!island.player; Layout.fillWidth: true; player: island.player; active: visible }
        }
    }
    Component { id: controlsPage; LagoonDashboard { onOpenPanel: page => island.openPanel(page) } }
    Component { id: calendarPage; CalendarCard { cal: island.cal; onAccountsRequested: island.openPanel("calendars") } }
    Component { id: weatherPage; WeatherCard {} }
    Component {
        id: mediaPage
        ColumnLayout {
            MediaCard { visible: !!island.player; Layout.fillWidth: true; player: island.player; active: visible }
            UiLabel { visible: !island.player; text: "No active player"; color: Colors.muted }
        }
    }
    Component {
        id: workspacesPage
        ColumnLayout {
            spacing: Shared.DesktopStyle.space3
            SectionLabel { text: "Workspaces on " + (island.modelData?.name ?? "") }
            GridLayout {
                columns: 4
                Layout.fillWidth: true
                Repeater {
                    model: Hyprland.workspaces.values.filter(w => w.id > 0 && w.monitor?.name === island.modelData?.name)
                        .sort((a, b) => a.id - b.id)
                    UiButton {
                        required property var modelData
                        Layout.fillWidth: true
                        text: "Desk " + modelData.id
                        selected: island.workspace === modelData.id
                        onClicked: { drawer.dismiss(); Hypr.clickWorkspace(modelData.id, false) }
                    }
                }
            }
            UiButton { Layout.fillWidth: true; text: "Applications"; glyph: "\u{F003B}"; onClicked: island.openPanel("launchpad") }
            UiButton { Layout.fillWidth: true; text: "Displays"; glyph: "\u{F0379}"; onClicked: island.openPanel("displays") }
        }
    }
}
