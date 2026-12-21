pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Pipewire
import Quickshell.Io
import "AudioRoute.js" as Route

Singleton {
    id: root
    property string effectsConfig: ""
    readonly property var selected: Pipewire.defaultAudioSink
    readonly property var sink: !selected || Route.hardware(selected.name) ? selected
        : Route.resolve(selected, Pipewire.linkGroups.values, Pipewire.nodes.values,
            selected.name === "easyeffects_sink" ? effectsConfig : "")
    FileView {
        id: effects
        path: root.selected?.name === "easyeffects_sink"
            ? (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config")
                + "/easyeffects/db/easyeffectsrc" : ""
        printErrors: false
        watchChanges: true
        onPathChanged: root.effectsConfig = ""
        onLoaded: root.effectsConfig = path ? text() : ""
        onLoadFailed: root.effectsConfig = ""
        onFileChanged: { root.effectsConfig = ""; reload() }
    }
    IpcHandler {
        target: "volume"
        function adjust(action: string): string {
            const audio = root.output
            if (!root.sink?.ready || !audio || !Number.isFinite(audio.volume)) return "unavailable"
            if (action === "mute") audio.muted = !audio.muted
            else if (action === "up") audio.volume = Math.min(1, audio.volume + 0.05)
            else if (action === "down") audio.volume = Math.max(0, audio.volume - 0.05)
            else return "invalid"
            return "ok"
        }
    }
    readonly property var source: Pipewire.defaultAudioSource
    readonly property var output: sink ? sink.audio : null
    readonly property var input: source ? source.audio : null
    property bool outputSettled: false
    property bool inputSettled: false
    property real lastOutputVol: -1
    property bool lastOutputMuted: false
    property real lastInputVol: -1
    property bool lastInputMuted: false
    signal changed(string kind, string device, real volume, bool muted)

    PwObjectTracker {
        objects: [root.sink, root.source, root.selected].filter((n, i, all) => !!n && all.indexOf(n) === i)
    }

    function resetOutput() {
        outputSettled = false
        outputSettle.stop()
        if (Pipewire.ready && sink && sink.ready) outputSettle.restart()
    }
    function resetInput() {
        inputSettled = false
        inputSettle.stop()
        if (Pipewire.ready && source && source.ready) inputSettle.restart()
    }
    function snapshotOutput() {
        if (output && Number.isFinite(output.volume)) {
            lastOutputVol = output.volume
            lastOutputMuted = !!output.muted
        } else {
            lastOutputVol = -1
        }
    }
    function snapshotInput() {
        if (input && Number.isFinite(input.volume)) {
            lastInputVol = input.volume
            lastInputMuted = !!input.muted
        } else {
            lastInputVol = -1
        }
    }
    function announce(kind, settled, node, audio) {
        if (!settled || !Pipewire.ready || !node || !node.ready || !audio) return
        const vol = Number(audio.volume)
        if (!Number.isFinite(vol)) return
        const mut = !!audio.muted
        if (kind === "Output") {
            if (lastOutputVol < 0) { lastOutputVol = vol; lastOutputMuted = mut; return }
            if (Math.abs(vol - lastOutputVol) < 1e-4 && mut === lastOutputMuted) return
            lastOutputVol = vol
            lastOutputMuted = mut
        } else {
            if (lastInputVol < 0) { lastInputVol = vol; lastInputMuted = mut; return }
            if (Math.abs(vol - lastInputVol) < 1e-4 && mut === lastInputMuted) return
            lastInputVol = vol
            lastInputMuted = mut
        }
        changed(kind, node.nickname || node.description || node.name, vol, mut)
    }

    onSinkChanged: resetOutput()
    onSourceChanged: resetInput()
    Component.onCompleted: { resetOutput(); resetInput() }

    Connections {
        target: Pipewire
        function onReadyChanged() { root.resetOutput(); root.resetInput() }
    }
    Connections {
        target: root.sink
        function onReadyChanged() { root.resetOutput() }
    }
    Connections {
        target: root.source
        function onReadyChanged() { root.resetInput() }
    }

    Timer {
        id: outputSettle; interval: 350
        onTriggered: {
            if (Pipewire.ready && root.sink && root.sink.ready) {
                root.snapshotOutput()
                root.outputSettled = true
            }
        }
    }
    Timer {
        id: inputSettle; interval: 350
        onTriggered: {
            if (Pipewire.ready && root.source && root.source.ready) {
                root.snapshotInput()
                root.inputSettled = true
            }
        }
    }

    Connections {
        target: root.output
        function onVolumeChanged() { root.announce("Output", root.outputSettled, root.sink, root.output) }
        function onMutedChanged() { root.announce("Output", root.outputSettled, root.sink, root.output) }
    }
    Connections {
        target: root.input
        function onVolumeChanged() { root.announce("Microphone", root.inputSettled, root.source, root.input) }
        function onMutedChanged() { root.announce("Microphone", root.inputSettled, root.source, root.input) }
    }
}
