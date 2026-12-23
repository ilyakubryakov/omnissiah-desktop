pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../shared" as Shared

Singleton {
    id: root
    property string recordingToken: ""
    readonly property bool recording: !!recordingToken
    property bool awake: false
    readonly property string scripts: Quickshell.env("ONINIX_SHARE") + "/hypr/scripts/"
    function toggleAwake() { if (!keepAwake.running) keepAwake.running = true }
    function stopRecording(token = recordingToken) {
        if (!token || token !== recordingToken || stopRecord.running) return
        stopRecord.command = [scripts + "screenrecord.sh", "stop", token]
        stopRecord.running = true
    }
    function captureAfterClose(arg) {
        Quickshell.execDetached(["sh", "-c", "sleep 0.3; exec \"$1\" --start-only \"$2\"", "sh", scripts + "shot.sh", arg])
    }
    Process {
        id: stopRecord
        onExited: { recorder.running = true; DesktopData.refresh() }
    }
    Process {
        id: keepAwake
        command: [root.scripts + "keep-awake.sh"]
        onExited: {
            awakeProbe.running = true
            DesktopData.refresh()
        }
    }
    Timer {
        interval: root.recording ? 2000 : 15000
        running: Shared.PowerState.screenOn; repeat: true; triggeredOnStart: true
        onTriggered: if (!recorder.running) recorder.running = true
    }
    Timer {
        interval: 15000; running: Shared.PowerState.screenOn; repeat: true; triggeredOnStart: true
        onTriggered: if (!awakeProbe.running) awakeProbe.running = true
    }
    Connections { target: DesktopData; function onActionDone(name) { if (!awakeProbe.running) awakeProbe.running = true } }
    Process {
        id: awakeProbe
        command: ["systemctl", "--user", "is-active", "--quiet", "oninix-keep-awake.service"]
        onExited: code => root.awake = code === 0
    }
    Process {
        id: recorder
        command: ["systemctl", "--user", "show", "-p", "ActiveState", "-p", "InvocationID", "oninix-screenrecord.service"]
        stdout: StdioCollector {
            onStreamFinished: {
                const match = /^InvocationID=([a-f0-9]{32})$/m.exec(text)
                root.recordingToken = match && /^ActiveState=active$/m.test(text) ? match[1] : ""
            }
        }
    }
}
