//@ pragma UseQApplication
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "shared" as Shared
import "bar"

ShellRoot {
    id: shell
    function openPanel(page) {
        PopupState.close()
        if (page === "launchpad") { calendar.opened = false; launchpad.toggle() }
        else if (page === "calendar") calendar.toggle()
        else if (page === "notifications") { calendar.opened = false; notifications.toggle() }
        else if (page === "notebook") { calendar.opened = false; notebook.toggle() }
        else { calendar.opened = false; desktop.show(page) }
    }

    readonly property var workScreens: Quickshell.screens

    readonly property var workMonitors: Hyprland.monitors.values
    Binding {
        target: Shared.PowerState; property: "desktopDpmsOn"
        value: !shell.workMonitors.length || shell.workMonitors.some(m => {
            const dpms = m.lastIpcObject?.dpmsStatus
            return dpms !== false && dpms !== 0
        })
    }
    Timer {
        interval: Shared.PowerState.desktopDpmsOn ? 5000 : 10000
        running: shell.workScreens.length > 0
        repeat: true; triggeredOnStart: true
        onTriggered: Hyprland.refreshMonitors()
    }

    Binding { target: Shared.DesktopStyle; property: "fullscreen"; value: (Hypr.active.fullscreen || 0) >= 2 }

    AudioOsd { dictationOsd: voiceOsd }
    DictationOsd { id: voiceOsd }
    WindowSwitcher {}
    MonthCalendar { id: calendar; cal: agenda; onAccountsRequested: desktop.show("calendars") }
    CalData { id: agenda }
    DesktopPanel { id: desktop; cal: agenda; onCalendarRequested: calendar.toggle(); onGuideRequested: cheat.open(); onToolRequested: tool => (tool === "overview" ? windowsTool : clipboardTool).toggle() }
    CheatPanel { id: cheat; screenTarget: Shared.Screens.main }
    QuickKeys { id: quickKeys }
    IpcHandler {
        target: "keys"
        function toggle(): void { quickKeys.toggle() }
    }
    ToolOverlay {
        id: windowsTool
        title: "Windows"
        Loader { Layout.fillWidth: true; active: windowsTool.opened; sourceComponent: WindowOverview { onChosen: windowsTool.close() } }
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
    IpcHandler {
        target: "tools"
        function toggle(tool: string): void {
            if (tool === "overview") windowsTool.toggle()
            else if (tool === "clipboard") clipboardTool.toggle()
        }
    }
    Launchpad { id: launchpad }
    WallpaperPicker {}
    MusicVisualizer {}
    IpcHandler {
        target: "visualizer"
        function toggle(): void { MusicViz.toggle() }
    }
    DesktopMenu { screens: shell.workScreens; cal: agenda; onOpenPanel: page => shell.openPanel(page) }
    Notebook { id: notebook }
    NotificationDrawer { id: notifications }
    NotificationPopups { drawerOutput: notifications.opened && notifications.screen ? notifications.screen.name : "" }
    Connections {
        target: DesktopData
        function onNotificationsRequested() { notifications.show() }
        function onNotificationsToggleRequested() { notifications.toggle() }
        function onNotificationSettingsRequested(target) { desktop.show("notification-settings", target) }
    }

    Variants {
        model: ShellLayout.isDock ? [] : workScreens
        TopBar { cal: agenda; onOpenPanel: page => shell.openPanel(page); onOpenCalendar: calendar.toggle() }
    }
    Variants {
        model: ShellLayout.isDock ? [] : workScreens
        BottomBar {
            cal: agenda
            onOpenCalendar: calendar.toggle()
            onOpenPanel: page => shell.openPanel(page)
        }
    }
    Variants {
        model: ShellLayout.isDock ? workScreens : []
        OmarchyTopBar {
            cal: agenda
            onOpenPanel: page => shell.openPanel(page)
            onOpenCalendar: calendar.toggle()
        }
    }
    Variants {
        model: ShellLayout.isDock ? workScreens : []
        StationDock {
            cal: agenda
            onOpenPanel: page => shell.openPanel(page)
            onOpenCalendar: calendar.toggle()
            onOpenTool: tool => (tool === "overview" ? windowsTool : clipboardTool).toggle()
        }
    }
}
