pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    readonly property string helper: "oninix-audio"
    property bool on: false
    property bool known: false
    property string error: ""
    property string pending: ""
    readonly property bool busy: pending !== ""

    function request(verb) {
        if (busy) return
        pending = verb
        audio.command = [helper, "system-sounds", verb]
        audio.running = true
    }

    function refresh() { request("status") }

    function toggle() {
        if (!known || busy) return
        error = ""
        known = false
        request(on ? "off" : "on")
    }

    function finish(code, output) {
        if (!busy) return
        let result = {}
        try { result = JSON.parse(output) || {} } catch (_) {}
        const ok = code === 0 && typeof result.on === "boolean"
        if (pending === "status") {
            if (ok) on = result.on
            known = ok
            pending = ""
        } else {
            if (!ok) {
                error = result.error || "Could not change system sounds"
                Quickshell.execDetached(["notify-send", "--app-name=Control Station", "--", "System sounds", error])
            }
            pending = ""
            Qt.callLater(root.refresh)
        }
    }

    Process {
        id: audio
        stdout: StdioCollector { id: reply }
        onExited: code => root.finish(code, reply.text)
        onRunningChanged: if (!running && root.busy) Qt.callLater(() => {
            if (!running && root.busy) root.finish(-1, "")
        })
    }
}
