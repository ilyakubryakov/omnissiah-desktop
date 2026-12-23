pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Templates as T
import Quickshell
import Quickshell.Bluetooth
import "../shared" as Shared
import "DeviceLogic.js" as Devices

// The desktop tile and the small round Island button share their actions.
T.AbstractButton {
    id: tile
    required property string actionId
    property bool round: false
    property bool preview: false
    signal openPanel(string page)
    readonly property string tileId: actionId === "game" && Sys.laptop ? "work" : actionId
    readonly property var primary: {
        if (tileId !== "network") return null
        const network = DesktopData.controls.network
        return network?.links?.find(link => link.device === network.primary)
    }
    readonly property var adapter: tileId === "bluetooth" ? Bluetooth.defaultAdapter : null
    readonly property bool lit: {
        switch (tileId) {
        case "network": return !!primary
        case "bluetooth": return !!adapter?.enabled
        case "awake": return StatusState.awake
        case "microphone": return !!Shared.AudioState.input && !Shared.AudioState.input.muted
        case "game": case "work": return Shared.StationMode.mode === tileId
        case "dark": return Colors.luminance(Colors.background) < Colors.luminance(Colors.foreground)
        case "capture": return false
        default: return !!DesktopData.controls[tileId]
        }
    }
    readonly property var spec: ({
        network: [round && primary?.name || "Network", "\u{F059F}"],
        bluetooth: ["Bluetooth", "\u{F00AF}"],
        dnd: [round ? "Do not disturb" : "Focus", "\u{F0376}"],
        nightlight: ["Night light", "\u{F0594}"],
        awake: [round ? "Awake" : "Keep awake", "\u{F0176}"],
        game: [round ? "Game" : "Game mode", "\u{F0296}"],
        work: [round ? "Work" : "Work mode", "\u{F00D6}"],
        microphone: ["Microphone", lit ? "\u{F036C}" : "\u{F036D}"],
        dark: [round ? "Dark" : "Dark mode", "\u{F025A}"],
        capture: ["Capture", "\u{F0D5D}"]
    })[tileId]
    readonly property string detail: {
        if (tileId === "network") return primary?.name || "Connections"
        if (tileId === "bluetooth") {
            if (!adapter) return "No adapter"
            const device = Devices.btList(adapter).find(row => row.connected)
            if (device) return device.label
        }
        if (tileId === "microphone" && !Shared.AudioState.input) return "No device"
        if (tileId === "capture") return "Select area"
        if (confirmMode.running) return "Click again"
        return lit ? "On" : "Off"
    }

    // Starting Game mode can close applications. Require an explicit second
    // press and never replace an active call, music or work session from here.
    Timer { id: confirmMode; interval: 4000 }
    Timer { id: doubleClickGuard; interval: Math.max(600, Qt.styleHints.mouseDoubleClickInterval) }
    onVisibleChanged: if (!visible) confirmMode.stop()
    Keys.onReturnPressed: event => { if (!event.isAutoRepeat && enabled) clicked() }
    Keys.onEnterPressed: event => { if (!event.isAutoRepeat && enabled) clicked() }
    onClicked: {
        switch (tileId) {
        case "network": openPanel("network"); break
        case "bluetooth": if (adapter) adapter.enabled = !adapter.enabled; break
        case "microphone": {
            const input = Shared.AudioState.input
            if (input) input.muted = !input.muted
            break
        }
        case "awake": DesktopData.act("keep-awake"); break
        case "dark": Quickshell.execDetached(["oninix-theme-schedule", "--toggle"]); break
        case "capture":
            StatusState.captureAfterClose("region")
            PopupState.close()
            break
        case "game": case "work":
            if (!lit && Shared.StationMode.mode !== "normal") openPanel("modes")
            else if (!lit && tileId === "game" && !confirmMode.running) {
                confirmMode.start()
                doubleClickGuard.restart()
            } else if (!doubleClickGuard.running) {
                confirmMode.stop()
                DesktopData.act("mode", [lit ? "normal" : tileId, "--if-current", Shared.StationMode.mode])
            }
            break
        default: DesktopData.act(tileId)
        }
    }
    enabled: tileId === "network" || tileId === "capture"
        || (tileId === "microphone" ? !!Shared.AudioState.input
            : tileId === "bluetooth" ? !!adapter : !DesktopData.busy)
    text: confirmMode.running ? "Confirm game" : spec[0]
    Accessible.name: (tileId === "dnd" ? "Do not disturb" : text) + ", " + detail
    hoverEnabled: true
    implicitHeight: Shared.DesktopStyle.px(round ? 70 : 46)
    opacity: enabled || preview ? 1 : Shared.DesktopStyle.disabledOpacity
    background: Rectangle {
        radius: Shared.DesktopStyle.radiusControl
        color: tile.down ? Colors.statePressed : tile.hovered ? Qt.alpha(Colors.foreground, 0.13)
            : tile.round ? "transparent" : Colors.controlFill
        border.color: tile.visualFocus ? Colors.accent : "transparent"
        border.width: Shared.DesktopStyle.focusWidth
    }
    contentItem: Item {
        Rectangle {
            id: disc
            width: Shared.DesktopStyle.px(tile.round ? 44 : 34)
            height: width
            radius: width / 2
            x: tile.round ? (parent.width - width) / 2 : Shared.DesktopStyle.px(6)
            y: tile.round ? Shared.DesktopStyle.space1 : (parent.height - height) / 2
            color: tile.lit ? Colors.accent : Colors.controlFill
            Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.control } }
            UiIcon {
                anchors.centerIn: parent
                text: tile.spec[1]
                size: tile.round ? Shared.DesktopStyle.iconMedium : Shared.DesktopStyle.iconSmall
                color: tile.lit ? Colors.onAccent : Colors.foreground
            }
        }
        Column {
            x: tile.round ? 0 : disc.x + disc.width + Shared.DesktopStyle.space2
            y: tile.round ? disc.y + disc.height + Shared.DesktopStyle.space1 : (parent.height - height) / 2
            width: Math.max(0, parent.width - x - (tile.round ? 0 : Shared.DesktopStyle.space1))
            UiLabel {
                width: parent.width
                text: tile.text
                color: confirmMode.running ? Colors.statusWarning : Colors.foreground
                font.pixelSize: tile.round ? Shared.DesktopStyle.textMicro : Shared.DesktopStyle.textSmall
                horizontalAlignment: tile.round ? Text.AlignHCenter : Text.AlignLeft
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
            UiLabel {
                visible: !tile.round
                width: parent.width
                text: tile.detail
                color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.textCaption
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
        }
    }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
