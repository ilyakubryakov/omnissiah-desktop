pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "SettingsCatalog.js" as Catalog
import "CommandLogic.js" as Logic
import "LaunchpadLogic.js" as Apps

ColumnLayout {
    id: root
    signal dismiss()
    signal navigate(string page, string target)
    signal meeting(string jobId)
    property string scope: "all"
    readonly property int scopeIndex: categories.order.indexOf(scope)
    property alias searchText: input.text
    readonly property string query: searchText.trim()
    readonly property var selection: rows[list.currentIndex] || null
    property int engineIndex: 0
    readonly property bool agentMode: scope === "agents" || selection?.kind === "agents"
    readonly property bool showEngines: scope === "agents"
        || (scope === "all" && rows.some(row => row.kind === "agents"))
    function selectEngine(index) {
        if (executing || !Logic.engines[index]) return
        engineIndex = index
        input.forceActiveFocus()
    }
    readonly property string launcher: "oninix-launcher"
    property int serial: 0
    property bool ready: false
    property bool online: false
    property bool pending: false
    property bool unavailable: false
    property int pendingSerial: -1
    property var partialRows: []
    property bool executing: false
    property bool queued: false
    property string error: ""
    property var localRows: []
    property string selectedKey: ""
    readonly property int rowHeight: Math.max(Shared.DesktopStyle.controlHeight, Shared.DesktopStyle.px(54))
    readonly property var nativeRows: buildRows()
    readonly property var rows: Logic.combine(nativeRows, localRows, scope)
    spacing: Shared.DesktopStyle.space2

    function wants(kind) { return scope === "all" || scope === kind }
    function buildRows() {
        const result = []
        const q = query
        if (wants("apps")) {
            const apps = AppIcons.apps
            const ids = q ? Apps.search(AppIcons.searchIndex, q).map(k => k.slice(4)) :
                scope === "apps" ? Object.keys(apps).sort((a,b) => (apps[a]?.name || a).localeCompare(apps[b]?.name || b)) : PinnedApps.visibleIds
            for (const id of ids.slice(0, scope === "apps" ? 100 : 8)) {
                const entry = apps[id]
                if (!entry) continue
                const title = entry.name || id
                const rank = Logic.score(q, title, id)
                result.push({kind:"apps", key:"app/" + id, title, detail:entry.genericName || "Application",
                             score:rank < 0 ? 19 : rank, app:entry})
            }
        }
        result.push(...Logic.actions(q, scope))
        if (wants("settings") && (q || scope !== "all")) result.push(...Logic.settings(q, Catalog))
        if (wants("windows") && (q || scope !== "all")) {
            for (const client of Hypr.clients.filter(c => c.workspace?.id > 0).concat(Minimized.windows)) {
                if (!/^0x[0-9a-f]+$/i.test(client.address)) continue
                const title = /1password|keepass/i.test(client.class) ? client.class : Hypr.title(client) || client.class
                const rank = Logic.score(q, title, client.class)
                if (rank >= 0) result.push({kind:"windows", key:"window/" + client.address,
                    title, score:rank, detail:(client.class || "Window") + (client.workspace?.id > 0 ?
                        " · Workspace " + client.workspace.id : " · Minimized"), client})
            }
        }
        if (wants("meetings") && (q || scope !== "all") && !SessionLock.locked) {
            for (const job of MeetingsData.history) {
                if (!["ready", "partial", "interrupted"].includes(job.state)) continue
                const date = String(job.created || "").slice(0, 10)
                const rank = Logic.score(q, job.title, "meeting recording встреча запись " + date)
                if (rank >= 0) result.push({kind:"meetings", key:"meeting/" + job.id, title:job.title,
                    score:rank, detail:"Review meeting · " + date, jobId:job.id})
            }
        }
        return result
    }

    function search() {
        serial++
        if (!unavailable) error = ""
        selectedKey = ""
        localRows = []
        queued = !unavailable && Logic.remoteKinds.includes(scope) && (!!query || scope !== "all")
        if (queued) debounce.restart()
        else debounce.stop()
        list.currentIndex = rows.length ? 0 : -1
        list.positionViewAtBeginning()
    }
    function send() {
        if (!online || pending || executing || !queued) return
        pending = true
        pendingSerial = serial
        partialRows = []
        queued = false
        watchdog.restart()
        worker.write(JSON.stringify({op:"query", kind:scope, text:query, serial}) + "\n")
    }
    function selectSource(source) {
        const index = categories.order.indexOf(source)
        if (index >= 0) changeScope(index)
    }
    function changeScope(next) {
        if (executing) return
        scope = categories.order[(next + categories.order.length) % categories.order.length]
        input.forceActiveFocus()
    }
    function move(delta) {
        if (executing) return
        const index = Logic.step(list.currentIndex, delta, rows.length)
        selectedKey = rows[index]?.key || ""
        list.currentIndex = index
        if (index >= 0) list.positionViewAtIndex(index, ListView.Contain)
    }
    function run(request) {
        if (executing || !online) return
        debounce.stop()
        executing = true
        watchdog.restart()
        worker.write(JSON.stringify(request) + "\n")
    }
    function disconnectWorker() {
        watchdog.stop()
        debounce.stop()
        unavailable = true
        online = executing = pending = queued = false
        partialRows = []
        localRows = []
        error = "Local search unavailable. Reopen the palette to retry."
    }
    function receive(line) {
        if (unavailable) return
        let reply = null
        if (line.length < 32768) {
            try { reply = JSON.parse(line) } catch (_) {}
        }
        if (pending) {
            if (reply?.error) {
                if (pendingSerial === serial) error = "Local search failed. Edit your search to retry."
            } else {
                if (!Logic.validPacket(reply, pendingSerial, partialRows.length)) {
                    disconnectWorker()
                    return
                }
                partialRows = partialRows.concat(reply.rows)
                if (reply.more) return
                if (pendingSerial === serial) localRows = partialRows
            }
            partialRows = []
            pending = false
            if (executing) { watchdog.restart(); return }
        } else if (executing) {
            if (reply?.done === true && reply.serial === serial) { dismiss(); return }
            executing = false
            error = reply?.missingAgent ? "This agent is not installed on this device." :
                "Could not open this result."
        } else return
        watchdog.stop()
        if (!debounce.running) send()
    }
    function choose(row, fresh = false) {
        if (!row || executing) return
        if (row.serial !== undefined) {
            const request = Logic.openRequest(row, serial, engineIndex, fresh)
            if (request) run(request)
            return
        }
        if (row.page) navigate(row.page, row.target)
        else if (row.jobId) meeting(row.jobId)
        else if (row.app) row.app.execute()
        else if (row.client) Minimized.show(row.client)
        else if (row.flag) Quickshell.execDetached([launcher, row.flag])
        else if (row.tool === "shelf") DesktopData.shelfToggleRequested()
        else if (row.tool === "meetings") meeting("")
        else if (row.tool === "settings") navigate("controls", "")
        dismiss()
    }

    onQueryChanged: if (ready) search()
    onScopeChanged: if (ready) search()
    onRowsChanged: {
        if (!ready) return
        const keep = selectedKey ? rows.findIndex(row => row.key === selectedKey) : -1
        list.currentIndex = keep >= 0 ? keep : rows.length ? 0 : -1
        if (list.currentIndex >= 0) list.positionViewAtIndex(list.currentIndex, ListView.Contain)
    }
    Component.onCompleted: {
        ready = true
        Hypr.refresh()
        search()
        Qt.callLater(() => input.forceActiveFocus())
    }

    Component.onDestruction: worker.stdinEnabled = false
    Timer { id: debounce; interval: 95; onTriggered: root.send() }
    Timer { id: watchdog; interval: 10000; running: true; onTriggered: root.disconnectWorker() }
    Process {
        id: worker
        command: [root.launcher, "--palette"]
        stdinEnabled: true
        running: !root.unavailable
        onStarted: {
            watchdog.stop()
            root.online = true
            if (!debounce.running) root.send()
        }
        onExited: root.disconnectWorker()
        stdout: SplitParser { onRead: line => root.receive(line) }
    }

    TextField {
        id: input
        Layout.fillWidth: true
        implicitHeight: Shared.DesktopStyle.controlHeight + Shared.DesktopStyle.space2
        placeholderText: root.scope === "notes" ? "Search note titles and paths" :
            "Search apps, windows, settings, files, notes and more"
        Accessible.name: "Search this device"
        maximumLength: 512
        readOnly: root.executing
        inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhSensitiveData
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textTitle
        color: Colors.foreground
        placeholderTextColor: Colors.muted
        selectionColor: Colors.selection
        selectedTextColor: Colors.foreground
        background: Rectangle {
            color: Colors.background
            radius: Shared.DesktopStyle.radiusControl
            border.color: input.activeFocus ? Colors.accent : Colors.outline
        }
        Keys.priority: Keys.BeforeItem
        Keys.onPressed: event => {
            if (input.inputMethodComposing) return
            const ctrl = event.modifiers & Qt.ControlModifier
            if (event.key === Qt.Key_Escape) { if (!root.executing) root.dismiss() }
            else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab)
                root.changeScope(root.scopeIndex + (event.key === Qt.Key_Backtab || event.modifiers & Qt.ShiftModifier ? -1 : 1))
            else if (event.key === Qt.Key_Up || (ctrl && event.key === Qt.Key_P)) root.move(-1)
            else if (event.key === Qt.Key_Down || (ctrl && event.key === Qt.Key_N)) root.move(1)
            else if (event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown)
                root.move((event.key === Qt.Key_PageUp ? -1 : 1) * Math.max(1, Math.floor(list.height / root.rowHeight)))
            else if (root.showEngines && event.modifiers === Qt.AltModifier
                     && event.key >= Qt.Key_0 && event.key <= Qt.Key_4) {
                root.selectEngine(event.key - Qt.Key_0)
            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                if (!event.isAutoRepeat) {
                    root.choose(root.selection, !!(event.modifiers & Qt.ShiftModifier))
                }
            } else return
            event.accepted = true
        }
    }
    CommandCategories {
        id: categories
        Layout.fillWidth: true
        selected: root.scope
        enabled: !root.executing
        onChoose: category => root.selectSource(category)
    }
    RowLayout {
        visible: root.showEngines
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space1
        Repeater {
            model: Logic.engines
            UiButton {
                required property int index
                required property var modelData
                text: modelData[1]
                selected: root.engineIndex === index
                subtle: !selected
                enabled: !root.executing
                Accessible.name: text + " · Alt+" + index
                onClicked: root.selectEngine(index)
            }
        }
        Item { Layout.fillWidth: true }
        UiButton {
            text: "New session"
            enabled: root.selection?.kind === "agents" && !root.executing
            onClicked: root.choose(root.selection, true)
        }
    }
    ListView {
        id: list
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        reuseItems: true
        model: root.rows
        ScrollBar.vertical: ScrollBar {}
        delegate: Rectangle {
            id: hit
            required property var modelData
            required property int index
            width: list.width
            height: root.rowHeight
            radius: Shared.DesktopStyle.radiusControl
            color: ListView.isCurrentItem ? Colors.stateOn : pointer.containsMouse ? Colors.stateHover : "transparent"
            Accessible.role: Accessible.Button
            Accessible.name: modelData.title + " · " + modelData.kind
            Accessible.onPressAction: root.choose(hit.modelData)
            RowLayout {
                anchors { fill: parent; leftMargin: Shared.DesktopStyle.space3; rightMargin: Shared.DesktopStyle.space4 }
                spacing: Shared.DesktopStyle.space3
                Image {
                    visible: !!hit.modelData.app
                    Layout.preferredWidth: Shared.DesktopStyle.iconLarge
                    Layout.preferredHeight: Shared.DesktopStyle.iconLarge
                    source: hit.modelData.app ? AppIcons.icon(hit.modelData.app) : ""
                    asynchronous: true
                    fillMode: Image.PreserveAspectFit
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.gapHair
                    UiLabel {
                        Layout.fillWidth: true
                        text: hit.modelData.title || ""
                        wrapMode: Text.NoWrap; elide: Text.ElideRight
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        text: hit.modelData.detail || ""
                        font.pixelSize: Shared.DesktopStyle.textSmall
                        color: Colors.muted
                        wrapMode: Text.NoWrap; elide: Text.ElideMiddle
                    }
                }
                UiLabel {
                    text: Logic.scopes.find(s => s[0] === hit.modelData.kind)?.[1] || "Action"
                    font.pixelSize: Shared.DesktopStyle.textSmall
                    color: hit.ListView.isCurrentItem ? Colors.accent : Colors.muted
                }
            }
            MouseArea { id: pointer; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.choose(hit.modelData) }
        }
        UiLabel {
            anchors.centerIn: parent
            visible: !list.count
            color: Colors.muted
            text: root.pending || root.queued ? "Looking on this device…" : "No results in this category"
        }
    }
    RowLayout {
        Layout.fillWidth: true
        UiLabel {
            Layout.fillWidth: true
            color: root.error ? Colors.statusUrgent : Colors.muted
            font.pixelSize: Shared.DesktopStyle.textSmall
            text: root.error || (root.executing ? "Opening…" : root.agentMode ?
                "Alt+0-4 · agent     Enter · start     Shift+Enter · new" :
                "Tab · category    ↑↓ · select    Enter · open    Drag to reorder")
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
        }
    }
}
