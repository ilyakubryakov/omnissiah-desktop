pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "BarItemsLogic.js" as Items
import "BatteryLogic.js" as Battery

ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.space6
    readonly property bool laptop: Quickshell.env("ONINIX_LAPTOP") === "1"
    readonly property bool powerChip: Items.powerChipPlaced(ShellPrefs.layouts, "primary", ShellLayout.isDock || ShellLayout.isBeos || ShellLayout.isPlasma)
    readonly property bool keepAwake: StatusState.awake
    readonly property var idleChoices: [0, 1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120]
    readonly property string batteryHelper: "oninix-battery"
    property var batteryStatus: null
    readonly property var chargeLimit: batteryStatus?.charge_limit || ({})
    property string limitError: ""
    function refreshBattery() {
        if (root.laptop && !batteryRead.running && !limitAction.running) batteryRead.running = true
    }
    function changeLimit(op) {
        if (limitAction.running) return
        limitError = ""
        limitAction.lastOut = ""
        limitAction.lastErr = ""
        limitAction.exitCode = -1
        limitAction.command = [root.batteryHelper, "limit", op]
        limitAction.running = true
    }
    Component.onCompleted: { refreshBattery(); DesktopData.readSettings() }
    onVisibleChanged: if (visible) { refreshBattery(); DesktopData.readSettings() }
    Process {
        id: batteryRead
        command: [root.batteryHelper, "status", "--json"]
        stdout: StdioCollector { onStreamFinished: { const d = DesktopData.parse(text); if (d && typeof d.present === "boolean") root.batteryStatus = d } }
    }
    Process {
        id: limitAction
        property string lastOut: ""
        property string lastErr: ""
        property int exitCode: -1
        stdout: StdioCollector { onStreamFinished: limitAction.lastOut = text.trim() }
        stderr: StdioCollector { onStreamFinished: limitAction.lastErr = text.trim() }
        onExited: code => { limitAction.exitCode = code }
        onRunningChanged: if (!running) Qt.callLater(() => {
            const parsed = DesktopData.parse(limitAction.lastOut)
            if (parsed && parsed.error) root.limitError = parsed.error
            else if (limitAction.exitCode !== 0) root.limitError = limitAction.lastErr || "Could not update charge limit."
            else root.limitError = ""
            root.refreshBattery()
        })
    }
    function idleLabel(m) {
        return m === 0 ? "Never" : m < 60 ? m + " min" : (m / 60) + " h";
    }
    function launch(command) {
        Qt.callLater(() => Quickshell.execDetached(command));
    }

    SettingsGroup {
        title: "Power and idle"
        footer: root.keepAwake ? "Keep awake is active: automatic lock, screen off and sleep are paused."
            : "Screen off keeps apps running. Move the mouse or press a key to wake the displays."
        SettingsRow {
            title: "Keep awake"
            subtitle: "Pauses automatic lock, screen off and sleep until turned off."
            UiSwitch {
                name: "Keep awake"
                checked: root.keepAwake
                enabled: !DesktopData.busy
                onToggled: DesktopData.act("keep-awake")
            }
        }
        SettingsRow {
            visible: !root.powerChip
            stacked: true
            title: "Session"
            subtitle: "The power chip is hidden with its panel group, so the session card is here."
            Loader {
                Layout.fillWidth: true
                active: !root.powerChip
                sourceComponent: PowerMenu { active: true }
            }
        }
        SettingsRow {
            title: "Screen off"
            UiButton {
                text: "Turn off displays"
                onClicked: root.launch(["sh", "-c", "sleep 1; hyprctl eval 'hl.dispatch(hl.dsp.dpms({ action = \"disable\" }))'"])
            }
        }
        SettingsRow {
            readonly property bool loaded: Array.isArray(DesktopData.settings.inhibitors)
            readonly property var blockers: loaded ? DesktopData.settings.inhibitors : []
            readonly property var failedSources: Array.isArray(DesktopData.settings.inhibitorsFailed) ? DesktopData.settings.inhibitorsFailed : []
            stacked: true
            title: "Active inhibitors"
            subtitle: !loaded
                ? "Checking systemd-inhibit and Hyprland idle locks..."
                : blockers.length
                    ? blockers.length + (blockers.length === 1 ? " process is holding idle or sleep." : " processes are holding idle or sleep.")
                        + (failedSources.length ? " (" + failedSources.join(", ") + " unavailable.)" : "")
                    : failedSources.length
                        ? "Could not query " + failedSources.join(" or ") + "."
                        : "None active in systemd-inhibit or Hyprland idle locks."
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space1
                Repeater {
                    model: Array.isArray(DesktopData.settings.inhibitors) ? DesktopData.settings.inhibitors : []
                    RowLayout {
                        id: inhRow
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: Shared.DesktopStyle.space2
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Shared.DesktopStyle.gapHair
                            UiLabel {
                                Layout.fillWidth: true
                                text: inhRow.modelData.who || "Unknown"
                                font.pixelSize: Shared.DesktopStyle.textSmall
                                font.weight: Font.Medium
                                wrapMode: Text.NoWrap
                                maximumLineCount: 1
                                elide: Text.ElideRight
                            }
                            UiLabel {
                                Layout.fillWidth: true
                                visible: !!(inhRow.modelData.why)
                                text: inhRow.modelData.why || ""
                                color: Colors.muted
                                font.pixelSize: Shared.DesktopStyle.textCaption
                                wrapMode: Text.NoWrap
                                maximumLineCount: 1
                                elide: Text.ElideRight
                            }
                        }
                        Rectangle {
                            readonly property bool blocking: (inhRow.modelData.mode || "block").startsWith("block")
                            radius: Shared.DesktopStyle.radiusBadge
                            color: blocking ? Colors.stateOn : Colors.surfaceRaised
                            border.width: 1
                            border.color: blocking ? Colors.accent : Colors.outline
                            clip: true
                            Layout.maximumWidth: Shared.DesktopStyle.px(180)
                            implicitWidth: Math.min(Shared.DesktopStyle.px(180), badgeText.implicitWidth + Shared.DesktopStyle.space3)
                            implicitHeight: Shared.DesktopStyle.px(22)
                            UiLabel {
                                id: badgeText
                                anchors.centerIn: parent
                                width: Math.max(0, Math.min(implicitWidth, parent.width - Shared.DesktopStyle.space2))
                                text: (inhRow.modelData.what || "idle") + " · " + (inhRow.modelData.mode || "block")
                                font.pixelSize: Shared.DesktopStyle.textCaption
                                color: parent.blocking ? Colors.onText : Colors.muted
                                wrapMode: Text.NoWrap
                                maximumLineCount: 1
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Item { Layout.fillWidth: true }
                    UiButton {
                        text: "Refresh"
                        glyph: "\u{F0450}"
                        enabled: !DesktopData.busy
                        onClicked: DesktopData.readSettings()
                    }
                }
            }
        }
    }

    SettingsGroup {
        visible: !!DesktopData.settings.idle
        title: "Lock and sleep"
        footer: "Timeouts count from your last activity and are saved for this machine. Never disables only that timer. Keep awake pauses these timers. Super+L, closing the lid and sleep still lock at once. Lock, restart and shut down are in the session card at the bottom-right corner."
        Repeater {
            model: root.laptop
                ? [["lock", "Lock screen after"], ["screen", "Turn off display after (AC)"], ["suspend", "Suspend after (AC)"],
                   ["battery_screen", "Turn off display on battery"], ["battery_suspend", "Suspend on battery"]]
                : [["lock", "Lock screen after"], ["screen", "Turn off display after"], ["suspend", "Suspend after"]]
            SettingsRow {
                id: idle
                required property var modelData
                title: modelData[1]
                SettingCombo {
                    Layout.preferredWidth: Shared.DesktopStyle.px(160)
                    readonly property int minutes: (DesktopData.settings.idle || {})[idle.modelData[0]] ?? 0
                    readonly property var choices: Array.from(new Set(root.idleChoices.concat([minutes]))).sort((a, b) => a - b)
                    model: choices.map(m => root.idleLabel(m))
                    currentIndex: choices.indexOf(minutes)
                    enabled: !DesktopData.busy
                    onActivated: i => DesktopData.act("idle-set", [idle.modelData[0], String(choices[i])])
                }
            }
        }
    }

    SettingsGroup {
        visible: root.laptop
        title: "Battery"
        footer: "Balanced is the everyday profile. Use Performance for demanding work, or Power saver to extend battery life. Closing the lid suspends the laptop."
        SettingsRow {
            title: "Battery"
            subtitle: {
                const h = (DesktopData.settings || {}).battery || {}
                const sleep = ((DesktopData.settings || {}).batteryPolicy || {}).sleep || {}
                const parts = []
                if (h.health !== null && h.health !== undefined)
                    parts.push("Health " + h.health + "% of design capacity" + (h.cycles !== null && h.cycles !== undefined ? " · " + h.cycles + " cycles" : ""))
                if (sleep.sleeps > 0 && sleep.pct_per_h !== null && sleep.pct_per_h !== undefined)
                    parts.push("Sleep drain " + sleep.pct_per_h + "%/h (" + sleep.sleeps + " sleeps)")
                return parts.join(" · ")
            }
            UiLabel {
                color: Colors.muted
                font.features: { "tnum": 1 }
                text: {
                    const b = (DesktopData.controls.laptop || {}).battery;
                    return b ? b.percent + "% · " + b.status : "Unavailable";
                }
            }
        }
        SettingsRow {
            visible: !!(DesktopData.settings || {}).batteryPolicy
            title: "When plugged in"
            subtitle: "Applies on the next AC connection. Restore uses your previous AC profile."
            Segmented {
                model: [{id: "restore", title: "Restore"}, {id: "balanced", title: "Balanced"},
                    {id: "performance", title: "Performance"}, {id: "power-saver", title: "Power saver"}]
                current: DesktopData.settings.batteryPolicy?.ac_profile || "restore"
                enabled: !DesktopData.busy
                onChosen: id => DesktopData.act("battery-policy", ["ac-profile", id])
            }
        }
        SettingsRow {
            visible: !!(DesktopData.settings || {}).batteryPolicy
            title: "Default profile on battery"
            subtitle: "Auto switches to Power saver at " + (((DesktopData.settings || {}).batteryPolicy || {}).low_battery_pct ?? 20) + "%."
            Segmented {
                model: [{ id: "balanced", title: "Balanced" }, { id: "power-saver", title: "Power saver" }, { id: "keep", title: "Keep AC" }]
                current: ((DesktopData.settings || {}).batteryPolicy || {}).battery_profile || "balanced"
                enabled: !DesktopData.busy
                onChosen: id => DesktopData.act("battery-policy", ["battery-profile", id])
            }
        }
        SettingsRow {
            visible: !!(DesktopData.settings || {}).batteryPolicy
            title: "Wi-Fi power save"
            subtitle: "Explicit network settings win. Battery disables saving during calls. System restores the previous setting."
            Segmented {
                model: [{id: "battery", title: "Battery"}, {id: "compatible", title: "BE211 off"}, {id: "system", title: "System"}]
                current: DesktopData.settings.batteryPolicy?.wifi_policy || "battery"
                enabled: !DesktopData.busy
                onChosen: id => DesktopData.act("battery-policy", ["wifi-policy", id])
            }
        }
        SettingsRow {
            visible: !!(DesktopData.settings || {}).batteryPolicy
            title: "Disable window blur on battery"
            subtitle: "Saves GPU power on high-DPI OLED panels while unplugged."
            UiSwitch {
                name: "Disable window blur on battery"
                checked: ((DesktopData.settings || {}).batteryPolicy || {}).blur_off !== false
                enabled: !DesktopData.busy
                onToggled: on => DesktopData.act("battery-policy", ["blur-off", on ? "on" : "off"])
            }
        }
        SettingsRow {
            visible: root.chargeLimit.supported === true
            title: "Charge to only 80%"
            subtitle: root.limitError || Battery.limitDescription(root.chargeLimit)
            UiSwitch {
                name: "Charge to only 80%"
                checked: Battery.limitIs80(root.chargeLimit)
                enabled: root.chargeLimit.writable === true && !limitAction.running && !root.chargeLimit.top_up
                onToggled: on => root.changeLimit(on ? "on" : "off")
            }
        }
        SettingsRow {
            visible: root.chargeLimit.supported === true
            title: "One-time full charge"
            subtitle: "Temporarily charge to 100% before returning to the limit."
            UiButton {
                text: root.chargeLimit.top_up ? "Cancel top-up" : "Top up to 100% once"
                enabled: root.chargeLimit.writable === true && !limitAction.running
                    && (!!root.chargeLimit.top_up || (root.chargeLimit.once === true && !root.chargeLimit.pending_reboot && root.chargeLimit.limit !== 100))
                onClicked: root.changeLimit(root.chargeLimit.top_up ? "cancel" : "once")
            }
        }
        SettingsRow {
            title: "Power profile"
            subtitle: Battery.profileReason(root.batteryStatus)
            Segmented {
                model: ((DesktopData.controls.laptop || {}).profiles || []).map(p => ({
                    id: p,
                    title: ({ "power-saver": "Power saver", balanced: "Balanced", performance: "Performance" })[p] || p
                }))
                current: (DesktopData.controls.laptop || {}).profile || ""
                enabled: !DesktopData.busy
                onChosen: id => DesktopData.act("power-profile", [id])
            }
        }
        SettingsRow {
            title: "Brightness"
            RowLayout {
                spacing: Shared.DesktopStyle.space2
                UiSlider {
                    id: powerBrightness
                    Layout.preferredWidth: Shared.DesktopStyle.px(250)
                    from: 5; to: 100; stepSize: 1
                    enabled: (DesktopData.controls.laptop || {}).brightness != null
                    Accessible.name: "Display brightness"
                    onMoved: DesktopData.setBrightness(Math.round(value))
                    Binding {
                        target: powerBrightness; property: "value"
                        value: DesktopData.brightnessTarget >= 0 ? DesktopData.brightnessTarget : (DesktopData.controls.laptop || {}).brightness ?? 50
                        when: !powerBrightness.pressed
                        restoreMode: Binding.RestoreNone
                    }
                }
                UiLabel {
                    Layout.preferredWidth: Shared.DesktopStyle.px(46)
                    horizontalAlignment: Text.AlignRight
                    font.features: { "tnum": 1 }
                    color: Colors.muted
                    text: Math.round(powerBrightness.value) + "%"
                }
            }
        }
        SettingsRow {
            visible: (DesktopData.controls.laptop || {}).kbd_brightness != null
            title: "Keyboard backlight"
            RowLayout {
                spacing: Shared.DesktopStyle.space2
                UiSlider {
                    id: powerKbdBrightness
                    Layout.preferredWidth: Shared.DesktopStyle.px(250)
                    from: 0; to: 100; stepSize: 25
                    Accessible.name: "Keyboard backlight"
                    onMoved: DesktopData.setKbdBrightness(Math.round(value))
                    Binding {
                        target: powerKbdBrightness; property: "value"
                        value: DesktopData.kbdBrightnessTarget >= 0 ? DesktopData.kbdBrightnessTarget : (DesktopData.controls.laptop || {}).kbd_brightness ?? 0
                        when: !powerKbdBrightness.pressed
                        restoreMode: Binding.RestoreNone
                    }
                }
                UiLabel {
                    Layout.preferredWidth: Shared.DesktopStyle.px(46)
                    horizontalAlignment: Text.AlignRight
                    font.features: { "tnum": 1 }
                    color: Colors.muted
                    text: Math.round(powerKbdBrightness.value) + "%"
                }
            }
        }
    }
}
