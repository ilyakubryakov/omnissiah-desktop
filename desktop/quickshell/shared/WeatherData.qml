pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    property var forecast: ({})
    property double clock: Date.now()
    readonly property real checkedAt: forecast.updatedAt || 0
    readonly property bool loading: fetch.running
    property string error: ""
    property string location: ""
    readonly property bool configured: location !== ""
    function coordinates(value) {
        const parts = value.split(",").map(part => part.trim())
        if (parts.length !== 2 || parts.some(part => !/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(part)))
            return null
        const [latitude, longitude] = parts.map(Number)
        if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null
        return latitude.toFixed(4) + "," + longitude.toFixed(4)
    }
    function setLocation(value) {
        const next = value.trim() === "" ? "" : coordinates(value)
        if (next === null) return false
        store.setText(next + "\n")
        return true
    }
    property bool forceQueued: false
    function refresh(force) {
        if (!configured) return
        if (fetch.running) { if (force) forceQueued = true; return }
        fetch.request = location
        fetch.forced = !!force
        fetch.running = true
    }
    onLocationChanged: {
        forecast = ({})
        error = ""
        forceQueued = false
        refresh(false)
    }
    FileView {
        id: store
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix-weather"
        watchChanges: true
        printErrors: false
        blockWrites: true
        atomicWrites: true
        onFileChanged: reload()
        onSaved: reload()
        onSaveFailed: root.error = "Could not save the weather location."
        onLoaded: root.location = root.coordinates(text().trim()) || ""
    }
    SystemClock {
        enabled: root.configured
        precision: SystemClock.Minutes
        onDateChanged: root.clock = date.getTime()
    }
    Timer {
        interval: 15 * 60 * 1000
        running: root.configured && PowerState.screenOn
        repeat: true
        property bool wasRunning: false
        Component.onCompleted: wasRunning = running
        onRunningChanged: {
            if (running && !wasRunning) {
                root.clock = Date.now()
                if (root.clock - root.checkedAt >= 15 * 60 * 1000) root.refresh(false)
            }
            wasRunning = running
        }
        onTriggered: root.refresh(false)
    }
    Process {
        id: fetch
        property string request: ""
        property bool forced: false
        command: ["oninix-weather", forced ? "--weather-refresh" : "--weather"]
        stdout: StdioCollector { id: reply }
        onExited: code => {
            if (request !== root.location || root.forceQueued) {
                const force = root.forceQueued
                root.forceQueued = false
                Qt.callLater(() => root.refresh(force))
                if (request !== root.location) return
            }
            try {
                const data = JSON.parse(reply.text)
                if (code !== 0 || data.location !== request || !Array.isArray(data.hourly)
                    || !Array.isArray(data.daily) || !data.current || !Number.isFinite(data.updatedAt))
                    throw new Error("Forecast unavailable")
                root.forecast = data
                root.clock = Date.now()
                root.error = ""
            } catch (_) {
                root.error = root.checkedAt ? "Could not update. Showing the last available forecast."
                    : "Forecast unavailable. Please try again."
            }
        }
    }
}
