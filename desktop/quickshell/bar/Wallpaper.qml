pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import "../shared" as Shared
import "WallpaperLogic.js" as Logic

Scope {
    id: root
    required property var screens
    readonly property string directory: Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-desktop"
    readonly property string livewallStatusPath: Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-livewall/status.json"
    property var wallpapers: Logic.parse("")
    property string liveOutput: ""
    property int bootstrapAttempts: 0

    property var pendingMarks: []
    function surfaceMapped(output) {
        if (!/^[\w.:-]{1,64}$/.test(output)) return
        if (!pendingMarks.includes(output)) pendingMarks = pendingMarks.concat([output])
        markNext()
    }
    function markNext() {
        if (surfaceMarker.running || !pendingMarks.length) return
        const next = pendingMarks.slice(), output = next.shift()
        pendingMarks = next
        surfaceMarker.command = ["sh", "-c", 'd="$XDG_RUNTIME_DIR/oninix-desktop"; mkdir -p "$d" && touch "$d/wallpaper-surface.$1"', "mark", output]
        surfaceMarker.running = true
    }
    Process {
        id: surfaceMarker
        onExited: {
            if (!root.pendingMarks.length) stateFile.reload()
            Qt.callLater(root.markNext)
        }
    }

    FileView {
        path: Quickshell.env("XDG_RUNTIME_DIR")
        preload: false
        watchChanges: !liveStatusFile.loadedOnce
        printErrors: false
        onFileChanged: liveStatusFile.reload()
    }
    FileView {
        path: Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-livewall"
        preload: false
        watchChanges: !liveStatusFile.loadedOnce
        printErrors: false
        onFileChanged: liveStatusFile.reload()
    }
    FileView {
        id: liveStatusFile
        property bool loadedOnce: false
        path: root.livewallStatusPath
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            loadedOnce = true
            try {
                const st = JSON.parse(text())
                root.liveOutput = (st && st.state === "playing" && typeof st.output === "string")
                    ? st.output : ""
            } catch (_) {
                root.liveOutput = ""
            }
        }
        onLoadFailed: root.liveOutput = ""
    }

    FileView {
        path: root.directory
        preload: false
        watchChanges: !stateFile.loadedOnce
        printErrors: false
        onFileChanged: stateFile.reload()
    }
    FileView {
        id: stateFile
        property bool loadedOnce: false
        path: root.directory + "/wallpaper.json"
        watchChanges: true
        printErrors: false
        blockAllReads: true
        onFileChanged: reload()
        onLoaded: {
            root.wallpapers = Logic.parse(text())
            loadedOnce = true
        }
    }
    Timer {
        interval: 500
        repeat: true
        running: root.screens.length > 0 && !stateFile.loadedOnce && root.bootstrapAttempts < 8
        onTriggered: { root.bootstrapAttempts++; stateFile.reload() }
    }
    Component.onCompleted: stateFile.reload()

    Variants {
        model: root.screens
        PanelWindow {
            id: surface
            required property var modelData
            screen: modelData
            color: Colors.background
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Background
            WlrLayershell.namespace: "oninix-wallpaper"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

            readonly property string wanted: Logic.imageKey(root.wallpapers, modelData.name)
            readonly property size pixels: Qt.size(Math.ceil(width * devicePixelRatio), Math.ceil(height * devicePixelRatio))
            readonly property bool sized: width > 0 && height > 0
            readonly property var layers: [first, second]
            property int shown: -1
            readonly property int fadeTime: Shared.PowerState.screenOn ? Shared.DesktopStyle.slow : 0

            function request() {
                if (!wanted || !sized) return
                const backIndex = shown === 0 ? 1 : 0, back = layers[backIndex]
                if (shown >= 0 && layers[shown].key === wanted) {
                    if (!fade.running) back.key = ""
                    return
                }
                if (back.key === wanted) {
                    if (back.status === Image.Ready)
                        present(backIndex, fade.running && shown >= 0 ? 1 - layers[shown].opacity : 0)
                    return
                }
                if (fade.running) return
                back.key = wanted
            }
            function loaded(index) {
                const image = layers[index]
                if (index === shown || !image.key || image.key !== wanted) return
                if (image.status === Image.Ready) present(index)
                else if (image.status === Image.Error) {
                    console.warn("Wallpaper decode failed on " + modelData.name)
                    image.key = ""
                }
            }
            function present(index, opacity = 0) {
                const next = layers[index], old = layers[1 - index]
                fade.stop()
                shown = index
                next.z = 1
                old.z = 0
                old.opacity = old.key ? 1 : 0
                if (fadeTime > 0 && old.key) {
                    next.opacity = opacity
                    fade.from = opacity
                    fade.target = next
                    fade.duration = Math.max(1, Math.round(fadeTime * (1 - opacity)))
                    fade.start()
                } else {
                    next.opacity = 1
                    settle()
                }
            }
            function settle() {
                const old = layers[1 - shown]
                old.key = ""
                old.opacity = 0
                if (shown >= 0 && layers[shown].key !== wanted) request()
            }
            onWantedChanged: request()
            onSizedChanged: request()
            onBackingWindowVisibleChanged: if (backingWindowVisible) root.surfaceMapped(modelData.name)
            Component.onCompleted: {
                request()
            }

            readonly property bool hasWindows: {
                if (!ShellLayout.wallpaperDimOnWindows || !Shared.PowerState.screenOn)
                    return false
                if (root.liveOutput !== "" && root.liveOutput === surface.modelData.name)
                    return false
                const mon = Hyprland.monitors.values.find(m => m && m.name === surface.modelData.name)
                if (!mon) return false
                const ipc = mon.lastIpcObject
                if (ipc && ipc.dpmsStatus === false) return false
                const wsName = mon.activeWorkspace ? (mon.activeWorkspace.name || "") : ""
                const spName = ipc && ipc.specialWorkspace ? (ipc.specialWorkspace.name || "") : ""
                if (!wsName && !spName) return false
                return Hyprland.toplevels.values.some(t => t && t.workspace && t.workspace.name
                    && ((wsName && t.workspace.name === wsName) || (spName && t.workspace.name === spName)))
            }
            property real blurAmount: hasWindows ? 0.45 : 0
            Behavior on blurAmount { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }

            NumberAnimation { id: fade; property: "opacity"; from: 0; to: 1; easing.type: Easing.InOutQuad; onFinished: surface.settle() }
            Item {
                id: wallImages
                anchors.fill: parent
                layer.enabled: surface.blurAmount > 0.001 && width > 0 && height > 0
                layer.textureSize: Qt.size(Math.max(1, Math.round(width / 2)), Math.max(1, Math.round(height / 2)))
                layer.effect: MultiEffect {
                    autoPaddingEnabled: false
                    blurEnabled: true
                    blurMax: 32
                    blur: surface.blurAmount
                }
                Image {
                    id: first
                    property string key: ""
                    anchors.fill: parent
                    source: Logic.url(key)
                    sourceSize: surface.pixels
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    cache: false
                    smooth: true
                    opacity: 0
                    onStatusChanged: surface.loaded(0)
                }
                Image {
                    id: second
                    property string key: ""
                    anchors.fill: parent
                    source: Logic.url(key)
                    sourceSize: surface.pixels
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    cache: false
                    smooth: true
                    opacity: 0
                    onStatusChanged: surface.loaded(1)
                }
            }
            Rectangle {
                anchors.fill: parent
                color: Colors.background
                opacity: surface.hasWindows ? 0.34 : 0
                Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            }
        }
    }
}
