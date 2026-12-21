pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Io

QtObject {
    id: root
    required property var command
    property var task: null
    readonly property bool busy: task !== null
    signal finished(var reply)
    function send(data) {
        if (busy) return
        task = worker.createObject(root, {command: root.command, input: JSON.stringify(data)})
        if (!task) { finished({error: "Helper unavailable"}); return }
        watchdog.interval = 5000
        watchdog.restart()
        task.running = true
    }
    readonly property Timer watchdog: Timer {
        onTriggered: if (root.task) root.task.finish(true)
    }
    readonly property Component worker: Component {
        Process {
            id: job
            property string input: ""
            property var reply: null
            property var result: null
            property bool launched: false
            stdinEnabled: true
            onStarted: {
                if (root.task !== job) return
                launched = true
                root.watchdog.interval = 75000
                root.watchdog.restart()
                write(input)
                input = ""
                stdinEnabled = false
            }
            onRunningChanged: if (!running && !launched && root.task === job) finish(true)
            stdout: StdioCollector {
                onStreamFinished: {
                    try { job.reply = JSON.parse(text) || ({}) } catch (_) { job.reply = {} }
                    job.finish(false)
                }
            }
            onExited: code => { result = code; finish(false) }
            function finish(timeout) {
                if (root.task !== job || (!timeout && (result === null || reply === null))) return
                root.task = null
                root.watchdog.stop()
                if (timeout) running = false
                const fallback = timeout && launched ? "No reply. Check status before trying again." : "Helper unavailable"
                root.finished(!timeout && (reply.error || (result === 0 && reply.ok === true)) ? reply : {error: fallback})
                job.destroy()
            }
        }
    }
}
