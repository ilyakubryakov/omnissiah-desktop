pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "SettingsCatalog.js" as Catalog
import "PanelInput.js" as InputLogic

FloatingWindow {
    id: root
    readonly property bool laptop: Quickshell.env("ONINIX_LAPTOP") === "1"
    title: "Control Station"
    property var cal: null
    signal calendarRequested()
    signal guideRequested()
    signal toolRequested(string tool)
    property bool opened: false
    property bool openingFromKey: false
    readonly property bool gaming: Shared.StationMode.gaming
    onGamingChanged: if (gaming) close(true)
    property string page: "controls"
    property string section: "network"
    property string appearanceSection: "themes"
    property var scrollPositions: ({})
    property var history: []
    readonly property var matchingPages: InputLogic.currentFirst(Catalog.search(search.text, root.laptop), section, search.text)
    property int searchIndex: -1
    onMatchingPagesChanged: searchIndex = search.text && matchingPages.length ? 0 : -1
    function back() {
        if (!history.length) return
        const destination = history[history.length - 1]
        history = history.slice(0, -1)
        search.clear()
        choose(destination, "", true)
    }
    function navigate(step) {
        searchIndex = InputLogic.nextEnabled(matchingPages, searchIndex, step)
        const entry = navRepeater.itemAt(searchIndex)
        if (!entry || !navigation.contentItem) return
        const top = entry.mapToItem(navigation.contentItem.contentItem, 0, 0).y
        const view = navigation.contentItem
        if (top < view.contentY) view.contentY = top
        else if (top + entry.height > view.contentY + view.height)
            view.contentY = Math.max(0, top + entry.height - view.height)
    }
    property string requiredStyle: ""
    property string focusText: ""
    property real highlightY: -1
    function pageMeta(key) {
        if (key === "widgetLibrary")
            return {id: "widgetLibrary", group: "personal", tone: "cyan", title: "Widgets", glyph: "\u{F072C}"}
        return Catalog.page(key)
    }
    readonly property int navigationWidth: Math.max(Shared.DesktopStyle.px(198),
        Math.ceil(Math.max(...Catalog.pages.map(page => navigationMetrics.advanceWidth(page.title))))
        + Shared.DesktopStyle.iconLarge + Shared.DesktopStyle.space8 + 2 * Shared.DesktopStyle.space2)
    screen: Shared.Screens.main
    visible: Shared.Screens.main !== null && opened && !gaming
    implicitWidth: Math.min(Shared.DesktopStyle.px(1080), screen ? screen.width - Shared.DesktopStyle.px(40) : Shared.DesktopStyle.px(1080))
    implicitHeight: Math.min(Shared.DesktopStyle.px(900), screen ? screen.height - Shared.DesktopStyle.px(80) : Shared.DesktopStyle.px(900))
    minimumSize: Qt.size(Math.min(Shared.DesktopStyle.px(760), implicitWidth), Math.min(Shared.DesktopStyle.px(560), implicitHeight))
    color: "transparent"
    onClosed: root.close(true)
    FontMetrics {
        id: navigationMetrics
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.fontSize
        font.weight: Font.DemiBold
    }
    function remember() {
        const next = Object.assign({}, scrollPositions)
        next[section] = section === "panels" && pageLoader.item?.panelTab !== "layout" ? 0 : scroll.ScrollBar.vertical.position
        scrollPositions = next
        ShellPrefs.send("ui", {last: section, scroll: next})
    }
    function choose(key, target, returning) {
        if (key === "session" && target === "Shelf") { DesktopData.shelfToggleRequested(); return }
        if (key === "guide") { openGuide(); return }
        const resolved = pageMeta(key).id
        if (opened) {
            remember()
            if (!returning && resolved !== section) history = history.slice(-31).concat([section])
        }
        section = resolved
        if (["themes", "panels", "apps"].includes(section)) {
            page = "appearance"; appearanceSection = section
        } else if (["calendars", "modes", "notifications", "widgetLibrary"].includes(section)) page = section
        else { page = "controls"; DesktopData.controlTab = section }
        DesktopData.page = page; CalendarAccounts.opened = page === "calendars"
        requiredStyle = section === "panels" && typeof Catalog.styleHint === "function"
            ? Catalog.styleHint(target, ShellLayout.layout) : ""
        const gallery = {"Desktop widgets": "Widget gallery", "Desktop cards": "Widget gallery",
            "Show Today card": "Meeting agenda", "Show agent office": "Agent office", "Show music visualizer": "Visualizer"}
        focusText = section === "panels" && Object.prototype.hasOwnProperty.call(gallery, target) ? gallery[target] : requiredStyle ? "Desktop style"
            : target === "Panel widgets" && ShellLayout.isBeos ? "Deskbar replicants" : target || ""
        highlightY = -1; restoreScroll.restart()
        DesktopData.refresh()
    }
    function show(which, focusTarget, withoutMotion) {
        if (gaming) return
        if (which === "session" && focusTarget === "Shelf") { DesktopData.shelfToggleRequested(); return }
        if (which === "guide") { openGuide(); return }
        if (which === "notifications") { DesktopData.notificationsRequested(); return }
        if (!opened) { history = []; search.clear() }
        PopupState.close()
        let key = which === "controls" ? (DesktopData.controlTab || ShellPrefs.ui.last || "network") : which === "appearance" ? "themes"
            : which === "notification-settings" ? "notifications" : which
        const target = which === "wallpaper" ? "Wallpaper" : which === "widgets" ? "Panel widgets" : focusTarget
        if (which === "wallpaper") key = "themes"
        if (which === "widgets") key = "panels"
        openingFromKey = !!withoutMotion
        if (openingFromKey) { pageEnter.stop(); pageLoader.entrance = 1 }
        choose(key, target)
        openingFromKey = false
        opened = true; DesktopData.open = true; DesktopData.refresh(); DesktopData.error = ""
        Hypr.refresh(); body.forceActiveFocus()
        const client = Hypr.clients.find(c => c.class === "org.quickshell" && Hypr.title(c) === root.title)
        if (client) Minimized.show(client)
    }
    function close(withoutMotion) {
        if (!opened) return
        remember(); ShellPrefs.editingPanels = false; opened = false; DesktopData.open = false; DesktopData.controlTab = ""
        DesktopData.clips = []; CalendarAccounts.opened = false
    }
    function toggle(which, withoutMotion) {
        if (opened && Hypr.active.class === "org.quickshell" && Hypr.active.title === title) close(withoutMotion)
        else show(which, "", withoutMotion)
    }
    function openGuide() { close(); guideRequested() }
    Connections { target: ShellLayout; function onLayoutChanged() { root.requiredStyle = "" } }
    function findLabel(item, text) {
        if (!item) return null
        if (typeof item.text === "string" && item.text.toLowerCase().includes(text.toLowerCase()) && item.visible) return item
        for (const child of (item.children || [])) { const found = findLabel(child, text); if (found) return found }
        return null
    }
    Timer {
        id: restoreScroll; interval: 160
        onTriggered: {
            if (root.page === "widgetLibrary" && pageLoader.item?.draft) {
                scroll.contentItem.contentY = 0
                return
            }
            if (root.focusText) {
                if (pageLoader.item && pageLoader.item.reveal && pageLoader.item.reveal(root.focusText)) { restart(); return }
                const label = root.findLabel(pageLoader.item, root.focusText)
                if (label) {
                    root.highlightY = Math.max(0, label.mapToItem(pageLoader, 0, 0).y - Shared.DesktopStyle.px(8))
                    scroll.ScrollBar.vertical.position = Math.max(0, Math.min(1 - scroll.ScrollBar.vertical.size, root.highlightY / Math.max(1, pageLoader.height)))
                    highlightDelay.restart()
                }
            } else scroll.ScrollBar.vertical.position = Math.max(0, Math.min(1 - scroll.ScrollBar.vertical.size, root.scrollPositions[root.section] || 0))
        }
    }
    Timer { id: highlightDelay; interval: 2000; onTriggered: root.highlightY = -1 }
    IpcHandler {
        target: "desktop"
        function toggle(page: string): void {
            if (page === "controls" && PopupState.withoutMotion(() => ControlCenterState.toggle())) return
            if (page === "notifications") { PopupState.withoutMotion(() => DesktopData.notificationsToggleRequested()); return }
            if (page === "overview" || page === "clipboard") { root.close(true); root.toolRequested(page); return }
            root.toggle(page === "settings" ? "controls" : page, true)
        }
        function close(): void { root.close(true) }
        function control(tab: string): void { root.show(tab, "", true) }
    }
    Connections { target: ShellPrefs; function onReady() { root.scrollPositions = ShellPrefs.ui.scroll || ({}) } function onChanged() { if (root.opened && root.page === "appearance") DesktopData.readAppearance() } }
    Connections { target: PinnedApps; function onSettingsRequested() { root.show("apps") } }
    Connections {
        target: DesktopData
        function onControlTabChanged() {
            if (root.opened && root.page === "controls" && root.section !== DesktopData.controlTab) root.choose(DesktopData.controlTab)
        }
    }
    FocusScope {
        id: body; anchors.fill: parent
        Keys.onEscapePressed: { if (search.text) search.clear(); else root.close() }
        Keys.onPressed: event => {
            if (root.opened && event.key === Qt.Key_Left && event.modifiers === Qt.AltModifier && root.history.length) {
                root.back()
                event.accepted = true
            } else if (root.opened && event.key === Qt.Key_F && (event.modifiers & Qt.ControlModifier)) {
                search.forceActiveFocus()
                event.accepted = true
            }
        }
        Rectangle {
            anchors.fill: parent
            radius: Shared.DesktopStyle.radiusWindow
            color: Colors.surface
            border.pixelAligned: false
            border.width: Shared.DesktopStyle.windowStroke(Screen.name, Screen.devicePixelRatio)
            border.color: Colors.windowOutline
        }
        ColumnLayout {
            anchors.fill: parent; anchors.margins: Shared.DesktopStyle.space4; spacing: Shared.DesktopStyle.space4
            RowLayout {
                Layout.fillWidth: true; spacing: Shared.DesktopStyle.space4
                Item {
                    Layout.preferredWidth: root.navigationWidth; Layout.preferredHeight: Shared.DesktopStyle.px(44)
                    BrandEmblem {
                        y: Shared.DesktopStyle.px(2)
                        size: Shared.DesktopStyle.px(40)
                        monochrome: false
                        badge: true
                    }
                    UiLabel { x: Shared.DesktopStyle.px(54); anchors.verticalCenter: parent.verticalCenter; text: "Control Station"; font.pixelSize: Shared.DesktopStyle.textLabel; font.weight: Font.DemiBold }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.SizeAllCursor; onPressed: root.startSystemMove() }
                }
                UiButton {
                    visible: root.history.length > 0
                    subtle: true
                    glyph: "\u{F0141}"
                    Accessible.name: "Back (Alt+Left)"
                    onClicked: root.back()
                }
                TextField {
                    id: search; Layout.fillWidth: true; placeholderText: "Find a setting…   Ctrl+F"
                    color: Colors.foreground; placeholderTextColor: Colors.muted; selectByMouse: true
                    implicitHeight: Shared.DesktopStyle.controlHeight
                    leftPadding: Shared.DesktopStyle.controlPadding; rightPadding: Shared.DesktopStyle.controlPadding
                    font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.fontSize
                    background: Rectangle { radius: Shared.DesktopStyle.radiusControl; color: Colors.surfaceRaised; border.color: search.activeFocus ? Colors.accent : Colors.outline; border.width: Shared.DesktopStyle.stroke }
                    Keys.onDownPressed: root.navigate(1)
                    Keys.onUpPressed: root.navigate(-1)
                    Keys.onPressed: event => {
                        if (!event.isAutoRepeat && event.modifiers === Qt.NoModifier && !text && root.history.length && [Qt.Key_Backspace, Qt.Key_Left].includes(event.key)) {
                            root.back()
                            event.accepted = true
                        }
                    }
                    onAccepted: {
                        const destination = root.matchingPages[root.searchIndex]
                        if (!destination) return
                        const hits = Catalog.matches(text, destination.id, root.laptop, ShellLayout.layout)
                        root.choose(destination.id, hits.length ? hits[0].target : Catalog.target(text)); clear()
                    }
                }
                UiButton { subtle: true; glyph: "\u{F0156}"; Accessible.name: "Close Control Station"; onClicked: root.close() }
            }
            RowLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; spacing: Shared.DesktopStyle.space4
                ScrollView {
                    id: navigation; Layout.preferredWidth: root.navigationWidth; Layout.fillHeight: true; clip: true
                    contentWidth: availableWidth; ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ColumnLayout {
                        width: navigation.availableWidth; spacing: Shared.DesktopStyle.gapHair
                        Repeater {
                            id: navRepeater
                            model: root.matchingPages
                            ColumnLayout {
                                id: entry
                                required property var modelData
                                required property int index
                                readonly property bool groupStart: index > 0 && navRepeater.model[index - 1].group !== modelData.group
                                readonly property var hits: Catalog.matches(search.text, modelData.id, root.laptop, ShellLayout.layout)
                                Layout.fillWidth: true; spacing: Shared.DesktopStyle.gapHair
                                Rectangle {
                                    visible: entry.groupStart
                                    Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space1; Layout.bottomMargin: Shared.DesktopStyle.space1
                                    Layout.leftMargin: Shared.DesktopStyle.space2; Layout.rightMargin: Shared.DesktopStyle.space2
                                    implicitHeight: Shared.DesktopStyle.stroke; color: Colors.outline
                                }
                                SidebarItem {
                                    Layout.fillWidth: true
                                    text: entry.modelData.title; glyph: entry.modelData.glyph; tone: Colors[entry.modelData.tone] || Colors.accent
                                    selected: search.activeFocus && root.searchIndex >= 0 ? root.searchIndex === entry.index : root.section === entry.modelData.id
                                    onClicked: { root.choose(entry.modelData.id, search.text ? (entry.hits.length ? entry.hits[0].target : Catalog.target(search.text)) : ""); search.clear() }
                                }
                                Repeater {
                                    model: entry.hits
                                    UiButton {
                                        required property var modelData
                                        Layout.fillWidth: true; Layout.leftMargin: Shared.DesktopStyle.space6; subtle: true; alignLeft: true; size: "small"
                                        text: modelData.title; glyph: "\u{F0142}"
                                        Accessible.name: "Go to " + modelData.title
                                        onClicked: { root.choose(entry.modelData.id, modelData.target); search.clear() }
                                    }
                                }
                            }
                        }
                        UiLabel { visible: root.matchingPages.length === 0; text: "No matching settings"; color: Colors.muted; Layout.fillWidth: true }
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.fillHeight: true; spacing: Shared.DesktopStyle.space3
                    RowLayout {
                        Layout.fillWidth: true
                        UiLabel { text: root.pageMeta(root.section).title; font.pixelSize: Shared.DesktopStyle.textHeadline; font.weight: Font.DemiBold; Layout.fillWidth: true }
                        UiLabel { visible: DesktopData.busy || ShellPrefs.busy || ShellLayout.busy; text: "Saving…"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall }
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: !!root.requiredStyle
                        text: "Available in " + root.requiredStyle + ". Choose a desktop style below."
                        color: Colors.muted
                        wrapMode: Text.WordWrap
                    }
                    UiLabel {
                        readonly property string bannerError: DesktopData.error || ShellPrefs.error || ShellLayout.error || LiveWallpaperData.actionError
                        visible: bannerError !== ""
                        text: bannerError
                        color: Colors.statusUrgent; Layout.fillWidth: true
                    }
                    RowLayout {
                        visible: root.page === "appearance" && ShellPrefs.undoAvailable
                        Layout.fillWidth: true
                        UiLabel { text: ShellPrefs.undoLabel; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall; Layout.fillWidth: true }
                        UiButton { size: "small"; text: "Undo"; glyph: "\u{F054C}"; enabled: !ShellPrefs.busy; onClicked: ShellPrefs.send("undo", null) }
                    }
                    ScrollView {
                        id: scroll; Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 0
                        clip: true; contentWidth: availableWidth; contentHeight: pageLoader.implicitHeight
                        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                        ScrollBar.vertical.policy: contentHeight > availableHeight ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                        Loader {
                            id: pageLoader; width: scroll.availableWidth - Shared.DesktopStyle.px(12); active: root.opened
                            property real entrance: 1
                            opacity: entrance
                            onLoaded: restoreScroll.restart()
                            onSourceComponentChanged: if (root.opened && !root.openingFromKey) pageEnter.restart()
                            NumberAnimation {
                                id: pageEnter; target: pageLoader; property: "entrance"; from: 0; to: 1
                                duration: Shared.DesktopStyle.control; easing.type: Easing.OutCubic
                            }
                            sourceComponent: root.page === "appearance" ? appearance : root.page === "calendars" ? calendars : root.page === "modes" ? modes
                                : root.page === "widgetLibrary" ? widgetLibrary
                                : root.page === "notifications" ? notificationSettings : controls
                            Rectangle {
                                visible: root.highlightY >= 0; y: Math.max(0, root.highlightY); width: parent.width; height: Shared.DesktopStyle.px(40)
                                radius: Shared.DesktopStyle.radiusControl; color: "transparent"; border.width: Shared.DesktopStyle.px(2); border.color: Colors.accent
                            }
                        }
                    }
                }
            }
        }
    }
    Repeater {
        model: [Qt.TopEdge, Qt.BottomEdge, Qt.LeftEdge, Qt.RightEdge,
                Qt.TopEdge | Qt.LeftEdge, Qt.TopEdge | Qt.RightEdge,
                Qt.BottomEdge | Qt.LeftEdge, Qt.BottomEdge | Qt.RightEdge]
        MouseArea {
            required property int modelData
            readonly property bool horizontal: !!(modelData & (Qt.LeftEdge | Qt.RightEdge))
            readonly property bool vertical: !!(modelData & (Qt.TopEdge | Qt.BottomEdge))
            readonly property bool corner: horizontal && vertical
            width: corner ? Shared.DesktopStyle.px(14) : horizontal ? Shared.DesktopStyle.px(7) : root.width - Shared.DesktopStyle.px(28)
            height: corner ? Shared.DesktopStyle.px(14) : vertical ? Shared.DesktopStyle.px(7) : root.height - Shared.DesktopStyle.px(28)
            x: modelData & Qt.RightEdge ? root.width - width : horizontal ? 0 : Shared.DesktopStyle.px(14)
            y: modelData & Qt.BottomEdge ? root.height - height : vertical ? 0 : Shared.DesktopStyle.px(14)
            cursorShape: corner ? ((modelData === (Qt.TopEdge | Qt.LeftEdge) || modelData === (Qt.BottomEdge | Qt.RightEdge)) ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor) : horizontal ? Qt.SizeHorCursor : Qt.SizeVerCursor
            onPressed: root.startSystemResize(modelData)
        }
    }
    Component { id: controls; ControlCenter { cal: root.cal } }
    Component { id: calendars; CalendarAccountsPage {} }
    Component {
        id: appearance
        AppearancePanel {
            cal: root.cal
            section: root.appearanceSection
            viewportHeight: scroll.availableHeight
            onLibraryRequested: root.choose("widgetLibrary")
            onPanelTabSelected: {
                restoreScroll.stop()
                root.requiredStyle = ""
                root.focusText = ""
                root.highlightY = -1
                scroll.contentItem.contentY = 0
            }
        }
    }
    Component {
        id: widgetLibrary
        WidgetLibrary {
            onPanelLayoutRequested: root.choose("panels", "Panel widgets")
            onScrollToTop: {
                restoreScroll.stop()
                root.highlightY = -1
                scroll.contentItem.contentY = 0
            }
        }
    }
    Component { id: modes; WorkModesPage {} }
    Component { id: notificationSettings; NotificationsPage { onPageRequested: (page, target) => root.choose(page, target) } }
}
