pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "WallpaperLogic.js" as Wallpaper
import "PanelInput.js" as InputLogic

Scope {
    id: root
    required property var output
    required property bool bottom
    required property real bandHeight
    required property color surface
    required property real requested
    required property bool adaptive
    readonly property bool sampling: adaptive && requested < 1 && !!output
    property string overrideKey: ""
    property string overrideUrl: ""
    readonly property string preview: !sampling ? "" : overrideKey ? overrideUrl : ShellLayout.wallpaperPreview
    readonly property var strip: InputLogic.panelStrip(probe.sourceSize.width, probe.sourceSize.height,
        output?.width || 0, output?.height || 0, bandHeight, bottom)
    readonly property real alpha: {
        if (!sampling) return requested
        if (!strip || !palette.colors.length) return 1
        const titleFloor = Math.min(4.5, ShellLayout.contrast(Colors.foreground, surface))
        const mutedFloor = Math.min(3, ShellLayout.contrast(Colors.muted, surface))
        let opacity = requested
        for (const behind of palette.colors) {
            while (opacity < 1) {
                const shown = ShellLayout.blend(behind, surface, opacity)
                if (ShellLayout.contrast(Colors.foreground, shown) >= titleFloor &&
                    ShellLayout.contrast(Colors.muted, shown) >= mutedFloor) break
                opacity += 0.05
            }
        }
        return Math.min(1, opacity)
    }

    FileView {
        id: state
        path: root.sampling ? Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-desktop/wallpaper.json" : ""
        printErrors: false
        watchChanges: root.sampling
        onFileChanged: reload()
        onLoaded: { root.stateReady = root.sampling; root.selectOverride() }
        onLoadFailed: { root.stateReady = false; root.overrideKey = "" }
    }
    function selectOverride() {
        const saved = Wallpaper.parse(state.text())
        const name = output?.name || ""
        overrideKey = sampling && saved.outputs[name] ? Wallpaper.imageKey(saved, name) : ""
    }
    property bool stateReady: false
    onSamplingChanged: if (!sampling) { stateReady = false; overrideKey = "" }
    onOutputChanged: if (sampling && stateReady) selectOverride()
    onOverrideKeyChanged: {
        overrideUrl = ""
        if (overrideKey) Qt.callLater(lookup)
    }
    function lookup() {
        if (!overrideKey || reader.running) return
        reader.key = overrideKey
        reader.command = [DesktopData.helper, "wallpaper-preview", overrideKey.slice(overrideKey.indexOf(" ") + 1)]
        reader.running = true
    }
    Process {
        id: reader
        property string key: ""
        stdout: StdioCollector {
            onStreamFinished: {
                if (reader.key !== root.overrideKey) return
                try { root.overrideUrl = JSON.parse(text).url || "" } catch (_) { root.overrideUrl = "" }
            }
        }
        onExited: if (key !== root.overrideKey) Qt.callLater(root.lookup)
    }
    Image {
        id: probe
        visible: false
        source: root.preview
        asynchronous: true
    }
    ColorQuantizer {
        id: palette
        source: probe.status === Image.Ready && root.strip ? root.preview : ""
        imageRect: root.strip ? Qt.rect(root.strip.x, root.strip.y, root.strip.width, root.strip.height) : Qt.rect(0, 0, 1, 1)
        rescaleSize: 64
        depth: 2
    }
}
