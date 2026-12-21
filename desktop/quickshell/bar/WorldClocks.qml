pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import "../shared" as Shared

ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.space2

    readonly property string stateHome: Quickshell.env("XDG_STATE_HOME") || (Quickshell.env("HOME") + "/.local/state")
    readonly property var featured: [
        { city: "London", zone: "Europe/London" }, { city: "Berlin", zone: "Europe/Berlin" },
        { city: "New York", zone: "America/New_York" }, { city: "Los Angeles", zone: "America/Los_Angeles" },
        { city: "Chicago", zone: "America/Chicago" }, { city: "Sao Paulo", zone: "America/Sao_Paulo" },
        { city: "Toronto", zone: "America/Toronto" }, { city: "Mexico City", zone: "America/Mexico_City" },
        { city: "Reykjavik", zone: "Atlantic/Reykjavik" }, { city: "Dubai", zone: "Asia/Dubai" },
        { city: "Mumbai", zone: "Asia/Kolkata" }, { city: "Singapore", zone: "Asia/Singapore" },
        { city: "Tokyo", zone: "Asia/Tokyo" }, { city: "Seoul", zone: "Asia/Seoul" },
        { city: "Sydney", zone: "Australia/Sydney" }, { city: "Auckland", zone: "Pacific/Auckland" }
    ]
    readonly property string helper: "oninix-world-clocks"
    readonly property bool active: visible && !!Window.window?.visible
    property bool editing: false
    property var catalog: featured
    property var clocks: []
    property var times: ({})
    property string query: ""
    property bool queued: false
    readonly property var matches: catalog.filter(item => {
        const needle = query.trim().toLowerCase()
        return !needle || item.city.toLowerCase().includes(needle) || item.zone.toLowerCase().includes(needle)
    }).filter(item => !clocks.some(clockItem => clockItem.zone === item.zone))
    readonly property string summary: clocks.slice(0, 3).map(item => item.city + " " + time(item.zone)).join(" · ")

    function read(text) {
        try {
            const value = JSON.parse(text || "[]")
            if (Array.isArray(value)) clocks = value.filter(item => item && typeof item.city === "string" &&
                typeof item.zone === "string" && /^[A-Za-z0-9_+][A-Za-z0-9_+/-]{0,127}$/.test(item.zone)).slice(0, 32)
        } catch (_) { clocks = [] }
    }
    function save() { store.setText(JSON.stringify(clocks) + "\n") }
    function add(item) {
        if (!item || clocks.length >= 32 || clocks.some(other => other.zone === item.zone)) return
        clocks = clocks.concat([{city: item.city, zone: item.zone}])
        save(); query = ""
    }
    function remove(index) { clocks = clocks.filter((_, position) => position !== index); save() }
    function time(zone) { return times[zone] || (reader.pending ? "…" : "Unavailable") }
    function refresh() {
        if (!active || !clocks.length) return
        if (reader.pending || reader.running) { queued = true; return }
        queued = false
        reader.pending = true
        reader.streamDone = false
        reader.processDone = false
        reader.result = ({})
        reader.command = [helper, "--"].concat(clocks.map(item => item.zone))
        reader.running = true
    }
    onClocksChanged: Qt.callLater(refresh)
    onActiveChanged: {
        if (active) Qt.callLater(refresh)
        else editing = false
    }
    onEditingChanged: {
        if (editing && !catalogReader.running && catalog.length === featured.length) catalogReader.running = true
        if (!editing) query = ""
    }
    SystemClock {
        precision: SystemClock.Minutes
        enabled: root.active && root.clocks.length > 0
        onDateChanged: Qt.callLater(root.refresh)
    }
    Process {
        id: reader
        property bool pending: false
        property bool streamDone: false
        property bool processDone: false
        property bool success: false
        property var result: ({})
        function finish() {
            if (!pending || !streamDone || !processDone) return
            root.times = success ? result : ({})
            pending = false
            if (root.queued) Qt.callLater(root.refresh)
        }
        stdout: StdioCollector {
            onStreamFinished: {
                try { reader.result = JSON.parse(text) || ({}) } catch (_) { reader.result = ({}) }
                reader.streamDone = true
                reader.finish()
            }
        }
        onExited: code => {
            success = code === 0
            processDone = true
            finish()
        }
        onRunningChanged: if (!running && pending) Qt.callLater(() => {
            if (!running && pending && !processDone) {
                pending = false
                root.times = ({})
                if (root.queued) Qt.callLater(root.refresh)
            }
        })
    }
    Process {
        id: catalogReader
        command: [root.helper, "--catalog"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const extra = JSON.parse(text).filter(zone => !root.featured.some(item => item.zone === zone))
                    root.catalog = root.featured.concat(extra.map(zone => ({zone, city: zone.split("/").pop().replace(/_/g, " ")})))
                } catch (_) {}
            }
        }
    }
    FileView {
        id: store
        path: root.stateHome + "/oninix/world-clocks.json"
        printErrors: false; watchChanges: true; atomicWrites: true; blockWrites: true
        onLoaded: root.read(text())
        onFileChanged: reload()
    }
    RowLayout {
        Layout.fillWidth: true
        UiLabel {
            Layout.fillWidth: true
            text: root.summary || "World clocks"
            textFormat: Text.PlainText
            elide: Text.ElideRight
            font.pixelSize: Shared.DesktopStyle.textLabel
        }
        UiButton {
            size: "small"; subtle: true
            text: root.editing ? "Done" : root.clocks.length ? "Edit" : "Add"
            onClicked: root.editing = !root.editing
        }
    }
    ListView {
        visible: root.editing && count > 0
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, 3 * Shared.DesktopStyle.controlHeight)
        model: root.editing ? root.clocks : []
        clip: true
        ScrollBar.vertical: ScrollBar {}
        delegate: RowLayout {
            id: row
            required property var modelData
            required property int index
            width: ListView.view.width
            height: Shared.DesktopStyle.controlHeight
            UiLabel { Layout.fillWidth: true; textFormat: Text.PlainText; text: row.modelData.city; color: Colors.muted; elide: Text.ElideRight }
            UiLabel { text: root.time(row.modelData.zone); font.pixelSize: Shared.DesktopStyle.textLabel; font.weight: Font.DemiBold }
            UiButton { size: "small"; subtle: true; glyph: "\u{F0156}"; Accessible.name: "Remove " + row.modelData.city; onClicked: root.remove(row.index) }
        }
    }
    RowLayout {
        visible: root.editing
        Layout.fillWidth: true
        TextField {
            id: search
            Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.controlHeight
            placeholderText: "Search city or time zone"; text: root.query
            onTextChanged: root.query = text
            onAccepted: root.add(root.matches[0])
            color: Colors.foreground; selectionColor: Colors.accent
            background: Rectangle { color: Colors.lightBackground; radius: Shared.DesktopStyle.radiusBadge }
            font.pixelSize: Shared.DesktopStyle.textLabel
        }
        UiButton { text: "Add"; enabled: root.matches.length > 0 && root.clocks.length < 32; onClicked: root.add(root.matches[0]) }
    }
    Repeater {
        model: root.editing ? root.matches.slice(0, 3) : []
        delegate: UiButton {
            required property var modelData
            Layout.fillWidth: true; text: modelData.city + " · " + modelData.zone; subtle: true; size: "small"
            enabled: root.clocks.length < 32
            onClicked: root.add(modelData)
        }
    }
}
