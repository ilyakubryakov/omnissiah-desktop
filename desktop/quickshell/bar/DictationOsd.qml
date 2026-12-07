pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared

PanelWindow {
    id: root
    readonly property var stateData: DictationData.data
    readonly property var monitor: Hypr.monitors.find(m => m.id === stateData.monitor)
    readonly property var targetScreen: Quickshell.screens.find(s => root.monitor && s.name === root.monitor.name) || Shared.Screens.main
    screen: targetScreen
    visible: targetScreen !== null && stateData.phase !== "idle"
    anchors.bottom: true
    margins.bottom: PanelStyle.osdInset
    readonly property bool compact: ["recording", "transcribing"].includes(stateData.phase) && !stateData.text && !DictationData.error
    readonly property real remaining: (stateData.limit || 90) - (stateData.seconds || 0)
    function clock(seconds) { const s = Math.max(0, Math.floor(seconds)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") }
    implicitWidth: Shared.DesktopStyle.px(compact ? 320 : 420)
    implicitHeight: contents.implicitHeight + Shared.DesktopStyle.px(28)
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-dictation"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    focusable: false
    Connections {
        target: DictationData
        function onDataChanged() {
            if (["inserted", "copied", "empty", "handed"].includes(DictationData.data.phase)) { if (!hide.running) hide.start() }
            else hide.stop()
        }
    }
    Timer { id: hide; interval: 2000; onTriggered: DictationData.call({op:"dismiss"}) }
    Rectangle {
        anchors.fill: parent
        color: Colors.surface; border.width: Shared.DesktopStyle.stroke
        border.color: Colors.windowOutline
        radius: Shared.DesktopStyle.radiusCard
        ColumnLayout {
            id: contents
            anchors { top: parent.top; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.space4 }
            spacing: Shared.DesktopStyle.space3
            RowLayout {
                Layout.fillWidth: true
                UiLabel { text: root.stateData.phase === "recording" ? "\u{F036C}" : "\u{F030C}"; font.family: Colors.iconFont; color: Colors.accent; font.pixelSize: Shared.DesktopStyle.px(20) }
                VoiceLine {
                    visible: root.compact
                    Layout.fillWidth: true
                    running: root.visible && root.compact
                    level: DictationData.level
                    calm: root.stateData.phase !== "recording"
                    Accessible.name: root.stateData.phase === "recording" ? "Listening" : "Recognizing speech"
                }
                UiLabel {
                    visible: root.compact && root.stateData.phase === "recording"
                    text: root.remaining <= 10 ? root.clock(Math.ceil(root.remaining)) : root.clock(root.stateData.seconds || 0)
                    color: root.remaining <= 10 ? Colors.dangerText : Colors.dim
                    font.bold: root.remaining <= 10
                    font.pixelSize: Shared.DesktopStyle.px(12)
                }
                UiLabel { visible: !root.compact; text: root.stateData.phase === "recording" ? "Listening · " + Math.floor(root.stateData.seconds) + "s" : root.stateData.phase === "transcribing" ? "Whisper · recognizing" : "Dictation"; font.bold: true; Layout.fillWidth: true }
                UiButton { glyph: "\u{F0156}"; Accessible.name: "Cancel or dismiss dictation"; onClicked: DictationData.call({op:DictationData.active ? "cancel" : "dismiss"}) }
            }
            UiLabel { visible: !root.compact; text: DictationData.error || root.stateData.message || ""; Layout.fillWidth: true; color: Colors.dim; font.pixelSize: Shared.DesktopStyle.px(12) }
            ScrollView {
                visible: !!root.stateData.text
                Layout.fillWidth: true; Layout.preferredHeight: Math.min(Shared.DesktopStyle.px(160), transcript.implicitHeight + Shared.DesktopStyle.px(8))
                contentWidth: availableWidth; clip: true
                TextArea { id: transcript; text: root.stateData.text || ""; readOnly: true; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; color: Colors.foreground; font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.fontSize; background: null }
            }
            RowLayout {
                visible: !!root.stateData.text || root.stateData.phase === "error"
                UiButton { visible: !!root.stateData.text; text: "Copy text"; onClicked: DictationData.call({op:"copy"}) }
                UiButton { visible: root.stateData.phase === "error"; text: "Retry"; onClicked: DictationData.call({op:"retry"}) }
                Item { Layout.fillWidth: true }
            }
        }
    }
}
