pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Hyprland
import "../shared" as Shared
import "MusicVizLogic.js" as Viz

FloatingWindow {
    id: root
    title: "Music visualizer"
    visible: MusicViz.open
    implicitWidth: MusicViz.initialSize.width
    implicitHeight: MusicViz.initialSize.height
    minimumSize: MusicViz.minimumSize
    color: Colors.background
    onClosed: MusicViz.hide()

    readonly property var client: {
        if (!visible) return null
        for (const window of Hyprland.toplevels.values) {
            if (window.title === root.title && (window.wayland?.appId === "org.quickshell"
                || window.lastIpcObject?.["class"] === "org.quickshell")) return window
        }
        return null
    }
    readonly property bool seen: Viz.seen(visible, minimized, SessionLock.locked,
        client?.workspace?.id, client?.monitor?.activeWorkspace?.id, client?.monitor?.lastIpcObject?.dpmsStatus)
    Binding { target: MusicViz; property: "shown"; value: root.seen }
    onVisibleChanged: {
        if (visible) { view.wake(); body.forceActiveFocus() }
        else { commitSize(); fullscreen = false }
    }
    function toggleFullscreen() { commitSize(); fullscreen = !fullscreen }

    property var sizeNotes: []
    function noteSize() {
        if (!visible || fullscreen || maximized) return
        const last = sizeNotes[sizeNotes.length - 1]
        if (last && last.width === width && last.height === height) return sizeSettle.restart()
        sizeNotes = sizeNotes.slice(-3).concat([{width: width, height: height}])
        sizeSettle.restart()
    }
    function commitSize() {
        sizeSettle.stop()
        const windowed = !fullscreen && !maximized
        const size = Viz.windowedSize(sizeNotes, windowed ? null : {width: width, height: height})
        sizeNotes = []
        if (size) MusicViz.rememberSize(size.width, size.height)
        if (!windowed || !visible) MusicViz.flushSize()
    }
    onWidthChanged: noteSize()
    onHeightChanged: noteSize()
    onFullscreenChanged: sizeSettle.restart()
    onMaximizedChanged: sizeSettle.restart()
    Timer { id: sizeSettle; interval: 150; onTriggered: root.commitSize() }

    FocusScope {
        id: body
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: { if (root.fullscreen) root.fullscreen = false; else MusicViz.hide() }
        Keys.onSpacePressed: view.togglePlaying()
        Keys.onLeftPressed: view.seekBy(-5)
        Keys.onRightPressed: view.seekBy(5)
        Keys.onPressed: event => {
            if (event.key !== Qt.Key_F || event.modifiers !== Qt.NoModifier) return
            root.toggleFullscreen()
            event.accepted = true
        }
        MusicVizView {
            id: view
            anchors.fill: parent
            seen: root.seen
            fullscreen: root.fullscreen
            onFullscreenRequested: root.toggleFullscreen()
            onCloseRequested: MusicViz.hide()
            onPinRequested: MusicViz.pin()
        }
    }
}
