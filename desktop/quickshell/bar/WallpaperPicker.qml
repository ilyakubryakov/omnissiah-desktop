pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "WallpaperLogic.js" as Logic

FloatingWindow {
    id: root
    title: "Wallpaper gallery"
    property LiveWallpaperWindow liveWindow: LiveWallpaperWindow {}
    visible: DesktopData.wallpapersOpen
    implicitWidth: Shared.DesktopStyle.px(1040)
    implicitHeight: Shared.DesktopStyle.px(780)
    minimumSize: Qt.size(Shared.DesktopStyle.px(760), Shared.DesktopStyle.px(560))
    color: Colors.background
    onClosed: DesktopData.wallpapersOpen = false
    readonly property var wallpaper: DesktopData.appearance.wallpaper || ({})
    readonly property string slot: wallpaper.mode !== "variant" ? "shared" : DesktopData.wallpaperSlot === "shared" ? activeVariant : DesktopData.wallpaperSlot
    readonly property string selected: wallpaper[slot] || wallpaper.shared || ""
    readonly property string activeVariant: (DesktopData.appearance.palettes.find(p => p.id === DesktopData.appearance.schedule.palette) || {}).mode || "dark"
    readonly property string directory: wallpaper.directory || ""
    property int generation: 0
    property var images: []
    property var thumbnails: ({})
    property string error: ""
    property bool detailed: false
    readonly property string query: search.text.trim().toLocaleLowerCase()
    readonly property var filtered: query ? images.filter(image => image.name.toLocaleLowerCase().includes(query)) : images
    readonly property int targetCellWidth: Shared.DesktopStyle.px(detailed ? 224 : 172)
    readonly property int columns: Math.max(1, Math.floor(grid.width / targetCellWidth))
    property string cursor: ""
    readonly property int index: Logic.galleryIndex(filtered, cursor, selected)
    readonly property string currentPath: filtered[index]?.path || ""
    readonly property string previewUrl: thumbnails[currentPath] || ""
    readonly property var activeImage: detailed ? preview : grid.currentItem?.thumb || null
    readonly property bool displaying: !!previewUrl && !!activeImage && activeImage.source.toString() === previewUrl
    readonly property bool decoded: displaying && activeImage.status === Image.Ready
    readonly property bool failed: !!currentPath && (thumbnails[currentPath] === "" ||
        (displaying && activeImage.status === Image.Error))
    property int frames: 0
    property bool entered: false
    readonly property bool canApply: visible && !!currentPath && decoded && frames >= 2 && !DesktopData.busy
    function applyCurrent() {
        if (canApply) act(["wallpaper", slot, currentPath])
    }
    function choose(path) {
        if (!entered || !path) return
        scrubber.origin = -1
        if (currentPath === path) applyCurrent()
        else cursor = path
    }
    function step(delta, vertical) {
        scrubber.origin = -1
        const next = vertical ? Logic.vertical(index, delta, columns, filtered.length) : Logic.cycle(index, delta, filtered.length)
        if (entered && next >= 0) cursor = filtered[next].path
    }
    function focusBrowser() {
        if (detailed) previewPane.forceActiveFocus()
        else grid.forceActiveFocus()
    }
    onDetailedChanged: {
        frames = 0
        if (detailed && previewUrl) preview.source = previewUrl
        if (visible) { Qt.callLater(focusBrowser); Qt.callLater(reveal); previewDelay.restart() }
    }
    function reveal() {
        if (visible && index >= 0 && index < grid.count) {
            grid.currentIndex = index
            grid.positionViewAtIndex(index, GridView.Contain)
        }
    }
    function cancelThumbnail() {
        if (thumbnail.running && thumbnail.generation >= 0) {
            thumbnail.generation = -1
            thumbnail.signal(15)
        }
    }
    onCurrentPathChanged: {
        frames = 0
        if (thumbnail.running && thumbnail.path !== currentPath && !previewUrl) cancelThumbnail()
        if (visible) { Qt.callLater(reveal); previewDelay.restart() }
    }
    onPreviewUrlChanged: {
        frames = 0
        if (detailed && previewUrl) preview.source = previewUrl
    }
    onFailedChanged: if (failed) { entered = true; previewDelay.restart() }
    onDecodedChanged: {
        frames = 0
        if (decoded) previewDelay.restart()
    }
    onSelectedChanged: if (visible && selected) {
        scrubber.origin = -1
        cursor = selected
        Qt.callLater(reveal)
    }
    onDirectoryChanged: if (visible) refresh()
    readonly property bool memoryPressure: Sys.mem >= 90 || (Sys.gpu.vramPct || 0) >= 95
    onMemoryPressureChanged: if (memoryPressure && !visible) preview.source = ""
    Timer { id: release; interval: 60000; onTriggered: if (!root.visible) preview.source = "" }
    FrameAnimation {
        running: root.visible && root.decoded && root.frames < 2
        onTriggered: {
            root.frames++
            if (root.frames >= 2) root.entered = true
        }
    }
    onVisibleChanged: {
        scrubber.origin = -1
        if (visible) { release.stop(); DesktopData.readAppearance(); refresh(); body.forceActiveFocus() }
        else {
            generation++
            cancelThumbnail()
            refreshDelay.stop()
            previewDelay.stop()
            images = []; thumbnails = {}; search.clear(); error = ""; entered = false
            if (memoryPressure) preview.source = ""
            else release.restart()
        }
    }
    function refresh() {
        scrubber.origin = -1
        cancelThumbnail()
        generation++; images = []; thumbnails = {}; error = ""; grid.contentY = 0
        entered = false; cursor = selected
        if (listing.running) { refreshDelay.restart(); return }
        listing.generation = generation
        listing.running = true
    }
    function act(args) { DesktopData.act("appearance", args) }
    function nextThumbnail() {
        if (!visible || thumbnail.running || (grid.moving && (decoded || failed))) return
        const y = Math.max(0, grid.contentY - grid.originY)
        const first = Math.floor(y / grid.cellHeight) * columns
        const end = (Math.ceil((y + grid.height) / grid.cellHeight) + 1) * columns
        const paths = Logic.thumbnailBatch(filtered, thumbnails, index, first, end, decoded || failed)
        if (!paths.length) return
        thumbnail.generation = generation
        thumbnail.paths = paths
        thumbnail.command = [DesktopData.helper, "wallpaper-preview"].concat(paths)
        thumbnail.running = true
    }
    Timer { id: refreshDelay; interval: 100; onTriggered: if (root.visible) root.refresh() }
    Timer { id: previewDelay; interval: 80; onTriggered: root.nextThumbnail() }
    Process {
        id: listing
        property int generation: 0
        command: [DesktopData.helper, "data", "wallpapers"]
        stdout: StdioCollector { onStreamFinished: {
            if (!root.visible || listing.generation !== root.generation) return
            const result = DesktopData.parse(text)
            root.error = result.error || ""
            root.images = result.images || []
            if (!root.images.length) root.entered = true
            Qt.callLater(root.reveal)
            Qt.callLater(root.nextThumbnail)
        } }
    }
    Process {
        id: thumbnail
        property var paths: []
        readonly property string path: paths[0] || ""
        property int generation: 0
        function remember(path, url) {
            if (!root.visible || generation !== root.generation || !path) return
            const cells = root.columns * (2 + Math.ceil(grid.height / grid.cellHeight))
            root.thumbnails = Logic.rememberThumbnail(root.thumbnails, path, url, root.currentPath, cells)
        }
        stdout: SplitParser { onRead: line => {
            const result = DesktopData.parse(line)
            const index = thumbnail.paths.length === 1 ? 0 : result?.index
            if (!Number.isInteger(index) || index < 0 || index >= thumbnail.paths.length) return
            thumbnail.remember(thumbnail.paths[index], result?.url || "")
            if (thumbnail.running) thumbnailWatchdog.restart()
        } }
        onStarted: thumbnailWatchdog.restart()
        onExited: (code, status) => {
            thumbnailWatchdog.stop()
            if (code !== 0 || status !== 0) remember(paths.find(p => root.thumbnails[p] === undefined), "")
            if (root.visible) previewDelay.restart()
        }
    }
    Timer {
        id: thumbnailWatchdog
        interval: 35000
        onTriggered: if (thumbnail.running) thumbnail.signal(15)
    }
    FocusScope {
        id: body
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: DesktopData.wallpapersOpen = false
        Keys.onPressed: event => {
            if (event.modifiers & (Qt.MetaModifier | Qt.ControlModifier | Qt.AltModifier)) return
            if (directoryField.activeFocus || search.activeFocus) return
            if (event.key === Qt.Key_F6) {
                search.forceActiveFocus()
                event.accepted = true
                return
            }
            if (!previewPane.activeFocus && !grid.activeFocus && (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab)) return
            switch (event.key) {
            case Qt.Key_Tab: root.step(event.modifiers & Qt.ShiftModifier ? -1 : 1); break
            case Qt.Key_Backtab: root.step(-1); break
            case Qt.Key_G: if (!event.isAutoRepeat) root.detailed = !root.detailed; break
            case Qt.Key_Left: root.step(-1); break
            case Qt.Key_Right: root.step(1); break
            case Qt.Key_Up: root.step(-1, true); break
            case Qt.Key_Down: root.step(1, true); break
            case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space:
                if (!event.isAutoRepeat) root.applyCurrent()
                break
            default: return
            }
            event.accepted = true
        }
        ColumnLayout {
            anchors.fill: parent; anchors.margins: Shared.DesktopStyle.px(24); spacing: Shared.DesktopStyle.px(14)
            RowLayout {
                Layout.fillWidth: true
                UiLabel {
                    text: "Wallpapers"; font.pixelSize: Shared.DesktopStyle.textHeadline; font.weight: Font.DemiBold; Layout.fillWidth: true
                    MouseArea { anchors.fill: parent; onPressed: root.startSystemMove() }
                }
                UiLabel { text: root.filtered.length + " images"; font.pixelSize: Shared.DesktopStyle.px(12); color: Colors.muted }
                Segmented {
                    Layout.preferredWidth: Shared.DesktopStyle.px(190)
                    model: [{id: "grid", title: "Grid"}, {id: "preview", title: "Preview"}]
                    current: root.detailed ? "preview" : "grid"
                    onChosen: id => root.detailed = id === "preview"
                }
                UiButton { text: "Close · Esc"; onClicked: DesktopData.wallpapersOpen = false }
            }
            RowLayout {
                Layout.fillWidth: true
                TextField {
                    id: directoryField
                    Layout.fillWidth: true
                    text: root.directory
                    placeholderText: "Wallpaper folder"
                    color: Colors.foreground; selectionColor: Colors.accent
                    background: Rectangle { color: Colors.lightBackground; radius: Shared.DesktopStyle.radiusBadge; border.width: 1; border.color: directoryField.activeFocus ? Colors.accent : Colors.selection }
                    enabled: !DesktopData.busy
                    onAccepted: if (text.trim()) root.act(["wallpaper-directory", text])
                }
                UiButton { text: "Save folder"; enabled: !DesktopData.busy && !!directoryField.text.trim(); onClicked: root.act(["wallpaper-directory", directoryField.text]) }
                UiButton { text: "Browse…"; enabled: !DesktopData.busy; onClicked: folderPicker.open() }
                UiButton { text: "Refresh"; enabled: !listing.running; onClicked: root.refresh() }
            }
            RowLayout {
                Layout.fillWidth: true
                UiButton { text: "All themes"; selected: root.wallpaper.mode !== "variant"; enabled: !DesktopData.busy; onClicked: root.act(["wallpaper-mode", "shared"]) }
                UiButton {
                    text: "Light"; selected: root.wallpaper.mode === "variant" && root.slot === "light"; enabled: !DesktopData.busy
                    onClicked: { DesktopData.wallpaperSlot = "light"; if (root.wallpaper.mode !== "variant") root.act(["wallpaper-mode", "variant"]) }
                }
                UiButton {
                    text: "Dark"; selected: root.wallpaper.mode === "variant" && root.slot === "dark"; enabled: !DesktopData.busy
                    onClicked: { DesktopData.wallpaperSlot = "dark"; if (root.wallpaper.mode !== "variant") root.act(["wallpaper-mode", "variant"]) }
                }
                Item { Layout.fillWidth: true }
                TextField {
                    id: search
                    Layout.preferredWidth: Shared.DesktopStyle.px(240)
                    placeholderText: "Search collection…"
                    color: Colors.foreground; selectionColor: Colors.accent
                    background: Rectangle { color: Colors.lightBackground; radius: Shared.DesktopStyle.radiusBadge; border.width: 1; border.color: search.activeFocus ? Colors.accent : Colors.selection }
                    enabled: root.entered
                    onAccepted: if (root.index >= 0) root.focusBrowser()
                    onTextChanged: {
                        if (thumbnail.path !== root.currentPath) root.cancelThumbnail()
                        scrubber.origin = -1
                        grid.contentY = 0
                        Qt.callLater(root.reveal)
                        previewDelay.restart()
                    }
                }
            }
            UiLabel {
                Layout.fillWidth: true; elide: Text.ElideMiddle; font.pixelSize: Shared.DesktopStyle.px(12); color: Colors.muted
                text: root.selected ? "Selected · " + root.selected : "No wallpaper selected for this variant"
            }
            UiLabel {
                visible: !!root.error || !!DesktopData.error
                text: root.error || DesktopData.error; color: Colors.red; wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(Shared.DesktopStyle.px(238), body.height * 0.30)
                visible: root.detailed && root.index >= 0
                UiButton { text: "Previous"; enabled: root.entered; onClicked: root.step(-1) }
                Rectangle {
                    id: previewPane
                    activeFocusOnTab: true
                    Layout.fillWidth: true; Layout.fillHeight: true
                    color: Colors.lightBackground; radius: Shared.DesktopStyle.radiusControl
                    border.color: activeFocus ? Colors.accent : Colors.selection
                    Image {
                        id: preview
                        anchors.fill: parent; anchors.margins: Shared.DesktopStyle.spaceUnit
                        visible: root.decoded
                        asynchronous: true; cache: false
                        fillMode: Image.PreserveAspectFit
                    }
                    UiLabel {
                        anchors.centerIn: parent
                        visible: !root.decoded
                        text: root.failed ? "Preview unavailable · use Choose another file…" : "Loading preview…"
                        color: root.failed ? Colors.red : Colors.muted
                    }
                    MouseArea {
                        id: scrubber
                        anchors.fill: parent
                        property int origin: -1
                        property real originX: 0
                        property string pressedPath: ""
                        property bool dragged: false
                        enabled: root.entered
                        onPressed: mouse => {
                            previewPane.forceActiveFocus()
                            origin = root.index; originX = mouse.x
                            pressedPath = root.currentPath; dragged = false
                        }
                        onCanceled: origin = -1
                        onReleased: origin = -1
                        onPositionChanged: mouse => {
                            if (!pressed || origin < 0) return
                            const i = Logic.scrub(origin, originX, mouse.x, Shared.DesktopStyle.px(70), root.filtered.length)
                            if (i >= 0) {
                                if (pressed && i !== root.index) dragged = true
                                root.cursor = root.filtered[i].path
                            }
                        }
                        onClicked: if (!dragged && root.currentPath === pressedPath) root.applyCurrent()
                    }
                }
                UiButton { text: "Next"; enabled: root.entered; onClicked: root.step(1) }
            }
            GridView {
                id: grid
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; reuseItems: true; cacheBuffer: 0
                cellWidth: width / root.columns; cellHeight: cellWidth * 0.5625 + Shared.DesktopStyle.px(36)
                model: root.visible ? root.filtered : []
                keyNavigationEnabled: false
                activeFocusOnTab: !root.detailed
                onContentYChanged: previewDelay.restart()
                onHeightChanged: previewDelay.restart()
                onWidthChanged: { previewDelay.restart(); Qt.callLater(root.reveal) }
                onMovingChanged: {
                    if (moving && thumbnail.path !== root.currentPath) root.cancelThumbnail()
                    if (!moving) previewDelay.restart()
                }
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Item {
                    id: card
                    required property var modelData
                    required property int index
                    property bool pooled: false
                    GridView.onPooled: pooled = true
                    GridView.onReused: pooled = false
                    readonly property bool current: root.currentPath === modelData.path
                    readonly property alias thumb: cardImage
                    readonly property string preview: !pooled && (root.entered || current) ? root.thumbnails[modelData.path] || "" : ""
                    width: grid.cellWidth; height: grid.cellHeight
                    function choose() { root.focusBrowser(); root.choose(modelData.path) }
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.name
                    Accessible.onPressAction: choose()
                    Accessible.selected: current
                    Rectangle {
                        anchors.fill: parent; anchors.margins: Shared.DesktopStyle.px(6); radius: Shared.DesktopStyle.radiusControl
                        color: Colors.lightBackground
                        border.width: root.currentPath === card.modelData.path || card.activeFocus ? Shared.DesktopStyle.px(2) : 1
                        border.color: root.currentPath === card.modelData.path || card.activeFocus ? Colors.accent : Colors.selection
                        Image {
                            id: cardImage
                            anchors { top: parent.top; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.spaceUnit }
                            height: Math.max(0, parent.height - Shared.DesktopStyle.px(32))
                            source: card.preview; asynchronous: true; cache: false
                            sourceSize: Qt.size(Shared.DesktopStyle.px(320), Shared.DesktopStyle.px(200))
                            fillMode: Image.PreserveAspectCrop
                            clip: true
                        }
                        UiLabel {
                            anchors.centerIn: parent; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(12)
                            visible: cardImage.status !== Image.Ready
                            text: root.thumbnails[card.modelData.path] === "" || cardImage.status === Image.Error ? "Preview unavailable" : "Loading preview…"
                        }
                        UiLabel {
                            anchors { bottom: parent.bottom; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.px(12) }
                            text: (root.selected === card.modelData.path ? "✓  " : "") + card.modelData.name
                            font.pixelSize: Shared.DesktopStyle.px(12); elide: Text.ElideMiddle; wrapMode: Text.NoWrap
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: card.choose() }
                    }
                }
                UiLabel {
                    anchors.centerIn: parent; color: Colors.muted
                    visible: listing.running || root.filtered.length === 0 && !root.error
                    text: listing.running ? "Reading collection…" : root.images.length ? "No matching images" : "No images in this folder"
                }
            }
            RowLayout {
                Layout.fillWidth: true
                UiButton { text: "Choose another file…"; enabled: !DesktopData.busy; onClicked: filePicker.open() }
                UiButton { text: "Open folder"; enabled: !!root.wallpaper.directoryUrl; onClicked: Qt.openUrlExternally(root.wallpaper.directoryUrl) }
                Item { Layout.fillWidth: true }
                UiButton { text: "Apply"; enabled: root.canApply; onClicked: root.applyCurrent() }
                UiLabel { Layout.fillWidth: true; elide: Text.ElideRight; text: DesktopData.busy ? "Saving…" : root.slot !== "shared" && root.slot !== root.activeVariant ? "Saving for " + root.slot + " themes · current theme is " + root.activeVariant : "G · switch view · click again or Enter to apply"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(12) }
            }
        }
    }
    FolderDialog {
        id: folderPicker; title: "Wallpaper collection"
        currentFolder: root.wallpaper.directoryUrl || "file:///"
        onAccepted: root.act(["wallpaper-directory", selectedFolder.toString()])
    }
    FileDialog {
        id: filePicker; title: "Wallpaper for " + root.slot
        currentFolder: root.wallpaper.directoryUrl || "file:///"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp)"]
        fileMode: FileDialog.OpenFile
        onAccepted: root.act(["wallpaper", root.slot, selectedFile.toString()])
    }
}
