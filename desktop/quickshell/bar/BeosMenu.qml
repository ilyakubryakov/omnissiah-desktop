pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import "../shared" as Shared
import "BeosLogic.js" as Beos
import "DockLogic.js" as Dock

PanelWindow {
    id: root
    required property var barWindow
    property var triggerItem: null
    signal openPanel(string page)
    signal openTool(string tool)
    signal openReplicant(string id)

    property bool opened: false
    property string activeSubmenu: ""
    property real submenuAnchorY: 0
    property string query: ""
    property string armedPower: ""

    Connections {
        target: PopupState
        function onCurrentChanged() {
            if (PopupState.current && root.opened) root.close()
        }
        function onPanelPressed(source) {
            if (root.opened && source !== root.triggerItem) root.close()
        }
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
        activeSubmenu = ""
        submenuAnchorY = 0
        armedPower = ""
        opened = true
        Qt.callLater(() => searchField.forceActiveFocus())
    }
    function close() {
        opened = false
        activeSubmenu = ""
        armedPower = ""
    }
    function toggle() {
        if (opened) close()
        else open()
    }

    readonly property string barEdge: barWindow ? barWindow.edge : "right"
    readonly property string edge: barWindow ? (barWindow.popupEdge || barWindow.edge) : "right"
    readonly property bool sideBar: edge === "left" || edge === "right"
    readonly property int clearance: barWindow ? barWindow.popupClearance : Shared.DesktopStyle.px(212)
    readonly property int screenWidth: screen ? screen.width : Shared.DesktopStyle.px(1920)
    readonly property int availableWidth: Math.max(1,
        screenWidth - (sideBar ? clearance : 0) - 2 * Shared.DesktopStyle.space1)
    readonly property bool stackSubmenu: availableWidth < Shared.DesktopStyle.px(248) + Shared.DesktopStyle.px(120)
    readonly property int primaryWidth: Math.min(Shared.DesktopStyle.px(248), availableWidth)
    readonly property int submenuWidth: stackSubmenu ? primaryWidth
        : Math.min(Shared.DesktopStyle.px(272), availableWidth - primaryWidth)
    readonly property bool isLight: Colors.luminance(Colors.background) > 0.5
    readonly property bool beveled: ShellLayout.beosSurface === "bevel"
    readonly property color bevelDark: isLight
        ? Colors.mix(Colors.outline, Colors.shadow, 0.35)
        : Colors.mix(Colors.darkBackground, Colors.shadow, 0.85)
    readonly property color bevelSurface: {
        if (!beveled) return Colors.surface
        if (isLight) return Colors.mix(Colors.surface, Colors.darkBackground, 0.28)
        const base = Colors.mix(Colors.surface, Colors.surfaceRaised, 0.55)
        if (Colors.contrast(base, bevelDark) >= 1.32) return base
        for (let i = 1; i <= 24; i++) {
            const cand = Colors.mix(base, Colors.foreground, i * 0.005)
            if (Colors.contrast(cand, bevelDark) >= 1.32) return cand
        }
        return Colors.mix(base, Colors.foreground, 0.12)
    }
    readonly property color bevelLight: {
        if (isLight) return Qt.lighter(Colors.surface, 1.2)
        for (let i = 0; i <= 19; i++) {
            const cand = Colors.mix(bevelSurface, Colors.bright, Math.min(1.0, 0.25 + i * 0.04))
            if (Colors.contrast(cand, bevelSurface) >= 1.38) return cand
        }
        return Colors.mix(bevelSurface, Colors.bright, 1.0)
    }
    readonly property color bevelMuted: Colors.firstLegible([Colors.muted, Colors.mix(Colors.muted, Colors.foreground, 0.5), Colors.foreground], bevelSurface)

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
        return out.slice(0, 24).map(r => r.entry)
    }

    readonly property var favoriteEntries: {
        const pins = PinnedApps.visibleIds || []
        const map = AppIcons.apps || {}
        const out = []
        for (let i = 0; i < pins.length; i++) if (map[pins[i]]) out.push(map[pins[i]])
        return out
    }

    readonly property var appCategories: ["Coding", "Internet", "Music & Media", "Office", "Design", "Gaming", "System & Utilities"]

    function entriesInCategory(cat) {
        return allEntries.filter(e => Beos.categoryOf(e) === cat)
    }

    readonly property var desktopTools: [
        { title: "Files", glyph: "\u{F024B}", cmd: ["oninix-app", "luciole"] },
        { title: "Control Center", glyph: "\u{F0493}", action: () => root.openPanel("controls") },
        { title: "Notebook & Meetings", glyph: "\u{F03EB}", action: () => root.openPanel("notebook") },
        { title: "Launchpad Grid", glyph: "\u{F003B}", action: () => root.openPanel("launchpad") },
        { title: "Shelf Drop Zone", glyph: "\u{F0C3F}", action: () => DesktopData.shelfToggleRequested() },
        { title: "Notifications", glyph: "\u{F009A}", action: () => DesktopData.notificationsToggleRequested() },
        { title: "Doctor & Updates", glyph: "\u{F1663}", action: () => root.openReplicant("care") },
        { title: "Pulse & Resources", glyph: "\u{F035B}", action: () => root.openReplicant("pulse") },
        { title: "Weather Forecast", glyph: "\u{F0595}", action: () => root.openReplicant("weather") },
        { title: "Media Controls", glyph: "\u{F03E4}", action: () => root.openReplicant("media") },
        { title: "Desktop Tools", glyph: "\u{F1064}", action: () => root.openReplicant("tools") },
        { title: "Clipboard History", glyph: "\u{F014C}", action: () => root.openTool("clipboard") },
        { title: "Windows Overview", glyph: "\u{F056E}", action: () => root.openTool("overview") },
        { title: "Frame Times", glyph: "\u{F012A}", cmd: ["oninix-app", "kitty", "--hold", "-e", "oninix-frametimes", "list"] }
    ]

    readonly property var studioItems: [
        { title: "Normal Mode", glyph: "\u{F01DF}", action: () => DesktopData.act("mode", ["normal"]) },
        { title: "Work Mode", glyph: "\u{F00D6}", action: () => DesktopData.act("mode", ["work"]) },
        { title: "Call Mode", glyph: "\u{F03F2}", action: () => DesktopData.act("mode", ["call"]) },
        { title: "Game Mode", glyph: "\u{F0298}", action: () => DesktopData.act("mode", ["game"]) },
        { title: "Recording Mode", glyph: "\u{F075A}", action: () => DesktopData.act("mode", ["music"]) },
        { title: "Soundcheck", glyph: "\u{F147D}", cmd: ["oninix-app", "kitty", "--hold", "-e", "oninix-soundcheck"] },
        { title: "Audio Settings", glyph: "\u{F057E}", action: () => root.openPanel("audio") }
    ]

    readonly property var desktopItems: [
        { title: "Deskbar & Replicants", glyph: "\u{F056E}", action: () => root.openPanel("panels") },
        { title: "Themes & Appearance", glyph: "\u{F03D8}", action: () => root.openPanel("appearance") },
        { title: "Change Wallpaper…", glyph: "\u{F02E9}", action: () => root.openPanel("wallpaper") },
        { title: "Display Settings", glyph: "\u{F0379}", action: () => root.openPanel("displays") },
        { title: "System & Updates", glyph: "\u{F06B0}", action: () => root.openPanel("system") },
        { title: "Agents & Budgets", glyph: "\u{F0674}", action: () => root.openPanel("agents") },
        { title: "Show Desktop", glyph: "\u{F01DF}", cmd: ["hyprctl", "eval", "require(\"minimize\").toggle_desktop()"] }
    ]

    function runItem(item) {
        root.close()
        Qt.callLater(() => {
            if (item.action) item.action()
            else if (item.cmd) Quickshell.execDetached(item.cmd)
        })
    }

    function launchEntry(entry) {
        if (!entry) return
        root.close()
        Qt.callLater(() => PinnedApps.start(entry.id))
    }

    function runPower(id, cmd, confirm) {
        if (confirm && armedPower !== id) {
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
    WlrLayershell.namespace: "oninix-beos-menu"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    color: "transparent"

    readonly property bool openLeftOfBar: barEdge === "right"
    readonly property bool hasSubmenu: query.trim() === "" && activeSubmenu !== ""
    readonly property int maxMenuHeight: Math.max(Shared.DesktopStyle.px(320), (screen ? screen.height : 1080) - clearance - Shared.DesktopStyle.px(24))
    readonly property int searchContentHeight: Shared.DesktopStyle.px(44) + (searchResults.length > 0 ? searchResults.length * Shared.DesktopStyle.px(28) : Shared.DesktopStyle.px(32))
    readonly property int primaryHeight: Math.min(maxMenuHeight, query.trim() !== "" ? Math.max(Shared.DesktopStyle.px(120), Math.min(Shared.DesktopStyle.px(460), searchContentHeight)) : (primaryCol.implicitHeight + Shared.DesktopStyle.px(12)))
    readonly property int submenuHeight: hasSubmenu ? Math.min(stackSubmenu ? Math.max(Shared.DesktopStyle.px(96), maxMenuHeight - primaryHeight) : maxMenuHeight,
        Math.max(Shared.DesktopStyle.px(96), subCol.implicitHeight + Shared.DesktopStyle.px(12))) : 0
    readonly property int submenuTopOffset: hasSubmenu && !stackSubmenu ? Math.max(0, Math.min(Math.max(0, maxMenuHeight - submenuHeight), Math.round(submenuAnchorY))) : 0
    readonly property int submenuBottomOffset: hasSubmenu && !stackSubmenu ? Math.max(0, Math.min(Math.max(0, maxMenuHeight - submenuHeight), Math.round(primaryHeight - submenuAnchorY - submenuHeight))) : 0
    anchors {
        top: edge !== "bottom"
        bottom: edge === "bottom"
        right: openLeftOfBar
        left: !openLeftOfBar
    }
    margins {
        top: edge === "top" ? clearance + Shared.DesktopStyle.space1 : (edge === "bottom" ? 0 : Shared.DesktopStyle.space1)
        bottom: edge === "bottom" ? clearance + Shared.DesktopStyle.space1 : 0
        right: openLeftOfBar ? (sideBar ? clearance : 0) + Shared.DesktopStyle.space1 : 0
        left: edge === "left" ? clearance + Shared.DesktopStyle.space1 : (openLeftOfBar ? 0 : Shared.DesktopStyle.space1)
    }
    implicitWidth: Math.min(availableWidth, primaryWidth + (hasSubmenu && !stackSubmenu ? submenuWidth : 0))
    implicitHeight: hasSubmenu && stackSubmenu ? Math.min(maxMenuHeight, primaryHeight + submenuHeight)
        : hasSubmenu ? Math.min(maxMenuHeight, Math.max(primaryHeight, edge === "bottom" ? (submenuHeight + submenuBottomOffset) : (submenuTopOffset + submenuHeight))) : primaryHeight

    Variants {
        model: root.opened && !(root.barWindow && root.barWindow.fullscreen) && !Shared.StationMode.gaming
            ? Quickshell.screens : []
        PanelWindow {
            id: menuCatcher
            required property var modelData
            readonly property var dockEntry: ShellLayout.dockClearances[modelData.name]
            readonly property var dockOwner: dockEntry?.owner
            readonly property var dockHole: Dock.catcherInputRect(
                dockOwner?.edge ?? dockEntry?.edge, width, height, 0,
                dockOwner?.width ?? 0, dockOwner?.deskbarInput)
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
                    x: menuCatcher.dockHole.x; y: menuCatcher.dockHole.y
                    width: menuCatcher.dockHole.width; height: menuCatcher.dockHole.height
                }
            }
            MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onPressed: root.close() }
        }
    }

    MouseArea {
        anchors.fill: parent
        onClicked: root.close()
    }

    GridLayout {
        id: menuRowWrap
        anchors.fill: parent
        columns: root.stackSubmenu ? 1 : 2
        columnSpacing: -1
        rowSpacing: -1
        layoutDirection: root.openLeftOfBar ? Qt.RightToLeft : Qt.LeftToRight

        Rectangle {
            id: primaryPane
            Layout.preferredWidth: root.primaryWidth
            Layout.preferredHeight: root.primaryHeight
            Layout.alignment: root.edge === "bottom" ? Qt.AlignBottom : Qt.AlignTop
            radius: 0
            color: root.bevelSurface
            border.width: 1
            border.color: Colors.windowOutline
            clip: true

            MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
            Keys.onEscapePressed: root.close()

            Rectangle { visible: root.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: root.bevelLight; opacity: 0.65 }
            Rectangle { visible: root.beveled; anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: root.bevelLight; opacity: 0.55 }
            Rectangle { visible: root.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: root.bevelDark; opacity: 0.65 }
            Rectangle { visible: root.beveled; anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: root.bevelDark; opacity: 0.55 }

            ColumnLayout {
                id: primaryCol
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.px(6) }
                height: root.query.trim() !== "" ? parent.height - Shared.DesktopStyle.px(12) : implicitHeight
                spacing: Shared.DesktopStyle.px(2)

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(28)
                    radius: 0
                    color: Colors.background
                    border.width: 1
                    border.color: searchField.activeFocus ? Colors.accent : Colors.outline

                    RowLayout {
                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                        spacing: Shared.DesktopStyle.space2
                        UiIcon { text: "\u{F0349}"; size: Shared.DesktopStyle.iconSmall; color: Colors.muted }
                        TextInput {
                            id: searchField
                            Layout.fillWidth: true
                            onTextChanged: if (root.query !== text) root.query = text
                            Connections {
                                target: root
                                function onQueryChanged() {
                                    if (searchField.text !== root.query) searchField.text = root.query
                                }
                            }
                            color: Colors.foreground
                            selectionColor: Colors.accent
                            selectedTextColor: Colors.background
                            font.family: Colors.textFont
                            font.pixelSize: Shared.DesktopStyle.px(12)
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
                                visible: searchField.text === ""
                                anchors.verticalCenter: parent.verticalCenter
                                text: "Find applications…"
                                color: Colors.muted
                                font.pixelSize: Shared.DesktopStyle.px(12)
                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                            }
                        }
                    }
                }

                ScrollView {
                    visible: root.query.trim() !== ""
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: availableWidth

                    ColumnLayout {
                        id: searchListCol
                        width: parent.width
                        spacing: Shared.DesktopStyle.px(2)
                        UiLabel {
                            visible: root.query.trim() !== "" && root.searchResults.length === 0
                            Layout.fillWidth: true
                            Layout.topMargin: Shared.DesktopStyle.space2
                            horizontalAlignment: Text.AlignHCenter
                            text: "No matching applications"
                            font.pixelSize: Shared.DesktopStyle.px(12)
                            color: root.bevelMuted
                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                        }
                        Repeater {
                            model: root.searchResults
                            Rectangle {
                                id: resRow
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: Shared.DesktopStyle.px(26)
                                radius: 0
                                color: resHit.containsMouse ? Colors.stateOn : "transparent"
                                clip: true
                                RowLayout {
                                    anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                                    spacing: Shared.DesktopStyle.space2
                                    Image {
                                        Layout.preferredWidth: Shared.DesktopStyle.px(16); Layout.preferredHeight: Shared.DesktopStyle.px(16)
                                        source: AppIcons.icon(resRow.modelData)
                                        sourceSize: Qt.size(Shared.DesktopStyle.px(32), Shared.DesktopStyle.px(32))
                                        fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true
                                    }
                                    UiLabel {
                                        Layout.fillWidth: true
                                        text: resRow.modelData.name || resRow.modelData.id
                                        font.pixelSize: Shared.DesktopStyle.px(12)
                                        color: resHit.containsMouse ? Colors.onText : Colors.foreground
                                        wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                    }
                                }
                                MouseArea {
                                    id: resHit
                                    anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: root.launchEntry(resRow.modelData)
                                }
                            }
                        }
                    }
                }

                ColumnLayout {
                    visible: root.query.trim() === ""
                    Layout.fillWidth: true
                    spacing: Shared.DesktopStyle.px(1)

                    component MenuRow: Rectangle {
                        id: mr
                        property string glyph: ""
                        property string title: ""
                        property string submenuId: ""
                        property color tone: Colors.foreground
                        signal triggered()
                        readonly property bool active: submenuId !== "" && root.activeSubmenu === submenuId
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(26)
                        radius: 0
                        color: active ? Colors.stateOn : mrHit.containsMouse ? Colors.stateHover : "transparent"
                        clip: true

                        RowLayout {
                            anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                            spacing: Shared.DesktopStyle.space2
                            UiIcon { text: mr.glyph; size: Shared.DesktopStyle.iconSmall; color: mr.active ? Colors.onText : mr.tone }
                            UiLabel {
                                Layout.fillWidth: true
                                text: mr.title
                                font.pixelSize: Shared.DesktopStyle.px(12)
                                font.weight: mr.active ? Font.DemiBold : Font.Normal
                                color: mr.active ? Colors.onText : Colors.foreground
                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                            }
                            UiIcon {
                                visible: mr.submenuId !== ""
                                text: root.openLeftOfBar ? "\u{F0141}" : "\u{F0142}"
                                size: Shared.DesktopStyle.px(13)
                                color: mr.active ? Colors.onText : root.bevelMuted
                            }
                        }
                        MouseArea {
                            id: mrHit
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onEntered: if (mr.submenuId !== "") {
                                root.submenuAnchorY = Math.max(0, mr.mapToItem(primaryPane, 0, 0).y)
                                root.activeSubmenu = mr.submenuId
                            }
                            onClicked: {
                                if (mr.submenuId !== "") {
                                    root.submenuAnchorY = Math.max(0, mr.mapToItem(primaryPane, 0, 0).y)
                                    root.activeSubmenu = mr.submenuId
                                } else mr.triggered()
                            }
                        }
                    }

                    component MenuGroove: Item {
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(6)
                        Rectangle { anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter } height: 1; color: Colors.outline }
                        Rectangle { visible: root.beveled; anchors { left: parent.left; right: parent.right; top: parent.verticalCenter; topMargin: 1 } height: 1; color: root.bevelLight; opacity: 0.45 }
                    }

                    MenuRow { glyph: "\u{F04CE}"; title: "Favorites"; submenuId: "favorites"; tone: Colors.accent }
                    MenuRow { glyph: "\u{F003B}"; title: "Applications"; submenuId: "applications"; tone: Colors.accent }
                    MenuGroove {}
                    MenuRow { glyph: "\u{F0493}"; title: "Desktop Tools"; submenuId: "desktopTools"; tone: Colors.cyan }
                    MenuRow { glyph: "\u{F075A}"; title: "Studio & Modes"; submenuId: "studio"; tone: Colors.magenta }
                    MenuRow { glyph: "\u{F03D8}"; title: "Desktop & Look"; submenuId: "desktop"; tone: Colors.foreground }
                    MenuGroove {}
                    MenuRow { glyph: "\u{F03EB}"; title: "Notebook"; tone: MeetingsData.active ? Colors.red : Colors.accent; onTriggered: { root.close(); root.openPanel("notebook") } }
                    MenuRow { glyph: "\u{F0C3F}"; title: "Shelf"; tone: Colors.accent; onTriggered: { root.close(); DesktopData.shelfToggleRequested() } }

                    MenuGroove {}

                    MenuRow { glyph: "\u{F033E}"; title: "Lock Screen"; tone: Colors.accent; onTriggered: root.runPower("lock", ["loginctl", "lock-session"], false) }
                    MenuRow { glyph: "\u{F0904}"; title: "Sleep"; tone: Colors.cyan; onTriggered: root.runPower("sleep", ["systemctl", "suspend"], false) }
                    MenuRow {
                        glyph: "\u{F0709}"
                        title: root.armedPower === "reboot" ? "Click again to Restart" : "Restart"
                        tone: Colors.yellow
                        onTriggered: root.runPower("reboot", ["systemctl", "reboot"], true)
                    }
                    MenuRow {
                        glyph: "\u{F061A}"
                        title: root.armedPower === "uefi" ? "Confirm UEFI reboot" : "Reboot to UEFI"
                        tone: Colors.blue
                        onTriggered: root.runPower("uefi", ["systemctl", "reboot", "--firmware-setup"], true)
                    }
                    MenuRow {
                        glyph: "\u{F0425}"
                        title: root.armedPower === "poweroff" ? "Click again to Shut down" : "Shut down"
                        tone: Colors.red
                        onTriggered: root.runPower("poweroff", ["systemctl", "poweroff"], true)
                    }
                }
            }
        }

        Rectangle {
            id: submenuPane
            visible: root.hasSubmenu
            Layout.preferredWidth: root.submenuWidth
            Layout.preferredHeight: root.submenuHeight
            Layout.alignment: root.edge === "bottom" ? Qt.AlignBottom : Qt.AlignTop
            Layout.topMargin: root.edge === "bottom" ? 0 : root.submenuTopOffset
            Layout.bottomMargin: root.edge === "bottom" ? root.submenuBottomOffset : 0
            radius: 0
            color: root.bevelSurface
            border.width: 1
            border.color: Colors.windowOutline
            clip: true

            MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
            Rectangle { visible: root.beveled; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 } height: 1; color: root.bevelLight; opacity: 0.65 }
            Rectangle { visible: root.beveled; anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: root.bevelLight; opacity: 0.55 }
            Rectangle { visible: root.beveled; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: 1; color: root.bevelDark; opacity: 0.65 }
            Rectangle { visible: root.beveled; anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 1 } width: 1; color: root.bevelDark; opacity: 0.55 }

            ScrollView {
                id: subScroll
                anchors { fill: parent; margins: Shared.DesktopStyle.px(5) }
                clip: true
                contentWidth: availableWidth

                ColumnLayout {
                    id: subCol
                    width: subScroll.availableWidth
                    spacing: Shared.DesktopStyle.px(1)

                    Repeater {
                        model: root.activeSubmenu === "favorites" ? root.favoriteEntries : []
                        Rectangle {
                            id: favRow
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: Shared.DesktopStyle.px(28)
                            radius: 0
                            color: favHit.containsMouse ? Colors.stateOn : "transparent"
                            clip: true
                            RowLayout {
                                anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                                spacing: Shared.DesktopStyle.space2
                                Image {
                                    Layout.preferredWidth: Shared.DesktopStyle.px(16); Layout.preferredHeight: Shared.DesktopStyle.px(16)
                                    source: AppIcons.icon(favRow.modelData)
                                    sourceSize: Qt.size(Shared.DesktopStyle.px(32), Shared.DesktopStyle.px(32))
                                    fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true
                                }
                                UiLabel {
                                    Layout.fillWidth: true
                                    text: favRow.modelData.name || favRow.modelData.id
                                    font.pixelSize: Shared.DesktopStyle.px(12)
                                    color: favHit.containsMouse ? Colors.onText : Colors.foreground
                                    wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                }
                            }
                            MouseArea {
                                id: favHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: root.launchEntry(favRow.modelData)
                            }
                        }
                    }

                    Repeater {
                        model: root.activeSubmenu === "applications" ? root.appCategories : []
                        ColumnLayout {
                            id: catBlock
                            required property string modelData
                            readonly property var entries: root.entriesInCategory(modelData)
                            visible: entries.length > 0
                            Layout.fillWidth: true
                            spacing: Shared.DesktopStyle.px(1)

                            UiLabel {
                                Layout.fillWidth: true
                                Layout.topMargin: Shared.DesktopStyle.space1
                                Layout.leftMargin: Shared.DesktopStyle.space2
                                text: catBlock.modelData
                                font.pixelSize: Shared.DesktopStyle.px(11)
                                font.weight: Font.DemiBold
                                color: Colors.accent
                                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                            }
                            Repeater {
                                model: catBlock.entries
                                Rectangle {
                                    id: appRow
                                    required property var modelData
                                    Layout.fillWidth: true
                                    implicitHeight: Shared.DesktopStyle.px(24)
                                    radius: 0
                                    color: appHit.containsMouse ? Colors.stateOn : "transparent"
                                    clip: true
                                    RowLayout {
                                        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                                        spacing: Shared.DesktopStyle.space2
                                        Image {
                                            Layout.preferredWidth: Shared.DesktopStyle.px(16); Layout.preferredHeight: Shared.DesktopStyle.px(16)
                                            source: AppIcons.icon(appRow.modelData)
                                            sourceSize: Qt.size(Shared.DesktopStyle.px(32), Shared.DesktopStyle.px(32))
                                            fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true
                                        }
                                        UiLabel {
                                            Layout.fillWidth: true
                                            text: appRow.modelData.name || appRow.modelData.id
                                            font.pixelSize: Shared.DesktopStyle.px(12)
                                            color: appHit.containsMouse ? Colors.onText : Colors.foreground
                                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                        }
                                    }
                                    MouseArea {
                                        id: appHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: root.launchEntry(appRow.modelData)
                                    }
                                }
                            }
                        }
                    }

                    Repeater {
                        model: root.activeSubmenu === "desktopTools" ? root.desktopTools
                            : root.activeSubmenu === "studio" ? root.studioItems
                            : root.activeSubmenu === "desktop" ? root.desktopItems : []
                        Rectangle {
                            id: subActRow
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: Shared.DesktopStyle.px(26)
                            radius: 0
                            color: subActHit.containsMouse ? Colors.stateOn : "transparent"
                            clip: true
                            RowLayout {
                                anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
                                spacing: Shared.DesktopStyle.space2
                                UiIcon { text: subActRow.modelData.glyph; size: Shared.DesktopStyle.iconSmall; color: subActHit.containsMouse ? Colors.onText : Colors.accent }
                                UiLabel {
                                    Layout.fillWidth: true
                                    text: subActRow.modelData.title
                                    font.pixelSize: Shared.DesktopStyle.px(12)
                                    color: subActHit.containsMouse ? Colors.onText : Colors.foreground
                                    wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                                }
                            }
                            MouseArea {
                                id: subActHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: root.runItem(subActRow.modelData)
                            }
                        }
                    }
                }
            }
        }
    }
}
