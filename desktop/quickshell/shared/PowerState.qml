pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root
    readonly property string directory: Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-power"
    readonly property var sleepCommand: ["systemctl", Quickshell.env("ONINIX_LAPTOP") === "1" ? "sleep" : "suspend"]
    readonly property var hibernateCommand: ["systemctl", "hibernate"]
    property bool onBattery: false
    property bool policyScreenOn: true
    property bool desktopDpmsOn: true
    readonly property bool screenOn: policyScreenOn && desktopDpmsOn
    property bool call: false

    Component.onCompleted: stateFile.reload()

    property FileView directoryBootstrap: FileView {
        path: root.directory
        preload: false
        watchChanges: true
        printErrors: false
        onFileChanged: {
            stateFile.reload()
            watchChanges = false
        }
    }

    property FileView stateFile: FileView {
        path: root.directory + "/state.json"
        watchChanges: true
        printErrors: false
        preload: false
        blockAllReads: true
        onFileChanged: reload()
        onLoaded: {
            try {
                const s = JSON.parse(text())
                root.onBattery = s.on_battery === true
                root.policyScreenOn = s.screen_on !== false
                root.call = s.call === true
            } catch (_) {
                root.onBattery = false
                root.policyScreenOn = true
                root.call = false
            }
        }
        onLoadFailed: {
            root.onBattery = false
            root.policyScreenOn = true
            root.call = false
        }
    }
}
