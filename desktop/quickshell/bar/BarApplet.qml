import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Effects
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.Pipewire
import Quickshell.Services.SystemTray
import Quickshell.Hyprland
import "../shared" as Shared
import "BatteryLogic.js" as Battery

Item {
    id: root
    property bool pinnedTrayOnly: false
    property real trayLimit: 0
    property bool compact: false
    property bool detailed: false
    readonly property bool iconOnly: compact || vertical
    readonly property bool showName: detailed && !iconOnly
    required property string token
    required property var bar
    readonly property int workDisplayCount: Quickshell.screens.length
    readonly property var drawBattery: token === "draw" ? DesktopData.controls.laptop?.battery : null
    readonly property bool shown: token === "battery" ? Quickshell.env("ONINIX_LAPTOP") === "1"
        && !!DesktopData.controls.laptop?.battery
        : token === "draw" ? drawBattery?.status === "Discharging" && drawBattery.watts > 0
        : token === "displays" ? Quickshell.env("ONINIX_LAPTOP") === "1" && workDisplayCount > 1
        : token === "recording" ? StatusState.recording
        : token === "awake" ? StatusState.awake : true
    readonly property int compactSlot: root.bar && root.bar.wellChipSize !== undefined ? root.bar.wellChipSize : 0
    readonly property int slotHeight: compactSlot > 0 ? compactSlot : (root.bar && root.bar.barHeight !== undefined ? root.bar.barHeight : PanelStyle.barHeight)
    readonly property bool vertical: !!(root.bar && root.bar.vertical)
    implicitWidth: loader.item ? loader.item.implicitWidth : 0
    implicitHeight: compactSlot > 0 ? compactSlot : (loader.item && vertical ? loader.item.implicitHeight : slotHeight)

    function activate() {
        if (shown) loader.item?.activate()
    }

    Loader {
        id: loader
        height: root.compactSlot > 0 ? root.compactSlot : (root.vertical ? implicitHeight : parent.height)
        sourceComponent: ({
            applications: applications, notebook: notebook, tray: tray, network: network, battery: battery, draw: draw,
            displays: displays, recording: recording, awake: awake, capture: capture, microphone: microphone,
            notifications: notifications, volume: volume, clock: clock, controls: controls
        })[root.token] || null
    }

    Component {
        id: applications
        Seg {
            id: appsSeg
            toolTip: "Applications"
            tint: Colors.accent
            iconComponent: Component {
                BrandEmblem {
                    size: Math.max(Shared.DesktopStyle.iconSmall, Colors.fontSize + Shared.DesktopStyle.gapHair)
                    color: appsSeg.glyphColor
                }
            }
            onClicked: root.bar.openPanel("launchpad")
        }
    }
    Component {
        id: notebook
        Seg {
            glyph: "\u{F03EB}"
            label: root.showName ? "Notebook" : ""
            toolTip: MeetingsData.active ? "Meeting recording · " + MeetingsData.clock(MeetingsData.active.elapsed) : "Notebook"
            tint: MeetingsData.active ? Colors.red : Colors.accent
            onClicked: root.bar.openPanel("notebook")
        }
    }

    Component {
        id: tray
        Flickable {
            id: trayView
            function activate() {
                PopupState.barPressed(trayToggle)
                trayToggle.rightClicked()
            }
            contentWidth: icons.implicitWidth
            contentHeight: icons.implicitHeight
            implicitWidth: root.trayLimit > 0 && !root.vertical ? Math.min(contentWidth, root.trayLimit) : contentWidth
            implicitHeight: root.trayLimit > 0 && root.vertical ? Math.min(contentHeight, root.trayLimit) : contentHeight
            interactive: root.vertical ? contentHeight > height : contentWidth > width
            clip: interactive
            boundsBehavior: Flickable.StopAtBounds
            readonly property string hint: interactive ? " · Shift+scroll to browse tray" : ""
            function browse(delta) {
                if (root.vertical) contentY = Math.max(0, Math.min(contentHeight - height, contentY - delta))
                else contentX = Math.max(0, Math.min(contentWidth - width, contentX - delta))
            }
            GridLayout {
                id: icons
                height: root.vertical ? implicitHeight : trayView.height
                columns: root.vertical ? 1 : -1
                rows: root.vertical ? -1 : 1
                flow: root.vertical ? GridLayout.TopToBottom : GridLayout.LeftToRight
                columnSpacing: Shared.DesktopStyle.px(6)
                rowSpacing: Shared.DesktopStyle.px(6)
                Seg {
                    id: trayToggle
                    Layout.alignment: Qt.AlignCenter
                    visible: !root.pinnedTrayOnly
                    glyph: root.vertical ? (trayState.shown ? "\u{F0143}" : "\u{F0140}") : (trayState.shown ? "\u{F0142}" : "\u{F0141}")
                    tint: Colors.muted
                    label: root.showName ? "Tray" : ""
                    toolTip: (trayState.shown ? "Hide tray" : "Show tray") + " · Right-click to manage" + trayView.hint
                    wheelEnabled: trayView.interactive
                    onWheel: steps => trayView.browse(steps * root.slotHeight)
                    onClicked: { trayOptions.dismiss(); trayState.shown = !trayState.shown }
                    onRightClicked: trayOptions.togglePinned()
                }
                Repeater {
                    model: SystemTray.items.values
                    delegate: trayDelegate
                }
            }
            PersistentProperties {
                id: trayState
                reloadableId: "compactTrayState-" + (root.bar?.screen?.name || "main")
                property bool shown: false
            }
            BarPopup {
                id: trayOptions
                anchorItem: trayToggle
                barWindow: root.bar
                hoverOpens: false
                cardWidth: Shared.DesktopStyle.cardNarrow
                RowLayout {
                    Layout.fillWidth: true
                    UiLabel { text: "System tray"; font.weight: Font.DemiBold; Layout.fillWidth: true }
                    UiButton {
                        text: "Close"
                        Accessible.name: "Close tray settings"
                        onClicked: trayOptions.dismiss()
                    }
                }
                UiLabel {
                    Layout.fillWidth: true
                    color: Colors.muted
                    font.pixelSize: Shared.DesktopStyle.textSmall
                    text: SystemTray.items.values.length ? "Click an app to cycle between normal, pinned and hidden."
                        : "No apps in the system tray."
                }
                Flickable {
                    id: trayList
                    visible: trayRows.count > 0
                    Layout.fillWidth: true
                    implicitHeight: Math.min(contentHeight, Math.max(Shared.DesktopStyle.controlHeight,
                        trayOptions.viewBottom - trayOptions.viewTop - Shared.DesktopStyle.px(160)))
                    contentWidth: width
                    contentHeight: trayChoices.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    Controls.ScrollBar.vertical: Controls.ScrollBar {}
                    ColumnLayout {
                        id: trayChoices
                        width: parent.width
                        spacing: Shared.DesktopStyle.gapHair
                        Repeater {
                            id: trayRows
                            model: trayOptions.opened || trayOptions.visible ? SystemTray.items.values : []
                            DropdownRow {
                                required property var modelData
                                Layout.preferredHeight: Shared.DesktopStyle.touchTarget
                                label: modelData.title || modelData.id || "Tray item"
                                detail: ShellPrefs.trayMode(modelData)
                                enabled: !!ShellPrefs.trayId(modelData)
                                onClicked: ShellPrefs.nextTrayMode(modelData)
                            }
                        }
                    }
                }
            }
            Component {
                id: trayDelegate
                Item {
                    id: trayIcon
                    Layout.alignment: Qt.AlignCenter
                    required property var modelData
                    readonly property string trayMode: ShellPrefs.trayMode(modelData)
                    visible: trayMode === "pinned" || (!root.pinnedTrayOnly && trayState.shown && trayMode === "normal")
                    readonly property int iconSize: Math.max(Shared.DesktopStyle.iconSmall, Colors.fontSize + Shared.DesktopStyle.gapHair)
                    implicitWidth: iconSize + Shared.DesktopStyle.space1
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
                    ApplicationIcon {
                        id: traySymbol
                        visible: hasSymbol
                        anchors.centerIn: parent
                        appClass: trayIcon.modelData.id || ""
                        glyph: trayIcon.glyph
                        glyphColor: trayMenu.open && trayMenu.item === trayIcon.modelData ? Colors.bright : Colors.foreground
                        iconSize: Math.round(trayIcon.iconSize / foundScale)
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
                        text: (trayIcon.modelData.tooltipTitle || trayIcon.modelData.title || "") + trayView.hint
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
                        onWheel: w => {
                            if (trayView.interactive && (w.modifiers & Qt.ShiftModifier)) {
                                trayView.browse((w.angleDelta.y || w.angleDelta.x) * root.slotHeight / 120)
                                return
                            }
                            trayIcon.modelData.scroll(Math.round(w.angleDelta.y / 120), false)
                        }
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
            readonly property bool wired: links.some(c => c.type === "ethernet" || c.type === "802-3-ethernet")
            readonly property bool wireless: links.some(c => c.type === "wifi" || c.type === "802-11-wireless")
            readonly property string status: wired ? "LAN" : wireless ? "Wi-Fi"
                : ({full: "Connected", portal: "Sign-in required", limited: "Limited", none: "Offline"})[DesktopData.network.connectivity] || "Network"
            glyph: wired ? "\u{F0200}" : wireless ? "\u{F05A9}" : "\u{F05AA}"
            label: root.iconOnly || ((wired || wireless) && !root.showName) ? "" : status
            Accessible.name: "Network · " + status
            tint: DesktopData.activeVpns.length ? Colors.accent : Colors.foreground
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
    component BatteryButton: Seg {
        id: batteryButton
        onClicked: powerPopup.togglePinned()
        BarPopup {
            id: powerPopup
            anchorItem: batteryButton; barWindow: root.bar
            triggerHovered: batteryButton.hovered
            PowerCard {
                opened: powerPopup.opened
                Layout.fillWidth: true
                onDetailsRequested: { root.bar.openPanel("power") }
            }
        }
    }
    Component {
        id: draw
        BatteryButton {
            readonly property string watts: root.shown ? root.drawBattery.watts.toFixed(1) + " W" : ""
            glyph: "\u{F0241}"
            tabular: true
            label: root.iconOnly ? "" : watts
            toolTip: "Battery draw · " + watts
        }
    }
    Component {
        id: battery
        BatteryButton {
            id: batterySeg
            readonly property var battery: (DesktopData.controls.laptop || {}).battery
            readonly property var info: Battery.iconState(battery)
            readonly property color groundColor: root.bar && root.bar.barSurface !== undefined
                ? root.bar.barSurface
                : root.bar && root.bar.panelBase !== undefined
                    ? root.bar.panelBase
                    : !ShellLayout.isDock && !ShellLayout.isBeos && !ShellLayout.isPlasma
                        ? ShellLayout.groupSurface(batterySeg.accentGroup)
                        : ShellLayout.panelSurface
            function readable(c, minRatio) {
                const ground = batterySeg.groundColor
                if (Colors.contrast(c, ground) >= minRatio) return c
                for (let step = 1; step <= 10; step++) {
                    const candidate = Colors.mix(c, Colors.foreground, step / 10)
                    if (Colors.contrast(candidate, ground) >= minRatio) return candidate
                }
                return Colors.best([Colors.foreground, Colors.bright, Colors.background], ground)
            }
            readonly property color fillColor: info.level === "charging" ? readable(Colors.green, 3.0)
                : info.level === "low" ? readable(Colors.red, 3.0)
                : info.level === "warn" ? readable(Colors.yellow, 3.0)
                : batterySeg.glyphColor
            readonly property color shellColor: info.level === "normal" ? Qt.alpha(batterySeg.glyphColor, 0.72) : fillColor
            label: root.iconOnly || !DesktopData.batteryPercent ? "" : info.label
            toolTip: info.label + " · Right-click to " + (DesktopData.batteryPercent ? "hide" : "show") + " percentage"
            onRightClicked: DesktopData.batteryPercent = !DesktopData.batteryPercent
            tabular: true
            tint: info.level === "low" ? readable(Colors.red, 4.5)
                : info.level === "warn" ? readable(Colors.yellow, 4.5)
                : Colors.foreground
            preserveTint: info.level === "low" || info.level === "warn"
            iconComponent: Component {
                GridLayout {
                    columns: root.vertical ? 1 : 2
                    rowSpacing: Shared.DesktopStyle.px(1)
                    columnSpacing: Shared.DesktopStyle.px(2)
                    Item {
                        Layout.alignment: Qt.AlignHCenter | Qt.AlignVCenter
                        implicitWidth: shell.width + Shared.DesktopStyle.px(1) + nub.width
                        implicitHeight: shell.height
                        Rectangle {
                            id: shell
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            width: Shared.DesktopStyle.px(22)
                            height: Shared.DesktopStyle.px(12)
                            radius: width * 0.14
                            color: "transparent"
                            border.width: 1
                            border.color: batterySeg.shellColor
                            Item {
                                id: track
                                anchors.fill: parent
                                anchors.margins: Shared.DesktopStyle.gapHair
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    width: batterySeg.info.valid && batterySeg.info.fraction > 0
                                        ? Math.max(1, track.width * batterySeg.info.fraction)
                                        : 0
                                    radius: shell.width * 0.06
                                    color: batterySeg.fillColor
                                    Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.glide; easing.type: Easing.OutCubic } }
                                    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.control } }
                                }
                            }
                        }
                        Rectangle {
                            id: nub
                            anchors.left: shell.right
                            anchors.leftMargin: Shared.DesktopStyle.px(1)
                            anchors.verticalCenter: shell.verticalCenter
                            width: Shared.DesktopStyle.gapHair
                            height: Shared.DesktopStyle.px(5)
                            radius: width / 2
                            color: batterySeg.shellColor
                        }
                    }
                    UiIcon {
                        visible: batterySeg.info.charging
                        Layout.alignment: Qt.AlignHCenter | Qt.AlignVCenter
                        text: "\u{F140B}"
                        size: Shared.DesktopStyle.textSmall
                        color: batterySeg.fillColor
                    }
                }
            }
        }
    }

    Component {
        id: displays
        Seg {
            glyph: "\u{F0379}"
            label: root.iconOnly ? "" : String(root.workDisplayCount)
            tint: Colors.accent
            toolTip: root.workDisplayCount + " displays · Click to switch · Right-click for settings"
            onClicked: DesktopData.displaySwitcherToggleRequested()
            onRightClicked: root.bar.openPanel("displays")
        }
    }

    Component {
        id: recording
        Seg {
            glyph: "\u{F0EC3}"
            tint: Colors.red
            label: root.showName ? "Recording" : ""
            toolTip: "Stop recording"
            preserveTint: true
            onClicked: StatusState.stopRecording()
        }
    }
    Component {
        id: awake
        Seg {
            glyph: "\u{F06CA}"
            label: root.showName ? "Awake" : ""
            toolTip: "Keep awake"
            tint: Colors.accent
            onClicked: StatusState.toggleAwake()
        }
    }

    Component {
        id: capture
        Seg {
            id: captureSeg
            readonly property var cap: DesktopData.controls.capture || ({ mode: "region", key: "SUPER+SHIFT+S" })
            glyph: cap.mode === "video" ? "\u{F0BDC}" : cap.mode === "screen" ? "\u{F0E51}" : "\u{F0D5D}"
            tint: DesktopData.webcamActive ? Colors.statusWarning : captureMenu.open ? Colors.accent : Colors.foreground
            label: root.iconOnly ? "" : DesktopData.webcamActive ? "CAM" : root.showName ? "Capture" : ""
            preserveTint: DesktopData.webcamActive
            badge: root.iconOnly && DesktopData.webcamActive ? Colors.statusWarning : "transparent"
            toolTip: captureMenu.open ? "" : (DesktopData.webcamActive ? "Webcam active · " : "") + "Capture · " + ({ region: "area or window", screen: "whole screen", video: "video" })[cap.mode]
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
                DropdownRow { glyph: "\u{F0BDC}"; label: "Video recording"; current: captureMenu.cap.mode === "video"; detail: current ? "\u{F012C}" : ""; onClicked: captureMenu.pick("mode", "video") }
                DropdownRow { header: true; label: "Options" }
                DropdownRow { glyph: captureMenu.cap.audio === "yes" ? "\u{F0132}" : "\u{F0131}"; label: "Record system audio"; current: captureMenu.cap.audio === "yes"; onClicked: captureMenu.flip("audio") }
                DropdownRow { glyph: captureMenu.cap.mic === "yes" ? "\u{F0132}" : "\u{F0131}"; label: "Record microphone"; current: captureMenu.cap.mic === "yes"; onClicked: captureMenu.flip("mic") }
                DropdownRow { glyph: captureMenu.cap.pointer === "yes" ? "\u{F0132}" : "\u{F0131}"; label: "Show pointer"; current: captureMenu.cap.pointer === "yes"; onClicked: captureMenu.flip("pointer") }
                DropdownRow { glyph: captureMenu.cap.backdrop === "yes" ? "\u{F0132}" : "\u{F0131}"; label: "Styled backdrop"; current: captureMenu.cap.backdrop === "yes"; onClicked: captureMenu.flip("backdrop") }
                DropdownRow { header: true; label: "Now" }
                DropdownRow {
                    glyph: StatusState.recording ? "\u{F0667}" : "\u{F0D5D}"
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
                    glyph: "\u{F020B}"
                    label: "Pick colour"
                    detail: "Super+Print"
                    onClicked: { captureMenu.open = false; Hypr.exec("sh -c 'sleep 0.2; exec " + StatusState.scripts + "capture.sh colour'") }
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
            glyph: input && !input.muted ? "\u{F036E}" : "\u{F036D}"
            tint: !input ? Colors.muted : input.muted ? Colors.foreground : Colors.accent
            label: root.showName ? (!input ? "No mic" : input.muted ? "Muted" : "Mic on") : ""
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
        Seg {
            id: notificationSeg
            label: root.showName ? (DesktopData.controls.dnd ? "DND" : "Notifications") : ""
            Accessible.name: DesktopData.controls.dnd ? "Notifications · Do not disturb" : "Notifications"
            glyph: DesktopData.controls.dnd ? "\u{F0A91}" : "\u{F009C}"
            badge: DesktopData.unreadCount > 0 ? (DesktopData.controls.dnd ? Colors.muted : Colors.statusUrgent)
                : DesktopData.notifications.degraded ? Colors.statusWarning : "transparent"
            tint: DesktopData.controls.dnd ? Colors.muted : Colors.foreground
            onClicked: { notificationPopup.dismiss(); root.bar.openPanel("notifications") }
            BarPopup {
                id: notificationPopup
                anchorItem: notificationSeg; barWindow: root.bar
                triggerHovered: notificationSeg.hovered && !DesktopData.notificationsOpen
                cardWidth: Shared.DesktopStyle.cardDefault
                NotificationCard { Layout.fillWidth: true; onDetailsRequested: root.bar.openPanel("notifications") }
            }
        }
    }
    Component {
        id: volume
        Seg {
            id: volSeg
            readonly property var sink: Pipewire.defaultAudioSink
            readonly property var audio: sink ? sink.audio : null
            glyph: audio && audio.muted ? "\u{F075F}" : "\u{F057E}"
            label: root.iconOnly ? "" : (audio ? Math.round(audio.volume * 100) + "%" : "--")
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
            label: Qt.formatDateTime(systemClock.date, ShellPrefs.clockFormat)
            onClicked: calendarPopup.togglePinned()
            onRightClicked: ShellPrefs.nextClock()
            SystemClock { id: systemClock; precision: ShellPrefs.clockFormat.includes("ss") ? SystemClock.Seconds : SystemClock.Minutes }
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
            label: root.showName ? "Controls" : ""
            glyph: "\u{F062E}"
            toolTip: "Control Center · " + (DesktopData.controls.mode || "normal") + " · Super+Ctrl+C"
            tint: (DesktopData.controls.mode || "normal") === "normal" ? Colors.foreground : Colors.accent
            onClicked: controlCenter.togglePinned()
            readonly property bool primary: !ShellLayout.isLagoon && root.visible && root.bar.screen === Shared.Screens.main
            property bool primaryCounted: false
            function syncPrimary() {
                if (primaryCounted === primary) return
                primaryCounted = primary
                ControlCenterState.chips += primaryCounted ? 1 : -1
            }
            onPrimaryChanged: syncPrimary()
            Component.onCompleted: syncPrimary()
            Component.onDestruction: if (primaryCounted) { primaryCounted = false; ControlCenterState.chips -= 1 }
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
                    heightLimit: Math.max(Shared.DesktopStyle.tileHeight * 2,
                        (root.bar.screen ? root.bar.screen.height : Shared.DesktopStyle.px(720))
                        - (root.bar.vertical ? Shared.DesktopStyle.space4 : root.bar.height)
                        - PanelStyle.outerGap - Shared.DesktopStyle.px(50))
                    onSettingsRequested: page => { controlCenter.dismiss(); root.bar.openPanel(page || "controls") }
                }
            }
        }
    }
}
