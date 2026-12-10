pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Services.Pipewire
import "../shared" as Shared

ColumnLayout {
    id: root
    property bool studioExpanded: false
    property var denoise: ({})
    property string denoiseError: ""
    spacing: Shared.DesktopStyle.space6
    readonly property int sliderWidth: Shared.DesktopStyle.px(300)
    readonly property var nodes: Pipewire.nodes.values.filter(n => n.audio)
    Process {
        id: denoiseRead
        running: true
        command: ["oninix-audio", "denoise", "status"]
        stdout: StdioCollector { onStreamFinished: { try { root.denoise = JSON.parse(text) } catch (_) { root.denoise = {} } } }
    }
    Process {
        id: denoiseToggle
        stdout: StdioCollector { onStreamFinished: { try { const d = JSON.parse(text); root.denoiseError = d.error || ""; if (!d.error) root.denoise = d } catch (_) { root.denoiseError = "Could not switch noise cancelling" } } }
    }
    onVisibleChanged: if (visible && !denoiseRead.running && !denoiseToggle.running) denoiseRead.running = true
    PwObjectTracker {
        objects: root.nodes
    }
    function deviceName(node) {
        return (node.description || node.name || "Audio device").replace(/^.* HD Audio /, "");
    }
    component DevicePicker: UiComboBox {
        id: picker
        required property bool input
        readonly property var devices: root.nodes.filter(n => !n.isStream && n.isSink !== input)
        Layout.preferredWidth: Shared.DesktopStyle.px(300)
        model: devices.map(n => root.deviceName(n))
        currentIndex: devices.indexOf(input ? Pipewire.defaultAudioSource : Pipewire.defaultAudioSink)
        Accessible.name: input ? "Input device" : "Output device"
        onActivated: index => {
            if (input)
                Pipewire.preferredDefaultAudioSource = devices[index];
            else
                Pipewire.preferredDefaultAudioSink = devices[index];
        }
        palette.button: Colors.selection
        palette.buttonText: Colors.foreground
        palette.base: Colors.background
        palette.text: Colors.foreground
        palette.highlight: Colors.accent
        palette.highlightedText: Colors.background
    }
    component VolumeControl: RowLayout {
        id: volume
        required property var node
        readonly property var audio: node?.audio ?? null
        spacing: Shared.DesktopStyle.space2
        UiSlider {
            id: volSlider
            Layout.preferredWidth: root.sliderWidth - Shared.DesktopStyle.px(52)
            from: 0; to: 1; stepSize: 0.01
            enabled: !!volume.audio
            tint: volume.audio?.muted ? Colors.muted : Colors.accent
            onMoved: if (volume.audio) volume.audio.volume = value
            Accessible.name: "Volume " + (volume.node?.description || "")
            Binding {
                target: volSlider; property: "value"
                value: volume.audio?.volume ?? 0
                when: !volSlider.pressed
                restoreMode: Binding.RestoreNone
            }
        }
        UiLabel {
            Layout.preferredWidth: Shared.DesktopStyle.px(46)
            horizontalAlignment: Text.AlignRight
            font.features: { "tnum": 1 }
            text: volume.audio ? Math.round(volume.audio.volume * 100) + "%" : "—"
            color: Colors.muted
        }
        UiButton {
            enabled: !!volume.audio
            text: volume.audio?.muted ? "Muted" : "Mute"
            selected: !!volume.audio?.muted
            onClicked: if (volume.audio) volume.audio.muted = !volume.audio.muted
        }
    }

    SettingsGroup {
        title: "Output"
        SettingsRow {
            title: "Output device"
            DevicePicker { input: false }
        }
        SettingsRow {
            title: "System sounds"
            subtitle: "Event and notification beeps; music and apps are not affected"
            SystemSoundsButton {}
        }
        SettingsRow {
            visible: !!Pipewire.defaultAudioSink
            title: "Volume"
            Loader {
                active: !!Pipewire.defaultAudioSink
                sourceComponent: VolumeControl { node: Pipewire.defaultAudioSink }
            }
        }
    }

    SettingsGroup {
        title: "Microphone"
        SettingsRow {
            title: "Input device"
            subtitle: Pipewire.defaultAudioSource ? "" : "No input device"
            DevicePicker { input: true }
        }
        SettingsRow {
            visible: !!Pipewire.defaultAudioSource
            title: "Input volume"
            Loader {
                active: !!Pipewire.defaultAudioSource
                sourceComponent: VolumeControl { node: Pipewire.defaultAudioSource }
            }
        }
        SettingsRow {
            visible: root.denoise.available === true
            title: "Noise cancelling"
            subtitle: root.denoiseError || (root.denoise.on ? "Calls use Mic (denoised); raw input stays available for recording" : "Remove keyboard, fan and room noise from calls")
            UiSwitch {
                name: "Microphone noise cancelling"
                checked: !!root.denoise.on
                enabled: !denoiseRead.running && !denoiseToggle.running
                onToggled: on => {
                    root.denoiseError = ""
                    denoiseToggle.command = ["oninix-audio", "denoise", on ? "on" : "off"]
                    denoiseToggle.running = true
                }
            }
        }
    }

    SettingsGroup {
        title: "Applications"
        SettingsRow {
            visible: !root.nodes.some(n => n.isStream)
            subtitle: "No applications playing or recording audio"
        }
        Repeater {
            model: root.nodes.filter(n => n.isStream)
            SettingsRow {
                id: stream
                required property var modelData
                title: root.deviceName(modelData)
                VolumeControl { node: stream.modelData }
            }
        }
    }

    SettingsGroup {
        title: "Music / recording"
        SettingsRow {
            title: "Studio tools"
            UiButton {
                glyph: "\u{F075A}"
                text: root.studioExpanded ? "Collapse" : "Show"
                selected: root.studioExpanded
                onClicked: root.studioExpanded = !root.studioExpanded
            }
        }
        SettingsRow {
            visible: root.studioExpanded
            stacked: true
            Loader {
                Layout.fillWidth: true
                active: root.studioExpanded
                sourceComponent: Shared.MusicControls {}
            }
        }
    }
}
