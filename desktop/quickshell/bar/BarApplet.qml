import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.Pipewire
import Quickshell.Services.SystemTray
import Quickshell.Hyprland
import "../shared" as Shared

Item {
    id: root
    required property string token
    required property var bar
    readonly property bool shown: token === "battery" ? Quickshell.env("ONINIX_LAPTOP") === "1"
        && !!DesktopData.controls.laptop?.battery
        : token === "recording" ? StatusState.recording
        : token === "awake" ? StatusState.awake : true
    readonly property int slotHeight: root.bar && root.bar.barHeight !== undefined ? root.bar.barHeight : PanelStyle.barHeight
    implicitWidth: loader.item ? loader.item.implicitWidth : 0
    implicitHeight: slotHeight

    Loader {
        id: loader
        height: parent.height
        sourceComponent: ({
            applications: applications, notebook: notebook, tray: tray, network: network, battery: battery,
            recording: recording, awake: awake, capture: capture, microphone: microphone,
            notifications: notifications, volume: volume, clock: clock, controls: controls
        })[root.token] || null
    }

    Component {
        id: applications
        Seg { glyph: "\u{F313}"; toolTip: "Applications"; tint: Colors.accent; onClicked: root.bar.openPanel("launchpad") }
    }
    Component {
        id: notebook
        Seg {
            glyph: "\u{F03EB}"
            toolTip: MeetingsData.active ? "Meeting recording · " + MeetingsData.clock(MeetingsData.active.elapsed) : "Notebook"
            tint: MeetingsData.active ? Colors.red : Colors.accent
            onClicked: root.bar.openPanel("notebook")
        }
    }

    Component {
        id: tray
        RowLayout {
            spacing: Shared.DesktopStyle.px(6)
            PersistentProperties {
                id: trayState
                reloadableId: "compactTrayState"
                property bool shown: false
            }
            Seg {
                glyph: trayState.shown ? "\u{F0142}" : "\u{F0141}"
                tint: Colors.muted
                toolTip: trayState.shown ? "Hide tray" : "Show tray"
                onClicked: trayState.shown = !trayState.shown
            }
            Repeater {
                model: SystemTray.items.values
                Item {
                    id: trayIcon
                    required property var modelData
                    visible: trayState.shown
                    readonly property int iconSize: Math.round((Colors.fontSize + Shared.DesktopStyle.px(2)) * 0.8)
                    implicitWidth: Colors.fontSize + Shared.DesktopStyle.px(4)
                    implicitHeight: root.slotHeight
                    readonly property string glyph: {
                        const k = ((trayIcon.modelData.id || "") + " " + (trayIcon.modelData.title || "") + " "
                                   + (trayIcon.modelData.tooltipTitle || "")).toLowerCase()
                        const ic = ("" + (trayIcon.modelData.icon || "")).toLowerCase()
                        if (k.includes("blueman")) {
                            if (ic.includes("disabled")) return "\u{F00B2}"
                            if (ic.includes("active")) return "\u{F00B1}"
                            return "\u{F00AF}"
                        }
                        if (k.includes("nextcloud")) {
                            if (ic.includes("state-sync")) return "\u{F063F}"
                            if (ic.includes("state-ok")) return "\u{F0160}"
                            if (ic.includes("state-offline")) return "\u{F0164}"
                            if (ic.includes("state-pause")) return "\u{F0163}"
                            if (ic.includes("state-error") || ic.includes("state-warning")) return "\u{F09E0}"
                            return "\u{F015F}"
                        }
                        if (k.includes("kde connect")) return "\u{F011C}"
                        const app = Hypr.icon(k)
                        return app === Hypr.genericGlyph ? "" : app
                    }
                    ApplicationIcon {
                        id: traySymbol
                        visible: hasSymbol
                        anchors.centerIn: parent
                        appClass: trayIcon.modelData.id || ""
                        glyph: trayIcon.glyph
                        glyphColor: trayMenu.open && trayMenu.item === trayIcon.modelData ? Colors.bright : Colors.foreground
                        iconSize: Colors.fontSize + Shared.DesktopStyle.px(2)
                    }
                    Image {
                        visible: !traySymbol.hasSymbol
                        anchors.centerIn: parent
                        width: trayIcon.iconSize
                        height: trayIcon.iconSize
                        source: {
                            const ic = "" + (trayIcon.modelData.icon || "")
                            if (ic === "") return ""
                            if (ic.indexOf("/") < 0 && ic.indexOf(":") < 0)
                                return Quickshell.iconPath(ic, "application-x-executable")
                            return ic
                        }
                        sourceSize.width: Shared.DesktopStyle.px(32)
                        sourceSize.height: Shared.DesktopStyle.px(32)
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                        mipmap: true
                        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software
                        layer.effect: MultiEffect {
                            brightness: 1.0
                            colorization: 1.0
                            colorizationColor: trayMenu.open && trayMenu.item === trayIcon.modelData ? Colors.bright : Colors.foreground
                        }
                    }
                    BarToolTip {
                        target: trayIcon
                        shown: hover.containsMouse && !trayMenu.open
                        text: trayIcon.modelData.tooltipTitle || trayIcon.modelData.title || ""
                    }
                    MouseArea {
                        id: hover
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                        onPressed: PopupState.barPressed(hover)
                        onClicked: m => {
                            const item = trayIcon.modelData
                            if (m.button === Qt.MiddleButton) item.secondaryActivate()
                            else if (m.button === Qt.RightButton || item.onlyMenu) {
                                if (item.hasMenu) trayMenu.show(item, trayIcon)
                            } else {
                                const keys = [item.id, item.title].map(v => ("" + (v || "")).toLowerCase()).filter(v => v.length > 2)
                                const parked = Minimized.windows.find(c => keys.some(k =>
                                    ("" + (c["class"] || "")).toLowerCase().includes(k) || Hypr.title(c).toLowerCase() === k))
                                if (parked) Minimized.show(parked)
                                item.activate()
                            }
                        }
                        onWheel: w => trayIcon.modelData.scroll(Math.round(w.angleDelta.y / 120), false)
                    }
                }
            }
            TrayMenu {
                id: trayMenu
                barWindow: root.bar
                anchorItem: root.bar.contentItem
            }
        }
    }

    Component {
        id: network
        Seg {
            id: networkSeg
            readonly property var links: DesktopData.network.links || []
            readonly property bool wired: links.some(c => c.type === "ethernet")
            readonly property bool wireless: links.some(c => c.type === "wifi")
            glyph: wired ? "\u{F0200}" : wireless ? "\u{F05A9}" : "\u{F05AA}"
            label: wired || wireless ? "" : ({full: "Connected", portal: "Sign-in required", limited: "Limited", none: "Offline"})[DesktopData.network.connectivity] || "Network"
            tint: Colors.foreground
            onClicked: networkPopup.togglePinned()
            BarPopup {
                id: networkPopup
                anchorItem: networkSeg; barWindow: root.bar
                triggerHovered: networkSeg.hovered
                onOpenedChanged: if (opened) DesktopData.refresh()
                NetworkCard { Layout.fillWidth: true; onDetailsRequested: { root.bar.openPanel("network") } }
            }
        }
    }
    Component {
        id: battery
        Seg {
            id: batterySeg
            readonly property var battery: (DesktopData.controls.laptop || {}).battery
            glyph: battery && battery.status === "Charging" ? "\u{F0084}" : "\u{F0079}"
            label: battery ? battery.percent + "%" : "--"
            tint: battery && battery.percent <= 15 && battery.status === "Discharging" ? Colors.red : Colors.foreground
            onClicked: powerPopup.togglePinned()
            BarPopup {
                id: powerPopup
                anchorItem: batterySeg; barWindow: root.bar
                triggerHovered: batterySeg.hovered
                PowerCard {
                    opened: powerPopup.opened
                    Layout.fillWidth: true
                    onDetailsRequested: { root.bar.openPanel("power") }
                }
            }
        }
    }

    Component {
        id: recording
        Seg {
            glyph: "\u{F044A}"
            tint: Colors.red
            onClicked: Hypr.exec(StatusState.scripts + "screenrecord.sh")
        }
    }
    Component {
        id: awake
        Seg {
            toolTip: "Keep awake"
            onClicked: StatusState.toggleAwake()
        }
    }


    Component {
        id: capture
        Seg {
            id: captureSeg
            readonly property var cap: DesktopData.controls.capture || ({ mode: "region", key: "SUPER+SHIFT+S" })
            glyph: cap.mode === "video" ? "\u{F0567}" : cap.mode === "screen" ? "\u{F0E51}" : "\u{F0100}"
            tint: captureMenu.open ? Colors.accent : Colors.foreground
            toolTip: captureMenu.open ? "" : "Capture · " + ({ region: "area or window", screen: "whole screen", video: "video" })[cap.mode]
                + " · " + captureMenu.pretty(cap.key)
            onClicked: captureMenu.open = !captureMenu.open
            Dropdown {
                id: captureMenu
                anchorItem: captureSeg
                barWindow: root.bar
                cardWidth: Shared.DesktopStyle.cardNarrow
                readonly property var cap: captureSeg.cap
                function pretty(combo) {
                    const names = { SUPER: "Super", CTRL: "Ctrl", ALT: "Alt", SHIFT: "Shift" }
                    return (combo || "").split("+").map(k => names[k] || k).join("+")
                }
                function pick(key, value) { DesktopData.act("capture-set", [key, value]) }
                function flip(key) { pick(key, cap[key] === "yes" ? "no" : "yes") }
                function now(args) {
                    open = false
                    Hypr.exec("sh -c 'sleep 0.3; exec " + StatusState.scripts + "shot.sh " + args + "'")
                }

                DropdownRow { header: true; label: captureMenu.pretty(captureMenu.cap.key) + " captures" }
                DropdownRow { glyph: "\u{F0A6D}"; label: "Area or window"; current: captureMenu.cap.mode === "region"; detail: current ? "\u{F012C}" : ""; onClicked: captureMenu.pick("mode", "region") }
                DropdownRow { glyph: "\u{F0E51}"; label: "Whole screen"; current: captureMenu.cap.mode === "screen"; detail: current ? "\u{F012C}" : ""; onClicked: captureMenu.pick("mode", "screen") }
                DropdownRow { glyph: "\u{F0567}"; label: "Video recording"; current: captureMenu.cap.mode === "video"; detail: current ? "\u{F012C}" : ""; onClicked: captureMenu.pick("mode", "video") }
                DropdownRow { header: true; label: "Options" }
                DropdownRow { glyph: captureMenu.cap.audio === "yes" ? "\u{F0132}" : "\u{F0131}"; label: "Record system audio"; current: captureMenu.cap.audio === "yes"; onClicked: captureMenu.flip("audio") }
                DropdownRow { glyph: captureMenu.cap.mic === "yes" ? "\u{F0132}" : "\u{F0131}"; label: "Record microphone"; current: captureMenu.cap.mic === "yes"; onClicked: captureMenu.flip("mic") }
                DropdownRow { glyph: captureMenu.cap.pointer === "yes" ? "\u{F0132}" : "\u{F0131}"; label: "Show pointer"; current: captureMenu.cap.pointer === "yes"; onClicked: captureMenu.flip("pointer") }
                DropdownRow { header: true; label: "Now" }
                DropdownRow {
                    glyph: StatusState.recording ? "\u{F044A}" : "\u{F0100}"
                    label: StatusState.recording ? "Stop recording" : "Capture"
                    onClicked: captureMenu.now("")
                }
                DropdownRow {
                    visible: !StatusState.recording && captureMenu.cap.mode !== "video"
                    glyph: "\u{F0193}"
                    label: "Capture and save"
                    detail: captureMenu.pretty(captureMenu.cap.key_save)
                    onClicked: captureMenu.now("save")
                }
                DropdownRow {
                    glyph: "\u{F024F}"
                    label: "Screenshots folder"
                    onClicked: { captureMenu.open = false; Hypr.exec("xdg-open " + Quickshell.env("HOME") + "/Pictures/Screenshots") }
                }
                DropdownRow {
                    glyph: "\u{F097B}"
                    label: "Shortcuts…"
                    onClicked: { captureMenu.open = false; root.bar.openPanel("session") }
                }
            }
        }
    }

    Component {
        id: microphone
        Seg {
            id: micSeg
            readonly property var input: Shared.AudioState.input
            readonly property var node: Shared.AudioState.source
            glyph: input && !input.muted ? "\u{F036C}" : "\u{F036D}"
            tint: !input ? Colors.muted : input.muted ? Colors.foreground : Colors.accent
            toolTip: !input ? "No microphone"
                : "Microphone · " + (input.muted ? "muted" : Math.round(input.volume * 100) + "%")
                  + (node ? "\n" + (node.nickname || node.description || node.name) : "")
                  + "\nClick to " + (input.muted ? "unmute" : "mute") + " · scroll for level · right-click for Sound settings"
            onClicked: if (input) input.muted = !input.muted
            onRightClicked: { root.bar.openPanel("audio") }
            wheelEnabled: !!input
            onWheel: steps => { if (input) input.volume = Math.max(0, Math.min(1, input.volume + steps * 0.05)) }
        }
    }
    Component {
        id: notifications
        RowLayout {
            id: notificationGroup
            spacing: Shared.DesktopStyle.px(3)
            readonly property bool watching: visible && root.bar.visible
            readonly property var dpms: root.bar.screen ? Hyprland.monitorFor(root.bar.screen)?.lastIpcObject?.dpmsStatus : false
            readonly property bool outputActive: watching && dpms !== false && dpms !== 0
            property bool counted: false
            function syncInbox() {
                if (counted === outputActive) return
                counted = outputActive
                AgentInboxData.viewers += counted ? 1 : -1
            }
            onOutputActiveChanged: syncInbox()
            Component.onCompleted: syncInbox()
            Component.onDestruction: if (counted) AgentInboxData.viewers--
            Seg {
                visible: AgentInboxData.age !== ""
                label: AgentInboxData.age
                toolTip: "Agent inbox · oldest item " + label + " ago"
                tint: Colors.statusWarning
                preserveTint: true
                iconComponent: Component {
                    Rectangle {
                        implicitWidth: Shared.DesktopStyle.px(6)
                        implicitHeight: implicitWidth
                        radius: width / 2
                        color: Colors.statusWarning
                    }
                }
                onClicked: AgentInboxData.openMenu()
            }
            Seg {
                id: notificationSeg
                glyph: "\u{F009A}"
                badge: DesktopData.unreadCount === 0 ? "transparent" : DesktopData.controls.dnd ? Colors.muted : Colors.statusUrgent
                tint: DesktopData.controls.dnd ? Colors.muted : Colors.foreground
                onClicked: { notificationPopup.dismiss(); root.bar.openPanel("notifications") }
                BarPopup {
                    id: notificationPopup
                    anchorItem: notificationSeg; barWindow: root.bar
                    triggerHovered: notificationSeg.hovered && !DesktopData.notificationsOpen
                    cardWidth: Shared.DesktopStyle.cardDefault
                    onOpenedChanged: if (opened) DesktopData.readNotifications()
                    Timer { interval: 5000; repeat: true; running: notificationPopup.opened; onTriggered: DesktopData.readNotifications() }
                    NotificationCard { Layout.fillWidth: true; onDetailsRequested: root.bar.openPanel("notifications") }
                }
            }
        }
    }
    Component {
        id: volume
        Seg {
            id: volSeg
            readonly property var sink: Pipewire.defaultAudioSink
            readonly property var audio: sink ? sink.audio : null
            glyph: audio && audio.muted ? "\u{F0581}" : "\u{F057E}"
            label: audio ? Math.round(audio.volume * 100) + "%" : "--"
            tabular: true
            tint: audio && audio.muted ? Colors.muted : Colors.foreground
            toolTip: !audio ? "No output device"
                : "Output · " + (audio.muted ? "muted" : Math.round(audio.volume * 100) + "%")
                  + "\n" + (sink.nickname || sink.description || sink.name)
                  + "\nClick to " + (audio.muted ? "unmute" : "mute") + " · scroll for volume · right-click for Sound settings"
            onClicked: if (audio) audio.muted = !audio.muted
            onRightClicked: { root.bar.openPanel("audio") }
            wheelEnabled: !!audio
            onWheel: steps => { if (audio) audio.volume = Math.max(0, Math.min(1, audio.volume + steps * 0.05)) }
            PwObjectTracker { objects: [Pipewire.defaultAudioSink] }
        }
    }
    Component {
        id: clock
        Seg {
            id: clockSeg
            label: Qt.formatDateTime(systemClock.date, "ddd d · HH:mm")
            onClicked: calendarPopup.togglePinned()
            SystemClock { id: systemClock; precision: SystemClock.Minutes }
            BarPopup {
                id: calendarPopup
                anchorItem: clockSeg
                barWindow: root.bar
                triggerHovered: clockSeg.hovered
                cardWidth: Shared.DesktopStyle.cardDefault
                onOpenedChanged: if (opened) calendarBody.reset()
                CalendarCard { id: calendarBody; Layout.fillWidth: true; cal: root.bar.cal; onAccountsRequested: { PopupState.close(); root.bar.openPanel("calendars") } }
            }
        }
    }
    Component {
        id: controls
        Seg {
            id: controlsSeg
            glyph: "\u{F062E}"
            toolTip: "Control Center · " + (DesktopData.controls.mode || "normal") + " · Super+Ctrl+C"
            tint: (DesktopData.controls.mode || "normal") === "normal" ? Colors.foreground : Colors.accent
            onClicked: controlCenter.togglePinned()
            readonly property bool primary: root.bar.screen === Shared.Screens.main
            onPrimaryChanged: ControlCenterState.chips += primary ? 1 : -1
            Component.onCompleted: if (primary) ControlCenterState.chips += 1
            Component.onDestruction: if (primary) ControlCenterState.chips -= 1
            Connections {
                target: ControlCenterState
                function onToggleRequested() { if (controlsSeg.primary) controlCenter.togglePinned() }
            }
            BarPopup {
                id: controlCenter
                anchorItem: controlsSeg; barWindow: root.bar
                cardWidth: Shared.DesktopStyle.cardDefault
                onOpenedChanged: if (opened) DesktopData.refresh()
                ControlCenterCard {
                    Layout.fillWidth: true
                    opened: controlCenter.opened
                    heightLimit: (root.bar.screen ? root.bar.screen.height : Shared.DesktopStyle.px(720))
                                 - root.bar.height - PanelStyle.outerGap - Shared.DesktopStyle.px(50)
                    onSettingsRequested: page => { controlCenter.dismiss(); root.bar.openPanel(page || "controls") }
                }
            }
        }
    }
}
