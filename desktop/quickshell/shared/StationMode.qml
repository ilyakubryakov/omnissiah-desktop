pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root
    readonly property string directory: Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-desktop"
    property string mode: "normal"
    readonly property bool gaming: mode === "game"
    Component.onCompleted: modeFile.reload()

    property FileView directoryBootstrap: FileView {
        path: root.directory
        preload: false
        watchChanges: true
        printErrors: false
        onFileChanged: {
            modeFile.reload()
            watchChanges = false
        }
    }

    property FileView modeFile: FileView {
        path: root.directory + "/mode.json"
        watchChanges: true
        printErrors: false
        preload: false
        blockAllReads: true
        onFileChanged: reload()
        onLoaded: {
            try { root.mode = JSON.parse(text()).name || "normal" }
            catch (_) { root.mode = "normal" }
        }
        onLoadFailed: root.mode = "normal"
    }
}
