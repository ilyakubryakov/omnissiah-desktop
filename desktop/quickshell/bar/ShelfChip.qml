pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "ShelfLogic.js" as Shelf

StatusChip {
    id: root
    required property var barWindow
    property Item popupAnchor: null
    property bool backgroundWatch: false
    property Item fallbackAnchor: null
    readonly property bool activeWatch: backgroundWatch ? (!!barWindow && !Shared.StationMode.gaming) : visible

    readonly property string helper: "oninix-shelf"
    readonly property string directory: Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-desktop/shelf"
    property var view: Shelf.snapshot(null)
    property string loadedText: ""
    property bool initialized: false
    property var pendingView: null
    property string dragId: ""
    property bool receivingDrop: false
    readonly property var job: action.job
    property int session: 0
    property string page: "shelf"
    property string panel: ""
    property var target: null
    property var confirmation: null
    property var selected: []
    property string group: ""
    property string cursorId: ""
    readonly property var groups: Shelf.groups(view)
    readonly property var shown: Shelf.filterTiles(Shelf.groupItems(view, group), filterText)
    readonly property var activeKeys: selecting ? selected : target ? [target.id] : []
    readonly property var batch: Shelf.members(view, activeKeys)
    readonly property bool images: batch.length > 0 && batch.every(i => i.kind === "image" && !i.remote)
    function moveCursor(delta) {
        if (!shown.length) return
        const current = shown.findIndex(i => i.id === cursorId)
        const index = Math.max(0, Math.min(shown.length - 1, current < 0 ? 0 : current + delta))
        cursorId = shown[index].id
        const tile = tileList.itemAt(index)
        if (tile) list.contentY = Math.max(0, Math.min(tile.y, Math.max(0, list.contentHeight - list.height)))
    }
    function browse(groupId) {
        if (groupId && !selecting && panel && !job) closePanel(true)
        group = groupId
        cursorId = ""
        list.contentY = 0
        focusPanel(keyboard)
    }
    function derive(command, format) {
        const ids = batch.map(i => i.id)
        if (!ids.length) return
        const args = [command].concat(ids)
        if (format) args.push("--format", format)
        run(args, {success: command === "read-text" ? "Text added. Clipboard unchanged." : "New copy on Shelf. Originals kept.",
            timeout: command === "pdf" || command === "read-text" ? "1200s" : "75s", hold: true,
            done: () => { group = ""; filterField.clear(); endSelection() }})
    }
    function collect(name) {
        const label = name.trim()
        if (!label || !selected.length) return
        const ids = batch.map(i => i.id)
        run(["collect"].concat(ids, ["--name", label.startsWith("--") ? " " + label : label]), {
            success: "Collection pinned.", done: result => {
                group = "collection:" + result.pinned[0].collection
                filterField.clear()
                endSelection()
            }
        })
    }
    property bool selecting: false
    property var history: []
    property var matches: []
    property bool searched: false
    property string feedback: ""
    property bool failed: false
    property real now: 0
    property var previewData: null
    property string filterText: ""

    property Item hoverTipTarget: null
    property string hoverTipText: ""
    property Item focusTipTarget: null
    property string focusTipText: ""
    readonly property Item tipTarget: hoverTipTarget || focusTipTarget
    readonly property string tipText: hoverTipTarget ? hoverTipText : focusTipText
    property real lastSync: 0

    function setHoverTip(item, text, active) {
        if (active) {
            hoverTipTarget = item
            hoverTipText = text
        } else if (hoverTipTarget === item) {
            hoverTipTarget = null
            hoverTipText = ""
        }
    }

    function setFocusTip(item, text, active) {
        if (active) {
            focusTipTarget = item
            focusTipText = text
        } else if (focusTipTarget === item) {
            focusTipTarget = null
            focusTipText = ""
        }
    }

    function clearTips() {
        hoverTipTarget = null
        hoverTipText = ""
        focusTipTarget = null
        focusTipText = ""
    }

    function refreshInBackground() {
        if (!root.activeWatch || root.job || bgSync.running) return
        const nowSec = Date.now() / 1000
        if (root.initialized && nowSec - root.lastSync < 10) return
        root.lastSync = nowSec
        bgSync.command = ["timeout", "--kill-after=2s", "5s", root.helper, "list", "--quiet"]
        bgSync.running = true
    }

    visible: !!barWindow && !Shared.StationMode.gaming
    readonly property int itemCount: view.items.length
    readonly property bool dragActive: chipDrop.containsDrag
    readonly property bool popupOpen: shelfPopup.opened
    glyph: "\u{F0C3F}"
    badge: view.items.length || chipDrop.containsDrag ? Colors.accent : "transparent"
    Accessible.name: "Shelf, " + view.items.length + " items"
    onActiveWatchChanged: {
        if (activeWatch) shelfFile.reload()
        else shelfPopup.dismiss()
    }
    onClicked: {
        if (shelfPopup.opened) shelfPopup.dismiss()
        else shelfPopup.reveal(false)
    }

    Connections {
        target: DesktopData
        function onShelfToggleRequested() {
            if (!root.activeWatch || !root.barWindow) return
            if (shelfPopup.opened) {
                shelfPopup.dismiss()
                return
            }
            const focused = Hypr.monitors.find(m => m.focused)
            const mainName = Shared.Screens.main ? Shared.Screens.main.name : ""
            const targetScreen = focused && focused.name ? focused.name : mainName
            const myScreen = root.barWindow.screen ? root.barWindow.screen.name : ""
            if (targetScreen && myScreen && myScreen !== targetScreen) return
            shelfPopup.reveal(false)
        }
    }

    function notice(message, error) {
        feedback = message
        failed = error
    }

    function run(args, options = {}, payload = undefined) {
        const runner = action
        if (runner.job || !(visible || root.activeWatch)) return false
        const command = [helper].concat(args, ["--quiet"])
        let argv = command
        if (options.binary) {
            argv = ["bash", "-o", "pipefail", "-c",
                    'base64 --decode | "$@"', "shelf"].concat(command)
        }
        const commandWithTimeout = ["timeout", "--kill-after=2s", options.timeout || "15s"].concat(argv)
        runner.start(commandWithTimeout, { args: args, options: options, session: session }, payload)
        if (options.hold) syncHolding()
        if (!options.silent) notice("", false)
        return true
    }

    function complete(current, result, code) {
        const options = current.options
        if (options.hold) syncHolding()
        const visibleSession = shelfPopup.opened && current.session === session
        const command = current.args[0]
        if (result && result.ok === true && code === 0) {
            if (options.done && (visibleSession || options.background)) options.done(result, current.args)
            if (visibleSession && panel === "progress") closePanel()
            if (visibleSession && options.success) notice(options.success, false)
            return
        }
        if (options.aborted) options.aborted()
        if (options.silent || !visibleSession) return
        const needsConfirmation = code === 3 && result && result.error === "confirm" && !current.args.includes("--confirm")
        if (visibleSession && needsConfirmation) {
            ask(Shelf.confirmation(result.reasons || [], command), "Continue", () => {
                run(current.args.concat(["--confirm"]), options)
            })
            return
        }
        if (visibleSession && panel === "progress") panel = ""
        const message = result?.message || (code === 124 || code === 137 ? "The action timed out." : "The shelf action failed.")
        notice(message, true)
    }

    function focusPanel(item) {
        shelfPopup.reveal(true)
        Qt.callLater(() => {
            if (shelfPopup.opened && shelfPopup.pinned) item.forceActiveFocus()
        })
    }

    function closePanel(keepOpen = false) {
        panel = ""
        target = null
        previewData = null
        confirmation = null
        if (!keepOpen && page === "shelf" && !selecting && !filterText) shelfPopup.reveal(false)
    }

    function openPreview(item) {
        if (!item) return
        target = item
        previewData = null
        panel = "preview"
        cursorId = item.id
        focusPanel(keyboard)
        run(["preview", item.id], { silent: true, done: result => {
            if (panel === "preview" && target && target.id === item.id)
                previewData = result.preview || null
        } })
    }

    function ask(message, label, accept) {
        confirmation = { message: message, label: label, accept: accept }
        panel = "confirm"
        focusPanel(cancelButton)
    }

    function showMenu(item) {
        target = item
        panel = "menu"
        focusPanel(menuBack)
    }

    function itemAction(command, label, timeout) {
        const item = target
        run([command, item.id], { success: label, timeout: timeout, done: () => closePanel() })
    }

    function beginSelection() {
        selecting = true
        shelfPopup.reveal(true)
    }

    function toggleItem(id) {
        if (!selecting) beginSelection()
        selected = selected.includes(id) ? selected.filter(value => value !== id) : selected.concat([id])
    }

    function endSelection() {
        selecting = false
        selected = []
        closePanel()
    }

    function makeStack(name) {
        if (selected.length < 2) return
        const args = ["stack"].concat(selected)
        if (name.trim()) args.push("--name", name.trim().startsWith("--") ? " " + name.trim() : name.trim())
        run(args, { success: "Stack created.", done: () => endSelection() })
    }

    function showHistory() {
        page = "history"
        searched = false
        searchField.clear()
        list.contentY = 0
        focusPanel(searchField)
        run(["history"], { done: result => { history = result.history || [] } })
    }

    function searchHistory(query) {
        list.contentY = 0
        if (!query.trim()) {
            searched = false
            run(["history"], { done: result => { history = result.history || [] } })
            return
        }
        run(["search", "--stdin"], { done: result => {
            matches = (result.items || []).map(item => item.id)
            history = result.history || []
            searched = true
        } }, query)
    }

    function restoreItem(id) {
        run(["readd", id], { success: "Back on the shelf.", done: () => {
            page = "shelf"
            closePanel()
        } })
    }

    function handOff(item, deliver, abort = () => {}, silent = false) {
        const cardSession = session
        const stillOpen = () => shelfPopup.opened && session === cardSession
        return run(["handed", item.id], {
            silent: silent, background: true, aborted: abort,
            done: result => {
                if (!stillOpen()) {
                    abort()
                    return
                }
                if (!run(["list"], { silent: true, background: true, aborted: abort, done: list => {
                    const fresh = Shelf.handedTile(item, Shelf.snapshot(list), result.handed)
                    if (stillOpen() && fresh) deliver(fresh)
                    else {
                        abort()
                        if (stillOpen()) notice("This shelf item changed. Try again.", true)
                    }
                } })) abort()
            }
        })
    }

    function useView(data) {
        if (dragId) pendingView = data
        else {
            view = data
            if (shelfPopup.opened) now = Date.now() / 1000
            if (selected.length) {
                const ids = Shelf.groupItems(data, group).map(item => item.id)
                const kept = selected.filter(id => ids.includes(id))
                if (kept.length !== selected.length) selected = kept
            }
        }
    }

    function syncHolding() {
        shelfPopup.holding = !!dragId || chipDrop.containsDrag || cardDrop.containsDrag
            || !!job && !!job.options.hold
    }

    function finishDrag() {
        dragId = ""
        syncHolding()
        if (pendingView) {
            const data = pendingView
            pendingView = null
            useView(data)
        }
    }

    function dropMime(event) {
        if (job || dragId || !activeWatch || !(event.supportedActions & Qt.CopyAction)
                || event.source && event.source.shelfDragSource) return ""
        const urls = event.hasUrls ? Array.from(event.urls, String) : []
        return Shelf.dropFormat(Array.from(event.formats), urls, event.hasText)
    }

    function dropItem(event) {
        const mime = dropMime(event)
        if (!mime) return false
        if (!shelfPopup.opened) {
            receivingDrop = true
            shelfPopup.reveal(false)
            receivingDrop = false
        }
        if (mime === "text/uri-list") {
            const data = event.getDataAsString(mime) || Array.from(event.urls, url => String(url)).join("\r\n")
            return run(["add", "--uri-list"], { success: "Added to shelf." }, data)
        }
        if (mime === "text/plain")
            return run(["add", "--data", mime], { success: "Text added." }, event.text)
        if (!Shelf.supportsImageFormat(mime)) {
            notice("Drop a PNG, JPEG, WebP or GIF picture, or drop the picture as a file.", true)
            return false
        }
        const bytes = new Uint8Array(event.getDataAsArrayBuffer(mime))
        const error = Shelf.imageDropError(bytes.length)
        if (error) {
            notice(error, true)
            return false
        }
        return run(["add", "--data", mime], {
            binary: true, success: "Picture added.", timeout: "30s"
        }, Shelf.base64Bytes(bytes))
    }

    component ShelfButton: UiButton {
        id: button
        required property string hint
        Accessible.name: hint
        HoverHandler { id: hover }
        readonly property bool hoverTipActive: visible && hover.hovered
        readonly property bool focusTipActive: visible && activeFocus
        onHoverTipActiveChanged: root.setHoverTip(button, hint, hoverTipActive)
        onFocusTipActiveChanged: root.setFocusTip(button, hint, focusTipActive)
        onHintChanged: {
            if (hoverTipActive) root.setHoverTip(button, hint, true)
            if (focusTipActive) root.setFocusTip(button, hint, true)
        }
        Component.onDestruction: {
            root.setHoverTip(button, "", false)
            root.setFocusTip(button, "", false)
        }
    }

    component GroupStrip: Flickable {
        id: strip
        property bool collecting: false
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(chips.implicitHeight, 2 * Shared.DesktopStyle.controlHeight + Shared.DesktopStyle.space1)
        contentWidth: width
        contentHeight: chips.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        onContentYChanged: shelfPopup.touch()
        clip: true
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        Flow {
            id: chips
            width: Math.max(0, strip.width - Shared.DesktopStyle.space2)
            spacing: Shared.DesktopStyle.space1
            Repeater {
                model: strip.collecting ? root.groups.filter(g => g.id.startsWith("collection:")) : root.groups
                ShelfButton {
                    required property var modelData
                    text: modelData.name
                    width: Math.min(implicitWidth, chips.width)
                    hint: (strip.collecting ? "Add to " : "Show ") + text
                    selected: !strip.collecting && root.group === modelData.id
                    onClicked: {
                        if (strip.collecting) stackName.text = text
                        else root.browse(modelData.id)
                    }
                }
            }
        }
    }

    component ShelfField: TextField {
        id: field
        onTextChanged: shelfPopup.touch()
        onCursorPositionChanged: shelfPopup.touch()
        onSelectedTextChanged: shelfPopup.touch()
        onActiveFocusChanged: shelfPopup.touch()
        Layout.fillWidth: true
        implicitHeight: Shared.DesktopStyle.controlHeight
        leftPadding: Shared.DesktopStyle.controlPadding
        rightPadding: Shared.DesktopStyle.controlPadding
        color: Colors.foreground
        placeholderTextColor: Colors.dim
        selectionColor: Colors.accent
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.fontSize
        selectByMouse: true
        Accessible.name: placeholderText
        background: Rectangle {
            color: Colors.lightBackground
            radius: Shared.DesktopStyle.radiusControl
            border.width: Shared.DesktopStyle.focusWidth
            border.color: field.activeFocus ? Colors.accent : Colors.selection
        }
    }

    component Tag: UiLabel {
        id: tag
        required property string hint
        font.family: Colors.iconFont
        font.pixelSize: Shared.DesktopStyle.px(13)
        color: Colors.accent
        Accessible.name: hint
        HoverHandler { id: hover }
        readonly property bool tipActive: visible && hover.hovered
        onTipActiveChanged: root.setHoverTip(tag, hint, tipActive)
        onHintChanged: if (tipActive) root.setHoverTip(tag, hint, true)
        Component.onDestruction: root.setHoverTip(tag, "", false)
    }

    component ShelfDrop: DropArea {
        onEntered: event => {
            if (root.dropMime(event)) event.accept(Qt.CopyAction)
            else event.accepted = false
        }
        onDropped: event => {
            if (root.dropItem(event)) event.accept(Qt.CopyAction)
            else event.accepted = false
        }
        onContainsDragChanged: root.syncHolding()
    }

    component ShelfProcess: QtObject {
        id: runner
        property var job: null
        property string input: ""

        function start(argv, request, payload) {
            job = request
            input = payload === undefined ? "" : payload
            process.command = argv
            process.stdinEnabled = payload !== undefined
            deadline.restart()
            process.running = true
        }

        function finish(request, result, code) {
            if (!request || request !== job) return
            job = null
            input = ""
            root.complete(request, result, code)
        }

        property Process process: Process {
            onStarted: {
                deadline.stop()
                if (stdinEnabled) {
                    write(runner.input)
                    runner.input = ""
                    stdinEnabled = false
                }
            }
            stdout: StdioCollector { id: output }
            onExited: code => {
                const request = runner.job
                const result = Shelf.parseObject(output.text)
                deadline.stop()
                Qt.callLater(() => runner.finish(request, result, code))
            }
        }

        property Timer deadline: Timer {
            interval: 4000
            onTriggered: {
                runner.process.running = false
                runner.finish(runner.job, null, 1)
            }
        }
    }

    ShelfProcess { id: action }

    Process {
        id: bgSync
        onExited: {
            if (root.activeWatch) shelfFile.reload()
        }
    }

    FileView {
        id: shelfDirectory
        path: root.directory
        preload: false
        printErrors: false
        watchChanges: root.activeWatch && !root.loadedText
        onFileChanged: shelfFile.reload()
    }

    FileView {
        path: root.directory.substring(0, root.directory.lastIndexOf("/"))
        preload: false
        printErrors: false
        watchChanges: root.activeWatch && !root.loadedText
        onFileChanged: {
            shelfDirectory.reload()
            shelfFile.reload()
        }
    }

    FileView {
        id: shelfFile
        path: root.directory + "/view.json"
        preload: root.activeWatch
        watchChanges: root.activeWatch
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            const data = text()
            if (data === root.loadedText) return
            const result = Shelf.parseObject(data)
            if (!result) return
            root.loadedText = data
            root.initialized = true
            root.useView(Shelf.snapshot(result))
        }
        onLoadFailed: {
            root.loadedText = ""
            root.useView(Shelf.snapshot(null))
            if (root.activeWatch && !root.initialized) {
                root.initialized = true
                root.lastSync = 0
                root.refreshInBackground()
            }
        }
    }

    BarToolTip {
        target: root
        shown: !root.customContent && root.hovered && !shelfPopup.opened
        text: "Shelf · Drop files, pictures or text"
    }

    BarToolTip {
        id: cardTip
        target: root.tipTarget || root
        shown: shelfPopup.opened && root.tipTarget !== null && root.tipText !== ""
        text: root.tipText
    }

    ShelfDrop { id: chipDrop; anchors.fill: parent }

    BarPopup {
        id: shelfPopup
        anchorItem: root.popupAnchor || (root.visible ? root : (root.fallbackAnchor || root))
        barWindow: root.barWindow
        above: !!root.barWindow && root.barWindow.edge === "bottom"
        cardWidth: root.panel === "compare" ? Shared.DesktopStyle.cardWide : Shared.DesktopStyle.cardDefault
        triggerHovered: root.visible && root.hovered
        hoverOpens: false
        idleClose: 15000
        triggerItem: root
        onOpenedChanged: {
            if (opened) {
                root.now = Date.now() / 1000
                shelfFile.reload()
                if (!root.receivingDrop)
                    root.refreshInBackground()
            } else {
                root.clearTips()
                root.session++
                root.page = "shelf"
                root.panel = ""
                root.target = null
                root.previewData = null
                root.confirmation = null
                root.selected = []
                root.group = ""
                root.cursorId = ""
                root.selecting = false
                root.matches = []
                root.history = []
                root.searched = false
                root.filterText = ""
                filterField.clear()
                searchField.clear()
                root.notice("", false)
                list.contentY = 0
            }
        }

        Item {
            Layout.fillWidth: true
            id: keyboard
            implicitHeight: content.implicitHeight
            Keys.onPressed: event => {
                if (!keyboard.activeFocus || root.page !== "shelf" || root.job || root.selecting) return
                if (event.key === Qt.Key_Escape && root.panel === "preview") {
                    event.accepted = true
                    root.closePanel(true)
                    return
                }
                if (event.modifiers !== Qt.NoModifier || ![Qt.Key_Space, Qt.Key_Down, Qt.Key_Up].includes(event.key)) return
                if (root.panel !== "" && root.panel !== "preview") return
                if (!root.shown.length && (root.panel !== "preview" || event.key !== Qt.Key_Space)) return
                event.accepted = true
                shelfPopup.touch()
                if (event.key === Qt.Key_Space) {
                    if (event.isAutoRepeat) return
                    if (root.panel === "preview") root.closePanel(true)
                    else root.openPreview(root.shown.find(i => i.id === root.cursorId) || root.shown[0])
                } else {
                    root.moveCursor(event.key === Qt.Key_Down ? 1 : -1)
                    if (root.panel === "preview") root.openPreview(root.shown.find(i => i.id === root.cursorId))
                }
            }

            ColumnLayout {
                id: content
                width: parent.width
                spacing: Shared.DesktopStyle.cardSpacing

                CardHeader {
                    Layout.fillWidth: true
                    glyph: "\u{F0C3F}"
                    title: "Shelf"
                    note: Shelf.nearCapacity(root.view.capacity) ? root.view.capacity.max_items + " max" : ""
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: root.page === "shelf" && root.panel === "" && !root.selecting
                    ShelfButton {
                        text: "+ Text"
                        hint: "Keep the current clipboard text"
                        enabled: !root.job
                        onClicked: root.run(["add-text", "--from-clipboard"], { success: "Text added." })
                    }
                    ShelfButton {
                        text: "History"
                        hint: "Search the shelf and recover earlier entries"
                        enabled: !root.job
                        onClicked: root.showHistory()
                    }
                    ShelfButton {
                        text: "Select"
                        hint: "Enter selection mode, then click the items to group"
                        enabled: !root.job && !!root.view.items.length
                        onClicked: root.beginSelection()
                    }
                    Item { Layout.fillWidth: true }
                    ShelfButton {
                        text: "Clear"
                        hint: "Clear unpinned shelf items"
                        subtle: true
                        enabled: !root.job && root.view.items.some(item => !item.pinned)
                        onClicked: root.ask("Clear all unpinned items?", "Clear",
                            () => root.run(["remove", "*"], { success: "Unpinned items cleared." }))
                    }
                }

                GroupStrip {
                    visible: root.page === "shelf" && !root.panel && !root.selecting && (root.groups.length > 1 || !!root.group)
                }

                ShelfField {
                    id: filterField
                    visible: root.page === "shelf" && root.panel === "" && !root.selecting
                        && (root.view.items.length >= 4 || root.filterText.length > 0)
                    placeholderText: "Filter shelf items…"
                    maximumLength: 160
                    TapHandler {
                        onTapped: root.focusPanel(filterField)
                    }
                    onTextChanged: {
                        shelfPopup.touch()
                        root.filterText = text
                    }
                    onActiveFocusChanged: {
                        shelfPopup.touch()
                        if (!shelfPopup.opened) return
                        if (activeFocus) shelfPopup.reveal(true)
                        else if (!text && root.panel === "" && root.page === "shelf" && !root.selecting)
                            shelfPopup.reveal(false)
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: root.selecting && root.panel === ""
                    UiLabel { text: root.selected.length + " selected"; color: Colors.dim; Layout.fillWidth: true }
                    ShelfButton {
                        text: "Zip"
                        hint: "Bundle the selected items into a .zip archive on the shelf"
                        enabled: !root.job && root.selected.length >= 1
                        onClicked: root.run(["zip"].concat(root.selected), {
                            success: "Archive added to shelf.", timeout: "60s", done: () => root.endSelection()
                        })
                    }
                    ShelfButton {
                        text: "Stack…"
                        hint: "Group the selected items into a stack"
                        enabled: !root.job && root.selected.length >= 2
                        onClicked: {
                            root.panel = "stack"
                            stackName.clear()
                            root.focusPanel(stackName)
                        }
                    }
                    ShelfButton { text: "Done"; hint: "Exit selection mode"; onClicked: root.endSelection() }
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.space1
                    visible: !root.panel && root.selecting || root.panel === "menu"
                    enabled: !root.job && !!root.batch.length
                    ShelfButton {
                        text: "Compare"
                        hint: "Select two local, non-private pictures"
                        visible: root.selecting || Shelf.canCompare(root.batch)
                        enabled: Shelf.canCompare(root.batch)
                        onClicked: { root.panel = "compare"; root.focusPanel(comparison) }
                    }
                    ShelfButton {
                        text: "PDF"
                        hint: "Create or merge PDF pages in selection order, stack members from top to bottom"
                        visible: root.selecting || Shelf.canPrint(root.batch)
                        enabled: Shelf.canPrint(root.batch)
                        onClicked: root.derive("pdf")
                    }
                    ShelfButton {
                        text: "OCR"
                        hint: "Read English and Russian into one new text tile without copying to clipboard"
                        visible: root.selecting || root.images
                        enabled: root.images
                        onClicked: root.derive("read-text")
                    }
                    ShelfButton {
                        text: "Collect…"
                        hint: "Pin files in a named collection, unpin to leave"
                        visible: root.selecting
                        onClicked: { root.panel = "collection"; stackName.clear(); root.focusPanel(stackName) }
                    }
                }
                UiLabel {
                    visible: root.panel === "collection"
                    Layout.fillWidth: true
                    text: "Pin across sessions. External files stay at their original paths. Unpin to leave the collection."
                    color: Colors.muted
                }
                GroupStrip {
                    visible: root.panel === "collection"
                    collecting: true
                }
                ShelfCompare {
                    id: comparison
                    Layout.fillWidth: true
                    visible: root.panel === "compare"
                    pictures: root.batch
                    onClosed: root.closePanel()
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.panel === "stack" || root.panel === "collection"
                    ShelfField {
                        id: stackName
                        placeholderText: root.panel === "collection" ? "New or existing collection" : "Stack name (optional)"
                        maximumLength: root.panel === "collection" ? 48 : 160
                        enabled: !root.job
                        onAccepted: root.panel === "collection" ? root.collect(text) : root.makeStack(text)
                    }
                    ShelfButton {
                        text: root.panel === "collection" ? "Pin" : "Create"
                        hint: root.panel === "collection" ? "Pin selected items to the collection" : "Create the stack"
                        enabled: !root.job && (root.panel === "collection" ? !!stackName.text.trim() : root.selected.length >= 2)
                        onClicked: root.panel === "collection" ? root.collect(stackName.text) : root.makeStack(stackName.text)
                    }
                    ShelfButton { text: "Back"; hint: "Return to selected items"; onClicked: root.closePanel() }
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: root.page === "history" && root.panel === ""
                    ShelfButton {
                        text: "Back"
                        hint: "Return to the shelf"
                        onClicked: {
                            root.page = "shelf"
                            root.closePanel()
                        }
                    }
                    ShelfField {
                        id: searchField
                        placeholderText: "Search shelf and history"
                        maximumLength: 1024
                        enabled: !root.job
                        onAccepted: root.searchHistory(text)
                    }
                    ShelfButton {
                        text: "Search"
                        hint: "Search names, devices and available text"
                        enabled: !root.job
                        onClicked: root.searchHistory(searchField.text)
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    visible: root.panel === "confirm" && !!root.confirmation
                    UiLabel {
                        Layout.fillWidth: true
                        text: root.confirmation ? root.confirmation.message : ""
                    }
                    RowLayout {
                        ShelfButton {
                            id: cancelButton
                            text: "Cancel"
                            hint: "Cancel this action"
                            onClicked: root.closePanel()
                        }
                        ShelfButton {
                            text: root.confirmation ? root.confirmation.label : ""
                            hint: text
                            enabled: !root.job
                            onClicked: {
                                const accept = root.confirmation.accept
                                root.panel = "progress"
                                root.confirmation = null
                                accept()
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: (root.panel === "menu") && !!root.target
                    ShelfButton {
                        id: menuBack
                        text: "Back"
                        hint: "Close item actions"
                        enabled: !root.job
                        onClicked: root.closePanel()
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        text: root.target?.name || ""
                        wrapMode: Text.NoWrap
                        elide: Text.ElideMiddle
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    visible: root.panel === "preview" && !!root.target
                    spacing: Shared.DesktopStyle.spaceUnit

                    RowLayout {
                        Layout.fillWidth: true
                        ShelfButton {
                            id: previewBack
                            text: "Back"
                            hint: "Close preview"
                            onClicked: root.closePanel()
                        }
                        UiLabel {
                            Layout.fillWidth: true
                            text: root.target ? root.target.name : ""
                            wrapMode: Text.NoWrap
                            elide: Text.ElideMiddle
                        }
                        UiLabel {
                            text: root.target ? Shelf.formatBytes(root.target.size) : ""
                            color: Colors.dim
                            font.pixelSize: Shared.DesktopStyle.px(11)
                            font.features: ({ "tnum": 1 })
                        }
                        ShelfButton {
                            glyph: "\u{F018F}"
                            hint: "Copy"
                            subtle: true
                            enabled: !root.job && !!root.target
                            onClicked: root.run(["copy", root.target.id], { success: "Copied." })
                        }
                        ShelfButton {
                            glyph: "\u{F03CC}"
                            hint: "Open in default app"
                            subtle: true
                            visible: !!root.target && !Shelf.isStack(root.target)
                            onClicked: {
                                if (root.target && root.target.uri) Qt.openUrlExternally(root.target.uri)
                                shelfPopup.dismiss()
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: Shared.DesktopStyle.px(240)
                        visible: !!root.target && root.target.kind === "image"
                            && !root.target.sensitive && !root.target.remote && root.target.thumb !== ""
                        radius: Shared.DesktopStyle.radiusControl
                        color: Colors.darkBackground
                        clip: true
                        Image {
                            anchors.fill: parent
                            anchors.margins: Shared.DesktopStyle.px(4)
                            source: root.panel === "preview" && root.target && root.target.kind === "image"
                                && !root.target.sensitive && !root.target.remote && root.target.thumb !== ""
                                ? (root.target.uri || Shelf.thumbnailUrl(root.target)) : ""
                            sourceSize: Qt.size(Shared.DesktopStyle.px(720), Shared.DesktopStyle.px(480))
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                            cache: false
                        }
                    }

                    UiLabel {
                        Layout.fillWidth: true
                        visible: !!root.target && root.target.kind === "image"
                            && (!!root.target.remote || root.target.thumb === "")
                        text: root.target && root.target.remote
                            ? "Remote image. Use Open to view in the default application."
                            : "Large image preview skipped. Use Open to view in the default application."
                        color: Colors.dim
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.min(Shared.DesktopStyle.px(240), Math.max(Shared.DesktopStyle.px(72), previewTextEdit.contentHeight + Shared.DesktopStyle.px(16)))
                        visible: !!root.previewData && root.previewData.text !== null && root.previewData.text !== undefined
                        radius: Shared.DesktopStyle.radiusControl
                        color: Colors.darkBackground
                        clip: true
                        Flickable {
                            anchors.fill: parent
                            anchors.margins: Shared.DesktopStyle.px(8)
                            contentWidth: width
                            contentHeight: previewTextEdit.contentHeight
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            TextEdit {
                                id: previewTextEdit
                                textFormat: TextEdit.PlainText
                                width: parent.width
                                readOnly: true
                                selectByMouse: true
                                wrapMode: TextEdit.Wrap
                                color: Colors.foreground
                                selectionColor: Colors.accent
                                font.family: Colors.iconFont
                                font.pixelSize: Shared.DesktopStyle.px(12)
                                text: root.previewData && root.previewData.text ? root.previewData.text : ""
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: !!root.previewData && root.previewData.kind === "stack"
                        spacing: Shared.DesktopStyle.px(4)
                        Repeater {
                            model: root.previewData && Array.isArray(root.previewData.members) ? root.previewData.members : []
                            RowLayout {
                                id: stackMember
                                required property var modelData
                                Layout.fillWidth: true
                                UiLabel {
                                    Layout.fillWidth: true
                                    text: stackMember.modelData.name
                                    wrapMode: Text.NoWrap
                                    elide: Text.ElideMiddle
                                }
                                UiLabel {
                                    text: Shelf.formatBytes(stackMember.modelData.size)
                                    color: Colors.dim
                                    font.pixelSize: Shared.DesktopStyle.px(11)
                                    font.features: ({ "tnum": 1 })
                                }
                            }
                        }
                    }

                    UiLabel {
                        Layout.fillWidth: true
                        visible: !!root.previewData && root.previewData.blocked === "sensitive"
                        text: "Preview hidden because this item looks sensitive. Copy or open explicitly."
                        color: Colors.dim
                    }

                    UiLabel {
                        Layout.fillWidth: true
                        visible: !!root.previewData && root.previewData.truncated
                        text: "Showing first 32 KB."
                        color: Colors.dim
                        font.pixelSize: Shared.DesktopStyle.px(11)
                    }

                    UiLabel {
                        Layout.fillWidth: true
                        visible: !!root.previewData && root.previewData.kind === "file"
                            && !root.previewData.blocked && root.previewData.text === null
                        text: (root.previewData && root.previewData.mime ? root.previewData.mime + " · " : "")
                            + "Binary file. Use Open to view in the default application."
                        color: Colors.dim
                    }
                }

                Flow {
                    Layout.fillWidth: true
                    visible: root.panel === "menu" && !!root.target
                    spacing: Shared.DesktopStyle.spaceUnit
                    enabled: !root.job
                    ShelfButton {
                        text: "Preview"
                        hint: "Quick inline preview inside the shelf"
                        onClicked: root.openPreview(root.target)
                    }
                    ShelfButton {
                        text: "Copy path"
                        hint: "Copy the file path to the clipboard"
                        onClicked: root.itemAction("copy-path", "Path copied.")
                    }
                    ShelfButton {
                        text: "Optimize (1920px)"
                        hint: "Resize large picture to max 1920px and strip metadata"
                        visible: root.target && root.target.kind === "image"
                        onClicked: {
                            const id = root.target.id
                            root.run(["optimize", id, "--max", "1920"], {
                                timeout: "65s",
                                done: result => {
                                    root.closePanel()
                                    root.notice("Optimized (" + Shelf.formatBytes(result.before)
                                        + " -> " + Shelf.formatBytes(result.after) + ").", false)
                                }
                            })
                        }
                    }
                    ShelfButton {
                        text: root.target && Shelf.isStack(root.target) ? "Zip stack" : "Zip"
                        hint: "Create a compressed .zip archive on the shelf"
                        onClicked: root.itemAction("zip", "Archive added to shelf.", "60s")
                    }
                    ShelfButton {
                        text: "Text from image"
                        hint: "Copy recognized text and add it to the shelf"
                        visible: root.target && root.target.kind === "image"
                        onClicked: {
                            const id = root.target.id
                            root.run(["ocr", id, "--tile"], {
                                success: "Text copied and added.", timeout: "105s", done: () => root.closePanel()
                            })
                        }
                    }
                    ShelfButton {
                        text: "Edit…"
                        hint: "Open in Omasnap and add the saved edit"
                        visible: root.target && root.target.kind === "image"
                        onClicked: {
                            Quickshell.execDetached(["oninix-app", root.helper, "edit", root.target.id])
                            shelfPopup.dismiss()
                        }
                    }
                    ShelfButton { text: "Save"; hint: "Save to Screenshots or Documents"; onClicked: root.itemAction("save", "Saved.") }
                    ShelfButton {
                        text: "Unstack"
                        hint: "Return members to individual shelf tiles"
                        visible: root.target && Shelf.isStack(root.target)
                        onClicked: root.itemAction("unstack", "Stack split.")
                    }
                    ShelfButton {
                        text: "Remove"
                        hint: "Remove from shelf"
                        danger: true
                        onClicked: root.itemAction("remove", "Removed from shelf.")
                    }
                }

                Flickable {
                    id: list
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(listRows.implicitHeight,
                        Math.min(Shared.DesktopStyle.px(384), (shelfPopup.screen ? shelfPopup.screen.height : Shared.DesktopStyle.px(720)) * 0.55))
                    visible: shelfPopup.opened && (root.panel === "")
                    clip: true
                    contentWidth: width
                    contentHeight: listRows.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    onContentYChanged: shelfPopup.touch()
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    ColumnLayout {
                        id: listRows
                        width: list.width - Shared.DesktopStyle.spaceUnit
                        spacing: Shared.DesktopStyle.spaceUnit

                        Repeater {
                            id: tileList
                            model: !shelfPopup.opened || root.panel === "choose" ? [] : root.page === "shelf"
                                ? root.shown
                                : root.searched ? root.view.items.filter(item => root.matches.includes(item.id)) : []
                            ShelfTile { }
                        }

                        Repeater {
                            model: list.visible && root.panel === "" && root.page === "history" ? root.history : []
                            RowLayout {
                                id: past
                                required property var modelData
                                Layout.fillWidth: true
                                UiLabel {
                                    Layout.fillWidth: true
                                    text: [past.modelData.collection, past.modelData.name, past.modelData.parent ? "derived" : ""].filter(Boolean).join(" · ")
                                    elide: Text.ElideMiddle
                                    wrapMode: Text.NoWrap
                                }
                                Tag { visible: !!past.modelData.sensitive; hint: "Looks sensitive"; text: "\u{F0306}" }
                                UiLabel {
                                    text: past.modelData.live ? "On shelf"
                                        : past.modelData.path || (past.modelData.saved_to || []).length ? "" : "File unavailable"
                                    color: Colors.dim
                                    font.pixelSize: Shared.DesktopStyle.px(11)
                                }
                                ShelfButton {
                                    text: "Re-add"
                                    hint: "Restore this file to the shelf"
                                    visible: !past.modelData.live
                                    enabled: !root.job
                                    onClicked: root.restoreItem(past.modelData.id)
                                }
                            }
                        }

                        UiLabel {
                            Layout.fillWidth: true
                            visible: root.panel === "" && root.page === "shelf" && !root.shown.length
                            text: root.filterText ? "No matches." : root.group === "phone" ? "Share a photo from Camera or Gallery using KDE Connect."
                                : root.group ? "No items here. Use All to view the full Shelf." : "Drop files, pictures or text here."
                            color: Colors.dim
                            Layout.topMargin: Shared.DesktopStyle.px(8)
                            Layout.bottomMargin: Shared.DesktopStyle.px(8)
                        }
                        UiLabel {
                            Layout.fillWidth: true
                            visible: root.panel === "" && root.page === "history" && !root.job
                                && !root.history.length && (!root.searched || !root.matches.length)
                            text: root.searched ? "No matches." : "No shelf history yet."
                            color: Colors.dim
                        }
                    }
                }

                UiLabel {
                    Layout.fillWidth: true
                    visible: !!root.feedback || !!root.job && !root.job.options.silent
                    text: root.feedback || "Working…"
                    color: root.failed ? Colors.red : Colors.dim
                }

                UiLabel {
                    Layout.fillWidth: true
                    visible: root.page === "shelf" && root.panel === "" && !root.selecting && !!root.view.items.length
                    text: shelfPopup.pinned ? "↑ ↓ · Space to preview · Double-click to open" : "Drag to share · Click, then Space to preview"
                    color: Colors.dim
                    font.pixelSize: Shared.DesktopStyle.px(11)
                }
            }

            ShelfDrop { id: cardDrop; anchors.fill: parent }
            Rectangle {
                anchors.fill: parent
                visible: cardDrop.containsDrag
                radius: Shared.DesktopStyle.radiusControl
                color: "transparent"
                border.width: Shared.DesktopStyle.focusWidth
                border.color: Colors.accent
            }
        }
    }

    component ShelfTile: Rectangle {
        id: tile
        required property var modelData
        readonly property bool stack: Shelf.isStack(modelData)
        readonly property bool picture: modelData.kind === "image"
        readonly property string thumbSource: picture && !modelData.sensitive ? Shelf.thumbnailUrl(modelData) : ""
        readonly property bool marked: root.selected.includes(modelData.id)
        readonly property bool shelfDragSource: true
        property var dragItem: modelData
        readonly property string expiry: Shelf.expiring(modelData, root.now)

        Layout.fillWidth: true
        implicitHeight: row.implicitHeight + Shared.DesktopStyle.px(12)
        radius: Shared.DesktopStyle.radiusControl
        color: tileHover.hovered || marked ? Colors.selection : Colors.lightBackground
        border.width: marked || (keyboard.activeFocus && root.cursorId === modelData.id) ? Shared.DesktopStyle.focusWidth : 0
        border.color: Colors.accent

        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction
        Drag.mimeData: Shelf.dragFormats(dragItem)
        Drag.imageSource: picture && root.dragId === modelData.id
            ? Shelf.dragThumbnailUrl(dragItem, root.directory + "/thumbs") : ""
        Drag.imageSourceSize: Qt.size(Shared.DesktopStyle.px(160), Shared.DesktopStyle.px(100))
        Drag.onDragFinished: {
            tile.Drag.active = false
            root.finishDrag()
            if (shelfPopup.opened) {
                root.lastSync = 0
                root.refreshInBackground()
            }
        }

        HoverHandler { id: tileHover }
        MouseArea {
            id: dragArea
            anchors.fill: parent
            preventStealing: true
            drag.target: root.selecting || shelfPopup.pinned || controlPressed ? null : dragProxy
            onClicked: mouse => {
                if (root.selecting || mouse.modifiers & Qt.ControlModifier)
                    root.toggleItem(tile.modelData.id)
                else {
                    root.cursorId = tile.modelData.id
                    root.focusPanel(keyboard)
                }
            }
            onDoubleClicked: mouse => {
                if (!root.selecting && !(mouse.modifiers & Qt.ControlModifier)) {
                    if (tile.stack) root.showMenu(tile.modelData)
                    else Qt.openUrlExternally(tile.modelData.uri)
                }
            }
            drag.onActiveChanged: {
                if (!drag.active || root.dragId || controlPressed) return
                root.dragId = tile.modelData.id
                root.syncHolding()
                tile.dragItem = tile.modelData
                Quickshell.execDetached([root.helper, "handed", tile.modelData.id, "--quiet"])
                Qt.callLater(() => {
                    if (root.dragId !== tile.modelData.id) return
                    if (dragArea.pressed) tile.Drag.active = true
                    else root.finishDrag()
                })
            }
            property bool controlPressed: false
            onPressed: mouse => { controlPressed = !!(mouse.modifiers & Qt.ControlModifier) }
        }
        Item { id: dragProxy }

        RowLayout {
            id: row
            anchors {
                left: parent.left
                right: parent.right
                verticalCenter: parent.verticalCenter
                margins: Shared.DesktopStyle.px(8)
            }
            spacing: Shared.DesktopStyle.spaceUnit * 2

            Item {
                implicitWidth: Shared.DesktopStyle.px(52)
                implicitHeight: Shared.DesktopStyle.px(36)
                Image {
                    id: thumbImage
                    anchors.fill: parent
                    visible: tile.thumbSource !== "" && status !== Image.Error
                    source: tile.thumbSource
                    sourceSize: Qt.size(Shared.DesktopStyle.px(104), Shared.DesktopStyle.px(72))
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    cache: true
                }
                UiLabel {
                    anchors.centerIn: parent
                    visible: !thumbImage.visible || tile.marked
                    text: tile.marked ? String(root.selected.indexOf(tile.modelData.id) + 1) : tile.stack ? "\u{F0256}"
                        : tile.picture ? "\u{F021F}" : tile.modelData.kind === "text" ? "\u{F09A8}" : "\u{F0214}"
                    font.family: tile.marked ? Colors.textFont : Colors.iconFont
                    font.pixelSize: Shared.DesktopStyle.iconLarge
                    color: Colors.accent
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.spaceUnit
                    UiLabel {
                        Layout.fillWidth: true
                        text: tile.modelData.name
                        wrapMode: Text.NoWrap
                        elide: Text.ElideMiddle
                    }
                    Rectangle {
                        visible: tile.stack
                        implicitWidth: countLabel.implicitWidth + Shared.DesktopStyle.px(10)
                        implicitHeight: countLabel.implicitHeight + Shared.DesktopStyle.px(4)
                        radius: height / 2
                        color: Colors.background
                        UiLabel {
                            id: countLabel
                            anchors.centerIn: parent
                            text: tile.stack ? String(tile.modelData.count) : ""
                            color: Colors.accent
                            font.pixelSize: Shared.DesktopStyle.px(12)
                            Accessible.name: text + " items in stack"
                        }
                    }
                    Tag { visible: !!tile.modelData.pinned; hint: "Pinned across sessions"; text: "\u{F0403}" }
                    Tag { visible: !!tile.modelData.sensitive; hint: "Looks sensitive"; text: "\u{F0306}" }
                }
                UiLabel {
                    Layout.fillWidth: true
                    visible: !!text
                    text: [tile.modelData.collection, tile.modelData.preview, tile.modelData.device, tile.expiry].filter(Boolean).join(" · ")
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                    color: Colors.dim
                    font.pixelSize: Shared.DesktopStyle.px(11)
                }
            }

            RowLayout {
                visible: !root.selecting && (tileHover.hovered || shelfPopup.pinned)
                spacing: 0
                enabled: !root.job
                ShelfButton {
                    glyph: "\u{F0208}"
                    hint: "Quick preview"
                    subtle: true
                    onClicked: root.openPreview(tile.modelData)
                }
                ShelfButton {
                    glyph: "\u{F018F}"
                    hint: "Copy"
                    subtle: true
                    onClicked: root.run(["copy", tile.modelData.id], { success: "Copied." })
                }
                ShelfButton {
                    glyph: "\u{F0339}"
                    hint: "Copy path"
                    subtle: true
                    onClicked: root.run(["copy-path", tile.modelData.id], { success: "Path copied." })
                }
                ShelfButton {
                    glyph: tile.modelData.pinned ? "\u{F0403}" : "\u{F0930}"
                    hint: tile.modelData.pinned ? "Unpin" : "Pin across sessions"
                    selected: !!tile.modelData.pinned
                    subtle: true
                    onClicked: root.run([tile.modelData.pinned ? "unpin" : "pin", tile.modelData.id], {
                        success: tile.modelData.pinned ? "Unpinned." : "Pinned.",
                        hold: !tile.modelData.pinned && !!tile.modelData.sensitive
                    })
                }
                ShelfButton {
                    glyph: "\u{F01D8}"
                    hint: "More actions"
                    subtle: true
                    onClicked: root.showMenu(tile.modelData)
                }
            }
        }
    }
}
