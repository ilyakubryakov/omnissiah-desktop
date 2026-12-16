pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import "../shared" as Shared
import "DockLogic.js" as Dock
import "PlasmaLogic.js" as Plasma

PanelWindow {
    id: root
    required property var barWindow
    property Item triggerItem: null
    signal openPanel(string page)
    signal openTool(string tool)

    property bool opened: false
    property string activeCategory: "favorites"
    property string query: ""
    property string armedPower: ""

    Connections {
        target: PopupState
        function onCurrentChanged() { if (PopupState.current && root.opened) root.close() }
        function onPanelPressed(source) { if (root.opened && source !== root.triggerItem) root.close() }
    }
    Connections {
        target: root.barWindow
        function onFullscreenChanged() {
            if (root.barWindow && root.barWindow.fullscreen && root.opened) root.close()
        }
    }

    function open() {
        if ((barWindow && barWindow.fullscreen) || Shared.StationMode.gaming) return
        PopupState.close()
        query = ""
        armedPower = ""
        opened = true
        Qt.callLater(() => searchInput.forceActiveFocus())
    }
    function close() {
        opened = false
        armedPower = ""
    }
    function toggle() {
        if (opened) close()
        else open()
    }

    readonly property var categories: [
        { id: "favorites", title: "Favorites", glyph: "\u{F04CE}" },
        { id: "all", title: "All Applications", glyph: "\u{F003B}" },
        { id: "desktopTools", title: "Desktop Tools", glyph: "\u{F0493}" },
        { id: "studio", title: "Studio & Media", glyph: "\u{F075A}" },
        { id: "agents", title: "Agents & AI", glyph: "\u{F06A9}" },
        { id: "places", title: "Places", glyph: "\u{F024B}" }
    ]

    readonly property string homeDir: Quickshell.env("HOME")

    readonly property var desktopActions: [
        { title: "Control Center", subtitle: "System & desktop settings", glyph: "\u{F0493}", action: () => root.openPanel("controls") },
        { title: "System & Updates", subtitle: "Doctor & updates", glyph: "\u{F06B0}", action: () => root.openPanel("system") },
        { title: "Notebook", subtitle: "Quick notes, meetings & dictation", glyph: "\u{F03EB}", action: () => root.openPanel("notebook") },
        { title: "Launchpad Grid", subtitle: "Full-screen app grid with folders", glyph: "\u{F003B}", action: () => root.openPanel("launchpad") },
        { title: "Shelf", subtitle: "Drag-and-drop staging", glyph: "\u{F0C3F}", action: () => DesktopData.shelfToggleRequested() },
        { title: "Notifications", subtitle: "History, rules & unread messages", glyph: "\u{F009A}", action: () => DesktopData.notificationsToggleRequested() },
        { title: "Clipboard History", subtitle: "Search recent clipboard entries", glyph: "\u{F014C}", action: () => root.openTool("clipboard") },
        { title: "Windows Overview", subtitle: "Overview of all open windows", glyph: "\u{F056E}", action: () => root.openTool("overview") },
        { title: "Appearance & Styles", subtitle: "Themes, Plasma, BeOS, Dock, Classic", glyph: "\u{F03D8}", action: () => root.openPanel("appearance") },
        { title: "Display Settings", subtitle: "Monitors, scale & night light", glyph: "\u{F0379}", action: () => root.openPanel("displays") }
    ]

    readonly property var studioActions: [
        { title: "Soundcheck", subtitle: "Check audio devices and routing", glyph: "\u{F147D}", cmd: ["oninix-app", "kitty", "--hold", "-e", "oninix-soundcheck"] },
        { title: "Audio Settings", subtitle: "Outputs, inputs & PipeWire routing", glyph: "\u{F057E}", action: () => root.openPanel("audio") },
        { title: "Recording Mode", subtitle: "Switch to Music / Recording", glyph: "\u{F075A}", action: () => DesktopData.act("mode", ["music"]) },
        { title: "Work Mode", subtitle: "Switch to Work profile", glyph: "\u{F00D6}", action: () => DesktopData.act("mode", ["work"]) },
        { title: "Normal Mode", subtitle: "Restore Normal desktop mode", glyph: "\u{F01DF}", action: () => DesktopData.act("mode", ["normal"]) },
        { title: "Frame Times", subtitle: "Inspect gaming frame-time captures", glyph: "\u{F012A}", cmd: ["oninix-app", "kitty", "--hold", "-e", "oninix-frametimes", "list"] }
    ]

    readonly property var agentActions: [
        { title: "Agents Settings", subtitle: "Budgets, defaults & local models", glyph: "\u{F0674}", action: () => root.openPanel("agents") }
    ]

    readonly property string userDirsPath: (Quickshell.env("XDG_CONFIG_HOME") || homeDir + "/.config") + "/user-dirs.dirs"
    property string userDirsText: ""
    FileView {
        path: root.userDirsPath
        printErrors: false
        watchChanges: true
        onFileChanged: reload()
        onLoaded: root.userDirsText = text()
        onLoadFailed: root.userDirsText = ""
    }
    readonly property var userDirEnv: ({
        XDG_DOCUMENTS_DIR: Quickshell.env("XDG_DOCUMENTS_DIR") || "",
        XDG_DOWNLOAD_DIR: Quickshell.env("XDG_DOWNLOAD_DIR") || "",
        XDG_PICTURES_DIR: Quickshell.env("XDG_PICTURES_DIR") || "",
        XDG_MUSIC_DIR: Quickshell.env("XDG_MUSIC_DIR") || "",
        XDG_VIDEOS_DIR: Quickshell.env("XDG_VIDEOS_DIR") || ""
    })

    readonly property var placeActions: [
        { title: "Files", glyph: "\u{F024B}", cmd: ["oninix-app", "luciole"] },
        { title: "Home", subtitle: root.homeDir, glyph: "\u{F02DC}", path: root.homeDir }
    ].concat(Plasma.userDirPlaces(root.homeDir, root.userDirsText, root.userDirEnv))

    readonly property var allEntries: {
        const list = Object.values(AppIcons.apps || {})
        list.sort((a, b) => (a.name || "").localeCompare(b.name || ""))
        return list
    }

    readonly property var searchResults: {
        const q = query.trim().toLowerCase()
        if (!q) return []
        const out = []
        for (let i = 0; i < allEntries.length; i++) {
            const e = allEntries[i]
            const name = (e.name || "").toLowerCase()
            const extra = ((e.genericName || "") + " " + (e.comment || "") + " " + (e.id || "")).toLowerCase()
            const score = name.indexOf(q) === 0 ? 0 : name.indexOf(q) !== -1 ? 1 : extra.indexOf(q) !== -1 ? 2 : -1
            if (score >= 0) out.push({ entry: e, score: score })
        }
        out.sort((a, b) => a.score - b.score || (a.entry.name || "").localeCompare(b.entry.name || ""))
        return out.slice(0, 40).map(r => r.entry)
    }

    readonly property var favoriteEntries: {
        const pins = PinnedApps.visibleIds || []
        const map = AppIcons.apps || {}
        const out = []
        for (let i = 0; i < pins.length; i++) {
            if (map[pins[i]]) out.push(map[pins[i]])
        }
        return out
    }

    function launchEntry(entry) {
        if (!entry) return
        root.close()
        Qt.callLater(() => PinnedApps.start(entry.id))
    }

    function runCustom(item) {
        root.close()
        Qt.callLater(() => {
            if (item.action) item.action()
            else if (item.cmd) Quickshell.execDetached(item.cmd)
            else if (item.path) Quickshell.execDetached(["oninix-app", "luciole", item.path])
        })
    }

    function runPower(id, cmd, needsConfirm) {
        if (needsConfirm && armedPower !== id) {
            armedPower = id
            powerDisarm.restart()
            return
        }
        root.close()
        Qt.callLater(() => Quickshell.execDetached(cmd))
    }

    Timer { id: powerDisarm; interval: 4000; onTriggered: root.armedPower = "" }

    screen: barWindow ? barWindow.screen : null
    visible: opened && !Shared.StationMode.gaming && !(barWindow && barWindow.fullscreen)
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-plasma-popup"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    color: "transparent"

    readonly property string edge: barWindow ? barWindow.edge : "bottom"
    readonly property int clearance: barWindow ? barWindow.popupClearance : Shared.DesktopStyle.px(52)
    anchors {
        bottom: edge === "bottom"
        top: edge === "top" || edge === "left"
        left: true
    }
    margins {
        bottom: edge === "bottom" ? clearance + Shared.DesktopStyle.space2 : 0
        top: edge === "top" ? clearance + Shared.DesktopStyle.space2 : (edge === "left" ? Shared.DesktopStyle.space3 : 0)
        left: edge === "left" ? clearance + Shared.DesktopStyle.space2
            : (ShellLayout.plasmaWidth === "fit" && barWindow
                ? Math.max(Shared.DesktopStyle.space3, Math.min(Math.max(Shared.DesktopStyle.space3, root.screenWidth - implicitWidth - Shared.DesktopStyle.space3), barWindow.kickoffAnchorX))
                : Shared.DesktopStyle.space3)
    }
    readonly property int screenWidth: screen ? screen.width : Shared.DesktopStyle.px(1920)
    readonly property int screenHeight: screen ? screen.height : Shared.DesktopStyle.px(1080)
    readonly property int sideReserve: edge === "left" ? clearance + Shared.DesktopStyle.space2 : Shared.DesktopStyle.space3
    implicitWidth: Math.min(Shared.DesktopStyle.px(640), Math.max(1, screenWidth - sideReserve - Shared.DesktopStyle.space3))
    implicitHeight: Math.max(Shared.DesktopStyle.px(280), Math.min(Shared.DesktopStyle.px(540),
        screenHeight - (edge === "top" || edge === "bottom" ? clearance + Shared.DesktopStyle.space2 : 0) - 2 * Shared.DesktopStyle.space3))

    Variants {
        model: root.opened && !(root.barWindow && root.barWindow.fullscreen) && !Shared.StationMode.gaming
            ? Quickshell.screens : []
        PanelWindow {
            id: kickoffCatcher
            required property var modelData
            readonly property var dockEntry: ShellLayout.dockClearances[modelData.name]
            readonly property var dockOwner: dockEntry?.owner
            readonly property var panelHole: Dock.panelCatcherRect(
                dockOwner?.edge ?? dockEntry?.edge, width, height,
                dockOwner?.width ?? 0, dockOwner?.height ?? 0, dockOwner?.plasmaInput)
            screen: modelData
            color: "transparent"
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Top
            WlrLayershell.namespace: "oninix-click-catcher"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            mask: Region {
                intersection: Intersection.Subtract
                Region {
                    x: kickoffCatcher.panelHole.x; y: kickoffCatcher.panelHole.y
                    width: kickoffCatcher.panelHole.width; height: kickoffCatcher.panelHole.height
                }
            }
            MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onPressed: root.close() }
        }
    }

    readonly property var glassSpec: ShellLayout.glassPopups ? Colors.glass(Colors.surface, 0.90) : null

    Rectangle {
        id: frame
        anchors.fill: parent
        radius: Shared.DesktopStyle.radiusWindow
        color: root.glassSpec ? Qt.alpha(Colors.surface, root.glassSpec.alpha) : Colors.surface
        border.width: 1
        border.color: root.glassSpec ? root.glassSpec.edge : Colors.windowOutline
        clip: true
        Keys.onEscapePressed: root.close()

        ColumnLayout {
            anchors { fill: parent; margins: 1 }
            spacing: 0

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Shared.DesktopStyle.px(56)
                topLeftRadius: Math.max(0, frame.radius - 1)
                topRightRadius: Math.max(0, frame.radius - 1)
                color: Colors.surfaceRaised

                RowLayout {
                    anchors { fill: parent; leftMargin: Shared.DesktopStyle.space4; rightMargin: Shared.DesktopStyle.space4 }
                    spacing: Shared.DesktopStyle.space3

                    UiIcon { text: "\u{F313}"; size: Shared.DesktopStyle.px(20); color: Colors.accent }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(34)
                        radius: Shared.DesktopStyle.radiusControl
                        color: Colors.background
                        border.width: 1
                        border.color: searchInput.activeFocus ? Colors.accent : Colors.outline

                        RowLayout {
                            anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                            spacing: Shared.DesktopStyle.space2
                            UiIcon { text: "\u{F0349}"; size: Shared.DesktopStyle.iconSmall; color: Colors.muted }
                            TextInput {
                                id: searchInput
                                Layout.fillWidth: true
                                onTextChanged: if (root.query !== text) root.query = text
                                Connections {
                                    target: root
                                    function onQueryChanged() {
                                        if (searchInput.text !== root.query) searchInput.text = root.query
                                    }
                                }
                                color: Colors.foreground
                                selectionColor: Colors.accent
                                selectedTextColor: Colors.background
                                font.family: Colors.textFont
                                font.pixelSize: Shared.DesktopStyle.px(13)
                                verticalAlignment: TextInput.AlignVCenter
                                clip: true
                                Keys.onEscapePressed: {
                                    if (root.query !== "") root.query = ""
                                    else root.close()
                                }
                                Keys.onReturnPressed: {
                                    if (root.searchResults.length > 0) root.launchEntry(root.searchResults[0])
                                }
                                UiLabel {
                                    visible: searchInput.text === ""
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "Search applications…"
                                    color: Colors.muted
                                    font.pixelSize: Shared.DesktopStyle.px(13)
                                    wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                }
                            }
                            UiButton {
                                visible: root.query !== ""
                                subtle: true; size: "small"; glyph: "\u{F0156}"
                                Accessible.name: "Clear search"
                                onClicked: { root.query = ""; searchInput.forceActiveFocus() }
                            }
                        }
                    }

                    UiButton {
                        subtle: true; size: "small"; glyph: "\u{F003B}"; text: "Grid"
                        onClicked: { root.close(); root.openPanel("launchpad") }
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Colors.outline }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                Rectangle {
                    visible: root.query.trim() === ""
                    Layout.preferredWidth: Math.min(Shared.DesktopStyle.px(176), Math.floor(root.implicitWidth / 2))
                    Layout.fillHeight: true
                    color: Qt.alpha(Colors.surfaceRaised, 0.55)

                    ColumnLayout {
                        anchors { fill: parent; margins: Shared.DesktopStyle.space2 }
                        spacing: Shared.DesktopStyle.px(2)

                        Repeater {
                            model: root.categories
                            Rectangle {
                                id: catItem
                                required property var modelData
                                readonly property bool selected: root.activeCategory === modelData.id
                                Layout.fillWidth: true
                                implicitHeight: Shared.DesktopStyle.px(36)
                                radius: Shared.DesktopStyle.radiusControl
                                color: selected ? Colors.stateOn : catMouse.containsMouse ? Colors.stateHover : "transparent"
                                clip: true

                                Rectangle {
                                    visible: catItem.selected
                                    anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: Shared.DesktopStyle.px(6); bottomMargin: Shared.DesktopStyle.px(6) }
                                    width: Shared.DesktopStyle.px(3)
                                    radius: Shared.DesktopStyle.gapHair
                                    color: Colors.accent
                                }

                                RowLayout {
                                    anchors { fill: parent; leftMargin: Shared.DesktopStyle.space3; rightMargin: Shared.DesktopStyle.space2 }
                                    spacing: Shared.DesktopStyle.space2
                                    UiIcon {
                                        text: catItem.modelData.glyph
                                        size: Shared.DesktopStyle.iconSmall
                                        color: catItem.selected ? Colors.onText : Colors.muted
                                    }
                                    UiLabel {
                                        Layout.fillWidth: true
                                        text: catItem.modelData.title
                                        font.pixelSize: Shared.DesktopStyle.px(13)
                                        font.weight: catItem.selected ? Font.DemiBold : Font.Normal
                                        color: catItem.selected ? Colors.onText : Colors.foreground
                                        wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                    }
                                }
                                MouseArea {
                                    id: catMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.activeCategory = catItem.modelData.id
                                }
                            }
                        }
                        Item { Layout.fillHeight: true }
                    }
                }

                Rectangle { visible: root.query.trim() === ""; Layout.fillHeight: true; implicitWidth: 1; color: Colors.outline }

                ScrollView {
                    id: contentScroll
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: availableWidth

                    ColumnLayout {
                        width: contentScroll.availableWidth
                        spacing: Shared.DesktopStyle.px(2)

                        GridLayout {
                            visible: root.query.trim() !== "" || root.activeCategory === "favorites" || root.activeCategory === "all"
                            Layout.fillWidth: true
                            Layout.margins: Shared.DesktopStyle.space3
                            columns: root.query.trim() === "" && root.activeCategory === "favorites" ? 3 : 2
                            columnSpacing: Shared.DesktopStyle.space2
                            rowSpacing: Shared.DesktopStyle.space2

                            Repeater {
                                model: root.query.trim() !== "" ? root.searchResults
                                    : root.activeCategory === "favorites" ? root.favoriteEntries
                                    : root.allEntries
                                Rectangle {
                                    id: appTile
                                    required property var modelData
                                    readonly property bool isGrid: root.query.trim() === "" && root.activeCategory === "favorites"
                                    Layout.fillWidth: true
                                    implicitHeight: isGrid ? Shared.DesktopStyle.px(88) : Shared.DesktopStyle.px(44)
                                    radius: Shared.DesktopStyle.radiusControl
                                    color: tileMouse.containsMouse ? Colors.stateHover : "transparent"
                                    border.width: 1
                                    border.color: tileMouse.containsMouse ? Colors.outline : "transparent"
                                    clip: true

                                    ColumnLayout {
                                        visible: appTile.isGrid
                                        anchors { fill: parent; margins: Shared.DesktopStyle.space2 }
                                        spacing: Shared.DesktopStyle.space1
                                        Image {
                                            Layout.alignment: Qt.AlignHCenter
                                            Layout.preferredWidth: Shared.DesktopStyle.px(36)
                                            Layout.preferredHeight: Shared.DesktopStyle.px(36)
                                            source: AppIcons.icon(appTile.modelData)
                                            sourceSize: Qt.size(Shared.DesktopStyle.px(72), Shared.DesktopStyle.px(72))
                                            fillMode: Image.PreserveAspectFit
                                            smooth: true; mipmap: true
                                        }
                                        UiLabel {
                                            Layout.fillWidth: true
                                            horizontalAlignment: Text.AlignHCenter
                                            text: appTile.modelData.name || appTile.modelData.id
                                            font.pixelSize: Shared.DesktopStyle.px(12)
                                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                        }
                                    }

                                    RowLayout {
                                        visible: !appTile.isGrid
                                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                                        spacing: Shared.DesktopStyle.space2
                                        Image {
                                            Layout.preferredWidth: Shared.DesktopStyle.px(24)
                                            Layout.preferredHeight: Shared.DesktopStyle.px(24)
                                            source: AppIcons.icon(appTile.modelData)
                                            sourceSize: Qt.size(Shared.DesktopStyle.px(48), Shared.DesktopStyle.px(48))
                                            fillMode: Image.PreserveAspectFit
                                            smooth: true; mipmap: true
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 0
                                            UiLabel {
                                                Layout.fillWidth: true
                                                text: appTile.modelData.name || appTile.modelData.id
                                                font.pixelSize: Shared.DesktopStyle.px(13)
                                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                            }
                                            UiLabel {
                                                visible: text !== ""
                                                Layout.fillWidth: true
                                                text: appTile.modelData.genericName || appTile.modelData.comment || ""
                                                font.pixelSize: Shared.DesktopStyle.px(10)
                                                color: Colors.muted
                                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                            }
                                        }
                                    }

                                    MouseArea {
                                        id: tileMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: mouse => {
                                            if (mouse.button === Qt.RightButton) {
                                                PinnedApps.toggle(appTile.modelData.id)
                                            } else {
                                                root.launchEntry(appTile.modelData)
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        ColumnLayout {
                            visible: root.query.trim() === "" && (root.activeCategory === "desktopTools" || root.activeCategory === "studio" || root.activeCategory === "agents" || root.activeCategory === "places")
                            Layout.fillWidth: true
                            Layout.margins: Shared.DesktopStyle.space3
                            spacing: Shared.DesktopStyle.space1

                            Repeater {
                                model: root.activeCategory === "desktopTools" ? root.desktopActions
                                    : root.activeCategory === "studio" ? root.studioActions
                                    : root.activeCategory === "agents" ? root.agentActions
                                    : root.placeActions
                                Rectangle {
                                    id: actRow
                                    required property var modelData
                                    Layout.fillWidth: true
                                    implicitHeight: Shared.DesktopStyle.px(48)
                                    radius: Shared.DesktopStyle.radiusControl
                                    color: actMouse.containsMouse ? Colors.stateHover : "transparent"
                                    border.width: 1
                                    border.color: actMouse.containsMouse ? Colors.outline : "transparent"
                                    clip: true

                                    RowLayout {
                                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space3; rightMargin: Shared.DesktopStyle.space3 }
                                        spacing: Shared.DesktopStyle.space3
                                        UiIcon { text: actRow.modelData.glyph; size: Shared.DesktopStyle.iconMedium; color: Colors.accent }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 0
                                            UiLabel {
                                                Layout.fillWidth: true
                                                text: actRow.modelData.title
                                                font.pixelSize: Shared.DesktopStyle.px(13)
                                                font.weight: Font.DemiBold
                                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                            }
                                            UiLabel {
                                                Layout.fillWidth: true
                                                text: actRow.modelData.subtitle || ""
                                                font.pixelSize: Shared.DesktopStyle.px(11)
                                                color: Colors.muted
                                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                            }
                                        }
                                    }
                                    MouseArea {
                                        id: actMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.runCustom(actRow.modelData)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Colors.outline }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Shared.DesktopStyle.px(44)
                bottomLeftRadius: Math.max(0, frame.radius - 1)
                bottomRightRadius: Math.max(0, frame.radius - 1)
                color: Colors.surfaceRaised

                RowLayout {
                    anchors { fill: parent; leftMargin: Shared.DesktopStyle.space3; rightMargin: Shared.DesktopStyle.space3 }
                    spacing: Shared.DesktopStyle.space2

                    UiButton {
                        subtle: true; size: "small"; glyph: "\u{F0493}"; text: "Control Center"
                        onClicked: { root.close(); root.openPanel("controls") }
                    }
                    Item { Layout.fillWidth: true }
                    UiButton {
                        subtle: true; size: "small"; glyph: "\u{F033E}"; text: "Lock"
                        onClicked: root.runPower("lock", ["loginctl", "lock-session"], false)
                    }
                    UiButton {
                        subtle: true; size: "small"; glyph: "\u{F0904}"; text: "Sleep"
                        onClicked: root.runPower("sleep", ["systemctl", "suspend"], false)
                    }
                    UiButton {
                        subtle: true; size: "small"; glyph: "\u{F0709}"
                        text: root.armedPower === "reboot" ? "Confirm?" : "Restart"
                        selected: root.armedPower === "reboot"
                        onClicked: root.runPower("reboot", ["systemctl", "reboot"], true)
                    }
                    UiButton {
                        subtle: true; size: "small"; glyph: "\u{F0425}"
                        text: root.armedPower === "poweroff" ? "Confirm?" : "Shut down"
                        selected: root.armedPower === "poweroff"
                        onClicked: root.runPower("poweroff", ["systemctl", "poweroff"], true)
                    }
                }
            }
        }
    }
}
