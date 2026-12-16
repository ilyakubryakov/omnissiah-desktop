pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import Quickshell.Io
import "../shared" as Shared
import "ScreenshotLogic.js" as Logic

PanelWindow {
    id: root

    readonly property string runtimeDir: Quickshell.env("XDG_RUNTIME_DIR") || ""
    readonly property string homeDir: Quickshell.env("HOME") || ""
    readonly property string focusedOutput: (Hypr.monitors.find(m => m.focused) || {}).name || ""
    readonly property string mainOutput: Shared.Screens.main ? Shared.Screens.main.name : ""

    property string requestedOutput: ""
    property string shotPath: ""
    property string savedPath: ""
    property int shotSerial: 0
    property bool showing: false
    property bool active: false
    readonly property bool saveBusy: saveProc.running || saveProc.pending
    readonly property bool saving: saveBusy && saveProc.shotToken === shotSerial
    property bool saveFailed: false
    property int durationMs: Logic.DEFAULT_DURATION_MS
    property int remainingMs: Logic.DEFAULT_DURATION_MS

    readonly property string targetOutput: Logic.pickOutput(
        requestedOutput, focusedOutput, mainOutput,
        Quickshell.screens.map(s => s.name)
    )
    readonly property var targetScreen: Quickshell.screens.find(s => s.name === targetOutput) || null
    property var placedOn: null

    function syncScreen() {
        if (!targetScreen) {
            placedOn = null
            return
        }
        if (placedOn === targetScreen) return
        placedOn = null
        Qt.callLater(() => { root.placedOn = root.targetScreen })
    }
    onTargetScreenChanged: syncScreen()
    Component.onCompleted: syncScreen()

    screen: placedOn
    visible: active && placedOn !== null

    anchors { left: true; bottom: true }
    readonly property string activeScreenName: placedOn ? placedOn.name : targetOutput
    readonly property int leftDockInset: ShellLayout.dockEdgeClearanceFor(activeScreenName, "left")
    readonly property int bottomDockInset: Math.max(
        PanelStyle.bottomChromeHeight,
        ShellLayout.dockEdgeClearanceFor(activeScreenName, "bottom")
    )
    margins.left: leftDockInset + Shared.DesktopStyle.space3
    margins.bottom: bottomDockInset + Shared.DesktopStyle.space3

    implicitWidth: Shared.DesktopStyle.px(276)
    implicitHeight: card.implicitHeight
    exclusionMode: ExclusionMode.Ignore
    color: "transparent"
    focusable: false
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-screenshot-preview"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    function removePreview(path) {
        if (!Logic.validPreviewPath(path, runtimeDir)) return
        if ((saveProc.running || saveProc.pending) && saveProc.sourcePath === path) return
        Quickshell.execDetached(["rm", "-f", "--", path])
    }

    function showShot(path, saved, output) {
        if (!Logic.validPreviewPath(path, runtimeDir)) return false
        if (!Logic.validSavedPath(saved, homeDir)) saved = ""
        const previous = shotPath
        hideCommit.stop()
        saveFailed = false
        shotPath = path
        savedPath = saved || ""
        requestedOutput = output || ""
        shotSerial += 1
        remainingMs = durationMs
        syncScreen()
        active = true
        showing = true
        if (previous.length > 0 && previous !== path) removePreview(previous)
        return true
    }

    function dismiss() {
        if (!active && !showing) return
        tick.stop()
        showing = false
        if (Shared.DesktopStyle.toastOut > 0) {
            hideCommit.interval = Shared.DesktopStyle.toastOut
            hideCommit.restart()
        } else {
            finishHide()
        }
    }

    function finishHide() {
        const oldPath = shotPath
        active = false
        shotPath = ""
        savedPath = ""
        saveFailed = false
        if (oldPath.length > 0) removePreview(oldPath)
    }

    function openEditor() {
        if (saving) return
        const path = shotPath
        const saved = savedPath
        if (!Logic.validPreviewPath(path, runtimeDir)) {
            dismiss()
            return
        }
        tick.stop()
        showing = false
        active = false
        shotPath = ""
        savedPath = ""
        saveFailed = false
        Quickshell.execDetached(Logic.editCommand(path, saved))
    }

    function saveNow() {
        if (saveProc.running || saveProc.pending || savedPath.length > 0 || !Logic.validPreviewPath(shotPath, runtimeDir)) return
        saveFailed = false
        saveProc.shotToken = shotSerial
        saveProc.sourcePath = shotPath
        saveProc.savedOutput = ""
        saveProc.exited = false
        saveProc.exitCode = -1
        saveProc.streamDone = false
        saveProc.pending = true
        saveProc.command = Logic.saveCommand(shotPath)
        saveProc.running = true
    }

    Timer {
        id: hideCommit
        repeat: false
        onTriggered: if (!root.showing) root.finishHide()
    }

    Timer {
        id: tick
        interval: 50
        repeat: true
        running: root.showing && !cardHover.hovered && !root.saving
        onTriggered: {
            root.remainingMs = Math.max(0, root.remainingMs - interval)
            if (root.remainingMs <= 0) root.dismiss()
        }
    }

    Process {
        id: saveProc
        property int shotToken: 0
        property string sourcePath: ""
        property string savedOutput: ""
        property bool pending: false
        property bool exited: false
        property int exitCode: -1
        property bool streamDone: false
        stdout: StdioCollector {
            onStreamFinished: {
                saveProc.savedOutput = text.trim()
                saveProc.streamDone = true
                saveProc.finish()
            }
        }
        onRunningChanged: {
            if (running) return
            const token = saveProc.shotToken
            Qt.callLater(() => {
                if (token !== saveProc.shotToken || saveProc.running || !saveProc.pending || saveProc.exited) return
                saveProc.abandon()
            })
        }
        onExited: (code) => {
            saveProc.exitCode = code
            saveProc.exited = true
            saveProc.finish()
        }
        function abandon() {
            pending = false
            streamDone = false
            const failedPath = saveProc.sourcePath
            const failedToken = saveProc.shotToken
            saveProc.sourcePath = ""
            saveProc.savedOutput = ""
            if (failedToken === root.shotSerial && root.active) {
                root.saveFailed = true
                if (root.showing && !cardHover.hovered) {
                    root.remainingMs = Logic.resumeDuration(root.remainingMs)
                }
            }
            if (failedPath.length > 0 && failedPath !== root.shotPath) {
                root.removePreview(failedPath)
            }
        }
        function finish() {
            if (!exited || !streamDone) return
            exited = false
            streamDone = false
            pending = false
            const code = exitCode
            const finishedPath = saveProc.sourcePath
            const finishedToken = saveProc.shotToken
            const dest = saveProc.savedOutput
            saveProc.sourcePath = ""
            saveProc.savedOutput = ""
            if (finishedToken === root.shotSerial && root.active) {
                if (code === 0 && dest.length > 0 && Logic.validSavedPath(dest, root.homeDir)) {
                    root.savedPath = dest
                    root.saveFailed = false
                } else {
                    root.saveFailed = true
                }
                if (root.showing && !cardHover.hovered) {
                    root.remainingMs = Logic.resumeDuration(root.remainingMs)
                }
            }
            if (finishedPath.length > 0 && finishedPath !== root.shotPath) {
                root.removePreview(finishedPath)
            }
        }
    }

    Item {
        id: host
        anchors.fill: parent
        opacity: root.showing ? 1 : 0
        Behavior on opacity {
            NumberAnimation {
                duration: root.showing ? Shared.DesktopStyle.toastIn : Shared.DesktopStyle.toastOut
                easing.type: Easing.OutCubic
            }
        }
        transform: Translate {
            y: root.showing ? 0 : Shared.DesktopStyle.px(16)
            Behavior on y {
                NumberAnimation {
                    duration: root.showing ? Shared.DesktopStyle.toastIn : Shared.DesktopStyle.toastOut
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Shared.DesktopStyle.easeOut
                }
            }
        }

        HoverHandler {
            id: cardHover
            onHoveredChanged: {
                if (!hovered && root.showing && !root.saving) {
                    root.remainingMs = Logic.resumeDuration(root.remainingMs)
                }
            }
        }

        Rectangle {
            id: card
            width: parent.width
            implicitHeight: contentCol.implicitHeight + Shared.DesktopStyle.space2 * 2
            radius: Shared.DesktopStyle.radiusCard
            color: Colors.surface
            border.width: Shared.DesktopStyle.stroke
            border.color: thumbMouse.containsMouse ? Colors.accent : Colors.windowOutline
            clip: true

            Behavior on border.color {
                ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad }
            }

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.RightButton
                onClicked: root.dismiss()
            }

            ColumnLayout {
                id: contentCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                    margins: Shared.DesktopStyle.space2
                }
                spacing: Shared.DesktopStyle.space2

                Rectangle {
                    id: thumbFrame
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(152)
                    radius: Shared.DesktopStyle.radiusSmall
                    color: Colors.darkBackground
                    clip: true

                    Image {
                        id: previewImg
                        anchors.fill: parent
                        anchors.margins: Shared.DesktopStyle.px(2)
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        cache: false
                        smooth: true
                        sourceSize.width: Shared.DesktopStyle.px(520)
                        sourceSize.height: Shared.DesktopStyle.px(304)
                        source: root.shotPath.length > 0 ? Logic.fileUrl(root.shotPath) : ""
                    }

                    Rectangle {
                        anchors.centerIn: parent
                        visible: opacity > 0.01
                        opacity: thumbMouse.containsMouse ? 1 : 0
                        radius: Shared.DesktopStyle.radiusControl
                        color: Colors.accent
                        implicitWidth: editRow.implicitWidth + Shared.DesktopStyle.space3 * 2
                        implicitHeight: Shared.DesktopStyle.px(30)

                        Behavior on opacity {
                            NumberAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.OutCubic }
                        }

                        RowLayout {
                            id: editRow
                            anchors.centerIn: parent
                            spacing: Shared.DesktopStyle.space1
                            Text {
                                text: "\u{F03EB}"
                                font.family: Colors.iconFont
                                font.pixelSize: Shared.DesktopStyle.textSmall
                                color: Colors.onAccent
                            }
                            Text {
                                text: "Edit screenshot"
                                font.family: Colors.textFont
                                font.pixelSize: Shared.DesktopStyle.textSmall
                                font.weight: Font.Medium
                                color: Colors.onAccent
                            }
                        }
                    }

                    MouseArea {
                        id: thumbMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        cursorShape: Qt.PointingHandCursor
                        onClicked: (mouse) => {
                            if (mouse.button === Qt.RightButton) root.dismiss()
                            else root.openEditor()
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.space1

                    Text {
                        Layout.fillWidth: true
                        text: root.saving
                            ? "Saving…"
                            : root.saveFailed
                                ? "Save failed · Click to edit"
                                : root.savedPath.length > 0
                                    ? "Saved & copied · Click to edit"
                                    : "Copied · Click to edit"
                        font.family: Colors.textFont
                        font.pixelSize: Shared.DesktopStyle.textCaption
                        color: root.saveFailed ? Colors.dangerText : Colors.muted
                        elide: Text.ElideRight
                    }

                    Rectangle {
                        id: saveBtn
                        visible: root.savedPath.length === 0
                        implicitWidth: Shared.DesktopStyle.px(24)
                        implicitHeight: Shared.DesktopStyle.px(24)
                        radius: Shared.DesktopStyle.radiusSmall
                        color: saveMouse.containsMouse ? Colors.controlHoverOnCard : Colors.controlFill
                        opacity: root.saveBusy ? Shared.DesktopStyle.disabledOpacity : 1

                        Text {
                            anchors.centerIn: parent
                            text: "\u{F0193}"
                            font.family: Colors.iconFont
                            font.pixelSize: Shared.DesktopStyle.textSmall
                            color: Colors.foreground
                        }

                        MouseArea {
                            id: saveMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            enabled: !root.saveBusy
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.saveNow()
                        }
                    }

                    Rectangle {
                        id: closeBtn
                        implicitWidth: Shared.DesktopStyle.px(24)
                        implicitHeight: Shared.DesktopStyle.px(24)
                        radius: Shared.DesktopStyle.radiusSmall
                        color: closeMouse.containsMouse ? Colors.controlHoverOnCard : Colors.controlFill

                        Text {
                            anchors.centerIn: parent
                            text: "\u{F0156}"
                            font.family: Colors.iconFont
                            font.pixelSize: Shared.DesktopStyle.textSmall
                            color: Colors.muted
                        }

                        MouseArea {
                            id: closeMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.dismiss()
                        }
                    }
                }
            }

            Rectangle {
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                height: Shared.DesktopStyle.px(2)
                width: root.durationMs > 0
                    ? Math.round(parent.width * (root.remainingMs / root.durationMs))
                    : 0
                color: Colors.accent
                opacity: cardHover.hovered ? 0.45 : 0.9
            }
        }
    }
}
