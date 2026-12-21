pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Dialogs
import QtQuick.Controls
import Quickshell
import "../shared" as Shared

SettingsGroup {
    id: root
    title: "Phone & tablet"
    property var devices: []
    property string message: ""
    property string operation: ""
    property string checked: ""
    property var pending: null
    readonly property bool canAct: !request.busy && !pending && !DesktopData.choosingFile
    readonly property bool opened: visible && DesktopData.open && DesktopData.controlTab === "devices"
        && Shared.PowerState.screenOn
    onOpenedChanged: if (!opened) { pending = null; devices = []; checked = ""; message = "" }
    footer: "Pair both devices in KDE Connect. To receive files, share to this computer from the device. Browse requires SFTP and folder access. Clipboard auto-sharing follows KDE Connect settings. No ADB or screen access."
    function begin(action, row) {
        if (!canAct || !opened) return
        const work = {action: action, id: row?.id, name: row?.name, kind: row?.kind}
        if (action === "share" || action === "clipboard" || action === "link") {
            pending = work
            if (action === "share") {
                DesktopData.choosingFile = true
                pick.open()
                if (!pick.visible) {
                    DesktopData.choosingFile = false
                    pending = null
                    message = "Could not open the file picker."
                }
            }
        } else run(work)
    }
    function run(work) {
        if (!work || !opened || request.busy) return
        message = ""
        operation = work.action
        pending = null
        request.send(work)
    }
    function titleFor(row) {
        const duplicate = devices.some(d => d.id !== row.id && d.kind === row.kind && d.name === row.name)
        return row.kind + " · " + row.name + (duplicate ? " · " + row.id.slice(-6) : "")
    }
    ConnectionRequest {
        id: request
        command: [DesktopData.helper, "mobile"]
        onFinished: reply => {
            if (!root.opened) return
            if (reply.error) {
                root.devices = []
                root.checked = ""
                root.message = reply.error
                return
            }
            if (root.operation === "status") {
                root.devices = reply.devices || []
                root.checked = Qt.formatTime(new Date(), "HH:mm:ss")
                root.message = reply.partial ? "Some devices did not respond. Refresh to retry."
                    : root.devices.length ? "" : "No paired phone or tablet found. Open KDE Connect on both devices."
            } else {
                root.message = ({share: "File offered to KDE Connect. Verify receipt on the device.", link: "Link offered to KDE Connect.",
                    browse: "Opening device files in Folio.", clipboard: "Clipboard sharing requested.",
                    ping: "Ping requested. Check the device for a notification."})[root.operation] || ""
            }
        }
    }
    FileDialog {
        id: pick
        fileMode: FileDialog.OpenFile
        title: "Choose a file to send"
        onAccepted: {
            DesktopData.choosingFile = false
            if (root.pending?.action !== "share") return
            root.pending = Object.assign({}, root.pending, {url: String(selectedFile)})
        }
        onRejected: { DesktopData.choosingFile = false; root.pending = null }
        Component.onDestruction: if (visible) DesktopData.choosingFile = false
    }
    SettingsRow {
        title: "KDE Connect"
        subtitle: request.busy ? "Waiting for KDE Connect…" : root.checked ? "Checked at " + root.checked
            : "Check paired devices on demand."
        UiButton {
            text: root.checked ? "Refresh" : "Check devices"
            enabled: root.canAct
            onClicked: root.begin("status", null)
        }
        UiButton {
            text: "Pair / manage…"
            enabled: root.canAct
            onClicked: Quickshell.execDetached(["oninix-app", "kdeconnect-app"])
        }
    }
    Repeater {
        model: root.devices
        SettingsRow {
            id: row
            required property var modelData
            title: root.titleFor(modelData)
            subtitle: modelData.online ? "Reachable" : "Offline · open KDE Connect on the same network."
            stacked: true
            Flow {
                visible: row.modelData.online
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space2
                enabled: root.canAct
                UiButton { text: "Ping"; onClicked: root.begin("ping", row.modelData) }
                UiButton { text: "Send file…"; onClicked: root.begin("share", row.modelData) }
                UiButton { text: "Send link…"; onClicked: root.begin("link", row.modelData) }
                UiButton { text: "Browse in Folio"; onClicked: root.begin("browse", row.modelData) }
                UiButton { text: "Send clipboard…"; onClicked: root.begin("clipboard", row.modelData) }
            }
        }
    }
    SettingsRow {
        visible: root.pending?.action === "link"
        title: root.pending?.action === "link" ? "Send link to " + root.titleFor(root.pending) + "?" : ""
        subtitle: "Public links only. Remove private query parameters before sending."
        stacked: true
        TextField {
            id: link
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            color: Colors.foreground
            placeholderTextColor: Colors.muted
            placeholderText: "https://…"
            maximumLength: 4096
            selectByMouse: true
            font.family: Colors.textFont
            inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoPredictiveText
            background: Rectangle {
                color: Colors.background
                radius: Shared.DesktopStyle.radiusControl
                border.width: Shared.DesktopStyle.stroke
                border.color: link.activeFocus ? Colors.accent : Colors.selection
            }
            onVisibleChanged: { clear(); if (visible) forceActiveFocus() }
            Keys.onEscapePressed: root.pending = null
        }
        UiButton { text: "Cancel"; onClicked: root.pending = null }
        UiButton {
            text: "Send"
            enabled: root.opened && !request.busy && /^https?:\/\/\S+$/i.test(link.text.trim())
            onClicked: root.run(Object.assign({}, root.pending, {url: link.text.trim()}))
        }
    }
    SettingsRow {
        visible: !DesktopData.choosingFile && (root.pending?.action === "clipboard" || !!root.pending?.url)
        title: root.pending ? "Send to " + root.titleFor(root.pending) + "?" : ""
        subtitle: root.pending?.action === "clipboard" ? "This shares the current clipboard. Check for passwords or private text first."
            : "Share the selected file with this device."
        UiButton { text: "Cancel"; onClicked: root.pending = null }
        UiButton { text: "Send"; enabled: root.opened && !request.busy; onClicked: root.run(root.pending) }
    }
    SettingsRow { visible: !!root.message; title: root.message }
}
