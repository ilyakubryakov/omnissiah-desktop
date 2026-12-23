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

// The host destroys the loader on close, releasing the text field, results,
// meeting titles and the short-lived search worker together.
ColumnLayout {
    id: root
    signal dismiss()
    property bool closing: false
    function finish() {
        if (closing) return
        closing = true
        // The host destroys the loader on dismissal. Let input handlers unwind.
        Qt.callLater(() => root.dismiss())
    }
    signal navigate(string page, string target)
    signal meeting(string jobId)
    property string scope: "all"
    readonly property int scopeIndex: categories.order.indexOf(scope)
    property alias searchText: input.text
    readonly property string query: searchText.trim()
    readonly property var selection: rows[list.currentIndex] || null
    // Per palette only. Choosing a backend never changes the global default.
    property int engineIndex: 0
    property bool engineMenu: false
    property int engineChoice: 0
    onEngineMenuChanged: if (engineMenu) engineChoice = engineIndex
    readonly property bool agentMode: scope === "agents" || selection?.kind === "agents"
    readonly property bool projectMode: scope === "projects" || selection?.kind === "projects"
    property var subview: null
    property var opening: null
    property var capabilities: null
    property int savedCursor: 0
    readonly property bool pickingAction: subview?.[0]?.kind === "pickAction"
    readonly property string scopeTitle: Logic.scopes.find(s => s[0] === scope)?.[1] || ""
    readonly property var shortcuts: Logic.shortcuts(selection, capabilities)
    readonly property bool showEngines: !subview && (scope === "agents" || scope === "projects"
        || (scope === "all" && rows.some(row => ["agents", "projects"].includes(row.kind))))
    onShowEnginesChanged: if (!showEngines) engineMenu = false
    function enterScope(source) {
        if (executing || closing) return
        engineMenu = false
        opening = null
        subview = null
        searchText = ""
        selectSource(source)
    }
    function back() {
        if (executing) return
        if (engineMenu) { engineMenu = false; input.forceActiveFocus(); return }
        if (!subview) { finish(); return }
        selectedKey = opening?.key || ""
        subview = null
        opening = null
        input.forceActiveFocus()
        input.cursorPosition = savedCursor
    }
    function showActions() {
        if (executing || subview || !shortcuts.length) return
        engineMenu = false
        savedCursor = input.cursorPosition
        opening = selection
        selectedKey = ""
        subview = Logic.actionRows(opening, capabilities)
        input.forceActiveFocus()
    }
    function shortcut(action) {
        choose(selection, action === "newSession", action === "newSession" ? undefined : action)
    }
    function selectEngine(index) {
        if (executing || !Logic.engines[index]) return
        engineMenu = false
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
    property bool refreshRequested: false
    property string error: ""
    property var localRows: []
    property string selectedKey: ""
    readonly property int rowHeight: Math.max(Shared.DesktopStyle.controlHeight, Shared.DesktopStyle.px(42))
    function section(index, row) {
        if (subview || query) return ""
        const previous = rows[index - 1]
        if (scope === "all" && previous?.kind !== row.kind)
            return row.kind === "apps" ? "Pinned apps" : "Desktop commands"
        if (scope === "agents" && (!previous || !!previous.live !== !!row.live))
            return row.live ? "Live sessions" : "Agents"
        return ""
    }
    readonly property var nativeRows: buildRows()
    readonly property var rows: subview || Logic.combine(nativeRows, localRows, scope)
    spacing: Shared.DesktopStyle.space1

    function wants(kind) { return scope === "all" || scope === kind }
    function buildRows() {
        const result = []
        const q = query
        if (wants("apps")) {
            const apps = AppIcons.apps
            const ids = q ? Apps.search(AppIcons.searchIndex, q).map(k => k.slice(4)) :
                scope === "apps" ? Object.keys(apps).sort((a, b) => (apps[a]?.name || a).localeCompare(apps[b]?.name || b)) : PinnedApps.visibleIds
            for (const id of ids.slice(0, scope === "apps" ? ids.length : 8)) {
                const entry = apps[id]
                if (!entry) continue
                const title = entry.name || id
                const rank = Logic.score(q, title, id)
                result.push({kind: "apps", key: "app/" + id, title, detail: entry.genericName || "Application",
                             score: rank < 0 ? 19 : rank, app: entry})
            }
        }
        result.push(...Logic.actions(q, scope))
        if (wants("settings") && (q || scope !== "all"))
            result.push(...Logic.settings(q, Catalog, Quickshell.env("ONINIX_LAPTOP") === "1"))
        if (wants("windows") && (q || scope !== "all")) {
            for (const client of Hypr.clients.filter(c => c.workspace?.id > 0).concat(Minimized.windows)) {
                if (!/^0x[0-9a-f]+$/i.test(client.address)) continue
                const title = /1password|keepass/i.test(client.class) ? client.class : Hypr.title(client) || client.class
                const rank = Logic.score(q, title, client.class)
                if (rank >= 0) result.push({kind: "windows", key: "window/" + client.address,
                    title, score: rank, detail: (client.class || "Window") + (client.workspace?.id > 0 ?
                        " · Workspace " + client.workspace.id : " · Minimized"), client})
            }
        }
        if (wants("meetings") && (q || scope !== "all") && !SessionLock.locked) {
            for (const job of MeetingsData.history) {
                if (!["ready", "partial", "interrupted"].includes(job.state)) continue
                const date = String(job.created || "").slice(0, 10)
                const rank = Logic.score(q, job.title, "meeting recording встреча запись " + date)
                if (rank >= 0) result.push({kind: "meetings", key: "meeting/" + job.id, title: job.title,
                    score: rank, detail: "Review meeting · " + date, jobId: job.id})
            }
        }
        return result
    }

    function search() {
        engineMenu = false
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
        worker.write(JSON.stringify({op: "query", kind: scope, text: query, serial, refresh: refreshRequested}) + "\n")
        refreshRequested = false
    }
    function selectSource(source) {
        const index = categories.order.indexOf(source)
        if (index >= 0) changeScope(index)
    }
    function changeScope(next) {
        if (executing || subview) return
        scope = categories.order[(next + categories.order.length) % categories.order.length]
        input.forceActiveFocus()
    }
    function move(delta) {
        if (executing) return
        engineMenu = false
        const index = Logic.step(list.currentIndex, delta, rows.length)
        selectedKey = rows[index]?.key || ""
        list.currentIndex = index
        if (index >= 0) list.positionViewAtIndex(index, ListView.Contain)
    }
    function run(request) {
        if (executing || !online) return
        engineMenu = false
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
        // The worker is FIFO. A query may still be returning while an
        // explicit action waits behind it. Never replay a failed action.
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
                if (reply.capabilities && typeof reply.capabilities === "object")
                    capabilities = reply.capabilities
                if (pendingSerial === serial) localRows = partialRows
            }
            partialRows = []
            pending = false
            if (executing) { watchdog.restart(); return }
        } else if (executing) {
            if (reply?.done === true && reply.serial === serial) { finish(); return }
            executing = false
            if (reply?.serial === serial && (reply.confirm || Array.isArray(reply.options))) {
                watchdog.stop()
                selectedKey = ""
                subview = reply.confirm ? [
                    {kind: "cancel", key: "cancel", title: "Cancel", detail: "Keep everything as it is"},
                    {kind: "confirm", key: "confirm", title: reply.confirm, detail: opening.title, index: opening.index}
                ] : reply.options.map((option, i) => ({
                    kind: "resume", key: "resume/" + i, index: i, title: option.title, detail: option.detail
                }))
                input.forceActiveFocus()
                return
            }
            watchdog.stop()
            if (subview) {
                back()
                refreshRequested = true
                search()
            }
            error = reply?.missingAgent ? "This agent is not installed on this device." :
                reply?.missingTool ? reply.missingTool + " is not installed on this device." :
                "Could not open this result."
        } else return
        watchdog.stop()
        if (!debounce.running) send()
    }
    function choose(row, fresh = false, action) {
        if (!row || executing || closing) return
        if (subview) {
            if (row.kind === "pickAction") {
                const target = opening
                back()
                choose(target, row.action === "newSession", row.action === "newSession" ? undefined : row.action)
            } else if (row.kind === "cancel") back()
            else run({op: row.kind, serial, index: row.index})
            return
        }
        if (row.serial !== undefined) {
            savedCursor = input.cursorPosition
            opening = row
            const request = Logic.openRequest(row, serial, engineIndex, fresh, action)
            if (request) run(request)
            return
        }
        if (row.page) navigate(row.page, row.target)
        else if (row.jobId) meeting(row.jobId)
        else if (row.app) row.app.execute()
        else if (row.client) Minimized.show(row.client)
        else if (row.tool === "shelf") DesktopData.shelfToggleRequested()
        else if (row.tool === "meetings") meeting("")
        else if (row.tool === "settings") navigate("controls", "")
        finish()
    }

    onQueryChanged: if (ready) search()
    onScopeChanged: if (ready) search()
    // Setting a JS-array model resets currentIndex. Restore only after the
    // view has installed the new model, even for an immediate Esc then Enter.
    function installRows() {
        list.model = rows
        const keep = selectedKey ? rows.findIndex(row => row.key === selectedKey) : -1
        list.currentIndex = keep >= 0 ? keep : rows.length ? 0 : -1
        if (list.currentIndex >= 0) list.positionViewAtIndex(list.currentIndex, ListView.Contain)
    }
    onRowsChanged: if (ready) installRows()
    Component.onCompleted: {
        ready = true
        installRows()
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
        objectName: "command-input"
        Layout.fillWidth: true
        implicitHeight: Shared.DesktopStyle.controlHeight + Shared.DesktopStyle.space2
        leftPadding: magnifier.width + Shared.DesktopStyle.space4 + Shared.DesktopStyle.space1
        rightPadding: headerActions.implicitWidth + Shared.DesktopStyle.space3
        UiIcon {
            id: magnifier
            visible: !root.subview
            anchors { left: parent.left; leftMargin: Shared.DesktopStyle.space3; verticalCenter: parent.verticalCenter }
            text: Logic.scopes.find(s => s[0] === root.scope)?.[2] || Logic.scopes[0][2]
            color: Colors.muted
        }
        RowLayout {
            visible: !!root.subview
            anchors {
                left: parent.left; right: headerActions.left; verticalCenter: parent.verticalCenter
                leftMargin: Shared.DesktopStyle.space1; rightMargin: Shared.DesktopStyle.space2
            }
            spacing: Shared.DesktopStyle.space3
            UiButton {
                glyph: "\u{F004D}"
                text: "Back"
                size: "small"
                enabled: !root.executing
                onClicked: root.back()
            }
            UiLabel {
                id: modeTitle
                Layout.fillWidth: true
                text: !root.subview ? "" : root.subview[0]?.kind === "cancel" ? "Confirm action" :
                    (root.pickingAction ? "Actions · " : "Resume · ") + (root.opening?.title || "")
                font.pixelSize: Shared.DesktopStyle.textTitle
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
        }
        Row {
            id: headerActions
            anchors { right: parent.right; rightMargin: Shared.DesktopStyle.space1; verticalCenter: parent.verticalCenter }
            spacing: Shared.DesktopStyle.space1
            UiLabel {
                anchors.verticalCenter: parent.verticalCenter
                visible: categories.narrow && !root.subview
                font.pixelSize: Shared.DesktopStyle.textSmall
                color: Colors.muted
                text: root.scopeTitle
            }
            UiButton {
                objectName: "command-engine"
                visible: root.showEngines && (root.agentMode || root.projectMode)
                size: "small"
                text: Logic.engines[root.engineIndex][1] + "  \u25BE"
                selected: root.engineMenu
                enabled: !root.executing
                Accessible.name: "Select agent engine · " + text
                ToolTip.visible: hovered
                ToolTip.text: root.projectMode ? "Alt+0 then 0-4" : "Alt+0-4"
                onClicked: { root.engineMenu = !root.engineMenu; input.forceActiveFocus() }
            }
            UiButton {
                size: "small"
                subtle: true
                glyph: "\u{F0156}"
                Accessible.name: "Close Command Palette"
                onClicked: root.finish()
            }
        }
        placeholderText: root.subview ? "" : root.scope === "agents" ? "Search agents and sessions" :
            root.scope === "projects" ? "Search projects" :
            root.scope === "notes" ? "Search note titles and paths" :
            root.scope === "all" ? "Search apps, windows, settings and more" : "Search this category"
        Accessible.name: root.subview ? modeTitle.text : "Search this device"
        maximumLength: 512
        readOnly: root.executing || !!root.subview
        inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhSensitiveData
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textTitle
        color: root.subview ? "transparent" : Colors.foreground
        placeholderTextColor: Colors.muted
        selectionColor: root.subview ? "transparent" : Colors.selection
        selectedTextColor: color
        background: Rectangle {
            color: Colors.background
            radius: Shared.DesktopStyle.radiusControl
            border.color: input.activeFocus && !root.subview ? Colors.accent : Colors.outline
        }
        Keys.priority: Keys.BeforeItem
        Keys.onPressed: event => {
            if (input.inputMethodComposing) return
            const mods = event.modifiers & ~Qt.KeypadModifier
            const ctrl = mods & Qt.ControlModifier
            const digit = event.key >= Qt.Key_0 && event.key <= Qt.Key_9 ? event.key - Qt.Key_0 : -1
            if (event.key === Qt.Key_Escape) { root.back() }
            else if (!root.executing && root.engineMenu && (event.key === Qt.Key_Up || event.key === Qt.Key_Down))
                root.engineChoice = Logic.step(root.engineChoice, event.key === Qt.Key_Up ? -1 : 1, Logic.engines.length)
            else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab)
                root.changeScope(root.scopeIndex + (event.key === Qt.Key_Backtab || event.modifiers & Qt.ShiftModifier ? -1 : 1))
            else if (event.key === Qt.Key_Up || (ctrl && event.key === Qt.Key_P)) root.move(-1)
            else if (event.key === Qt.Key_Down || (ctrl && event.key === Qt.Key_N)) root.move(1)
            else if (event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown)
                root.move((event.key === Qt.Key_PageUp ? -1 : 1) * Math.max(1, Math.floor(list.height / root.rowHeight)))
            else if (event.key === Qt.Key_Space && mods === Qt.ControlModifier) {
                if (!event.isAutoRepeat) {
                    if (root.pickingAction) root.back()
                    else root.showActions()
                }
            } else if (root.pickingAction && digit >= 0 && !mods) {
                if (!event.isAutoRepeat) root.choose(root.rows.find(row => row.digit === String(digit)))
            } else if (root.engineMenu && digit >= 0 && !mods) {
                if (!event.isAutoRepeat) root.selectEngine(digit)
            } else if (!root.subview && mods === Qt.ControlModifier && digit >= 0) {
                const target = categories.order[(digit + 9) % 10]
                if (!event.isAutoRepeat && target) root.selectSource(target === root.scope ? "all" : target)
            } else if (!root.subview && mods === Qt.AltModifier && digit >= 0) {
                const item = root.shortcuts.find(s => digit && s[2] === digit)
                if (event.isAutoRepeat) { event.accepted = true; return }
                if (item) root.shortcut(item[0])
                else if (root.agentMode && digit <= 4) root.selectEngine(digit)
                else if (!root.executing && root.projectMode && !digit) root.engineMenu = !root.engineMenu
                else return
            } else if (event.key === Qt.Key_F5 && !root.subview && !root.executing) {
                root.refreshRequested = true
                root.search()
            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                if (!event.isAutoRepeat) {
                    if (root.engineMenu) root.selectEngine(root.engineChoice)
                    else if (mods === Qt.AltModifier && !root.subview) root.showActions()
                    else if (!root.subview || !mods) root.choose(root.selection, !!(event.modifiers & Qt.ShiftModifier))
                }
            } else return
            event.accepted = true
        }
    }
    RowLayout {
        visible: root.showEngines && root.engineMenu
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space1
        Repeater {
            model: Logic.engines
            UiButton {
                required property int index
                required property var modelData
                text: index + "  " + modelData[1]
                size: "small"
                selected: root.engineChoice === index
                subtle: !selected
                enabled: !root.executing
                Accessible.name: text
                onClicked: root.selectEngine(index)
            }
        }
        Item { Layout.fillWidth: true }
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        spacing: Shared.DesktopStyle.space2
        CommandCategories {
            id: categories
            visible: !root.subview
            narrow: root.width < Shared.DesktopStyle.px(760)
            Layout.fillHeight: true
            selected: root.scope
            enabled: !root.executing
            onChoose: category => root.selectSource(category)
        }
        Rectangle {
            visible: categories.visible
            Layout.fillHeight: true
            implicitWidth: Shared.DesktopStyle.stroke
            color: Colors.outline
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            Layout.minimumHeight: 0
            clip: true
            reuseItems: true
            ScrollBar.vertical: ScrollBar {}
            delegate: Item {
                id: hit
                required property var modelData
                required property int index
                readonly property bool current: ListView.isCurrentItem
                readonly property string heading: root.section(index, modelData)
                readonly property bool verbose: !!modelData.live || ["confirm", "resume"].includes(modelData.kind)
                    || (list.width < Shared.DesktopStyle.px(570) && ["projects", "files", "notes"].includes(modelData.kind))
                readonly property string secondary: root.scope === "actions" || modelData.detail === "Application"
                    || modelData.detail === modelData.title ? "" : modelData.detail || ""
                width: list.width
                height: body.height + (heading ? Shared.DesktopStyle.px(28) : 0)
                UiLabel {
                    visible: !!hit.heading
                    anchors { left: parent.left; top: parent.top; leftMargin: Shared.DesktopStyle.space3; topMargin: Shared.DesktopStyle.space1 }
                    text: hit.heading
                    font.pixelSize: Shared.DesktopStyle.textSmall
                    font.weight: Font.DemiBold
                    color: Colors.muted
                }
                Rectangle {
                    id: body
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: hit.verbose ? Math.max(Shared.DesktopStyle.px(52), Shared.DesktopStyle.rowHeight + Shared.DesktopStyle.space2) : root.rowHeight
                    radius: Shared.DesktopStyle.radiusControl
                    color: hit.current ? Colors.stateOn : pointer.containsMouse ? Colors.stateHover : "transparent"
                    Accessible.role: Accessible.Button
                    Accessible.name: hit.modelData.title + " · " + hit.modelData.kind
                    Accessible.onPressAction: root.choose(hit.modelData)
                    MouseArea {
                        id: pointer
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.choose(hit.modelData)
                    }
                    RowLayout {
                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space3; rightMargin: Shared.DesktopStyle.space3 }
                        spacing: Shared.DesktopStyle.space3
                        UiLabel {
                            visible: root.pickingAction
                            Layout.preferredWidth: Shared.DesktopStyle.iconSmall
                            text: hit.modelData.digit || ""
                            color: hit.current ? Colors.onText : Colors.muted
                            horizontalAlignment: Text.AlignHCenter
                        }
                        Image {
                            id: picture
                            visible: status === Image.Ready
                            Layout.preferredWidth: Shared.DesktopStyle.iconLarge
                            Layout.preferredHeight: Shared.DesktopStyle.iconLarge
                            source: hit.modelData.app ? AppIcons.icon(hit.modelData.app) :
                                hit.modelData.icon ? Quickshell.iconPath(hit.modelData.icon, "folder") : ""
                            asynchronous: true
                            fillMode: Image.PreserveAspectFit
                        }
                        UiIcon {
                            visible: !picture.visible
                            size: Shared.DesktopStyle.iconMedium
                            color: hit.modelData.action === "end" || hit.modelData.kind === "confirm" ? Colors.statusUrgent :
                                hit.current || hit.modelData.live ? Colors.accent : Colors.muted
                            text: Logic.glyph(hit.modelData)
                        }
                        UiLabel {
                            visible: !hit.verbose
                            Layout.maximumWidth: hit.secondary ? hit.width * 0.54 : hit.width
                            Layout.fillWidth: !hit.secondary
                            text: hit.modelData.title || ""
                            font.weight: Font.Medium
                            wrapMode: Text.NoWrap
                            elide: Text.ElideRight
                        }
                        ColumnLayout {
                            visible: hit.verbose || !!hit.secondary
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: Shared.DesktopStyle.gapHair
                            UiLabel {
                                visible: hit.verbose
                                Layout.fillWidth: true
                                text: hit.modelData.title || ""
                                font.weight: Font.Medium
                                wrapMode: Text.NoWrap
                                elide: Text.ElideRight
                            }
                            UiLabel {
                                Layout.fillWidth: true
                                text: hit.secondary
                                font.pixelSize: hit.verbose ? Shared.DesktopStyle.textSmall : Shared.DesktopStyle.textLabel
                                color: Colors.muted
                                wrapMode: Text.NoWrap
                                elide: Text.ElideMiddle
                            }
                        }
                        UiLabel {
                            visible: !!hit.modelData.live || !!hit.modelData.count ||
                                (!root.subview && root.scope === "all" && !!root.query)
                            text: hit.modelData.live ? (hit.modelData.stopping ? "Stopping" :
                                hit.modelData.attached ? "●  Attached" : "●  Detached") :
                                hit.modelData.count ? hit.modelData.count + " live" :
                                Logic.scopes.find(s => s[0] === hit.modelData.kind)?.[1] || "Action"
                            font.pixelSize: Shared.DesktopStyle.textSmall
                            color: hit.modelData.stopping ? Colors.statusUrgent :
                                hit.modelData.live || hit.modelData.count ? Colors.statusAvailable :
                                hit.current ? Colors.onText : Colors.muted
                        }
                    }
                }
            }
            UiLabel {
                anchors.centerIn: parent
                visible: !list.count
                color: Colors.muted
                text: root.pending || root.queued ? "Looking on this device…" : "No results in this category"
            }
        }
    }
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: Shared.DesktopStyle.stroke
        color: Colors.outline
    }
    UiLabel {
        visible: !!root.error
        Layout.fillWidth: true
        color: Colors.statusUrgent
        font.pixelSize: Shared.DesktopStyle.textSmall
        text: root.error
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space1
        UiLabel {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.textSmall
            text: root.executing ? "Opening…" : root.engineMenu ? "0-4  Select engine     ↑↓  Select     Enter  Choose     Esc  Back" :
                root.pickingAction ? "Number  Quick action     ↑↓  Select     Enter  Choose     Esc  Back" :
                root.subview ? "↑↓  Select     Enter  Choose     Esc  Back" :
                root.projectMode ? "Enter  Folder     Shift+Enter  Terminal" :
                root.agentMode ? (root.selection?.live ? "Enter  Attach" : "Enter  Start or attach") :
                "Ctrl+1…0  Section     Tab  Next     ↑↓  Select     Enter  Open"
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
        }
        Repeater {
            model: root.projectMode ? root.shortcuts.slice(0, 4) : root.agentMode ? root.shortcuts.slice(0, 2) : []
            UiButton {
                required property var modelData
                objectName: "command-" + modelData[0]
                readonly property string bindingHint: modelData[2] ? "Alt+" + modelData[2] : "Shift+Enter"
                text: root.agentMode && !root.query && root.width >= Shared.DesktopStyle.px(860) ?
                    modelData[1] + "  " + bindingHint :
                    root.width >= Shared.DesktopStyle.px(890) && !root.query ? modelData[1] : ""
                glyph: Logic.glyph({action: modelData[0]})
                size: "small"
                subtle: true
                enabled: !root.executing
                Accessible.name: modelData[1]
                ToolTip.visible: hovered
                ToolTip.text: modelData[1] + " · " + bindingHint
                onClicked: root.shortcut(modelData[0])
            }
        }
        UiButton {
            visible: !!root.shortcuts.length
            text: root.width >= Shared.DesktopStyle.px(760) ? "Actions   Ctrl+Space" : "Actions"
            glyph: "\u{F01D9}"
            size: "small"
            enabled: !root.executing
            Accessible.name: "Actions · Ctrl+Space"
            ToolTip.visible: hovered
            ToolTip.text: "Ctrl+Space"
            onClicked: root.showActions()
        }
    }
}
