pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../shared" as Shared

Singleton {
    readonly property bool locked: lockMarker.loaded && lockMarker.text().trim() === "1"

    Timer { interval: 2000; running: !lockMarker.loaded; repeat: true; onTriggered: lockMarker.reload() }
    FileView {
        id: lockMarker
        path: Shared.StationMode.directory + "/locked"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
    }

    Connections {
        target: Shared.StationMode
        function onModeChanged() { lockMarker.reload() }
    }

}
