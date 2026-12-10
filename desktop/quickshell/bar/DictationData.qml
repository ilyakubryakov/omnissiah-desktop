pragma ComponentBehavior: Bound
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../shared" as Shared

Singleton {
    id: root
    property bool opened: false
    property bool ready: false
    property bool pending: false
    property string error: ""
    property var data: ({phase:"idle", settings:{}, devices:[], download:{}, text:"", message:""})
    property var settings: ({})
    property var devices: []
    property var queue: []
    readonly property bool active: ["recording", "transcribing", "cancelling"].includes(data.phase)
    property int sequence: 0
    property var requests: ({})
    function call(value) {
        if (!ready) { error = "Dictation service is reconnecting. Try again in a moment."; return }
        if (pending) { if (value.op !== "status") queue = queue.concat([value]); return }
        value.requestId = ++sequence
        requests[value.requestId] = value
        pending = true
        backend.write(JSON.stringify(value) + "\n")
    }
    function refresh() { call({op:"status"}) }
    function setting(key, value) { const settings = {}; settings[key] = value; call({op:"settings", settings:settings}) }
    property string lastBoot: ""
    property int lastSeq: -1
    function applyStatus(snapshot) {
        if (!snapshot) return
        if (snapshot.boot && snapshot.boot !== root.lastBoot) {
            root.lastBoot = snapshot.boot
            root.lastSeq = -1
        }
        if (typeof snapshot.seq === "number") {
            if (snapshot.seq < root.lastSeq) return
            root.lastSeq = snapshot.seq
        }
        if (snapshot.phase === "recording" && (root.data.phase !== "recording" || snapshot.seconds < (root.data.seconds || 0))) root.error = ""
        root.data = snapshot
        if (JSON.stringify(root.settings) !== JSON.stringify(snapshot.settings)) root.settings = snapshot.settings
        if (JSON.stringify(root.devices) !== JSON.stringify(snapshot.devices)) root.devices = snapshot.devices
    }
    Process {
        id: backend
        running: true; stdinEnabled: true
        command: ["oninix-dictation"]
        onStarted: { root.ready = true; root.refresh() }
        stdout: SplitParser { onRead: line => {
            try {
                const reply = JSON.parse(line)
                if (reply.event === "status") {
                    root.applyStatus(reply.data)
                    return
                }
                const request = root.requests[reply.requestId]
                delete root.requests[reply.requestId]; root.pending = false
                if (root.queue.length) { const next = root.queue[0]; root.queue = root.queue.slice(1); Qt.callLater(() => root.call(next)) }
                if (!reply.ok) { root.error = reply.message; return }
                if (!request) return
                if (request.op !== "status") root.error = ""
                root.applyStatus(reply.data)
            } catch (_) { root.pending = false; root.error = "Dictation response could not be read." }
        } }
        onExited: { root.ready = false; root.pending = false; root.requests = ({}); reconnect.restart() }
    }
    Timer { id: reconnect; interval: 2000; onTriggered: backend.running = true }
    property real voice: 0
    property bool voiceLive: false
    readonly property real level: voiceLive ? voice : (data.level || 0)
    Process {
        id: meter
        running: root.ready && root.data.phase === "recording"
        command: ["oninix-dictation", "levels"]
        stdout: SplitParser { onRead: line => { root.voice = Math.min(1, Math.max(0, (parseInt(line) || 0) / 100)); root.voiceLive = true } }
        onRunningChanged: if (!running) { root.voice = 0; root.voiceLive = false }
    }
    Timer {
        interval: root.active || root.data.download?.state === "downloading" ? 250 : root.opened ? 2000 : 15000
        repeat: true; running: root.ready && (Shared.PowerState.screenOn || root.active)
        triggeredOnStart: false; onTriggered: root.refresh()
    }
    onOpenedChanged: if (opened) refresh()
}
