pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import "../shared" as Shared
import "MusicVizLogic.js" as Viz

Singleton {
    id: root
    readonly property bool available: Quickshell.env("ONINIX_MUSIC_VISUALIZER") !== "0"
    readonly property int bars: 96
    property bool open: false
    property bool shown: false
    readonly property int frameRate: 60
    property var levels: []
    readonly property bool running: cava.running
    property bool cardSeen: false
    readonly property bool pinned: available && ShellLayout.lagoonWidgets.includes("oninixvisualizer")
    readonly property bool playing: PanelBriefing.player !== null
        && PanelBriefing.player.playbackState === MprisPlaybackState.Playing
    readonly property bool wanted: Viz.cavaWanted(open && shown, pinned && cardSeen, Shared.PowerState.screenOn, playing)
    function pin() {
        if (ShellLayout.toggleWidget("oninixvisualizer", true)) {
            ShellLayout.revealWidget("oninixvisualizer")
            hide()
        }
    }
    function unpin() {
        ShellLayout.toggleWidget("oninixvisualizer", false)
    }

    readonly property size minimumSize: Qt.size(Shared.DesktopStyle.px(360), Shared.DesktopStyle.px(200))
    readonly property size defaultSize: Qt.size(Shared.DesktopStyle.px(960), Shared.DesktopStyle.px(600))
    property var savedSize: null
    property size initialSize: defaultSize

    function show() {
        if (!available || open) return
        const size = Viz.restoredSize(savedSize, defaultSize, minimumSize, {width: 16384, height: 16384})
        initialSize = Qt.size(size.width, size.height)
        open = true
    }
    function hide() { open = false }
    onWantedChanged: cava.running = wanted
    function toggle() { open ? hide() : show() }
    function rememberSize(width, height) {
        const size = {width: Math.round(width), height: Math.round(height)}
        if (savedSize && savedSize.width === size.width && savedSize.height === size.height) return
        savedSize = size
        write.restart()
    }
    function flushSize() {
        if (!write.running) return
        write.stop()
        store.setText(JSON.stringify(savedSize))
    }
    Timer { id: write; interval: 800; onTriggered: store.setText(JSON.stringify(root.savedSize)) }

    Process {
        id: cava
        command: ["cava", "-p", Quickshell.env("ONINIX_SHARE") + "/quickshell/cava-viz.conf"]
        stdout: SplitParser {
            onRead: line => {
                const values = Viz.parse(line, root.bars)
                if (values) root.levels = values
            }
        }
        onRunningChanged: if (!running) root.levels = []
    }
    Timer { interval: 2000; repeat: true; running: root.wanted && !cava.running; onTriggered: cava.running = true }
    FileView {
        id: store
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix-music-visualizer.json"
        printErrors: false
        atomicWrites: true
        onLoaded: { try { root.savedSize = JSON.parse(text()) } catch (_) { root.savedSize = null } }
    }
}
