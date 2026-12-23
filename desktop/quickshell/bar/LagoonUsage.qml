pragma Singleton
import QtQuick
import Quickshell
import "../shared" as Shared

// Count display-on minutes only while the widget is installed, and hold
// session-local focus timer state without leaving this session.
Singleton {
    id: root
    readonly property bool installed: ShellLayout.lagoonWidgets.includes("screentime")
    property string day: ""
    property var hours: Array(24).fill(0)
    readonly property int minutes: hours.reduce((total, value) => total + value, 0)
    property double focusUntil: 0

    function focus(mins) {
        if (mins > 0) focusUntil = Date.now() + mins * 60000
        else focusUntil = 0
    }

    function sample(add) {
        const now = new Date()
        if (day !== now.toDateString()) {
            day = now.toDateString()
            hours = Array(24).fill(0)
        }
        if (!add) return
        const next = hours.slice()
        next[now.getHours()] = Math.min(60, next[now.getHours()] + 1)
        hours = next
    }
    Timer {
        interval: 60000
        running: root.installed && Shared.PowerState.screenOn
        repeat: true
        onRunningChanged: if (running) root.sample(false)
        onTriggered: root.sample(true)
    }
    Timer {
        interval: 1000
        running: root.focusUntil > 0
        repeat: true
        onTriggered: {
            if (Date.now() >= root.focusUntil) root.focusUntil = 0
        }
    }
}
