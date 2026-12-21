pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Templates as Templates
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "BatteryLogic.js" as Battery

ColumnLayout {
    id: root
    required property bool opened
    signal detailsRequested()

    readonly property var laptop: DesktopData.controls.laptop || ({})
    readonly property string helper: "oninix-battery"
    property var status: null
    readonly property var battery: status?.present ? status : null
    readonly property var limit: battery?.charge_limit || ({})
    readonly property var history: battery?.history || []
    readonly property string estimate: battery ? Battery.rateAndTime(battery) : ""
    readonly property bool hasHistory: history.some(hour => Number.isFinite(hour.percent_end))
    readonly property color chargeColor: battery?.state === "discharging" && battery.percent != null
        && battery.percent <= 15 ? Colors.statusUrgent : Colors.green
    property bool refreshQueued: false
    property bool changingLimit: false
    property string limitError: ""
    readonly property bool canChangeLimit: opened && Quickshell.env("ONINIX_LAPTOP_POWER") !== "0" && limit.writable === true
        && !changingLimit && !statusRead.running && !refreshQueued
    spacing: Shared.DesktopStyle.cardSpacing

    function requestStatus() {
        if (!opened) return
        refreshQueued = true
        refreshStatus()
    }

    function refreshStatus() {
        if (!opened || !refreshQueued || statusRead.running || changingLimit) return
        refreshQueued = false
        statusRead.result = null
        statusRead.parsed = false
        statusRead.exitCode = -1
        statusRead.completed = false
        statusSettle.stop()
        statusRead.running = true
    }

    onOpenedChanged: {
        if (opened) {
            DesktopData.refresh()
            requestStatus()
        } else {
            refreshQueued = false
            statusRead.running = false
        }
    }

    Timer {
        interval: 30000
        repeat: true
        running: root.opened
        onTriggered: if (!statusRead.running) root.requestStatus()
    }
    Process {
        id: statusRead
        property var result: null
        property bool parsed: false
        property int exitCode: -1
        property bool completed: false
        command: [root.helper, "status", "--json"]
        function finish() {
            if (!parsed || exitCode < 0 || completed) return
            completed = true
            if (root.opened && !root.refreshQueued) root.status = exitCode === 0 ? result : null
        }
        stdout: StdioCollector {
            onStreamFinished: {
                const data = DesktopData.parse(text)
                statusRead.result = typeof data?.present === "boolean" ? data : null
                statusRead.parsed = true
                statusRead.finish()
            }
        }
        onExited: code => {
            exitCode = code
            finish()
        }
        onRunningChanged: {
            if (running || !root.opened) return
            if (root.refreshQueued) Qt.callLater(root.refreshStatus)
            else statusSettle.restart()
        }
    }
    Timer {
        id: statusSettle
        interval: 1000
        onTriggered: if (!statusRead.running && !statusRead.completed && root.opened && !root.refreshQueued) root.status = null
    }

    function changeLimit(action) {
        if (!canChangeLimit) return
        limitError = ""
        errorExpiry.stop()
        limitAction.result = null
        limitAction.exitCode = -1
        changingLimit = true
        limitAction.command = [helper, "limit", action]
        limitAction.running = true
    }

    function finishLimitChange() {
        if (!changingLimit || limitAction.running) return
        const result = limitAction.result
        if (limitAction.exitCode !== 0 || !result || result.error) {
            limitError = result?.error || "Could not change the charge limit."
            errorExpiry.restart()
        }
        changingLimit = false
        requestStatus()
    }

    Timer { id: errorExpiry; interval: 6000; onTriggered: root.limitError = "" }
    Process {
        id: limitAction
        property var result: null
        property int exitCode: -1
        stdout: StdioCollector { onStreamFinished: limitAction.result = DesktopData.parse(text) }
        onExited: code => { limitAction.exitCode = code }
        onRunningChanged: if (!running) Qt.callLater(root.finishLimitChange)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.px(16)
        UiLabel {
            text: Battery.percent(root.battery ? root.battery.percent : root.laptop.battery?.percent)
            font.pixelSize: Shared.DesktopStyle.px(42)
            font.weight: Font.DemiBold
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.px(2)
            UiLabel {
                Layout.fillWidth: true
                text: root.battery ? Battery.stateLabel(root.battery.state, root.battery)
                    : statusRead.running ? "Loading battery details…" : "Battery details unavailable"
                font.weight: Font.DemiBold
            }
            UiLabel {
                Layout.fillWidth: true
                visible: text.length > 0
                text: root.estimate
                color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.px(13)
            }
        }
        UiLabel {
            visible: chargeMarker.visible
            text: Battery.percent(root.limit.limit) + " limit"
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.px(12)
        }
    }

    Rectangle {
        id: chargeBar
        Layout.fillWidth: true
        implicitHeight: Shared.DesktopStyle.px(8)
        radius: height / 2
        color: Colors.selection
        Rectangle {
            height: chargeBar.height
            width: chargeBar.width * Battery.fraction(root.battery ? root.battery.percent : root.laptop.battery?.percent)
            radius: chargeBar.radius
            color: root.chargeColor
        }
        Rectangle {
            id: chargeMarker
            visible: root.limit.supported === true && Number.isFinite(root.limit.limit) && root.limit.limit < 100
            width: Shared.DesktopStyle.px(2)
            height: Shared.DesktopStyle.px(12)
            radius: width / 2
            anchors.verticalCenter: chargeBar.verticalCenter
            x: chargeBar.width * Battery.fraction(root.limit.limit) - width / 2
            color: Colors.bright
        }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: 3
        uniformCellWidths: true
        columnSpacing: Shared.DesktopStyle.px(10)
        rowSpacing: Shared.DesktopStyle.px(8)
        Repeater {
            model: [
                ["Health", Battery.percent(root.battery?.health_pct)],
                ["Capacity", root.battery && (root.battery.full_wh != null || root.battery.design_wh != null)
                    ? Battery.number(root.battery.full_wh, 1) + " / " + Battery.number(root.battery.design_wh, 1) + " Wh" : "-"],
                ["Cycles", Battery.number(root.battery?.cycles)],
                ["Screen on · 24 h", root.hasHistory ? Battery.duration(root.battery.screen_on_24h_s) : "-"],
                ["Used · 24 h", root.hasHistory ? Battery.percent(root.battery.used_24h_pct) : "-"]
            ]
            ColumnLayout {
                id: metric
                required property var modelData
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.px(2)
                UiLabel {
                    Layout.fillWidth: true
                    text: metric.modelData[0]
                    color: Colors.muted
                    font.pixelSize: Shared.DesktopStyle.px(11)
                }
                UiLabel {
                    Layout.fillWidth: true
                    text: metric.modelData[1]
                    font.pixelSize: Shared.DesktopStyle.px(13)
                    font.weight: Font.DemiBold
                }
            }
        }
    }

    ColumnLayout {
        id: historyChart
        Layout.fillWidth: true
        visible: root.battery !== null
        spacing: Shared.DesktopStyle.px(4)
        readonly property int plotHeight: Shared.DesktopStyle.px(60)
        readonly property int stripHeight: Shared.DesktopStyle.px(4)
        readonly property int stripGap: Shared.DesktopStyle.px(4)

        RowLayout {
            Layout.fillWidth: true
            UiLabel { text: "Battery level · 24 h"; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Rectangle { implicitWidth: Shared.DesktopStyle.px(8); implicitHeight: width; radius: width / 2; color: Colors.green }
            UiLabel { text: "Charging"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(11) }
        }

        Item {
            id: plot
            Layout.fillWidth: true
            implicitHeight: historyChart.plotHeight + historyChart.stripGap + historyChart.stripHeight

            Repeater {
                model: [0, 0.5, 1]
                Rectangle {
                    required property real modelData
                    width: plot.width
                    height: Shared.DesktopStyle.px(1)
                    y: modelData * (historyChart.plotHeight - height)
                    color: Colors.selection
                }
            }

            RowLayout {
                anchors.fill: parent
                spacing: Shared.DesktopStyle.px(2)
                Repeater {
                    model: root.history
                    Item {
                        id: hour
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredWidth: Shared.DesktopStyle.px(1)
                        readonly property bool sampled: Number.isFinite(modelData.percent_end)
                        readonly property string description: modelData.label + ":00 · "
                            + (sampled ? Battery.percent(modelData.percent_end) : "No battery sample")
                            + (modelData.charging ? " · Charging" : "")
                            + " · Screen on " + Battery.duration(modelData.screen_on_s)
                        Accessible.role: Accessible.StaticText
                        Accessible.name: description
                        Rectangle {
                            width: hour.width
                            height: hour.sampled ? Math.max(Shared.DesktopStyle.px(1),
                                historyChart.plotHeight * Battery.fraction(hour.modelData.percent_end)) : 0
                            y: historyChart.plotHeight - height
                            radius: Shared.DesktopStyle.radiusBadge
                            color: hour.modelData.charging ? Colors.green : Colors.accent
                        }
                        Rectangle {
                            id: strip
                            y: historyChart.plotHeight + historyChart.stripGap
                            width: hour.width
                            height: historyChart.stripHeight
                            radius: height / 2
                            color: Colors.selection
                            Rectangle {
                                width: strip.width * Battery.fraction(hour.modelData.screen_on_s, 3600)
                                height: strip.height
                                radius: strip.radius
                                color: Colors.cyan
                            }
                        }
                        HoverHandler { id: hourHover }
                        ToolTip.visible: hourHover.hovered
                        ToolTip.text: description
                    }
                }
            }

            UiLabel {
                anchors.centerIn: parent
                visible: !root.hasHistory
                text: "No battery history yet"
                color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.px(12)
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: root.history.filter((hour, index) => index % 6 === 0)
                UiLabel {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredWidth: Shared.DesktopStyle.px(1)
                    text: modelData.label + ":00"
                    color: Colors.muted
                    font.pixelSize: Shared.DesktopStyle.px(10)
                }
            }
        }
        RowLayout {
            spacing: Shared.DesktopStyle.px(5)
            Rectangle { implicitWidth: Shared.DesktopStyle.px(10); implicitHeight: historyChart.stripHeight; radius: height / 2; color: Colors.cyan }
            UiLabel { text: "Screen on"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(11) }
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: profiles.model.length > 0
        spacing: Shared.DesktopStyle.px(4)
        UiLabel { text: "Power profile"; font.weight: Font.DemiBold }
        Segmented {
            id: profiles
            model: (root.laptop.profiles || []).map(id => ({
                id: id,
                title: ({ "power-saver": "Power saver", balanced: "Balanced", performance: "Performance" })[id] || id
            }))
            current: root.laptop.profile || root.battery?.profile || ""
            enabled: root.opened && !DesktopData.busy
            onChosen: id => DesktopData.act("power-profile", [id])
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: root.limit.supported === true
        spacing: Shared.DesktopStyle.px(4)
        UiLabel { text: "Charge limit"; font.weight: Font.DemiBold }
        Templates.Switch {
            id: limitSwitch
            Layout.fillWidth: true
            implicitHeight: Shared.DesktopStyle.controlHeight
            text: "Charge to only 80%"
            checked: Battery.limitIs80(root.limit)
            enabled: root.canChangeLimit && !root.limit.top_up
            onToggled: {
                root.changeLimit(checked ? "on" : "off")
                checked = Qt.binding(() => Battery.limitIs80(root.limit))
            }
            opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
            contentItem: UiLabel { text: limitSwitch.text; verticalAlignment: Text.AlignVCenter }
            indicator: Rectangle {
                x: limitSwitch.width - width
                anchors.verticalCenter: parent.verticalCenter
                width: Shared.DesktopStyle.px(42)
                height: Shared.DesktopStyle.px(22)
                radius: height / 2
                color: limitSwitch.checked ? Colors.accent : Colors.selection
                border.width: limitSwitch.activeFocus ? Shared.DesktopStyle.focusWidth : 0
                border.color: Colors.bright
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    x: limitSwitch.checked ? parent.width - width - Shared.DesktopStyle.px(3) : Shared.DesktopStyle.px(3)
                    width: Shared.DesktopStyle.px(16)
                    height: width
                    radius: width / 2
                    color: limitSwitch.checked ? Colors.background : Colors.foreground
                }
            }
        }
        UiButton {
            text: root.limit.top_up ? "Cancel top-up" : "Top up to 100% once"
            Layout.fillWidth: true
            enabled: root.canChangeLimit && (!!root.limit.top_up
                || root.limit.once === true && !root.limit.pending_reboot && root.limit.limit !== 100)
            onClicked: root.changeLimit(root.limit.top_up ? "cancel" : "once")
        }
        UiLabel {
            Layout.fillWidth: true
            visible: text.length > 0
            text: Battery.limitDescription(root.limit)
            color: root.limit.pending_reboot ? Colors.statusWarning : Colors.muted
            font.pixelSize: Shared.DesktopStyle.px(12)
        }
    }

    UiLabel {
        Layout.fillWidth: true
        visible: text.length > 0
        text: root.limitError
        color: Colors.statusUrgent
        font.pixelSize: Shared.DesktopStyle.px(12)
    }

    RowLayout {
        visible: root.laptop.brightness != null
        Layout.fillWidth: true
        UiLabel { text: "Brightness"; font.pixelSize: Shared.DesktopStyle.px(13) }
        UiSlider {
            id: brightness
            Layout.fillWidth: true
            from: 5
            to: 100
            stepSize: 1
            value: DesktopData.brightnessTarget >= 0 ? DesktopData.brightnessTarget : root.laptop.brightness ?? 5
            Accessible.name: "Display brightness"
            onMoved: DesktopData.setBrightness(Math.round(value))
        }
        UiLabel {
            text: Math.round(brightness.value) + "%"
            font.pixelSize: Shared.DesktopStyle.px(12)
            Layout.preferredWidth: Shared.DesktopStyle.px(40)
        }
    }
    UiButton { text: "Power, lock & sleep settings"; Layout.fillWidth: true; onClicked: root.detailsRequested() }
}
