pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import Quickshell
import Quickshell.Bluetooth
import Quickshell.Services.Pipewire
import "DeviceLogic.js" as Devices
import "../shared" as Shared

ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.space6
    property string tab: "network"
    readonly property bool awaitingWifiFrame: visible && tab === "network" && DesktopData.networkOpen
        && !DesktopData.wifiFrameReady && Shared.PowerState.screenOn
    readonly property var pageWindow: Window.window
    function requestWifiFrame() { if (awaitingWifiFrame && pageWindow) pageWindow.update() }
    onAwaitingWifiFrameChanged: Qt.callLater(requestWifiFrame)
    onPageWindowChanged: Qt.callLater(requestWifiFrame)
    Connections {
        target: root.pageWindow
        enabled: root.awaitingWifiFrame
        function onFrameSwapped() { if (root.awaitingWifiFrame) DesktopData.wifiShown() }
    }
    onTabChanged: if (tab !== "network") DesktopData.askSsid = ""
    focus: true
    Keys.onPressed: event => {
        if (!visible || tab !== "network" || !DesktopData.networkOpen || DesktopData.askSsid ||
            DesktopData.busy || DesktopData.joining || !DesktopData.wifi.device ||
            event.isAutoRepeat) return
        if (event.key === Qt.Key_R && event.modifiers === Qt.NoModifier && DesktopData.wifi.enabled && !DesktopData.scanning)
            DesktopData.scanWifi()
        else if (event.key === Qt.Key_W && event.modifiers === (DesktopData.wifi.enabled ? Qt.ShiftModifier : Qt.NoModifier))
            DesktopData.act("wifi-radio", [DesktopData.wifi.enabled ? "off" : "on"])
        else return
        event.accepted = true
    }
    readonly property bool laptop: Quickshell.env("ONINIX_LAPTOP") === "1"
    readonly property var wired: (DesktopData.network.links || []).filter(c => c.type === "ethernet")
    readonly property var adapter: Bluetooth.defaultAdapter
    readonly property bool usable: !!adapter && adapter.enabled
    readonly property var devices: Devices.btList(adapter)
    readonly property var paired: devices.filter(d => d.paired || d.connected)
    readonly property var nearby: usable && adapter.discovering ? devices.filter(d => !d.paired && !d.connected) : []
    property var pending: ({})
    property string btError: ""
    readonly property bool ownsScan: DesktopData.scanOwner === root
    readonly property bool bluetoothOpen: visible && tab === "bluetooth" && DesktopData.networkOpen && usable
    onBluetoothOpenChanged: {
        if (!bluetoothOpen && ownsScan) DesktopData.stopBluetoothScan(root)
        if (bluetoothOpen && DesktopData.scanOwner && DesktopData.scanAdapter === adapter) DesktopData.scanOwner = root
    }
    onAdapterChanged: {
        pending = ({})
        if (ownsScan) DesktopData.stopBluetoothScan(root)
    }
    onDevicesChanged: Qt.callLater(checkPending)
    Component.onDestruction: if (ownsScan) DesktopData.stopBluetoothScan(root)
    Timer {
        interval: 1000
        repeat: true
        running: Object.keys(root.pending).length > 0
        onTriggered: root.checkPending()
    }

    function launch(command) { Qt.callLater(() => Quickshell.execDetached(["oninix-app", ...command])) }
    function signalGlyph(s) {
        return s >= 75 ? "\u{F0928}" : s >= 50 ? "\u{F0925}" : s >= 25 ? "\u{F0922}" : "\u{F091F}"
    }
    function btGlyph(icon) {
        const i = icon || ""
        return i.includes("headset") ? "\u{F02CE}" : i.includes("audio") || i.includes("headphone") ? "\u{F02CB}"
            : i.includes("keyboard") ? "\u{F030C}" : i.includes("mouse") ? "\u{F037D}" : i.includes("phone") ? "\u{F011C}"
            : i.includes("gaming") || i.includes("joystick") ? "\u{F0297}" : "\u{F00AF}"
    }
    function begin(row, action) {
        const d = Devices.btDevice(adapter, row)
        if (!d || pending[row.key]) return
        btError = ""
        const next = Object.assign({}, pending)
        next[row.key] = {action: action, until: Date.now() + (action === "pair" ? 60000 : 20000)}
        pending = next
        if (action === "pair") d.pair()
        else if (action === "forget") d.forget()
        else d.connected = action === "connect"
    }
    function checkPending() {
        for (const key of Object.keys(pending)) {
            const job = pending[key]
            const row = devices.find(d => d.key === key)
            const done = Devices.btDone(job.action, row)
            if (!done && Date.now() < job.until) continue
            const next = Object.assign({}, pending)
            delete next[key]
            pending = next
            if (!done) btError = "Bluetooth " + job.action + " timed out. Try again."
            else if (job.action === "pair") {
                const d = Devices.btDevice(adapter, row)
                if (d) {
                    d.trusted = true
                    if (!d.connected) begin(row, "connect")
                }
            }
        }
    }
    function headset(row) {
        return row.connected && Shared.StationMode.mode === "normal"
            ? Devices.headset(Pipewire.nodes.values, row.address) : null
    }
    function useHeadset(row) {
        const sink = headset(row)
        if (sink && Devices.btDevice(adapter, row)) Pipewire.preferredDefaultAudioSink = sink
    }

    readonly property var targetTabs: ({
        "Wi-Fi": "network", "Wired": "network", "Advanced network settings": "network",
        "VPN": "vpn", "Bluetooth": "bluetooth"
    })
    function reveal(target) {
        const tab = targetTabs[target]
        if (!tab || root.tab === tab) return false
        root.tab = tab
        return true
    }

    component Glyph: Text {
        font.family: Colors.iconFont
        font.pixelSize: Shared.DesktopStyle.px(16)
        horizontalAlignment: Text.AlignHCenter
        Layout.preferredWidth: Shared.DesktopStyle.px(22)
        color: Colors.muted
    }
    component ClickRow: Item {
        id: click
        property bool stacked: false
        property alias title: inner.title
        property alias subtitle: inner.subtitle
        default property alias control: inner.control
        property bool clickable: true
        readonly property bool hovered: rowHover.hovered
        signal clicked()
        Layout.fillWidth: true
        implicitHeight: inner.implicitHeight
        readonly property bool first: {
            const kids = parent ? parent.children : []
            for (let i = 0; i < kids.length; i++) if (kids[i].visible && ("stacked" in kids[i])) return kids[i] === click
            return true
        }
        HoverHandler { id: rowHover }
        Rectangle {
            anchors { fill: parent; margins: Shared.DesktopStyle.space1 }
            radius: Shared.DesktopStyle.radiusSmall
            color: Qt.alpha(Colors.selection, 0.5)
            visible: rowHover.hovered && click.clickable
        }
        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: click.clickable ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: if (click.clickable) click.clicked()
        }
        SettingsRow { id: inner; anchors.fill: parent }
        Rectangle {
            visible: !click.first
            anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: Shared.DesktopStyle.space4; rightMargin: Shared.DesktopStyle.space4 }
            height: 1; color: Colors.selection
        }
    }

    Segmented {
        Layout.alignment: Qt.AlignHCenter
        model: [{id: "network", title: "Wi-Fi & wired"}, {id: "vpn", title: "VPN"}, {id: "bluetooth", title: "Bluetooth"}]
        current: root.tab
        onChosen: id => root.tab = id
    }

    SettingsGroup {
        visible: root.tab === "network" && DesktopData.networkManager && !!DesktopData.wifi.device
        title: "Wi-Fi"
        SettingsRow {
            title: "Wi-Fi"
            subtitle: DesktopData.wifi.enabled ? "R · Scan    Shift+W · Turn off" : "Wi-Fi is off    W · Turn on"
            UiButton {
                glyph: "\u{F0450}"
                text: DesktopData.scanning ? "Scanning…" : "Scan"
                enabled: DesktopData.wifi.enabled && !DesktopData.scanning && !DesktopData.busy
                onClicked: DesktopData.scanWifi()
            }
            UiSwitch {
                name: "Wi-Fi"
                checked: !!DesktopData.wifi.enabled
                enabled: !DesktopData.busy
                onToggled: on => { if (on !== checked) DesktopData.act("wifi-radio", [on ? "on" : "off"]) }
            }
        }
        SettingsRow {
            visible: DesktopData.wifiError !== ""
            stacked: true
            UiLabel { Layout.fillWidth: true; text: DesktopData.wifiError; color: Colors.red }
        }
        SettingsRow {
            visible: DesktopData.askSsid !== ""
            title: "Password for " + DesktopData.askSsid
            TextField {
                id: wifiPassword
                Layout.preferredWidth: Shared.DesktopStyle.px(220)
                echoMode: TextInput.Password
                placeholderText: "Password"
                color: Colors.foreground
                placeholderTextColor: Colors.muted
                font.family: Colors.textFont
                background: Rectangle { radius: Shared.DesktopStyle.radiusSmall; color: Colors.background; border.width: 1; border.color: wifiPassword.activeFocus ? Colors.accent : Colors.selection }
                onVisibleChanged: { text = ""; if (visible) forceActiveFocus() }
                onAccepted: if (text.length >= 8) DesktopData.connectWifi(DesktopData.askSsid, text, DesktopData.askUuid, "password")
                Keys.onEscapePressed: DesktopData.askSsid = ""
            }
            UiButton {
                text: "Join"
                enabled: wifiPassword.text.length >= 8
                onClicked: DesktopData.connectWifi(DesktopData.askSsid, wifiPassword.text, DesktopData.askUuid, "password")
            }
            UiButton {
                text: "Cancel"
                onClicked: DesktopData.askSsid = ""
            }
        }
        Repeater {
            model: DesktopData.wifi.enabled ? DesktopData.wifi.networks : []
            ClickRow {
                id: net
                required property var modelData
                readonly property bool secured: !["open", "owe"].includes(modelData.auth)
                readonly property int prio: typeof modelData.priority === "number" ? modelData.priority : 0
                clickable: !modelData.active && !DesktopData.askSsid && !DesktopData.joining
                title: modelData.ssid
                subtitle: DesktopData.joining === modelData.ssid ? "Connecting…"
                    : modelData.active ? (net.prio !== 0 ? "Connected · priority " + net.prio : "Connected")
                    : modelData.known ? (net.prio !== 0 ? "Saved · priority " + net.prio : "Saved")
                    : modelData.auth === "owe" ? "Enhanced Open" : modelData.auth === "other" ? "Use Network settings" : ""
                onClicked: {
                    if (net.modelData.active || DesktopData.joining !== "") return
                    if (net.modelData.auth === "password" && !net.modelData.known) {
                        DesktopData.askUuid = ""
                        DesktopData.askSsid = net.modelData.ssid
                    } else DesktopData.connectWifi(net.modelData.ssid, "", net.modelData.known, net.modelData.auth)
                }
                RowLayout {
                    visible: !!net.modelData.known && net.hovered
                    spacing: Shared.DesktopStyle.space1
                    UiButton {
                        glyph: "\u{F0374}"
                        implicitHeight: Shared.DesktopStyle.px(28)
                        enabled: !DesktopData.busy && net.prio > -999
                        Accessible.name: "Lower autoconnect priority for " + net.modelData.ssid
                        onClicked: DesktopData.act("wifi-priority", [net.modelData.known, String(Math.max(-999, Math.min(999, net.prio - 10)))])
                    }
                    UiLabel {
                        text: String(net.prio)
                        font.pixelSize: Shared.DesktopStyle.textCaption
                        font.features: ({ "tnum": 1 })
                        color: net.prio !== 0 ? Colors.accent : Colors.muted
                    }
                    UiButton {
                        glyph: "\u{F0415}"
                        implicitHeight: Shared.DesktopStyle.px(28)
                        enabled: !DesktopData.busy && net.prio < 999
                        Accessible.name: "Raise autoconnect priority for " + net.modelData.ssid
                        onClicked: DesktopData.act("wifi-priority", [net.modelData.known, String(Math.max(-999, Math.min(999, net.prio + 10)))])
                    }
                }
                UiButton {
                    visible: !!net.modelData.known && !net.modelData.active && net.hovered
                    text: "Forget"
                    danger: true
                    implicitHeight: Shared.DesktopStyle.px(28)
                    enabled: !DesktopData.busy
                    onClicked: DesktopData.act("wifi-forget", [net.modelData.known])
                }
                Glyph { visible: net.secured; text: "\u{F033E}"; font.pixelSize: Shared.DesktopStyle.iconSmall }
                Glyph {
                    text: root.signalGlyph(net.modelData.signal)
                    font.pixelSize: Shared.DesktopStyle.iconMedium
                    color: net.modelData.active || DesktopData.joining === net.modelData.ssid ? Colors.accent : Colors.foreground
                }
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "network" && (!root.laptop || root.wired.length > 0)
        title: "Wired"
        SettingsRow {
            title: "Wired"
            subtitle: root.wired.length ? root.wired.map(c => c.name).join(", ") + " · connected" : "Disconnected"
            Glyph { text: "\u{F0200}"; font.pixelSize: Shared.DesktopStyle.iconMedium; color: root.wired.length ? Colors.accent : Colors.muted }
        }
    }

    SettingsGroup {
        visible: root.tab === "network"
        SettingsRow {
            id: dnsRow
            readonly property var network: DesktopData.network
            readonly property var primary: (network.links || []).find(link => link.device === network.primary) || ({})
            title: "DNS provider"
            subtitle: ((primary.dns || []).join(", ") || "Unavailable") + " · applies to " + (primary.name || "the active connection")
            Repeater {
                model: [{id: "dhcp", label: "DHCP"}, {id: "cloudflare", label: "Cloudflare"}, {id: "google", label: "Google"}]
                UiButton {
                    required property var modelData
                    size: "small"; text: modelData.label
                    Accessible.name: "Use " + modelData.label + " DNS"
                    enabled: !!dnsRow.primary.uuid && !DesktopData.busy
                    onClicked: DesktopData.act("network-dns", [modelData.id, dnsRow.primary.uuid])
                }
            }
        }
        SettingsRow {
            title: "Advanced network settings"
            subtitle: "Profiles, addresses and DNS in the connection editor"
            UiButton { glyph: "\u{F0493}"; text: "Open"; onClicked: root.launch(["nm-connection-editor"]) }
        }
    }

    ConnectionRequest {
        id: importer
        command: ["oninix-vpn-import"]
        property string message: ""
        property bool failed: false
        property bool uncertain: false
        onFinished: reply => {
            failed = !!reply.error
            uncertain = reply.uncertain === true
            message = reply.error || "Profile saved for this user. Auto-connect is off."
            DesktopData.refresh()
        }
    }
    function chooseVpn(kind) {
        if (DesktopData.busy || importer.busy || DesktopData.choosingFile) return
        importer.message = ""
        vpnFile.kind = kind
        DesktopData.choosingFile = true
        vpnFile.open()
        if (!vpnFile.visible) {
            DesktopData.choosingFile = false
            importer.failed = true
            importer.uncertain = false
            importer.message = "Could not open the file picker."
        }
    }
    FileDialog {
        id: vpnFile
        property string kind: "openvpn"
        readonly property bool wireguard: kind === "wireguard"
        title: wireguard ? "Import WireGuard profile" : "Import OpenVPN profile"
        nameFilters: wireguard ? ["WireGuard (*.conf)"] : ["OpenVPN (*.ovpn *.conf)"]
        fileMode: FileDialog.OpenFile
        onAccepted: {
            DesktopData.choosingFile = false
            importer.send({kind: kind, url: String(selectedFile)})
        }
        onRejected: DesktopData.choosingFile = false
        Component.onDestruction: if (visible) DesktopData.choosingFile = false
    }
    SettingsGroup {
        visible: root.tab === "vpn"
        title: "VPN"
        footer: "Sign in connects with a terminal prompt. The OpenVPN plugin may extract certificates and keys, even if saving fails."
        SettingsRow {
            title: "Add a VPN"
            stacked: true
            subtitle: "Import trusted files only. Imported profiles stay disconnected. Keep referenced certificates in place. For manual setup, turn off auto-connect before saving."
            Flow {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space2
                enabled: DesktopData.networkManager && !DesktopData.busy && !importer.busy && !DesktopData.choosingFile
                UiButton { text: "Import OpenVPN"; onClicked: root.chooseVpn("openvpn") }
                UiButton { text: "Import WireGuard"; onClicked: root.chooseVpn("wireguard") }
                UiButton { text: "New connection…"; onClicked: root.launch(["nm-connection-editor", "--create"]) }
            }
        }
        SettingsRow {
            visible: importer.busy || importer.message !== ""
            title: importer.busy ? "Importing VPN…" : importer.uncertain ? "Save not confirmed" : importer.failed ? "Import failed" : "VPN imported"
            subtitle: importer.busy ? "" : importer.message
        }
        SettingsRow {
            visible: !DesktopData.networkManager || DesktopData.controls.vpns === null
            title: "NetworkManager profiles unavailable"
        }
        SettingsRow {
            visible: DesktopData.networkManager && DesktopData.controls.vpns !== null && !DesktopData.vpnProfiles.length
            title: "No VPN profiles"
            subtitle: "Choose an .ovpn file or a WireGuard file such as wg0.conf."
        }
        Repeater {
            model: DesktopData.vpnProfiles
            SettingsRow {
                id: vpn
                required property var modelData
                readonly property bool up: modelData.active === "yes"
                readonly property bool managed: modelData.source === "nm"
                readonly property bool settling: managed && modelData.state === "disconnecting"
                title: modelData.name
                subtitle: (modelData.provider || "System") + " · "
                    + (({connected: "Connected", connecting: "Connecting", disconnecting: "Disconnecting"})[modelData.state] || "Disconnected")
                Glyph { text: "\u{F0582}"; font.pixelSize: Shared.DesktopStyle.iconMedium; color: vpn.up ? Colors.accent : Colors.muted }
                UiButton {
                    visible: vpn.managed
                    text: "Edit…"
                    enabled: !DesktopData.busy && !importer.busy
                    onClicked: root.launch(["nm-connection-editor", "--edit", vpn.modelData.uuid])
                }
                UiButton {
                    visible: vpn.managed && vpn.modelData.state === "disconnected"
                    text: "Sign in…"
                    enabled: !DesktopData.busy && !importer.busy
                    onClicked: DesktopData.act("vpn", [vpn.modelData.id, "ask"])
                }
                UiButton {
                    visible: !vpn.managed || vpn.modelData.type !== "vpn" || vpn.modelData.state !== "disconnected"
                    text: vpn.modelData.state === "disconnected" ? "Connect"
                        : vpn.managed && vpn.modelData.state === "connecting" ? "Cancel" : "Disconnect"
                    enabled: !DesktopData.busy && !importer.busy && !vpn.settling
                    onClicked: DesktopData.act("vpn", vpn.managed ? [vpn.modelData.id, vpn.modelData.state === "disconnected" ? "up" : "down"] : [vpn.modelData.id])
                }
            }
        }
    }
    SettingsGroup {
        visible: root.tab === "bluetooth"
        title: "Bluetooth"
        SettingsRow {
            title: "Bluetooth"
            subtitle: !root.adapter ? "No Bluetooth adapter" : root.adapter.enabled ? "" : "Off"
            UiSwitch {
                visible: !!root.adapter
                name: "Bluetooth"
                checked: root.usable
                onToggled: on => { if (root.adapter) root.adapter.enabled = on }
            }
        }
        SettingsRow {
            visible: root.btError.length > 0
            subtitle: root.btError
        }
        Repeater {
            model: root.paired
            SettingsRow {
                id: bt
                required property var modelData
                readonly property string action: root.pending[modelData.key]?.action || ""
                title: modelData.label
                subtitle: action ? ({connect: "Connecting…", disconnect: "Disconnecting…", forget: "Removing…", pair: "Pairing…"})[action]
                    : (modelData.pairing ? "Pairing…" : !modelData.paired ? "Connected · not paired"
                           : modelData.connected ? "Connected" : "Paired")
                    + (modelData.batteryAvailable ? " · " + Math.round(modelData.battery * 100) + "%" : "")
                UiButton {
                    visible: !!root.headset(bt.modelData) && root.headset(bt.modelData) !== Pipewire.defaultAudioSink
                    text: "Use for audio"
                    enabled: !bt.action
                    onClicked: root.useHeadset(bt.modelData)
                }
                Glyph { text: root.btGlyph(bt.modelData.icon); font.pixelSize: Shared.DesktopStyle.iconMedium; color: bt.modelData.connected ? Colors.accent : Colors.muted }
                UiButton {
                    visible: !bt.modelData.paired
                    enabled: !bt.action && !bt.modelData.pairing
                    text: "Pair"
                    onClicked: root.begin(bt.modelData, "pair")
                }
                UiButton {
                    visible: bt.modelData.paired
                    text: bt.modelData.connected ? "Disconnect" : "Connect"
                    enabled: !bt.action
                    onClicked: root.begin(bt.modelData, bt.modelData.connected ? "disconnect" : "connect")
                }
                UiButton {
                    glyph: "\u{F0A7A}"
                    danger: true
                    Accessible.name: "Forget"
                    enabled: !bt.action
                    onClicked: root.begin(bt.modelData, "forget")
                }
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "bluetooth" && root.usable
        title: "Pair a new device"
        SettingsRow {
            title: root.adapter && root.adapter.discovering ? "Searching for devices…" : "Pair a new device"
            subtitle: root.usable && root.adapter.discovering ? "Put the device into pairing mode. If it asks for confirmation, click the Bluetooth notification." : ""
            UiButton {
                glyph: "\u{F0349}"
                text: root.ownsScan ? "Stop" : root.adapter?.discovering ? "Searching…" : "Search"
                selected: !!root.adapter && root.adapter.discovering
                enabled: root.ownsScan || (!root.adapter?.discovering && !DesktopData.scanAdapter)
                onClicked: root.ownsScan ? DesktopData.stopBluetoothScan(root) : DesktopData.startBluetoothScan(root, root.adapter)
            }
        }
        Repeater {
            model: root.nearby
            SettingsRow {
                id: found
                required property var modelData
                title: modelData.label
                Glyph { text: root.btGlyph(found.modelData.icon); font.pixelSize: Shared.DesktopStyle.iconMedium }
                UiButton {
                    enabled: !found.modelData.pairing && !root.pending[found.modelData.key]
                    text: !enabled ? "Pairing…" : "Pair"
                    onClicked: root.begin(found.modelData, "pair")
                }
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "bluetooth"
        SettingsRow {
            title: "Bluetooth manager"
            subtitle: "Device details, file transfer and audio profiles"
            UiButton { glyph: "\u{F0493}"; text: "Open"; onClicked: root.launch(["blueman-manager"]) }
        }
    }
}
