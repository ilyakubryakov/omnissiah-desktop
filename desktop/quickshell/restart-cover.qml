pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Wayland
import "shared" as Shared

ShellRoot {
    id: root
    readonly property string directory: Quickshell.env("ONINIX_PANEL_COVER_DIR")
    readonly property bool allowed: directory !== "" && Quickshell.env("WAYLAND_DISPLAY") !== ""
    readonly property var screens: allowed
        ? Quickshell.screens.filter(s =>
            Hyprland.monitors.values.some(m => {
                const output = m.lastIpcObject
                return m.name === s.name && output && output.disabled !== true
                    && output.dpmsStatus !== false && output.dpmsStatus !== 0
            })) : []
    readonly property bool captured: screens.length > 0 && covers.instances.length === screens.length
        && covers.instances.every(cover => cover.captured)
    readonly property bool presented: captured && showing && covers.instances.every(cover => cover.presented)
    property bool showing: false
    property bool finishing: false
    property real shade: 1

    function quit() {
        if (allowed) done.setText("done\n")
        Qt.quit()
    }
    function reveal() {
        if (finishing) return
        finishing = true
        if (!showing || !Shared.DesktopStyle.cover) quit()
        else fade.start()
    }
    Component.onCompleted: if (!allowed) Qt.callLater(root.quit)
    onCapturedChanged: if (captured) capturedFlag.setText("captured\n")
    onPresentedChanged: if (presented && !finishing)
        ready.setText(screens.map(s => s.name).join(",") + "\n")

    Timer {
        interval: 4000 - Shared.DesktopStyle.cover
        running: root.allowed
        onTriggered: root.reveal()
    }
    NumberAnimation {
        id: fade
        target: root; property: "shade"; to: 0
        duration: Shared.DesktopStyle.cover; easing.type: Easing.OutCubic
        onFinished: root.quit()
    }

    FileView { id: capturedFlag; path: root.allowed ? root.directory + "/captured" : ""; printErrors: false }
    FileView { id: ready; path: root.allowed ? root.directory + "/ready" : ""; printErrors: false }
    FileView {
        id: done
        path: root.allowed ? root.directory + "/done" : ""
        printErrors: false
        blockWrites: true
    }
    FileView {
        path: root.allowed ? root.directory + "/request" : ""
        watchChanges: true; printErrors: false
        onFileChanged: reload()
        onLoadFailed: if (!root.finishing) root.quit()
        onLoaded: {
            const request = text().trim()
            if (request === "show" && root.captured && !root.finishing) root.showing = true
            else if (request === "reveal") root.reveal()
            else if (request === "cancel") root.quit()
        }
    }
    FileView {
        path: root.allowed ? Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-desktop/locked" : ""
        watchChanges: true; printErrors: false
        onFileChanged: reload()
        onLoaded: if (text().trim() === "1") root.quit()
    }
    Connections {
        target: Shared.StationMode
        function onGamingChanged() { if (Shared.StationMode.gaming) root.quit() }
    }

    Variants {
        id: covers
        model: root.screens
        PanelWindow {
            id: layer
            required property var modelData
            readonly property bool captured: still.hasContent
            property bool presented: false
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            mask: Region {}
            color: "transparent"
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            WlrLayershell.namespace: "oninix-restart-cover"
            ScreencopyView {
                id: still
                anchors.fill: parent
                captureSource: layer.modelData
                live: false
                paintCursor: false
                opacity: root.showing ? root.shade : 0
            }
            Connections {
                target: still.Window.window
                enabled: root.showing && !layer.presented
                function onFrameSwapped() { layer.presented = true }
            }
        }
    }
}
