import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import "../shared" as Shared

PanelWindow {
    id: root
    property bool opened: false
    property var targetScreen: Shared.Screens.main
    screen: targetScreen || Shared.Screens.main
    visible: (opened || conceal.running) && (targetScreen !== null || Shared.Screens.main !== null)
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-notifications"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    function show() {
        const focused = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : ""
        targetScreen = Quickshell.screens.find(s => s.name === focused) || Shared.Screens.main
        PopupState.close(); DesktopData.error = ""; opened = true
        DesktopData.refresh(); acknowledge.restart()
        Qt.callLater(() => content.forceActiveFocus())
    }
    function toggle() { if (opened) opened = false; else show() }
    onOpenedChanged: { DesktopData.notificationsOpen = opened; if (!opened) conceal.restart() }
    Timer { id: conceal; interval: Shared.DesktopStyle.slow }
    Timer { id: acknowledge; interval: 100; onTriggered: { if (DesktopData.busy) restart(); else if (root.opened) DesktopData.act("mark-seen") } }
    IpcHandler { target: "notifications"; function toggle(): void { root.toggle() } function close(): void { root.opened = false } }
    MouseArea { anchors.fill: parent; onClicked: root.opened = false }
    Rectangle {
        id: surface
        readonly property int edge: PanelStyle.barHeight + PanelStyle.outerGap + Shared.DesktopStyle.space2
        readonly property int chrome: header.implicitHeight + column.spacing + 2 * Shared.DesktopStyle.cardPadding
        readonly property int tallest: Math.max(Shared.DesktopStyle.px(240), root.height - 2 * edge)
        readonly property int leftDockInset: ShellLayout.dockEdgeClearanceFor(root.screen?.name, "left")
        readonly property int rightDockInset: ShellLayout.dockEdgeClearanceFor(root.screen?.name, "right")
        width: Math.min(Shared.DesktopStyle.px(440), Math.max(Shared.DesktopStyle.px(8),
            root.width - leftDockInset - rightDockInset - Shared.DesktopStyle.space6))
        height: Math.min(tallest, chrome + Math.ceil(center.implicitHeight))
        anchors { top: parent.top; right: parent.right; rightMargin: surface.rightDockInset + Shared.DesktopStyle.space2; topMargin: edge }
        MouseArea { anchors.fill: parent }
        radius: Shared.DesktopStyle.radiusCard
        color: Colors.surface; border.width: Shared.DesktopStyle.stroke; border.color: Colors.windowOutline
        opacity: root.opened ? 1 : 0
        transform: Translate { x: root.opened ? 0 : surface.width + Shared.DesktopStyle.space3; Behavior on x { NumberAnimation { duration: Shared.DesktopStyle.slow; easing.type: Easing.OutCubic } } }
        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
        FocusScope {
            id: content
            anchors.fill: parent
            Keys.onEscapePressed: root.opened = false
            ColumnLayout {
                id: column
                anchors.fill: parent; anchors.margins: Shared.DesktopStyle.cardPadding; spacing: Shared.DesktopStyle.space2
                RowLayout {
                    id: header
                    Layout.fillWidth: true; spacing: Shared.DesktopStyle.space1
                    UiLabel { text: "Notifications"; font.pixelSize: Shared.DesktopStyle.textHeadline; font.weight: Font.DemiBold; Layout.fillWidth: true }
                    UiButton {
                        subtle: true; glyph: "\u{F0493}"; Accessible.name: "Notification settings"
                        onClicked: center.settingsRequested("")
                    }
                    UiButton { subtle: true; glyph: "\u{F0156}"; Accessible.name: "Close notifications"; onClicked: root.opened = false }
                }
                ScrollView {
                    id: messages
                    Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 0
                    contentWidth: availableWidth; clip: true
                    NotificationCenter {
                        id: center
                        width: messages.availableWidth
                        onActionInvoked: root.opened = false
                        onSettingsRequested: target => { root.opened = false; DesktopData.notificationSettingsRequested(target) }
                    }
                }
            }
        }
    }
}
