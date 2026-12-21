import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Io
import "../shared" as Shared

PanelWindow {
    id: root
    screen: Shared.Screens.main
    property bool shown: false
    visible: shown && Shared.Screens.main !== null && !Shared.StationMode.gaming
    anchors { bottom: true }
    property var dictationOsd: null
    margins.bottom: PanelStyle.osdInset
        + (dictationOsd?.visible && dictationOsd.screen === root.screen
           ? dictationOsd.implicitHeight + Shared.DesktopStyle.space2 : 0)
    implicitWidth: card.implicitWidth
    implicitHeight: card.implicitHeight
    exclusionMode: ExclusionMode.Ignore
    color: "transparent"
    focusable: false
    mask: Region { }
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-audio-osd"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    property string kind: "Output"
    property string device: ""
    property real volume: 0
    property bool muted: false
    property string pendingKind: "Output"
    property string pendingDevice: ""
    property real pendingVolume: 0
    property bool pendingMuted: false
    property int eventSeq: 0
    property int audioSeq: 0
    property int brightnessSeq: 0
    property int shownSeq: 0
    property bool brightnessPending: false
    property real quietUntil: 0
    property real quietVolume: -1

    function isDucking(nextKind, nextVolume) {
        return nextKind === "Output" && Date.now() / 1000 < root.quietUntil
            && (root.quietVolume < 0 || Math.abs(nextVolume - root.quietVolume) < 0.02)
    }

    function showLevel(nextKind, nextLevel, nextMuted, seq, nextDevice) {
        const level = Number(nextLevel)
        if (!Number.isFinite(level)) return
        if (Shared.StationMode.gaming) { shown = false; show.stop(); hide.stop(); return }
        const stamp = seq === undefined ? ++eventSeq : seq
        if (stamp < shownSeq) return
        shownSeq = stamp
        kind = nextKind
        if (nextDevice !== undefined) device = nextDevice
        volume = nextKind === "Brightness" ? Math.max(0, Math.min(1, level)) : Math.max(0, level)
        muted = !!nextMuted
        shown = true
        hide.restart()
    }

    function refreshBrightness() {
        if (Shared.StationMode.gaming) { shown = false; show.stop(); hide.stop(); return }
        brightnessSeq = ++eventSeq
        if (brightnessProbe.running) { brightnessPending = true; return }
        brightnessPending = false
        brightnessProbe.running = true
    }

    Process {
        id: brightnessProbe
        command: ["brightnessctl", "-c", "backlight", "-m"]
        stdout: StdioCollector {
            onStreamFinished: {
                if (Shared.StationMode.gaming) return
                const line = text.trim().split("\n")[0] || ""
                const cols = line.split(",")
                if (cols.length >= 5) {
                    const cur = Number(cols[2])
                    const max = Number(cols[4])
                    if (Number.isFinite(cur) && Number.isFinite(max) && max > 0) {
                        root.showLevel("Brightness", cur / max, false, root.brightnessSeq)
                    }
                }
            }
        }
        onExited: {
            if (root.brightnessPending) {
                root.brightnessPending = false
                if (!Shared.StationMode.gaming) brightnessProbe.running = true
            }
        }
    }

    Connections {
        target: Shared.StationMode
        function onGamingChanged() {
            if (Shared.StationMode.gaming) {
                root.brightnessPending = false
                root.shownSeq = ++root.eventSeq
                root.shown = false
                show.stop(); hide.stop()
            }
        }
    }

    FileView {
        path: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/oninix-duck-quiet"
        watchChanges: true
        printErrors: false
        onLoaded: {
            const parts = text().trim().split(/\s+/)
            root.quietUntil = Number(parts[0]) || 0
            root.quietVolume = parts.length > 1 ? Number(parts[1]) : -1
        }
        onFileChanged: reload()
    }
    Connections {
        target: DesktopData
        ignoreUnknownSignals: true
        function onBacklightAdjusted(level) {
            if (Number.isFinite(level) && !Shared.StationMode.gaming)
                root.showLevel("Brightness", level / 100, false, ++root.eventSeq)
        }
    }
    Connections {
        target: Shared.AudioState
        function onChanged(kind, device, volume, muted) {
            if (Shared.StationMode.gaming) return
            const level = Number(volume)
            if (!Number.isFinite(level)) return
            root.pendingKind = kind; root.pendingDevice = device
            root.pendingVolume = level; root.pendingMuted = !!muted
            root.audioSeq = ++root.eventSeq
            if (root.shown && root.kind === kind && !root.isDucking(kind, level)) {
                show.stop()
                root.showLevel(kind, level, muted, root.audioSeq, device)
                return
            }
            if (!show.running) show.start()
        }
    }
    Timer {
        id: show; interval: 100
        onTriggered: {
            if (Shared.StationMode.gaming) { root.shown = false; hide.stop(); return }
            if (root.audioSeq < root.shownSeq) return
            if (!root.isDucking(root.pendingKind, root.pendingVolume)) {
                root.showLevel(root.pendingKind, root.pendingVolume, root.pendingMuted, root.audioSeq, root.pendingDevice)
            }
        }
    }
    Timer {
        id: hide
        interval: 1200
        onTriggered: root.shown = false
    }

    OsdCard {
        id: card
        anchors.fill: parent
        kind: root.kind
        level: root.volume
        muted: root.muted
        animated: root.shown
        radius: Shared.DesktopStyle.radiusCard
        border.color: Colors.windowOutline
    }
}
