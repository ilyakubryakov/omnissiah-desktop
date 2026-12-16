pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../shared" as Shared
import "ColorPickerLogic.js" as Logic

Scope {
    id: root
    readonly property string helper: "oninix-color-picker"
    property bool active: false
    property string captureDir: ""
    property var monitorsByName: ({})
    property string currentMonitor: ""
    property int px: 0
    property int py: 0
    property int loupeGrid: 11
    property string sampledHex: ""
    property int sampledR: 0
    property int sampledG: 0
    property int sampledB: 0
    property bool captureCanceled: false
    property bool fallbackLaunched: false
    property int captureSeq: 0

    function launchFallback() {
        if (fallbackLaunched || captureCanceled) return
        fallbackLaunched = true
        Quickshell.execDetached(["hyprpicker", "-a", "-f", "hex"])
    }

    function open() {
        if (active || captureProc.running) return
        sampledHex = ""
        loupeGrid = 11
        captureCanceled = false
        fallbackLaunched = false
        captureSeq += 1
        captureProc.lastOut = ""
        captureProc.exited = false
        captureProc.exitCode = -1
        captureProc.streamDone = false
        captureProc.running = true
    }

    function cancel() {
        captureSeq += 1
        if (captureProc.running) captureCanceled = true
        if (!active && !captureDir) return
        const dir = captureDir
        cleanupState()
        if (dir) Quickshell.execDetached([root.helper, "finish", dir])
    }

    function confirm() {
        if (!active) return
        const dir = captureDir
        const mon = currentMonitor
        const x = px
        const y = py
        cleanupState()
        if (dir && mon) Quickshell.execDetached([root.helper, "finish", dir, mon, String(x), String(y)])
        else if (dir) Quickshell.execDetached([root.helper, "finish", dir])
    }

    function cleanupState() {
        active = false
        captureDir = ""
        monitorsByName = ({})
        currentMonitor = ""
        if (samplerProc.running) samplerProc.running = false
    }

    function queryPixel(monName, x, y) {
        const info = monitorsByName[monName]
        if (!info) return
        currentMonitor = monName
        px = Logic.clampCoord(x, info.imgWidth)
        py = Logic.clampCoord(y, info.imgHeight)
        if (samplerProc.running) samplerProc.write(monName + " " + px + " " + py + "\n")
    }

    function nudge(dx, dy, fast) {
        const info = monitorsByName[currentMonitor]
        if (!info) return
        const next = Logic.nudge(px, py, dx, dy, info.imgWidth, info.imgHeight, fast)
        queryPixel(currentMonitor, next.x, next.y)
    }

    Component.onDestruction: cancel()

    IpcHandler {
        target: "colorPicker"
        function open(): string { root.open(); return "ok" }
        function close(): string { root.cancel(); return "ok" }
    }

    Process {
        id: captureProc
        property string lastOut: ""
        property bool exited: false
        property int exitCode: -1
        property bool streamDone: false
        command: [root.helper, "capture"]
        stdout: StdioCollector {
            onStreamFinished: {
                captureProc.lastOut = text
                captureProc.streamDone = true
                captureProc.finish()
            }
        }
        onRunningChanged: {
            if (!running) {
                const seq = root.captureSeq
                Qt.callLater(() => {
                    if (seq === root.captureSeq && !captureProc.running && !captureProc.exited && !root.active && !root.captureCanceled) {
                        root.launchFallback()
                    }
                })
            }
        }
        onExited: code => {
            captureProc.exitCode = code
            captureProc.exited = true
            captureProc.finish()
        }
        function finish() {
            if (!exited || !streamDone) return
            streamDone = false
            const parsed = exitCode === 0 ? DesktopData.parse(captureProc.lastOut) : null
            if (root.captureCanceled) {
                if (parsed && parsed.dir) Quickshell.execDetached([root.helper, "finish", parsed.dir])
                root.captureCanceled = false
                return
            }
            if (!parsed || !parsed.dir || !Array.isArray(parsed.monitors) || !parsed.monitors.length) {
                if (parsed && parsed.dir) Quickshell.execDetached([root.helper, "finish", parsed.dir])
                root.launchFallback()
                return
            }
            const map = {}
            let focused = ""
            for (const m of parsed.monitors) {
                map[m.name] = m
                if (m.focused) focused = m.name
            }
            if (!focused) focused = parsed.monitors[0].name
            root.captureDir = parsed.dir
            root.monitorsByName = map
            root.currentMonitor = focused
            const first = map[focused]
            root.px = first ? Math.floor(first.imgWidth / 2) : 0
            root.py = first ? Math.floor(first.imgHeight / 2) : 0
            samplerProc.command = [root.helper, "sampler", parsed.dir]
            samplerProc.running = true
            root.active = true
        }
    }

    Process {
        id: samplerProc
        stdinEnabled: true
        onStarted: if (root.active && root.currentMonitor) root.queryPixel(root.currentMonitor, root.px, root.py)
        stdout: SplitParser {
            onRead: line => {
                const parts = line.trim().split(" ")
                if (parts.length !== 4) return
                root.sampledHex = parts[0]
                root.sampledR = parseInt(parts[1], 10) || 0
                root.sampledG = parseInt(parts[2], 10) || 0
                root.sampledB = parseInt(parts[3], 10) || 0
            }
        }
    }

    Variants {
        model: Quickshell.screens
        PanelWindow {
            id: overlay
            required property var modelData
            readonly property var monInfo: root.monitorsByName[modelData.name] || null
            readonly property bool isCurrent: root.currentMonitor === modelData.name
            readonly property int imgW: monInfo ? monInfo.imgWidth : 1
            readonly property int imgH: monInfo ? monInfo.imgHeight : 1
            readonly property real cursorX: width > 0 ? (root.px + 0.5) * width / imgW : 0
            readonly property real cursorY: height > 0 ? (root.py + 0.5) * height / imgH : 0

            screen: modelData
            visible: root.active && monInfo !== null
            color: "transparent"
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.namespace: "oninix-color-picker"
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: visible && isCurrent ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
            anchors { top: true; bottom: true; left: true; right: true }

            function claimFocus() {
                if (visible && isCurrent) Qt.callLater(() => hit.forceActiveFocus())
            }
            onVisibleChanged: claimFocus()
            onIsCurrentChanged: claimFocus()

            Image {
                id: frozenImage
                anchors.fill: parent
                source: overlay.monInfo ? overlay.monInfo.image : ""
                fillMode: Image.Stretch
                smooth: false
                cache: true
                asynchronous: false
            }

            MouseArea {
                id: hit
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                cursorShape: Qt.CrossCursor
                focus: overlay.visible && overlay.isCurrent
                onPositionChanged: mouse => {
                    if (!overlay.monInfo || overlay.width <= 0 || overlay.height <= 0) return
                    const nx = Math.floor(mouse.x * overlay.imgW / overlay.width)
                    const ny = Math.floor(mouse.y * overlay.imgH / overlay.height)
                    root.queryPixel(overlay.modelData.name, nx, ny)
                }
                onWheel: wheel => {
                    if (wheel.angleDelta.y !== 0)
                        root.loupeGrid = Logic.zoomStep(root.loupeGrid, wheel.angleDelta.y)
                }
                onClicked: mouse => {
                    if (mouse.button === Qt.RightButton) {
                        root.cancel()
                        return
                    }
                    if (overlay.monInfo && overlay.width > 0 && overlay.height > 0) {
                        const nx = Math.floor(mouse.x * overlay.imgW / overlay.width)
                        const ny = Math.floor(mouse.y * overlay.imgH / overlay.height)
                        root.queryPixel(overlay.modelData.name, nx, ny)
                    }
                    root.confirm()
                }
                Keys.onPressed: event => {
                    const fast = (event.modifiers & Qt.ShiftModifier) !== 0
                    if (event.key === Qt.Key_Escape) { root.cancel(); event.accepted = true }
                    else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) { root.confirm(); event.accepted = true }
                    else if (event.key === Qt.Key_Left) { root.nudge(-1, 0, fast); event.accepted = true }
                    else if (event.key === Qt.Key_Right) { root.nudge(1, 0, fast); event.accepted = true }
                    else if (event.key === Qt.Key_Up) { root.nudge(0, -1, fast); event.accepted = true }
                    else if (event.key === Qt.Key_Down) { root.nudge(0, 1, fast); event.accepted = true }
                    else if (event.key === Qt.Key_Plus || event.key === Qt.Key_Equal) { root.loupeGrid = Logic.zoomStep(root.loupeGrid, 120); event.accepted = true }
                    else if (event.key === Qt.Key_Minus) { root.loupeGrid = Logic.zoomStep(root.loupeGrid, -120); event.accepted = true }
                }
            }

            Rectangle {
                id: loupeCard
                readonly property int previewSize: Shared.DesktopStyle.px(154)
                readonly property var cropRect: Logic.clipRect(root.px, root.py, root.loupeGrid, overlay.imgW, overlay.imgH)
                readonly property var pos: Logic.loupePosition(
                    overlay.cursorX, overlay.cursorY,
                    overlay.width, overlay.height,
                    width, height, Shared.DesktopStyle.space4
                )
                visible: overlay.visible && overlay.isCurrent
                x: pos.x
                y: pos.y
                width: previewSize + Shared.DesktopStyle.space3 * 2
                height: loupeColumn.implicitHeight + Shared.DesktopStyle.space3 * 2
                radius: Shared.DesktopStyle.radiusCard
                color: Colors.surface
                border.width: 1
                border.color: Colors.windowOutline

                ColumnLayout {
                    id: loupeColumn
                    anchors.fill: parent
                    anchors.margins: Shared.DesktopStyle.space3
                    spacing: Shared.DesktopStyle.space2

                    Item {
                        id: previewBox
                        readonly property real cellW: width / loupeCard.cropRect.w
                        readonly property real cellH: height / loupeCard.cropRect.h
                        Layout.preferredWidth: loupeCard.previewSize
                        Layout.preferredHeight: loupeCard.previewSize
                        clip: true

                        Image {
                            source: loupeCard.visible ? frozenImage.source : ""
                            x: -loupeCard.cropRect.x * previewBox.cellW
                            y: -loupeCard.cropRect.y * previewBox.cellH
                            width: overlay.imgW * previewBox.cellW
                            height: overlay.imgH * previewBox.cellH
                            fillMode: Image.Stretch
                            smooth: false
                            cache: true
                            asynchronous: false
                        }

                        Rectangle {
                            x: (root.px - loupeCard.cropRect.x) * previewBox.cellW
                            y: (root.py - loupeCard.cropRect.y) * previewBox.cellH
                            width: Math.max(2, previewBox.cellW)
                            height: Math.max(2, previewBox.cellH)
                            radius: 0
                            color: "transparent"
                            border.width: Shared.DesktopStyle.px(2)
                            border.color: Colors.foreground
                            Rectangle {
                                anchors.fill: parent
                                anchors.margins: Shared.DesktopStyle.px(2)
                                radius: 0
                                color: "transparent"
                                border.width: 1
                                border.color: Colors.background
                            }
                        }

                        Rectangle {
                            anchors.fill: parent
                            radius: Shared.DesktopStyle.radiusSmall
                            color: "transparent"
                            border.width: 1
                            border.color: Colors.outline
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Shared.DesktopStyle.space2
                        Rectangle {
                            Layout.preferredWidth: Shared.DesktopStyle.px(24)
                            Layout.preferredHeight: Shared.DesktopStyle.px(24)
                            radius: Shared.DesktopStyle.radiusSmall
                            color: root.sampledHex !== "" ? root.sampledHex : Colors.surfaceRaised
                            border.width: 1
                            border.color: Colors.outline
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            UiLabel {
                                text: root.sampledHex || "--"
                                font.family: Colors.iconFont
                                font.pixelSize: Shared.DesktopStyle.textSmall
                                font.weight: Font.DemiBold
                            }
                            UiLabel {
                                text: root.sampledHex !== "" ? (root.sampledR + ", " + root.sampledG + ", " + root.sampledB) : ""
                                color: Colors.muted
                                font.family: Colors.iconFont
                                font.pixelSize: Shared.DesktopStyle.textMicro
                            }
                        }
                    }

                    UiLabel {
                        Layout.fillWidth: true
                        text: "Arrows 1 px · Shift 10 px · Wheel zoom"
                        color: Colors.muted
                        font.pixelSize: Shared.DesktopStyle.textMicro
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
}
