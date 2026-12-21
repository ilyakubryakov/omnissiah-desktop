import QtQuick
import "../shared" as Shared
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import "LaunchpadLogic.js" as Logic

PanelWindow {
    id: root

    property bool opened: false
    readonly property bool gaming: Shared.StationMode.gaming
    onGamingChanged: if (gaming) close()
    property var target: null
    property string query: ""
    property string openFolder: ""
    property int selected: 0
    property int folderSelected: 0
    property bool keyboardSelection: false
    property int heldModifiers: 0
    property var versions: ({})
    property bool versionsDirty: true
    function requestVersions() {
        if (!opened || !versionsDirty || versionRead.running) return
        versionsDirty = false
        versionRead.running = true
    }
    Process {
        id: versionRead
        command: [DesktopData.helper, "shell", "app-versions"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.versions = JSON.parse(text).versions || ({}) }
                catch (_) { root.versions = ({}) }
            }
        }
        onExited: (code, status) => {
            if (code !== 0) root.versionsDirty = true
            else if (root.versionsDirty) Qt.callLater(root.requestVersions)
        }
    }
    onAppsChanged: { versionsDirty = true; Qt.callLater(requestVersions) }
    onOpenFolderChanged: {
        folderSelected = 0
        folderGrid.savedOffset = 0
        if (openFolder !== "") search.forceActiveFocus()
    }
    property var st: ({ root: [], folders: {} })
    property bool loaded: false
    property bool seeding: false
    property string drag: ""
    property point dragPos: Qt.point(0, 0)
    property var hover: null
    property bool dragOut: false

    property var liveSize: null
    property int gripHovers: 0
    readonly property bool gripHovered: gripHovers > 0
    readonly property int cardPadding: Shared.DesktopStyle.px(28)
    readonly property int minCardWidth: Shared.DesktopStyle.px(520)
    readonly property int minCardHeight: Shared.DesktopStyle.px(420)
    readonly property var cardSize: Logic.cardSize(width, height, liveSize || ShellPrefs.launchpadSize, minCardWidth, minCardHeight)
    readonly property int gridWidth: Math.max(1, cardSize.width - 2 * cardPadding)
    readonly property int minCell: Shared.DesktopStyle.px(180)
    readonly property int columns: Logic.columns(gridWidth, minCell, 12)
    readonly property int cellW: Logic.cellWidth(gridWidth, columns)
    readonly property int cellH: Shared.DesktopStyle.px(152)
    readonly property int edgeGrip: Shared.DesktopStyle.px(10)
    readonly property int cornerGrip: Shared.DesktopStyle.px(22)
    function commitSize() {
        const size = liveSize
        liveSize = null
        const saved = Logic.clampSize(ShellPrefs.launchpadSize)
        if (size && (size.width !== saved.width || size.height !== saved.height)) ShellPrefs.send("launchpad-size", size)
    }
    readonly property bool canDrag: query === ""

    readonly property var rules: [
        { name: "Gaming", cats: ["Game"] },
        { name: "Coding", cats: ["Development", "IDE", "TextEditor", "TerminalEmulator"] },
        { name: "Music", cats: ["Audio", "Music", "Midi", "AudioVideo", "Video", "Player"] },
        { name: "Office", cats: ["Office", "WordProcessor", "Spreadsheet", "Presentation"] },
        { name: "Design", cats: ["Graphics", "3DGraphics", "Engineering"] },
        { name: "Internet", cats: ["Network", "WebBrowser", "Chat", "InstantMessaging", "Email", "RemoteAccess"] },
        { name: "System", cats: ["System", "Settings", "Monitor", "Security", "Utility", "FileManager", "HardwareSettings"] }
    ]

    readonly property var apps: AppIcons.apps
    readonly property var rootItems: st.root.filter(k => k.startsWith("folder:")
        ? !!st.folders[k.slice(7)] : !!apps[k.slice(4)])
    readonly property var results: Logic.search(AppIcons.searchIndex, query)

    function folderApps(fid) {
        const f = st.folders[fid]
        return f ? f.apps.filter(a => !!apps[a]) : []
    }
    function clone() { return JSON.parse(JSON.stringify(st)) }
    function newId() { return "f" + Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36) }
    function category(e) {
        const cats = e.categories || []
        const r = rules.find(r => r.cats.some(c => cats.includes(c)))
        return r ? r.name : ""
    }
    function insertNear(list, item, target, after) {
        const out = list.filter(x => x !== item)
        const i = target ? out.indexOf(target) : -1
        if (i < 0) out.push(item)
        else out.splice(i + (after ? 1 : 0), 0, item)
        return out
    }

    function save() { store.setText(JSON.stringify(st, null, 1)) }
    function reconcile() {
        if (!loaded) return
        const s = clone()
        const placed = new Set(s.root.filter(k => k.startsWith("app:")).map(k => k.slice(4)))
        for (const f of Object.values(s.folders)) for (const a of f.apps) placed.add(a)
        if (seeding) {
            for (const r of rules) {
                const fid = newId() + r.name.toLowerCase()
                s.folders[fid] = { name: r.name, apps: [] }
                s.root.push("folder:" + fid)
            }
        }
        let changed = seeding
        const fresh = Object.keys(apps).filter(id => !placed.has(id))
            .sort((a, b) => apps[a].name.localeCompare(apps[b].name))
        for (const id of fresh) {
            const name = category(apps[id])
            const fid = name ? Object.keys(s.folders).find(k => s.folders[k].name === name) : undefined
            if (fid) s.folders[fid].apps.push(id)
            else s.root.push("app:" + id)
            changed = true
        }
        if (seeding) {
            for (const fid of Object.keys(s.folders)) {
                if (s.folders[fid].apps.length) continue
                delete s.folders[fid]
                s.root = s.root.filter(k => k !== "folder:" + fid)
            }
            seeding = false
        }
        if (changed) { st = s; save() }
    }
    FileView {
        id: store
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix-launchpad.json"
        printErrors: false
        onLoaded: {
            try {
                const d = JSON.parse(text())
                const next = { root: Array.isArray(d.root) ? d.root : [], folders: d.folders || {} }
                if (JSON.stringify(root.st) !== JSON.stringify(next)) root.st = next
            } catch (_) {
                root.st = { root: [], folders: {} }
                root.seeding = true
            }
            root.loaded = true
            root.reconcile()
        }
        onLoadFailed: { root.seeding = true; root.loaded = true; root.reconcile() }
    }
    Connections {
        target: DesktopEntries
        function onApplicationsChanged() { root.reconcile() }
    }

    function launch(id) {
        const e = apps[id]
        if (!e) return
        close()
        if (e.runInTerminal)
            Hypr.exec("kitty -e " + e.command.map(a => "'" + a.replace(/'/g, "'\\''") + "'").join(" "))
        else
            Hypr.exec("'" + (id + ".desktop").replace(/'/g, "'\\''") + "'")
    }
    function activate(key) {
        if (key.startsWith("folder:")) { openFolder = key.slice(7); return }
        launch(key.slice(4))
    }
    function newFolder() {
        const s = clone()
        const fid = newId()
        s.folders[fid] = { name: "New folder", apps: [] }
        s.root.push("folder:" + fid)
        st = s; save()
        query = ""
        openFolder = fid
        Qt.callLater(() => { title.forceActiveFocus(); title.selectAll() })
    }
    function rename(fid, name) {
        const n = name.trim()
        if (!st.folders[fid] || n === "" || n === st.folders[fid].name) return
        const s = clone()
        s.folders[fid].name = n
        st = s; save()
    }
    function ungroup(fid) {
        if (!st.folders[fid]) return
        const s = clone()
        const at = s.root.indexOf("folder:" + fid)
        s.root.splice(at < 0 ? s.root.length : at, at < 0 ? 0 : 1, ...s.folders[fid].apps.map(a => "app:" + a))
        delete s.folders[fid]
        openFolder = ""
        st = s; save()
        search.forceActiveFocus()
    }

    function dropTarget(px, py) {
        const slot = pinSlot.mapFromItem(null, px, py)
        if (pinSlot.visible && Logic.inside(slot.x, slot.y, pinSlot.width, pinSlot.height))
            return { where: "pin", target: "panel" }
        if (openFolder !== "") {
            const p = folderGrid.mapFromItem(null, px, py)
            if (!Logic.inside(p.x, p.y, folderGrid.width, folderGrid.height))
                return { where: "out" }
            const c = folderGrid.contentItem.mapFromItem(null, px, py)
            const i = folderGrid.indexAt(c.x, c.y)
            if (i < 0) return { where: "folder", target: null }
            const it = folderGrid.itemAtIndex(i)
            if (!it || !folderApps(openFolder)[i]) return { where: "folder", target: null }
            return { where: "folder", target: "app:" + folderApps(openFolder)[i], into: false,
                     after: it.mapFromItem(null, px, py).x >= it.width / 2 }
        }
        const v = grid.mapFromItem(null, px, py)
        if (!Logic.inside(v.x, v.y, grid.width, grid.height)) return { where: "cancel", target: null }
        const c = grid.contentItem.mapFromItem(null, px, py)
        const i = grid.indexAt(c.x, c.y)
        if (i < 0) return { where: "root", target: null }
        const it = grid.itemAtIndex(i)
        if (!it) return { where: "root", target: null }
        const l = it.mapFromItem(null, px, py)
        const key = rootItems[i]
        if (!key) return { where: "root", target: null }
        const into = drag.startsWith("app:") && key !== drag
            && l.x > it.width * 0.25 && l.x < it.width * 0.75 && l.y < it.height * 0.8
        return { where: "root", target: key, into: into, after: l.x >= it.width / 2 }
    }
    function beginDrag(key) { drag = key; hover = null; dragOut = false }
    function moveDrag(px, py) {
        dragPos = Qt.point(px, py)
        const t = dropTarget(px, py)
        hover = t.target && t.target !== drag ? t : null
        dragOut = t.where === "out"
    }
    function endDrag(px, py) {
        const t = dropTarget(px, py)
        const key = drag
        drag = ""; hover = null; dragOut = false
        Qt.callLater(() => commitDrop(key, t))
    }
    function commitDrop(key, t) {
        if (!key || t.where === "cancel" || t.target === key) return
        const s = clone()
        const id = key.slice(key.indexOf(":") + 1)
        if (t.where === "pin") {
            if (key.startsWith("app:") && !PinnedApps.contains(id)) PinnedApps.toggle(id)
            return
        }
        if (t.where === "out" || t.where === "folder") {
            const f = s.folders[openFolder]
            if (!f) return
            if (t.where === "folder") {
                f.apps = insertNear(f.apps, id, t.target ? t.target.slice(4) : null, t.after)
            } else {
                f.apps = f.apps.filter(a => a !== id)
                s.root = insertNear(s.root, key, "folder:" + openFolder, true)
                openFolder = ""
            }
        } else if (t.into && t.target.startsWith("folder:")) {
            const f = s.folders[t.target.slice(7)]
            if (!f) return
            s.root = s.root.filter(k => k !== key)
            if (!f.apps.includes(id)) f.apps.push(id)
        } else if (t.into) {
            const fid = newId()
            s.folders[fid] = { name: category(apps[t.target.slice(4)]) || "New folder", apps: [t.target.slice(4), id] }
            s.root = s.root.filter(k => k !== key)
            s.root[s.root.indexOf(t.target)] = "folder:" + fid
            openFolder = fid
        } else {
            s.root = insertNear(s.root, key, t.target, t.after)
        }
        st = s; save()
    }

    function show() {
        if (gaming) return
        const mon = Hyprland.focusedMonitor
        const choices = Quickshell.screens
        target = choices.find(s => mon && s.name === mon.name) || choices.find(s => s === Shared.Screens.main) || choices[0] || null
        if (!target) return
        query = ""; openFolder = ""; selected = 0; keyboardSelection = false; drag = ""; hover = null
        dragOut = false; liveSize = null
        opened = true
        grid.cancelFlick()
        grid.positionViewAtBeginning()
        requestVersions()
        store.reload()
        search.forceActiveFocus()
    }
    function close() {
        if (!opened) return
        heldModifiers = 0
        opened = false; drag = ""; hover = null; dragOut = false
        commitSize()
    }
    function toggle() { opened ? close() : show() }
    IpcHandler {
        target: "launchpad"
        function toggle(): void { root.toggle() }
        function close(): void { root.close() }
    }

    screen: target
    visible: opened && !gaming && target !== null
    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-launchpad"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    onQueryChanged: { selected = 0; if (query !== "") openFolder = "" }

    Item {
        id: body
        anchors.fill: parent

        Rectangle {
            anchors.fill: parent
            color: Colors.shadow
            opacity: 0.28
        }
        MouseArea {
            anchors.fill: parent
            onClicked: root.close()
        }

        Rectangle {
            id: card
            anchors.centerIn: parent
            width: root.cardSize.width
            height: root.cardSize.height
            radius: Shared.DesktopStyle.radiusWindow
            color: Qt.rgba(Colors.background.r, Colors.background.g, Colors.background.b, 0.92)
            border.width: Shared.DesktopStyle.stroke
            border.color: root.liveSize !== null || root.gripHovered
                ? Qt.rgba(Colors.accent.r, Colors.accent.g, Colors.accent.b, 0.7)
                : Qt.rgba(Colors.bright.r, Colors.bright.g, Colors.bright.b, 0.16)

            MouseArea {
                anchors.fill: parent
                onClicked: search.forceActiveFocus()
            }

            Item {
                id: header
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: root.cardPadding
                height: Shared.DesktopStyle.px(46)

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: plusButton.left
                    anchors.rightMargin: Shared.DesktopStyle.px(12)
                    height: parent.height
                    radius: Shared.DesktopStyle.radiusControl
                    color: Qt.rgba(Colors.darkBackground.r, Colors.darkBackground.g, Colors.darkBackground.b, 0.6)
                    border.width: Shared.DesktopStyle.stroke
                    border.color: search.activeFocus ? Colors.accent : Colors.outline

                    Text {
                        id: lens
                        anchors.verticalCenter: parent.verticalCenter
                        x: Shared.DesktopStyle.px(16)
                        text: "\u{F0349}"
                        color: Colors.muted
                        font.family: Colors.iconFont
                        font.pixelSize: Shared.DesktopStyle.iconMedium
                    }
                    TextInput {
                        id: search
                        anchors.left: lens.right
                        anchors.leftMargin: Shared.DesktopStyle.px(10)
                        anchors.right: parent.right
                        anchors.rightMargin: Shared.DesktopStyle.px(16)
                        anchors.verticalCenter: parent.verticalCenter
                        color: Colors.bright
                        selectionColor: Colors.selection
                        font.family: Colors.textFont
                        font.pixelSize: Shared.DesktopStyle.fontSize
                        clip: true
                        text: root.query
                        onTextEdited: root.query = text
                        Text {
                            visible: !search.text
                            text: "Search apps…"
                            color: Colors.muted
                            font: search.font
                        }
                        onActiveFocusChanged: if (!activeFocus) root.heldModifiers = 0
                        Keys.onPressed: e => {
                            const bit = root.modifierBit(e.key)
                            if (bit) root.heldModifiers |= bit
                            root.handleKey(e)
                        }
                        Keys.onReleased: e => root.heldModifiers &= ~root.modifierBit(e.key)
                    }
                }
                Rectangle {
                    id: plusButton
                    anchors.right: parent.right
                    width: height
                    height: parent.height
                    radius: Shared.DesktopStyle.radiusControl
                    color: plus.containsMouse ? Qt.rgba(Colors.bright.r, Colors.bright.g, Colors.bright.b, 0.12)
                                              : Qt.rgba(Colors.darkBackground.r, Colors.darkBackground.g, Colors.darkBackground.b, 0.6)
                    border.width: Shared.DesktopStyle.stroke
                    border.color: Colors.outline
                    Text {
                        anchors.centerIn: parent
                        text: "\u{F0257}"
                        color: Colors.foreground
                        font.family: Colors.iconFont
                        font.pixelSize: Shared.DesktopStyle.px(20)
                    }
                    MouseArea {
                        id: plus
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.newFolder()
                    }
                    BarToolTip { target: plusButton; shown: plus.containsMouse; text: "New folder" }
                }
            }

            GridView {
                id: grid
                visible: root.openFolder === ""
                anchors.top: header.bottom
                anchors.topMargin: Shared.DesktopStyle.px(24)
                anchors.bottom: parent.bottom
                anchors.bottomMargin: Shared.DesktopStyle.px(20)
                anchors.horizontalCenter: parent.horizontalCenter
                width: root.columns * root.cellW
                cellWidth: root.cellW
                cellHeight: root.cellH
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: root.query === "" ? root.rootItems : root.results
                delegate: LaunchpadTile {
                    required property string modelData
                    required property int index
                    pad: root
                    key: modelData
                    selected: (root.query !== "" || root.keyboardSelection) && root.openFolder === "" && index === root.selected
                }
                Text {
                    visible: root.query !== "" && root.results.length === 0
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: Shared.DesktopStyle.px(40)
                    text: "No apps match"
                    color: Colors.muted
                    font.family: Colors.textFont
                    font.pixelSize: Shared.DesktopStyle.fontSize
                }
            }

            Item {
                id: folderView
                visible: root.openFolder !== ""
                anchors.top: header.bottom
                anchors.topMargin: Shared.DesktopStyle.px(16)
                anchors.bottom: parent.bottom
                anchors.bottomMargin: Shared.DesktopStyle.px(20)
                anchors.horizontalCenter: parent.horizontalCenter
                width: root.columns * root.cellW

                Item {
                    id: folderBar
                    anchors.left: parent.left
                    anchors.right: parent.right
                    height: Shared.DesktopStyle.px(40)

                    Rectangle {
                        id: backButton
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        width: backRow.implicitWidth + Shared.DesktopStyle.px(24)
                        height: Shared.DesktopStyle.px(32)
                        radius: Shared.DesktopStyle.radiusCard
                        color: back.containsMouse ? Qt.rgba(Colors.bright.r, Colors.bright.g, Colors.bright.b, 0.1) : "transparent"
                        Row {
                            id: backRow
                            anchors.centerIn: parent
                            spacing: Shared.DesktopStyle.px(4)
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: "\u{F0141}"
                                color: Colors.muted
                                font.family: Colors.iconFont
                                font.pixelSize: Shared.DesktopStyle.iconMedium
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: "All apps"
                                color: Colors.muted
                                font.family: Colors.textFont
                                font.pixelSize: Colors.fontSize
                            }
                        }
                        MouseArea {
                            id: back
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { root.openFolder = ""; search.forceActiveFocus() }
                        }
                    }
                    TextInput {
                        id: title
                        anchors.centerIn: parent
                        width: Math.min(parent.width - 2 * Shared.DesktopStyle.px(130), Math.max(contentWidth + Shared.DesktopStyle.px(8), Shared.DesktopStyle.px(120)))
                        horizontalAlignment: TextInput.AlignHCenter
                        clip: true
                        text: root.openFolder !== "" && root.st.folders[root.openFolder] ? root.st.folders[root.openFolder].name : ""
                        color: Colors.bright
                        selectionColor: Colors.selection
                        font.family: Colors.textFont
                        font.pixelSize: Shared.DesktopStyle.px(20)
                        font.weight: Font.DemiBold
                        onTextEdited: root.rename(root.openFolder, text)
                        onAccepted: search.forceActiveFocus()
                        Keys.onEscapePressed: { root.openFolder = ""; search.forceActiveFocus() }
                    }
                    Rectangle {
                        anchors.top: title.bottom
                        anchors.topMargin: Shared.DesktopStyle.px(3)
                        anchors.horizontalCenter: title.horizontalCenter
                        width: title.width
                        height: 1
                        color: title.activeFocus ? Colors.accent : "transparent"
                    }
                    Rectangle {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        width: ungroupLabel.implicitWidth + Shared.DesktopStyle.px(24)
                        height: Shared.DesktopStyle.px(32)
                        radius: Shared.DesktopStyle.radiusCard
                        color: ungroup.containsMouse ? Qt.rgba(Colors.bright.r, Colors.bright.g, Colors.bright.b, 0.1) : "transparent"
                        Text {
                            id: ungroupLabel
                            anchors.centerIn: parent
                            text: "Ungroup"
                            color: Colors.muted
                            font.family: Colors.textFont
                            font.pixelSize: Colors.fontSize
                        }
                        MouseArea {
                            id: ungroup
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.ungroup(root.openFolder)
                        }
                    }
                    Rectangle {
                        visible: root.drag !== ""
                        anchors.fill: parent
                        radius: Shared.DesktopStyle.radiusControl
                        color: Qt.rgba(Colors.background.r, Colors.background.g, Colors.background.b, 0.96)
                        border.width: Shared.DesktopStyle.stroke
                        border.color: root.dragOut ? Colors.accent : Colors.outline
                        Text {
                            anchors.centerIn: parent
                            text: "Drop outside the grid to take it out of the folder"
                            color: root.dragOut ? Colors.bright : Colors.muted
                            font.family: Colors.textFont
                            font.pixelSize: Colors.fontSize
                        }
                    }
                }

                GridView {
                    id: folderGrid
                    property real savedOffset: 0
                    onMovementEnded: savedOffset = contentY - originY
                    onModelChanged: Qt.callLater(restoreOffset)
                    function restoreOffset() {
                        root.folderSelected = Math.max(0, Math.min(root.folderSelected, count - 1))
                        contentY = originY + Math.max(0, Math.min(savedOffset, contentHeight - height))
                        if (root.keyboardSelection && count) positionViewAtIndex(root.folderSelected, GridView.Contain)
                    }
                    anchors.top: folderBar.bottom
                    anchors.topMargin: Shared.DesktopStyle.px(12)
                    anchors.bottom: parent.bottom
                    anchors.left: parent.left
                    anchors.right: parent.right
                    cellWidth: root.cellW
                    cellHeight: root.cellH
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: root.openFolder !== "" ? root.folderApps(root.openFolder).map(a => "app:" + a) : []
                    delegate: LaunchpadTile {
                        required property string modelData
                        required property int index
                        pad: root
                        key: modelData
                        selected: root.keyboardSelection && index === root.folderSelected
                    }
                    Text {
                        visible: folderGrid.count === 0
                        anchors.centerIn: parent
                        text: "Drag apps here"
                        color: Colors.muted
                        font.family: Colors.textFont
                        font.pixelSize: Shared.DesktopStyle.textLabel
                    }
                }
            }

            Repeater {
                model: [{ x: -1, y: 0 }, { x: 1, y: 0 }, { x: 0, y: -1 }, { x: 0, y: 1 },
                        { x: -1, y: -1 }, { x: 1, y: -1 }, { x: -1, y: 1 }, { x: 1, y: 1 }]
                MouseArea {
                    id: grip
                    required property var modelData
                    readonly property int edgeX: modelData.x
                    readonly property int edgeY: modelData.y
                    readonly property bool corner: edgeX !== 0 && edgeY !== 0
                    property point origin
                    property size start
                    property var stored: null
                    width: edgeX === 0 ? card.width - 2 * root.cornerGrip : corner ? root.cornerGrip : root.edgeGrip
                    height: edgeY === 0 ? card.height - 2 * root.cornerGrip : corner ? root.cornerGrip : root.edgeGrip
                    x: edgeX === 0 ? root.cornerGrip : edgeX < 0 ? -root.edgeGrip / 2 : card.width - width + root.edgeGrip / 2
                    y: edgeY === 0 ? root.cornerGrip : edgeY < 0 ? -root.edgeGrip / 2 : card.height - height + root.edgeGrip / 2
                    hoverEnabled: true
                    preventStealing: true
                    cursorShape: !corner ? (edgeX !== 0 ? Qt.SizeHorCursor : Qt.SizeVerCursor)
                        : edgeX === edgeY ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor
                    onContainsMouseChanged: root.gripHovers = Math.max(0, root.gripHovers + (containsMouse ? 1 : -1))
                    onPressed: m => {
                        origin = mapToItem(null, m.x, m.y)
                        start = Qt.size(card.width, card.height)
                        stored = Logic.clampSize(ShellPrefs.launchpadSize)
                    }
                    onPositionChanged: m => {
                        if (!pressed) return
                        const p = mapToItem(null, m.x, m.y)
                        root.liveSize = Logic.resized(start.width, start.height, p.x - origin.x, p.y - origin.y,
                                                      edgeX, edgeY, root.width, root.height, stored,
                                                      root.minCardWidth, root.minCardHeight)
                    }
                    onReleased: root.commitSize()
                    onCanceled: root.commitSize()
                }
            }
        }

        Rectangle {
            id: pinSlot
            visible: root.drag.startsWith("app:") && PinnedApps.loaded
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Shared.DesktopStyle.space2
            width: pinLabel.implicitWidth + Shared.DesktopStyle.px(48)
            height: Shared.DesktopStyle.px(44)
            radius: Shared.DesktopStyle.radiusCard
            color: Colors.background
            border.color: root.hover?.where === "pin" ? Colors.accent : Colors.outline
            UiLabel {
                id: pinLabel
                anchors.centerIn: parent
                text: PinnedApps.contains(root.drag.slice(4)) ? "Already pinned" : "Drop to pin to panel"
            }
        }

        LaunchpadIcon {
            visible: root.drag.startsWith("app:")
            x: root.dragPos.x - width / 2
            y: root.dragPos.y - height / 2
            width: Shared.DesktopStyle.px(80)
            height: Shared.DesktopStyle.px(80)
            opacity: 0.9
            entry: root.drag.startsWith("app:") ? root.apps[root.drag.slice(4)] || null : null
            sourceSize: Qt.size(Shared.DesktopStyle.px(128), Shared.DesktopStyle.px(128))
        }
        Rectangle {
            visible: root.drag.startsWith("folder:")
            x: root.dragPos.x - width / 2
            y: root.dragPos.y - height / 2
            width: Shared.DesktopStyle.px(80)
            height: Shared.DesktopStyle.px(80)
            radius: Shared.DesktopStyle.radiusWindow
            opacity: 0.9
            color: Colors.lightBackground
            border.width: Shared.DesktopStyle.stroke
            border.color: Colors.accent
        }
    }

    function modifierBit(key) {
        return key === Qt.Key_Alt ? Qt.AltModifier : key === Qt.Key_Control ? Qt.ControlModifier :
            key === Qt.Key_Shift ? Qt.ShiftModifier : 0
    }
    function handleKey(e) {
        if (e.key === Qt.Key_Escape || (e.key === Qt.Key_Backspace && !e.isAutoRepeat && e.modifiers === Qt.NoModifier && !query && openFolder)) {
            if (openFolder !== "") openFolder = ""
            else if (query !== "") query = ""
            else close()
            e.accepted = true
        } else {
            const inFolder = openFolder !== ""
            const model = inFolder ? folderGrid.model : query !== "" ? results : rootItems
            const view = inFolder ? folderGrid : grid
            const cols = Math.max(1, Math.floor(view.width / view.cellWidth))
            const index = inFolder ? folderSelected : selected
            if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                const key = model[Math.min(index, model.length - 1)]
                if (key && !e.isAutoRepeat) {
                    if (key.startsWith("app:") && (e.modifiers & Qt.AltModifier)) PinnedApps.toggle(key.slice(4))
                    else if (key.startsWith("app:") && (e.modifiers & (Qt.ControlModifier | Qt.ShiftModifier)))
                        Quickshell.execDetached(["wl-copy", "--", (e.modifiers & Qt.ControlModifier) ? apps[key.slice(4)].name : key.slice(4)])
                    else activate(key)
                }
            } else if ([Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown].includes(e.key)) {
                const page = cols * Math.max(1, Math.floor(view.height / view.cellHeight))
                const step = { [Qt.Key_PageUp]: -page, [Qt.Key_PageDown]: page, [Qt.Key_Left]: -1, [Qt.Key_Right]: 1, [Qt.Key_Up]: -cols, [Qt.Key_Down]: cols }[e.key]
                const next = Math.max(0, Math.min(model.length - 1, index + step))
                if (inFolder) folderSelected = next
                else selected = next
                keyboardSelection = true
                if (model.length) view.positionViewAtIndex(next, GridView.Contain)
            } else return
            e.accepted = true
        }
    }
}
