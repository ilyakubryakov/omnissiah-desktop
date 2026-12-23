pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Dialogs
import Quickshell.Io
import "../shared" as Shared

ColumnLayout {
    id: root
    required property string slot
    signal applyImage(string slot, string path)
    property var outputs: []
    property var colors: ({})
    property bool installed: false
    property string folder: ""
    property var refs: []
    property var result: null
    property string error: ""
    readonly property var screen: outputs[display.currentIndex]
    readonly property bool ready: installed && !!screen && !worker.pending && !!prompt.text.trim()
    spacing: Shared.DesktopStyle.space2

    function start(data) {
        if (worker.pending) return
        error = ""
        worker.reply = null
        worker.done = false
        worker.code = null
        worker.canceled = false
        worker.request = data
        worker.pending = true
        worker.stdinEnabled = true
        worker.running = true
    }
    function generate() {
        if (!ready) return
        start({op: "generate", prompt: prompt.text.trim(), colors, output: screen, folder, refs, slot})
    }
    function cancel() {
        if (!worker.pending) return
        worker.canceled = true
        if (worker.running) worker.signal(15)
    }
    readonly property string activeTheme: DesktopData.appearance.schedule?.palette || ""
    onActiveThemeChanged: if (outputs.length && !worker.pending) start({op: "info"})
    Component.onCompleted: start({op: "info"})
    Component.onDestruction: cancel()

    Process {
        id: worker
        command: [DesktopData.helper, "wallpaper-studio"]
        property var request: ({})
        property bool canceled: false
        property bool pending: false
        property var code: null
        property bool done: false
        property var reply: null
        onStarted: {
            if (canceled) { signal(15); return }
            write(JSON.stringify(request))
            stdinEnabled = false
        }
        stdout: StdioCollector {
            onStreamFinished: {
                try { worker.reply = JSON.parse(text) } catch (_) { worker.reply = null }
                worker.done = true
                worker.finish()
            }
        }
        onExited: (exitCode, status) => { code = status === 0 ? exitCode : -1; finish() }
        function finish() {
            if (!pending || !done || code === null) return
            pending = false
            if (canceled) return
            if (code !== 0 || !reply || reply.error) {
                root.error = reply?.error || "Wallpaper helper failed. Try refreshing."
                return
            }
            if (request.op === "info") {
                root.outputs = reply.outputs
                display.currentIndex = 0
                root.colors = reply.colors
                root.installed = reply.installed
                if (!reply.installed) root.error = "Install Codex CLI and sign in with ChatGPT."
            } else if (request.op === "references") {
                root.folder = request.folder
                root.refs = reply.refs
            } else if (reply.path) {
                root.result = Object.assign({}, reply, {slot: request.slot})
            }
        }
    }
    Timer {
        interval: 1800
        running: worker.pending && !worker.running
        onTriggered: { worker.code = -1; worker.done = true; worker.finish() }
    }
    RowLayout {
        Layout.fillWidth: true
        UiComboBox {
            id: display
            Layout.fillWidth: true
            model: root.outputs.map(o => o.name + "  ·  " + o.width + " × " + o.height)
            enabled: !worker.pending
            Accessible.name: "Wallpaper resolution"
        }
        RowLayout {
            spacing: Shared.DesktopStyle.gapHair
            Repeater {
                model: Object.values(root.colors)
                Rectangle {
                    required property string modelData
                    implicitWidth: Shared.DesktopStyle.px(13)
                    implicitHeight: Shared.DesktopStyle.px(22)
                    radius: Shared.DesktopStyle.radiusSmall
                    color: modelData
                    border.color: Colors.outline
                }
            }
        }
        UiButton { text: "Refresh"; enabled: !worker.pending; onClicked: root.start({op: "info"}) }
    }
    CalendarField {
        id: prompt
        Layout.fillWidth: true
        placeholderText: "Describe a scene, e.g. a quiet city at dusk"
        maximumLength: 500
        enabled: !worker.pending
        onAccepted: root.generate()
    }
    RowLayout {
        Layout.fillWidth: true
        UiButton {
            text: root.folder ? "Change folder" : "Add references"
            enabled: !worker.pending
            onClicked: picker.open()
        }
        UiButton {
            visible: !!root.folder
            enabled: !worker.pending
            text: "Clear"
            onClicked: { root.folder = ""; root.refs = [] }
        }
        Item { Layout.fillWidth: true }
        UiButton {
            visible: worker.pending
            text: "Cancel"
            onClicked: root.cancel()
        }
        UiButton {
            visible: !worker.pending
            text: "Generate"
            primary: true
            enabled: root.ready
            onClicked: root.generate()
        }
    }
    FolderDialog {
        id: picker
        title: "Choose up to three style references from a folder"
        onAccepted: {
            root.folder = ""
            root.refs = []
            root.start({op: "references", folder: selectedFolder.toString()})
        }
    }
    UiLabel {
        Layout.fillWidth: true
        color: Colors.muted
        font.pixelSize: Shared.DesktopStyle.textSmall
        text: worker.pending ? (worker.request.op === "generate" ? "Generating with Codex… This can take several minutes." : "Reading settings…")
            : "Generate sends your prompt, palette and size to Codex. Uses your ChatGPT allowance. "
              + (root.refs.length ? "Also sends resized copies of " + root.refs.map(r => r.name).join(", ") + "."
                                  : "Optional folder uses up to three images in name order.")
    }
    UiLabel { visible: !!root.error; Layout.fillWidth: true; color: Colors.statusWarning; text: root.error }
    Image {
        id: preview
        Layout.fillWidth: true
        Layout.preferredHeight: Shared.DesktopStyle.px(176)
        visible: !!root.result
        source: root.result?.url || ""
        sourceSize.width: 1024
        asynchronous: true
        cache: false
        fillMode: Image.PreserveAspectFit
    }
    RowLayout {
        visible: !!root.result
        Layout.fillWidth: true
        UiButton { text: "Open folder"; onClicked: Qt.openUrlExternally(root.result.directory) }
        Item { Layout.fillWidth: true }
        UiButton {
            text: root.result?.slot === "shared" ? "Apply to all themes" : "Apply to " + (root.result?.slot || "") + " themes"
            enabled: preview.status === Image.Ready && !worker.pending && !DesktopData.busy && root.result?.slot === root.slot
            onClicked: root.applyImage(root.slot, root.result.path)
        }
    }
}
