//@ pragma UseQApplication
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "shared" as Shared
import "bar"
import "bar/CommandLogic.js" as CommandLogic

ShellRoot {
    id: shell
    readonly property bool integrated: Quickshell.env("ONINIX_SINGLE_SHELL") !== "0"
    function openPanel(page) {
        PopupState.close()
        if (page === "launchpad") { calendar.opened = false; launchpad.toggle() }
        else if (page === "calendar") calendar.toggle()
        else if (page === "notifications") { calendar.opened = false; notifications.toggle() }
        else if (page === "notebook") { calendar.opened = false; notebook.toggle() }
        else if (page === "timers") {
            calendar.opened = false
            notebook.page = "timers"
            if (!notebook.opened) notebook.toggle()
        }
        else if (page === "island") { calendar.opened = false; desktop.show("panels", "Island") }
        else if (page === "cards") { calendar.opened = false; desktop.show("panels", "Desktop widgets") }
        else { calendar.opened = false; desktop.show(page) }
    }

    readonly property var workScreens: Quickshell.screens

    readonly property bool restartLayoutReady: ShellLayout.loaded && ShellPrefs.loaded
    component RestartFrame: Item {
        id: frame
        property bool submitted: false
        readonly property var renderWindow: Window.window
        readonly property bool awaiting: shell.restartLayoutReady && !submitted
        onRenderWindowChanged: {
            submitted = false
            if (awaiting) Qt.callLater(requestFrame)
        }
        onAwaitingChanged: if (awaiting) Qt.callLater(requestFrame)
        function requestFrame() {
            if (awaiting && renderWindow) renderWindow.update()
        }
        Connections {
            target: frame.renderWindow
            enabled: frame.awaiting
            function onFrameSwapped() { frame.submitted = true }
        }
    }
    IpcHandler {
        target: "restartCover"
        function ready(outputs: string): bool {
            if (!shell.integrated || !shell.restartLayoutReady) return false
            if (ShellLayout.isSinglePanel) {
                const panels = (ShellLayout.isBeos ? beosDeskbars : plasmaPanels).instances
                return outputs.split(",").every(name => {
                    const panel = panels.find(bar => bar.screen?.name === name)
                    return !!panel && (!panel.visible || panel.restartFrameReady)
                })
            }
            const primary = (ShellLayout.isLagoon ? lagoonBars : ShellLayout.isDock ? omarchyBars : topBars).instances
            const secondary = (ShellLayout.isDock ? docks : bottomBars).instances
            return outputs.split(",").every(name => {
                const top = primary.find(bar => bar.screen?.name === name)
                const bottom = secondary.find(bar => bar.screen?.name === name)
                return !!top && !!bottom && [top, bottom].every(bar => !bar.visible || bar.restartFrameReady)
            })
        }
    }

    readonly property var workMonitors: Hyprland.monitors.values
    function dpmsOn(monitor) {
        const dpms = monitor.lastIpcObject?.dpmsStatus
        return dpms !== false && dpms !== 0
    }
    Binding {
        target: Shared.PowerState; property: "desktopDpmsOn"
        value: !shell.workMonitors.length || shell.workMonitors.some(shell.dpmsOn)
    }
    Timer {
        interval: !shell.workMonitors.length || shell.workMonitors.some(shell.dpmsOn) ? 5000 : 10000
        running: Quickshell.screens.length > 0
        repeat: true; triggeredOnStart: true
        onTriggered: Hyprland.refreshMonitors()
    }

    Binding { target: Shared.DesktopStyle; property: "fullscreen"; value: (Hypr.active.fullscreen || 0) >= 2 }

    AudioOsd { id: audioOsd; dictationOsd: voiceOsd }
    IpcHandler {
        target: "osd"
        function brightness(): void {
            audioOsd.refreshBrightness()
        }
    }
    DictationOsd { id: voiceOsd }
    WindowSwitcher {}
    ColorPicker {}
    ScreenshotToast { id: screenshotToast }
    IpcHandler {
        target: "screenshotPreview"
        function show(path: string, savedPath: string, output: string): string {
            return screenshotToast.showShot(path, savedPath, output) ? "ok" : "err"
        }
        function hide(): void { screenshotToast.dismiss() }
    }
    MonthCalendar { id: calendar; cal: agenda; onAccountsRequested: desktop.show("calendars") }
    CalData { id: agenda }
    DesktopPanel { id: desktop; cal: agenda; onCalendarRequested: calendar.toggle(); onGuideRequested: cheat.open(); onToolRequested: tool => shell.openTool(tool) }
    CheatPanel { id: cheat; screenTarget: Shared.Screens.main }
    QuickKeys { id: quickKeys }
    ToolOverlay {
        id: commands
        Connections { target: SessionLock; function onLockedChanged() { if (SessionLock.locked) commands.close() } }
        title: "Command Palette"
        showHeading: !!ticket
        property string ticket: ""
        onOpenedChanged: if (!opened) ticket = ""
        cardWidth: Shared.DesktopStyle.px(960)
        cardHeight: Shared.DesktopStyle.px(690)
        Loader {
            id: commandLoader
            Layout.fillWidth: true
            Layout.preferredHeight: commands.viewportHeight
            active: commands.opened && !commands.ticket
            visible: active
            sourceComponent: CommandPalette {
                onDismiss: commands.close()
                onNavigate: (page, target) => desktop.show(page, target)
                onMeeting: jobId => { calendar.opened = false; notebook.openMeeting(jobId) }
            }
        }
        Loader {
            Layout.fillWidth: true
            Layout.preferredHeight: commands.viewportHeight
            active: commands.opened && !!commands.ticket
            visible: active
            sourceComponent: CommandPicker {
                ticket: commands.ticket
                onDismiss: commands.close()
            }
        }
    }
    IpcHandler {
        target: "commands"
        function show(scope: string): bool {
            if (!CommandLogic.scopes.some(s => s[0] === scope)) return false
            if (SessionLock.locked || Shared.StationMode.gaming || commands.ticket || commandLoader.item?.executing) return true
            commands.open()
            if (!commands.opened || !commandLoader.item) return false
            calendar.opened = false
            commandLoader.item.enterScope(scope)
            return true
        }
        function pick(ticket: string): bool {
            if (SessionLock.locked || Shared.StationMode.gaming || commands.opened || !/^command-[a-z0-9_]{8}$/.test(ticket)) return false
            commands.ticket = ticket
            commands.open()
            if (!commands.opened) { commands.ticket = ""; return false }
            calendar.opened = false
            return true
        }
        function toggle(): bool {
            if (SessionLock.locked || Shared.StationMode.gaming) return true
            if (commands.opened) { commands.close(); return true }
            commands.open()
            if (commands.opened) calendar.opened = false
            return commands.opened
        }
    }
    DisplaySwitcher {
        id: displaySwitcher
        onSettingsRequested: { DesktopData.controlTab = "displays"; shell.openPanel("controls") }
    }
    IpcHandler {
        target: "keys"
        function toggle(): void { quickKeys.toggle() }
    }
    IpcHandler {
        target: "displays"
        function toggle(): void { displaySwitcher.toggle() }
        function show(): void { displaySwitcher.open() }
    }
    IpcHandler {
        target: "shelf"
        function toggle(): void { DesktopData.shelfToggleRequested() }
    }
    ToolOverlay {
        id: windowsTool
        title: "Expose"
        cardWidth: Shared.DesktopStyle.px(1440)
        cardHeight: Shared.DesktopStyle.px(880)
        Loader { Layout.fillWidth: true; active: windowsTool.opened; sourceComponent: WindowOverview { onChosen: windowsTool.close() } }
    }
    IpcHandler {
        target: "expose"
        function toggle(): void { windowsTool.toggle() }
        function open(): void { windowsTool.open() }
        function close(): void { windowsTool.close() }
        function gestureUp(): void {
            if (launchpad.opened) launchpad.close()
            else windowsTool.toggle()
        }
        function gestureDown(): void {
            if (windowsTool.opened) windowsTool.close()
            else launchpad.toggle()
        }
    }
    ToolOverlay {
        id: clipboardTool
        title: "Clipboard"
        cardWidth: Shared.DesktopStyle.px(760)
        onOpenedChanged: { DesktopData.clipboardOpen = opened; if (opened) DesktopData.refresh() }
        Loader { Layout.fillWidth: true; active: clipboardTool.opened; sourceComponent: ClipboardPanel {} }
    }
    IpcHandler {
        target: "cheat"
        function toggle(): void { cheat.toggle() }
        function show(): void { cheat.open() }
        function hide(): void { cheat.close() }
    }
    function openTool(tool) {
        if (tool === "overview") windowsTool.toggle()
        else if (tool === "clipboard") clipboardTool.toggle()
    }
    IpcHandler {
        target: "tools"
        function toggle(tool: string): void { shell.openTool(tool) }
    }
    Launchpad { id: launchpad }
    WallpaperPicker {}
    MusicVisualizer {}
    IpcHandler {
        target: "visualizer"
        function toggle(): void { MusicViz.toggle() }
    }
    Wallpaper {
        id: wallpaperHost
        screens: shell.integrated ? shell.workScreens : []
    }
    Binding {
        target: ShellLayout
        property: "wallpapers"
        value: wallpaperHost.wallpapers
    }
    DesktopMenu { id: desktopMenu; screens: shell.workScreens; cal: agenda; onOpenPanel: page => shell.openPanel(page) }
    Notebook { id: notebook }
    Component.onCompleted: NotificationService.serve = shell.integrated
    NotificationDrawer { id: notifications; islands: lagoonBars.instances }
    NotificationPopups { drawerOutput: notifications.opened && notifications.screen ? notifications.screen.name : "" }
    Connections {
        target: DesktopData
        function onNotificationsRequested() { notifications.show() }
        function onNotificationsToggleRequested() { notifications.toggle() }
        function onNotificationSettingsRequested(target) { desktop.show("notification-settings", target) }
        function onDisplaySwitcherToggleRequested() { displaySwitcher.toggle() }
    }

    Variants {
        id: topBars
        model: ShellLayout.layout === "classic" ? workScreens : []
        TopBar {
            readonly property alias restartFrameReady: classicTopFrame.submitted
            RestartFrame { id: classicTopFrame }
            cal: agenda; onOpenPanel: page => shell.openPanel(page); onOpenCalendar: calendar.toggle()
        }
    }
    Variants {
        id: bottomBars
        model: ShellLayout.layout === "classic" ? workScreens : []
        BottomBar {
            readonly property alias restartFrameReady: classicBottomFrame.submitted
            RestartFrame { id: classicBottomFrame }
            cal: agenda
            onOpenCalendar: calendar.toggle()
            onOpenPanel: page => shell.openPanel(page)
        }
    }
    Variants {
        id: omarchyBars
        model: ShellLayout.layout === "omarchy" ? workScreens : []
        OmarchyTopBar {
            readonly property alias restartFrameReady: omarchyFrame.submitted
            RestartFrame { id: omarchyFrame }
            cal: agenda
            onOpenPanel: page => shell.openPanel(page)
            onOpenCalendar: calendar.toggle()
        }
    }
    Variants {
        id: lagoonBars
        model: ShellLayout.isLagoon ? workScreens : []
        LagoonIsland {
            readonly property alias restartFrameReady: lagoonFrame.submitted
            RestartFrame { id: lagoonFrame }
            cal: agenda
            cards: desktopMenu.lagoonFor(modelData)
            onOpenPanel: page => shell.openPanel(page)
        }
    }
    Variants {
        id: beosDeskbars
        model: ShellLayout.isBeos ? workScreens : []
        BeosDeskbar {
            readonly property alias restartFrameReady: beosFrame.submitted
            RestartFrame { id: beosFrame }
            cal: agenda
            onOpenPanel: page => shell.openPanel(page)
            onOpenCalendar: calendar.toggle()
            onOpenTool: tool => shell.openTool(tool)
        }
    }
    Variants {
        id: plasmaPanels
        model: ShellLayout.isPlasma ? workScreens : []
        PlasmaPanel {
            readonly property alias restartFrameReady: plasmaFrame.submitted
            RestartFrame { id: plasmaFrame }
            cal: agenda
            onOpenPanel: page => shell.openPanel(page)
            onOpenCalendar: calendar.toggle()
            onOpenTool: tool => shell.openTool(tool)
        }
    }
    Variants {
        id: docks
        model: ShellLayout.isDock ? workScreens : []
        StationDock {
            readonly property alias restartFrameReady: dockFrame.submitted
            RestartFrame { id: dockFrame }
            cal: agenda
            onOpenPanel: page => shell.openPanel(page)
            onOpenCalendar: calendar.toggle()
            onOpenTool: tool => shell.openTool(tool)
        }
    }
}
