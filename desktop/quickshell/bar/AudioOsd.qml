import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Io
import "../shared" as Shared

PanelWindow {
    id: root
    screen: Shared.Screens.main
    visible: hide.running && Shared.Screens.main !== null && !Shared.StationMode.gaming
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
    property real quietUntil: 0
    property real quietVolume: -1

    function showLevel(nextKind, nextLevel, nextMuted) {
        kind = nextKind
        volume = nextLevel
        muted = !!nextMuted
        if (!Shared.StationMode.gaming) hide.restart()
    }

    FileView {
        id: quiet
        path: Quickshell.env("XDG_RUNTIME_DIR") ? Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-duck-quiet" : ""
        watchChanges: true
        printErrors: false
        onLoaded: {
            const parts = text().trim().split(/\s+/)
            root.quietUntil = Number(parts[0]) || 0
            root.quietVolume = parts.length > 1 ? Number(parts[1]) : -1
        }
        onLoadFailed: { root.quietUntil = 0; root.quietVolume = -1 }
        onFileChanged: reload()
    }
    Connections {
        target: Shared.AudioState
        function onChanged(kind, device, volume, muted) {
            root.kind = kind; root.device = device; root.volume = volume; root.muted = muted
            if (kind === "Output" && !quiet.loaded && quiet.path) quiet.reload()
            show.restart()
        }
    }
    Timer {
        id: show; interval: 150
        onTriggered: {
            const ducking = root.kind === "Output" && Date.now() / 1000 < root.quietUntil
                && (root.quietVolume < 0 || Math.abs(root.volume - root.quietVolume) < 0.02)
            if (!ducking && !Shared.StationMode.gaming) hide.restart()
        }
    }
    Timer { id: hide; interval: 1200 }

    OsdCard {
        id: card
        anchors.fill: parent
        kind: root.kind
        level: root.volume
        muted: root.muted
        animated: root.visible
        radius: Shared.DesktopStyle.radiusCard
        border.color: Colors.windowOutline
    }
}
