pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "OfficeScene.js" as Scene

Singleton {
    id: root

    property bool enabled: false
    property bool exposed: false
    property bool suspended: false
    readonly property bool watching: enabled && !suspended
    property var snapshot: null
    property bool stale: false
    property string openError: ""
    readonly property bool canOpenTerminal: watching && !stale && !opener.pending
    readonly property string helper: "oninix-agents-live"
    readonly property var agents: snapshot?.agents ?? []
    property real offlineSince: 0
    property real startedAt: 0
    property int retryDelay: 1000

    function updateSuspension() {
        if (!enabled || exposed) {
            suspendDelay.stop()
            suspended = false
        } else if (!suspended && !suspendDelay.running) {
            suspendDelay.start()
        }
    }

    onEnabledChanged: updateSuspension()
    onExposedChanged: updateSuspension()

    function markOffline() {
        if (!offlineSince) offlineSince = Date.now()
        if (!watching || stale || staleTimer.running) return
        const remaining = 30000 - (Date.now() - offlineSince)
        if (remaining <= 0) stale = true
        else {
            staleTimer.interval = remaining
            staleTimer.start()
        }
    }

    function watcherStopped() {
        if (!watching || watcher.running || retry.running) return
        markOffline()
        if (startedAt && Date.now() - startedAt >= 30000) retryDelay = 1000
        startedAt = 0
        retry.interval = retryDelay
        retryDelay = Math.min(retryDelay * 2, 30000)
        retry.start()
    }

    onWatchingChanged: {
        staleTimer.stop()
        offlineSince = 0
        stale = false
        startedAt = 0
        if (watching) {
            retryDelay = 1000
            markOffline()
            watcher.running = true
        } else {
            retry.stop()
            watcher.running = false
            openError = ""
        }
    }

    function openAgent(id: string) {
        if (!canOpenTerminal) return
        const agent = agents.find(row => row.id === id)
        if (agent?.kind !== "interactive") return
        openError = ""
        opener.pending = true
        opener.exec([helper, "open", agent.id])
    }

    Timer {
        id: suspendDelay
        interval: 10000
        onTriggered: if (root.enabled && !root.exposed) root.suspended = true
    }
    Timer { id: staleTimer; onTriggered: root.stale = true }
    Timer { id: retry; onTriggered: if (root.watching) watcher.running = true }
    Timer { id: errorTimeout; interval: 5000; onTriggered: root.openError = "" }
    onOpenErrorChanged: {
        if (openError) errorTimeout.restart()
        else errorTimeout.stop()
    }

    Process {
        id: watcher
        command: [root.helper, "watch"]
        onStarted: root.startedAt = Date.now()
        onExited: Qt.callLater(root.watcherStopped)
        onRunningChanged: if (!running) Qt.callLater(root.watcherStopped)
        stdout: SplitParser {
            onRead: line => {
                if (!root.watching) return
                const value = Scene.snapshot(line)
                if (!value) return
                root.snapshot = value
                root.offlineSince = 0
                root.stale = false
                staleTimer.stop()
            }
        }
    }

    Process {
        id: opener
        property bool pending: false
        stderr: StdioCollector { id: openOutput }
        onExited: code => {
            pending = false
            if (root.watching && code !== 0)
                root.openError = openOutput.text.trim().split("\n")[0].slice(0, 180) || "Could not open agent session"
        }
        onRunningChanged: if (!running && pending) Qt.callLater(() => {
            if (running || !pending) return
            pending = false
            if (root.watching) root.openError = "Could not start oninix-agents-live"
        })
    }
}
