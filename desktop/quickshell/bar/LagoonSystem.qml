pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell.Bluetooth
import Quickshell.Hyprland
import "../shared" as Shared
import "DeviceLogic.js" as Devices

// The desktop and the customizer use the same content. Only a visible
// telemetry widget subscribes to the shared sampler and its rolling history.
Item {
    id: root
    required property string kind
    property bool preview: false
    signal openPanel(string page)
    implicitWidth: Shared.DesktopStyle.px(336)
    implicitHeight: implicitWidth
    enabled: !preview

    readonly property var spec: ({
        vitals: ["Vitals", "\u{F032A}", "system", vitals],
        performance: ["Performance", "\u{F012A}", "modes", performance],
        storage: ["Storage", "\u{F02CA}", "system", storage],
        network: ["Network", "\u{F059F}", "network", network],
        batteries: ["Batteries", "\u{F0079}", "power", devices],
        bluetooth: ["Bluetooth", "\u{F00AF}", "network", devices],
        workspaces: ["Workspaces", "\u{F056E}", "session", workspaces],
        audio: ["Sound", "\u{F057E}", "audio", sound]
    })[kind] || ["", "", "system", null]
    readonly property bool sampling: visible && !preview && ["vitals", "performance", "storage"].includes(kind)
    property bool subscribed: false
    function syncSamples() {
        if (sampling === subscribed) return
        subscribed = sampling
        Sys.users += subscribed ? 1 : -1
    }
    onSamplingChanged: syncSamples()
    Component.onCompleted: syncSamples()
    Component.onDestruction: if (subscribed) Sys.users--

    function measure(value, unit = "%") {
        return Number.isFinite(value) && value >= 0 ? Math.round(value) + unit : "--"
    }
    function capacity(gib) {
        return gib >= 1024 ? (gib / 1024).toFixed(1) + " TiB" : gib.toFixed(1) + " GiB"
    }

    RowLayout {
        id: header
        anchors { top: parent.top; left: parent.left; right: parent.right }
        spacing: Shared.DesktopStyle.space2
        UiIcon { text: root.spec[1]; color: Colors.accent; size: Shared.DesktopStyle.iconMedium }
        UiLabel {
            Layout.fillWidth: true
            text: root.spec[0]
            font.pixelSize: Shared.DesktopStyle.textTitle
            font.weight: Font.DemiBold
        }
        UiButton {
            glyph: "\u{F0142}"
            radius: height / 2
            color: Qt.alpha(Colors.foreground, 0.08)
            Accessible.name: "Open settings for " + root.spec[0]
            onClicked: root.openPanel(root.spec[2])
        }
    }
    Loader {
        anchors { top: header.bottom; bottom: parent.bottom; left: parent.left; right: parent.right }
        anchors.topMargin: Shared.DesktopStyle.space3
        sourceComponent: root.spec[3]
    }

    component Line: UiLabel {
        Layout.fillWidth: true
        wrapMode: Text.NoWrap
        elide: Text.ElideRight
        font.pixelSize: Shared.DesktopStyle.textLabel
    }
    component Caption: Line {
        color: Colors.muted
        font.pixelSize: Shared.DesktopStyle.textSmall
    }
    component Meter: ColumnLayout {
        id: meter
        required property string label
        required property real value
        property string note: ""
        property color tint: Colors.accent
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space1
        RowLayout {
            Layout.fillWidth: true
            Line { text: meter.label }
            UiLabel { text: root.measure(meter.value); font.pixelSize: Shared.DesktopStyle.textLabel }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: Shared.DesktopStyle.px(6)
            radius: height / 2
            color: Qt.alpha(meter.tint, 0.17)
            Rectangle {
                height: parent.height
                width: parent.width * Math.min(1, Math.max(0, meter.value / 100))
                radius: height / 2
                color: meter.tint
                Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            }
        }
        Caption { text: meter.note; visible: text !== "" }
    }
    component Dial: Item {
        id: dial
        required property real value
        required property string label
        property color tint: Colors.accent
        implicitWidth: Shared.DesktopStyle.px(120)
        implicitHeight: implicitWidth
        Canvas {
            anchors.fill: parent
            readonly property color ink: dial.tint
            readonly property real fraction: Math.min(1, Math.max(0, dial.value / 100))
            onInkChanged: requestPaint()
            onFractionChanged: requestPaint()
            onPaint: {
                const ctx = getContext("2d")
                ctx.reset()
                const r = width / 2, start = Math.PI * 0.75, arc = Math.PI * 1.5
                ctx.lineCap = "round"
                ctx.lineWidth = Shared.DesktopStyle.space2
                for (const fill of [false, true]) {
                    if (fill && !fraction) continue
                    ctx.beginPath()
                    ctx.arc(r, r, r - ctx.lineWidth, start, start + arc * (fill ? fraction : 1))
                    ctx.strokeStyle = fill ? ink : Qt.alpha(ink, 0.17)
                    ctx.stroke()
                }
            }
        }
        Column {
            anchors.centerIn: parent
            UiLabel {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.measure(dial.value)
                font.pixelSize: Shared.DesktopStyle.px(27)
            }
            UiLabel {
                anchors.horizontalCenter: parent.horizontalCenter
                text: dial.label
                font.pixelSize: Shared.DesktopStyle.textCaption
                color: Colors.muted
            }
        }
    }

    Component {
        id: vitals
        ColumnLayout {
            id: vitalsBody
            readonly property var gpu: Sys.gpu || ({})
            spacing: Shared.DesktopStyle.space3
            RowLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space4
                Dial { value: Sys.cpu; label: "CPU" }
                ColumnLayout {
                    Layout.fillWidth: true
                    Caption { text: "Processor" }
                    Line { text: root.measure(Sys.temp, "°C"); font.pixelSize: Shared.DesktopStyle.px(36) }
                    Caption {
                        text: Number.isFinite(Sys.cpuFreqGhz) ? Sys.cpuFreqGhz.toFixed(2) + " GHz"
                            : DesktopData.controls.laptop?.profile || "Temperature"
                    }
                }
            }
            Meter {
                label: "Memory"
                value: Sys.mem
                tint: Colors.cyan
                note: Sys.memTotalGiB ? root.capacity(Sys.memUsedGiB) + " of " + root.capacity(Sys.memTotalGiB) : ""
            }
            Meter {
                visible: vitalsBody.gpu.load != null
                label: vitalsBody.gpu.name || "GPU"
                value: vitalsBody.gpu.load ?? -1
                tint: Colors.magenta
                note: [root.measure(vitalsBody.gpu.temp, "°C"), root.measure(vitalsBody.gpu.powerW, " W"),
                    "VRAM " + root.measure(vitalsBody.gpu.vramPct)].filter(v => !v.endsWith("--")).join(" · ")
            }
            Meter {
                visible: vitalsBody.gpu.load == null
                label: "System storage"
                value: Sys.disk
                note: Sys.diskTotalGiB ? root.capacity(Sys.diskUsedGiB) + " of " + root.capacity(Sys.diskTotalGiB) : ""
            }
        }
    }
    Component {
        id: performance
        GridLayout {
            columns: 2
            columnSpacing: Shared.DesktopStyle.space2
            rowSpacing: Shared.DesktopStyle.space2
            component Graph: StatMeter {
                Layout.fillHeight: true
                color: Qt.alpha(Colors.foreground, 0.06)
                radius: Shared.DesktopStyle.radiusCard
                sparklineSlot: true
                valueTone: Colors.foreground
            }
            Graph {
                label: "CPU"; history: Sys.cpuHistory; value: Sys.cpu
                detail: Number.isFinite(Sys.loadAvg1) ? "Load " + Sys.loadAvg1.toFixed(2) : ""
            }
            Graph {
                label: "Memory"; history: Sys.memHistory; value: Sys.mem; tone: Colors.cyan
                detail: Sys.memTotalGiB ? root.capacity(Sys.memUsedGiB) : ""
            }
            Graph {
                label: "CPU temp"; history: Sys.tempHistory; value: Sys.temp; suffix: "°C"
                tone: Sys.temp >= Sys.cpuTjmax - 5 ? Colors.statusUrgent : Colors.yellow
                maxValue: Sys.cpuTjmax
                detail: Sys.cpuTjmaxKnown ? "Tjmax " + maxValue + "°C" : ""
                Layout.columnSpan: Sys.gpu?.load != null ? 1 : 2
            }
            Graph {
                visible: Sys.gpu?.load != null
                label: "GPU"; history: Sys.gpuHistory; value: Sys.gpu?.load ?? -1; tone: Colors.magenta
                detail: root.measure(Sys.gpu?.powerW, " W")
            }
            Caption {
                Layout.columnSpan: 2
                text: "Mode  ·  " + Shared.StationMode.mode
            }
        }
    }
    Component {
        id: storage
        ColumnLayout {
            id: drives
            readonly property var disks: Sys.disks.length ? Sys.disks : Sys.disk >= 0
                ? [{name: "System", mount: "/", pct: Sys.disk, usedGb: Sys.diskUsedGiB, totalGb: Sys.diskTotalGiB}] : []
            spacing: Shared.DesktopStyle.space2
            Caption { visible: !drives.disks.length; text: "Waiting for storage data" }
            Dial {
                visible: drives.disks.length === 1
                Layout.alignment: Qt.AlignHCenter
                value: drives.disks[0]?.pct ?? -1
                label: "Used"
            }
            Repeater {
                model: Math.min(4, drives.disks.length)
                Meter {
                    required property int index
                    readonly property var drive: drives.disks[index] || ({})
                    label: [drive.name, drive.mount].filter(Boolean).join("  ·  ")
                    value: drive.pct ?? -1
                    tint: value >= 92 ? Colors.statusUrgent : value >= 85 ? Colors.statusWarning
                        : index % 2 ? Colors.cyan : Colors.accent
                    note: drive.totalGb > 0 && Number.isFinite(drive.usedGb)
                        ? root.capacity(drive.usedGb) + " of " + root.capacity(drive.totalGb) : ""
                }
            }
        }
    }
    Component {
        id: devices
        ColumnLayout {
            id: radios
            readonly property bool power: root.kind === "batteries"
            readonly property var adapter: Bluetooth.defaultAdapter
            readonly property var paired: Devices.btList(adapter).filter(d => d.connected || d.paired)
                .sort((a, b) => Number(b.connected) - Number(a.connected))
            readonly property var rows: {
                const list = []
                const battery = DesktopData.controls.laptop?.battery
                if (power && Number.isFinite(battery?.percent)) {
                    const flow = Number.isFinite(battery.watts) && ["Charging", "Discharging"].includes(battery.status)
                        ? " · " + battery.watts.toFixed(1) + " W" : ""
                    list.push({label: "Laptop", note: (battery.status || "") + flow, charge: battery.percent})
                }
                for (const d of paired) {
                    const charge = d.connected && d.batteryAvailable && Number.isFinite(d.battery) ? d.battery * 100 : -1
                    if (!power || charge >= 0)
                        list.push({label: d.label, note: d.connected ? "Connected" : "Paired", charge: charge})
                }
                return list
            }
            spacing: Shared.DesktopStyle.space3
            RowLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space4
                Dial {
                    visible: radios.power
                    value: radios.rows[0]?.charge ?? -1
                    label: "Charge"
                    tint: value >= 0 && value <= 15 ? Colors.statusWarning : Colors.green
                }
                Rectangle {
                    visible: !radios.power
                    implicitWidth: Shared.DesktopStyle.px(88)
                    implicitHeight: implicitWidth
                    radius: width / 2
                    color: Qt.alpha(radios.adapter?.enabled ? Colors.accent : Colors.foreground, 0.13)
                    UiIcon {
                        anchors.centerIn: parent
                        color: radios.adapter?.enabled ? Colors.accent : Colors.muted
                        text: "\u{F00AF}"; size: Shared.DesktopStyle.iconHero
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Line {
                        text: radios.power ? radios.rows[0]?.label || "No batteries"
                            : !radios.adapter ? "No adapter" : radios.adapter.enabled ? "On" : "Off"
                        font.pixelSize: Shared.DesktopStyle.textHeadline
                    }
                    Caption {
                        text: radios.power ? radios.rows[0]?.note || "No charge data"
                            : radios.paired.filter(d => d.connected).length + " connected"
                    }
                }
            }
            Repeater {
                model: Math.min(3, Math.max(0, radios.rows.length - Number(radios.power)))
                ColumnLayout {
                    id: accessory
                    required property int index
                    readonly property var entry: radios.rows[index + Number(radios.power)] || ({})
                    Layout.fillWidth: true
                    Meter {
                        visible: accessory.entry.charge >= 0
                        label: accessory.entry.label || ""
                        value: accessory.entry.charge ?? -1
                        tint: value <= 15 ? Colors.statusWarning : Colors.accent
                    }
                    RowLayout {
                        visible: accessory.entry.charge < 0
                        Layout.fillWidth: true
                        Line { text: accessory.entry.label || "" }
                        UiLabel { text: accessory.entry.note || ""; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall }
                    }
                }
            }
            Item { Layout.fillHeight: true }
            Caption {
                text: radios.rows.length > (radios.power ? 4 : 3)
                    ? "+" + (radios.rows.length - (radios.power ? 4 : 3)) + " more devices"
                    : radios.power ? "Laptop and connected accessories" : "Manage devices in Connections"
            }
        }
    }

    Component {
        id: network
        ColumnLayout {
            id: link
            readonly property var snapshot: DesktopData.controls.network || ({})
            readonly property var mainLink: snapshot.links?.find(row => row.device === snapshot.primary)
            property var previous: null
            property var rates: [null, null]
            spacing: Shared.DesktopStyle.space3

            function bytes(value) {
                if (!Number.isFinite(value) || value < 0) return "--"
                const units = ["B", "KiB", "MiB", "GiB", "TiB"]
                let i = 0
                while (value >= 1024 && i < units.length - 1) { value /= 1024; ++i }
                return value.toFixed(i > 0 && value < 100 ? 1 : 0) + " " + units[i]
            }
            // Derive throughput from the existing NetworkManager snapshots.
            onSnapshotChanged: {
                const now = snapshot.timestamp
                if (now && now === previous?.timestamp) return
                const last = previous?.row
                const delta = now - previous?.timestamp
                const row = snapshot.links?.find(r => r.device === snapshot.primary)
                const continuous = delta > 0 && delta < 120 && row && last
                    && last.device === row.device && last.uuid === row.uuid
                rates = ["received", "sent"].map(k => continuous && Number.isFinite(last[k])
                    && Number.isFinite(row[k]) && row[k] >= last[k] ? (row[k] - last[k]) / delta : null)
                previous = {timestamp: now, row: row}
            }

            Line { text: link.mainLink?.name || "No active link"; font.pixelSize: Shared.DesktopStyle.textHeadline }
            Caption {
                text: ({full: "Connected", portal: "Sign-in required", limited: "Limited connectivity",
                    none: "Disconnected"})[link.snapshot.connectivity] || "Connectivity unavailable"
                color: link.snapshot.connectivity === "full" ? Colors.statusAvailable : Colors.muted
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space2
                Repeater {
                    model: 2
                    Rectangle {
                        id: traffic
                        required property int index
                        readonly property bool incoming: index === 0
                        readonly property color tone: incoming ? Colors.accent : Colors.cyan
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.preferredHeight: Shared.DesktopStyle.px(116)
                        color: Qt.alpha(tone, 0.10)
                        radius: Shared.DesktopStyle.radiusCard
                        ColumnLayout {
                            anchors { fill: parent; margins: Shared.DesktopStyle.space3 }
                            UiIcon {
                                text: traffic.incoming ? "\u{F0045}" : "\u{F005D}"
                                color: traffic.tone
                            }
                            Line {
                                readonly property var rate: link.rates[traffic.index]
                                text: link.bytes(rate) + (rate !== null ? "/s" : "")
                                font.pixelSize: Shared.DesktopStyle.textTitle
                            }
                            Caption {
                                text: (traffic.incoming ? "In  " : "Out  ")
                                    + link.bytes(traffic.incoming ? link.mainLink?.received : link.mainLink?.sent)
                            }
                        }
                    }
                }
            }
            Caption { text: "VPN  ·  " + DesktopData.vpnStatus }
        }
    }

    Component {
        id: workspaces
        GridLayout {
            columns: 3
            rowSpacing: Shared.DesktopStyle.space2
            columnSpacing: Shared.DesktopStyle.space2
            Repeater {
                model: 12
                Rectangle {
                    id: desk
                    required property int index
                    readonly property int number: index + 1
                    readonly property bool current: Hyprland.focusedWorkspace?.id === number
                    readonly property var apps: Hypr.classesOn(number)
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 1
                    Layout.preferredHeight: 1
                    radius: Shared.DesktopStyle.radiusControl
                    color: current ? Qt.alpha(Colors.accent, 0.22) : Qt.alpha(Colors.foreground, hover.hovered ? 0.13 : 0.06)
                    border.width: current ? Shared.DesktopStyle.stroke : 0
                    border.color: Colors.accent
                    Accessible.role: Accessible.Button
                    Accessible.name: "Workspace " + number
                    Accessible.onPressAction: Hypr.clickWorkspace(number, false)
                    Column {
                        anchors.centerIn: parent
                        spacing: Shared.DesktopStyle.space1
                        UiLabel {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: String(desk.number)
                            color: desk.current ? Colors.accent : Colors.foreground
                            font.weight: Font.DemiBold
                        }
                        Row {
                            anchors.horizontalCenter: parent.horizontalCenter
                            spacing: Shared.DesktopStyle.space1
                            Repeater {
                                model: desk.apps.slice(0, 3)
                                ApplicationIcon {
                                    required property string modelData
                                    appClass: modelData
                                    iconSize: Shared.DesktopStyle.iconSmall
                                }
                            }
                            UiLabel {
                                visible: desk.apps.length > 3
                                text: "+" + (desk.apps.length - 3)
                                font.pixelSize: Shared.DesktopStyle.textCaption
                            }
                        }
                    }
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: Hypr.clickWorkspace(desk.number, false) }
                }
            }
        }
    }

    Component {
        id: sound
        ColumnLayout {
            spacing: Shared.DesktopStyle.space4
            Repeater {
                model: ["output", "microphone"]
                ColumnLayout {
                    id: channel
                    required property string modelData
                    readonly property bool output: modelData === "output"
                    readonly property var node: output ? Shared.AudioState.sink : Shared.AudioState.source
                    readonly property var audio: output ? Shared.AudioState.output : Shared.AudioState.input
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.space2
                    RowLayout {
                        Layout.fillWidth: true
                        Line { text: channel.output ? "Output" : "Microphone"; font.pixelSize: Shared.DesktopStyle.textTitle }
                        UiLabel {
                            text: channel.audio ? (channel.audio.muted ? "Muted  ·  " : "")
                                + root.measure(channel.audio.volume * 100) : "--"
                            color: channel.audio?.muted ? Colors.muted : Colors.accent
                        }
                    }
                    Caption { text: channel.node ? Devices.audioLabel(channel.node) : "No device" }
                    LagoonSlider {
                        Layout.fillWidth: true
                        channel: channel.modelData
                        preview: root.preview
                    }
                }
            }
        }
    }
}
