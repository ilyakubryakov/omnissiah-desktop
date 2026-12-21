pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared

ToolOverlay {
    id: root
    title: "Displays"
    cardWidth: Shared.DesktopStyle.px(560)
    signal settingsRequested()
    property int revertLeft: 0
    readonly property var server: DesktopData.displays || ({})
    readonly property var list: server.displays || []
    readonly property var desktops: list.filter(d => d.role !== "edge" && d.role !== "tv")
    readonly property var profiles: server.profiles || []
    readonly property var activeProfile: profiles.find(p => p.active) || null
    readonly property var audioSinks: server.audioSinks || []
    readonly property bool hasExternal: desktops.length > 1

    onOpenedChanged: DesktopData.displaySwitcherOpen = opened
    onServerChanged: {
        revertLeft = server.pending === null || server.pending === undefined ? 0 : server.pending
    }
    Timer {
        interval: 1000; repeat: true
        running: root.revertLeft > 0
        onTriggered: root.revertLeft = Math.max(0, root.revertLeft - 1)
    }

    readonly property bool isLaptop: Quickshell.env("ONINIX_LAPTOP") === "1"
    readonly property var presets: (isLaptop ? [
        { id: "extend-right", label: "Extend Right", glyph: "\u{F0379}", detail: "External on right", needsExternal: true },
        { id: "extend-left", label: "Extend Left", glyph: "\u{F0379}", detail: "External on left", needsExternal: true },
        { id: "extend-above", label: "Extend Above", glyph: "\u{F0379}", detail: "External on top", needsExternal: true },
        { id: "mirror", label: "Mirror", glyph: "\u{F037A}", detail: "Projector / TV clone", needsExternal: true },
        { id: "external-only", label: "External Only", glyph: "\u{F08D4}", detail: "Turn off built-in", needsExternal: true },
        { id: "laptop-only", label: "Built-in Only", glyph: "\u{F0322}", detail: "Disconnect external", needsExternal: false }
    ] : [
        { id: "extend-right", label: "Extend Right", glyph: "\u{F0379}", detail: "Second on right", needsExternal: true },
        { id: "extend-left", label: "Extend Left", glyph: "\u{F0379}", detail: "Second on left", needsExternal: true },
        { id: "extend-above", label: "Extend Above", glyph: "\u{F0379}", detail: "Second on top", needsExternal: true },
        { id: "mirror", label: "Mirror", glyph: "\u{F037A}", detail: "Clone displays", needsExternal: true }
    ])

    SettingsGroup {
        visible: root.revertLeft > 0
        SettingsRow {
            title: "Keep this display layout?"
            subtitle: "Reverting in " + root.revertLeft + " s."
            UiButton { text: "Keep"; selected: true; enabled: !DesktopData.displayBusy; onClicked: DesktopData.displayCommand(["confirm"]) }
            UiButton { text: "Revert"; enabled: !DesktopData.displayBusy; onClicked: DesktopData.displayCommand(["revert"]) }
        }
    }

    UiLabel {
        visible: DesktopData.displayError !== ""
        Layout.fillWidth: true
        color: Colors.red
        text: DesktopData.displayError
    }

    SettingsGroup {
        title: root.desktops.length + (root.desktops.length === 1 ? " display connected" : " displays connected")
        SettingsRow {
            title: root.desktops.map(d => (d.model || d.name) + (d.enabled ? (d.mirror ? " (mirror)" : "") : " (off)")).join("  ·  ")
            subtitle: !root.isLaptop ? "" : root.activeProfile ? "Saved profile: " + root.activeProfile.name : "Not saved as an auto-profile yet"
            UiButton {
                visible: root.isLaptop
                text: root.activeProfile ? "Update profile" : "Save profile"
                size: "small"
                enabled: !DesktopData.displayBusy && root.desktops.length > 0
                onClicked: DesktopData.displayCommand(["save-profile"])
            }
        }
    }

    SettingsGroup {
        title: "Quick layout"
        SettingsRow {
            stacked: true
            GridLayout {
                Layout.fillWidth: true
                columns: 3
                columnSpacing: Shared.DesktopStyle.space2
                rowSpacing: Shared.DesktopStyle.space2
                Repeater {
                    model: root.presets
                    UiButton {
                        id: presetBtn
                        required property var modelData
                        Layout.fillWidth: true
                        glyph: modelData.glyph
                        text: modelData.label
                        enabled: !DesktopData.displayBusy && (!modelData.needsExternal || root.hasExternal)
                        onClicked: DesktopData.displayCommand(["preset", modelData.id])
                    }
                }
            }
        }
    }

    SettingsGroup {
        visible: root.audioSinks.length > 1
        title: "Audio output"
        Repeater {
            model: root.audioSinks
            SettingsRow {
                id: sinkRow
                required property var modelData
                title: modelData.name
                subtitle: modelData.isDisplay ? "HDMI / DisplayPort" : "Audio device"
                UiButton {
                    text: sinkRow.modelData.active ? "Active" : "Use"
                    selected: !!sinkRow.modelData.active
                    size: "small"
                    enabled: !sinkRow.modelData.active && !DesktopData.displayBusy
                    onClicked: DesktopData.displayCommand(["set-audio", String(sinkRow.modelData.id)])
                }
            }
        }
    }

    SettingsGroup {
        visible: DesktopData.ddcMonitors.length > 0
        title: "External brightness (DDC/CI)"
        Repeater {
            model: DesktopData.ddcMonitors
            SettingsRow {
                id: ddcRow
                required property var modelData
                title: modelData.model || ("Display " + modelData.bus)
                SettingSlider {
                    Layout.preferredWidth: Shared.DesktopStyle.px(240)
                    from: 0; to: 100; stepSize: 5
                    value: ddcRow.modelData.brightness ?? 50
                    format: v => Math.round(v) + "%"
                    onCommitted: v => DesktopData.setDdcBrightness(ddcRow.modelData.bus, v)
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        UiLabel {
            Layout.fillWidth: true
            text: "Super+Shift+D · Esc closes"
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.textSmall
        }
        UiButton {
            text: "All display settings…"
            glyph: "\u{F0493}"
            onClicked: { root.close(); root.settingsRequested() }
        }
    }
}
