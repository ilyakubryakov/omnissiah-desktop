pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Services.Pipewire
import Quickshell.Services.Mpris
import "DeviceLogic.js" as Devices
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
        return Devices.audioLabel(node)
    }
    readonly property var streams: {
        const rows = nodes.filter(n => n.isStream).map(n => ({
            id: n.id, name: n.name, label: deviceName(n), recording: n.isSink
        }))
        const anonymous = rows.filter(r => !r.recording && /^(Audio device|Playback|Audio Stream|Stream)$/i.test(r.label))
        if (anonymous.length === 1) {
            const candidates = Mpris.players.values.filter(p => p.playbackState === MprisPlaybackState.Playing &&
                p.identity && !rows.some(r => r.label.toLowerCase().includes(p.identity.toLowerCase())))
            if (candidates.length === 1) anonymous[0].label = candidates[0].identity
        }
        return rows
    }
    component DevicePicker: UiComboBox {
        id: picker
        required property bool input
        readonly property var devices: root.nodes.filter(n => !n.isStream && n.isSink !== input)
            .map(n => ({id: n.id, name: n.name, label: root.deviceName(n)}))
        Layout.preferredWidth: Shared.DesktopStyle.px(300)
        model: devices.map(n => n.label)
        currentIndex: devices.findIndex(n => n.id === (input ? Pipewire.defaultAudioSource : Pipewire.defaultAudioSink)?.id)
        Accessible.name: input ? "Input device" : "Output device"
        onActivated: index => {
            const choice = devices[index]
            const node = choice ? Devices.nodeFor(root.nodes, choice) : null
            if (!node || node.isStream || node.isSink === input) return
            if (input)
                Pipewire.preferredDefaultAudioSource = node
            else
                Pipewire.preferredDefaultAudioSink = node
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
        Keys.onPressed: event => {
            if (audio && event.key === Qt.Key_M && !event.isAutoRepeat && event.modifiers === Qt.NoModifier) {
                audio.muted = !audio.muted
                event.accepted = true
            }
        }
        spacing: Shared.DesktopStyle.space2
        UiSlider {
            id: volSlider
            Layout.preferredWidth: root.sliderWidth - Shared.DesktopStyle.px(52)
            from: 0; to: 1; stepSize: 0.01
            enabled: !!volume.audio
            tint: volume.audio?.muted ? Colors.muted : Colors.accent
            onMoved: if (volume.audio) volume.audio.volume = value
            Keys.onPressed: event => {
                if (!volume.audio || event.modifiers !== Qt.NoModifier ||
                    ![Qt.Key_Left, Qt.Key_Right].includes(event.key)) return
                const delta = event.key === Qt.Key_Left ? -0.05 : 0.05
                volume.audio.volume = Math.max(0, Math.min(1, volume.audio.volume + delta))
                event.accepted = true
            }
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
        footer: "Focus a volume slider · ← / → adjust by 5% · M toggles mute"
        SettingsRow {
            visible: !!Shared.AudioState.sink && !!Pipewire.defaultAudioSource
            title: "Mute input and output"
            subtitle: "Unmute each device separately"
            UiButton {
                text: "Mute both"
                enabled: !Shared.AudioState.sink?.audio?.muted || !Pipewire.defaultAudioSource?.audio?.muted
                onClicked: {
                    if (Pipewire.defaultAudioSource?.audio) Pipewire.defaultAudioSource.audio.muted = true
                    if (Shared.AudioState.sink?.audio) Shared.AudioState.sink.audio.muted = true
                }
            }
        }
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
            visible: !!Shared.AudioState.sink
            title: "Volume"
            Loader {
                active: !!Shared.AudioState.sink
                sourceComponent: VolumeControl { node: Shared.AudioState.sink }
            }
        }
        SettingsRow {
            visible: !!Shared.AudioState.selected && Shared.AudioState.selected !== Shared.AudioState.sink
            title: "DSP input"
            subtitle: Shared.AudioState.sink ? "Level before processing · media keys adjust the output"
                : "No single output detected · media keys paused"
            Loader {
                active: !!Shared.AudioState.selected && Shared.AudioState.selected !== Shared.AudioState.sink
                sourceComponent: VolumeControl { node: Shared.AudioState.selected }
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
            model: root.streams
            SettingsRow {
                id: stream
                required property var modelData
                title: modelData.label
                VolumeControl { node: Devices.nodeFor(root.nodes, stream.modelData) }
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
