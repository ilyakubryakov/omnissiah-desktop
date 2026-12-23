import QtQuick
import Quickshell.Io
import "../shared" as Shared

// Only an explicit Generate sends a draft. The editor owns applying it.
Item {
    id: root
    visible: false
    property string provider: "local"
    property string error: ""
    readonly property bool busy: worker.running || pending
    property bool pending: false
    property string payload: ""
    signal draftReady(var spec)

    function generate(prompt, key, spec) {
        if (busy) return
        if (Shared.StationMode.gaming) {
            error = "Leave Game mode to generate a widget."
            return
        }
        error = ""
        payload = JSON.stringify({prompt: prompt, id: key, spec: spec, provider: provider})
        pending = true
        worker.stdinEnabled = true
        worker.running = true
        deadline.restart()
    }
    function cancel() {
        deadline.stop()
        pending = false
        payload = ""
        error = ""
        worker.running = false
    }
    onProviderChanged: cancel()
    Timer {
        id: deadline
        interval: 100000
        onTriggered: { root.cancel(); root.error = "Generation timed out." }
    }
    // A missing executable emits neither onExited nor a completed stdout stream.
    Timer {
        interval: 500
        running: root.pending && !worker.running
        onTriggered: {
            if (!root.pending || worker.running) return
            root.cancel()
            root.error = "Could not run the widget helper. Try again."
        }
    }
    Process {
        id: worker
        command: [DesktopData.helper, "widget-draft"]
        onStarted: {
            if (root.pending) write(root.payload)
            root.payload = ""
            stdinEnabled = false
        }
        stdout: StdioCollector {
            onStreamFinished: {
                if (!root.pending) return
                root.pending = false
                deadline.stop()
                let result = null
                try { result = JSON.parse(text) } catch (_) {}
                if (result?.draft) root.draftReady(result.draft)
                else root.error = result?.error || "No draft returned. Try again."
            }
        }
    }
}
