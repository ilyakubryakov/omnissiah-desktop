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
    property bool selecting: false
    property var history: []
    property var matches: []
    property bool searched: false
    property string feedback: ""
    property bool failed: false
    property real now: 0

    visible: !!barWindow && !Shared.StationMode.gaming
    readonly property int itemCount: view.items.length
    readonly property bool dragActive: chipDrop.containsDrag
    readonly property bool popupOpen: shelfPopup.opened
    glyph: "\u{F0C3F}"
    badge: view.items.length || chipDrop.containsDrag ? Colors.accent : "transparent"
    Accessible.name: "Shelf, " + view.items.length + " items"
    onVisibleChanged: {
        if (visible) shelfFile.reload()
        else shelfPopup.dismiss()
    }
    onClicked: {
        if (shelfPopup.opened) shelfPopup.dismiss()
        else shelfPopup.reveal(false)
    }

    function notice(message, error) {
        feedback = message
        failed = error
    }

    function run(args, options = {}, payload = undefined) {
        const runner = action
        if (runner.job || !visible) return false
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
        confirmation = null
        if (!keepOpen && page === "shelf" && !selecting) shelfPopup.reveal(false)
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
                const ids = Shelf.tiles(data).map(item => item.id)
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
        if (job || dragId || !visible || !(event.supportedActions & Qt.CopyAction)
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
        BarToolTip { target: button; shown: button.visible && (hover.hovered || button.activeFocus); text: button.hint }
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
        BarToolTip { target: tag; shown: tag.visible && hover.hovered; text: tag.hint }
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

    FileView {
        id: shelfDirectory
        path: root.directory
        preload: false
        printErrors: false
        watchChanges: root.visible && !root.loadedText
        onFileChanged: shelfFile.reload()
    }

    FileView {
        path: root.directory.substring(0, root.directory.lastIndexOf("/"))
        preload: false
        printErrors: false
        watchChanges: root.visible && !root.loadedText
        onFileChanged: {
            shelfDirectory.reload()
            shelfFile.reload()
        }
    }

    FileView {
        id: shelfFile
        path: root.directory + "/view.json"
        preload: root.visible
        watchChanges: root.visible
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
            if (root.visible && !root.initialized && !root.job)
                root.initialized = root.run(["list"], { silent: true })
        }
    }

    BarToolTip {
        target: root
        shown: !root.customContent && root.hovered && !shelfPopup.opened
        text: "Shelf · Drop files, pictures or text"
    }

    ShelfDrop { id: chipDrop; anchors.fill: parent }

    BarPopup {
        id: shelfPopup
        anchorItem: root.popupAnchor || root
        barWindow: root.barWindow
        above: !!root.barWindow && root.barWindow.edge === "bottom"
        cardWidth: Shared.DesktopStyle.cardDefault
        triggerHovered: root.visible && root.hovered
        hoverOpens: false
        idleClose: 15000
        triggerItem: root
        onOpenedChanged: {
            if (opened) {
                root.now = Date.now() / 1000
                shelfFile.reload()
                if (!root.job && !root.receivingDrop)
                    root.run(["list"], { silent: true })
            } else {
                root.session++
                root.page = "shelf"
                root.panel = ""
                root.target = null
                root.confirmation = null
                root.selected = []
                root.selecting = false
                root.matches = []
                root.history = []
                root.searched = false
                searchField.clear()
                root.notice("", false)
                list.contentY = 0
            }
        }

        Item {
            Layout.fillWidth: true
            implicitHeight: content.implicitHeight

            ColumnLayout {
                id: content
                width: parent.width
                spacing: Shared.DesktopStyle.cardSpacing

                CardHeader {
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

                RowLayout {
                    Layout.fillWidth: true
                    visible: root.selecting && root.panel === ""
                    UiLabel { text: root.selected.length + " selected"; color: Colors.dim; Layout.fillWidth: true }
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

                RowLayout {
                    Layout.fillWidth: true
                    visible: root.panel === "stack"
                    ShelfField {
                        id: stackName
                        placeholderText: "Stack name (optional)"
                        maximumLength: 160
                        enabled: !root.job
                        onAccepted: root.makeStack(text)
                    }
                    ShelfButton {
                        text: "Create"
                        hint: "Create the stack"
                        enabled: !root.job && root.selected.length >= 2
                        onClicked: root.makeStack(stackName.text)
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

                Flow {
                    Layout.fillWidth: true
                    visible: root.panel === "menu" && !!root.target
                    spacing: Shared.DesktopStyle.spaceUnit
                    enabled: !root.job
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
                        hint: "Open in Swappy and add the saved edit"
                        visible: root.target && root.target.kind === "image"
                        onClicked: {
                            Quickshell.execDetached([root.helper, "edit", root.target.id])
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
                            model: !list.visible || root.panel !== "" ? [] : root.page === "shelf"
                                ? Shelf.tiles(root.view)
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
                                    text: past.modelData.name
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
                            visible: root.panel === "" && root.page === "shelf" && !root.view.items.length
                            text: "Drop files, pictures or text here."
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
                    text: "Drag to share · Double-click to open"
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
        readonly property bool marked: root.selected.includes(modelData.id)
        readonly property bool shelfDragSource: true
        property var dragItem: modelData
        readonly property string expiry: Shelf.expiring(modelData, root.now)

        Layout.fillWidth: true
        implicitHeight: row.implicitHeight + Shared.DesktopStyle.px(12)
        radius: Shared.DesktopStyle.radiusControl
        color: tileHover.hovered || marked ? Colors.selection : Colors.lightBackground
        border.width: marked ? Shared.DesktopStyle.focusWidth : 0
        border.color: Colors.accent

        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction
        Drag.mimeData: Shelf.dragFormats(dragItem)
        Drag.imageSource: picture ? Shelf.thumbnailUrl(dragItem) : ""
        Drag.imageSourceSize: Qt.size(Shared.DesktopStyle.px(160), Shared.DesktopStyle.px(100))
        Drag.onDragFinished: {
            tile.Drag.active = false
            root.finishDrag()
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
            }
            onDoubleClicked: mouse => {
                if (!root.selecting && !(mouse.modifiers & Qt.ControlModifier)) {
                    if (tile.stack) root.showMenu(tile.modelData)
                    else Qt.openUrlExternally(tile.modelData.uri)
                }
            }
            drag.onActiveChanged: {
                if (!drag.active || root.job || root.dragId || controlPressed) return
                root.dragId = tile.modelData.id
                root.syncHolding()
                if (!root.handOff(tile.modelData, fresh => {
                    if (!dragArea.pressed) {
                        root.finishDrag()
                        return
                    }
                    tile.dragItem = fresh
                    tile.Drag.active = true
                }, () => root.finishDrag(), true)) root.finishDrag()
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
                    anchors.fill: parent
                    visible: tile.picture
                    source: tile.picture ? Shelf.thumbnailUrl(tile.modelData) : ""
                    sourceSize: Qt.size(Shared.DesktopStyle.px(104), Shared.DesktopStyle.px(72))
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    cache: true
                }
                UiLabel {
                    anchors.centerIn: parent
                    visible: !tile.picture || tile.marked
                    text: tile.marked ? "\u{F012C}" : tile.stack ? "\u{F0256}"
                        : tile.modelData.kind === "text" ? "\u{F09A8}" : "\u{F0214}"
                    font.family: Colors.iconFont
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
                    text: [tile.modelData.preview, tile.modelData.device, tile.expiry].filter(Boolean).join(" · ")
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
                    glyph: "\u{F018F}"
                    hint: "Copy"
                    subtle: true
                    onClicked: root.run(["copy", tile.modelData.id], { success: "Copied." })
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
