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
    property bool instant: false
    readonly property bool gaming: Shared.StationMode.gaming
    onGamingChanged: if (gaming) close(true)
    property var targetScreen: Shared.Screens.main
    readonly property var activeScreen: targetScreen || Shared.Screens.main
    screen: activeScreen
    visible: !gaming && (opened || conceal.running) && activeScreen !== null
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-notifications"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    mask: Region { item: root.opened ? backdrop : null }
    function show(withoutMotion) {
        if (gaming) return
        instant = !!withoutMotion
        const focused = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : ""
        const choices = Quickshell.screens
        targetScreen = choices.find(s => s.name === focused) || choices.find(s => s === Shared.Screens.main) || choices[0] || null
        if (!targetScreen) return
        PopupState.close(); DesktopData.error = ""; opened = true
        DesktopData.refresh(); acknowledge.restart()
        Qt.callLater(() => { if (root.opened) content.forceActiveFocus() })
    }
    function close(withoutMotion) {
        instant = !!withoutMotion
        if (instant) conceal.stop()
        opened = false
    }
    function toggle(withoutMotion = PopupState.instant) { if (opened) close(withoutMotion); else show(withoutMotion) }
    onOpenedChanged: {
        DesktopData.notificationsOpen = opened
        if (opened) conceal.stop()
        else if (!instant && Shared.DesktopStyle.popupOut > 0) conceal.restart()
    }
    Timer { id: conceal; interval: Shared.DesktopStyle.popupOut }
    Timer { id: acknowledge; interval: 100; onTriggered: if (root.opened) NotificationService.markSeen() }
    IpcHandler { target: "notifications"; function toggle(): void { root.toggle(true) } function close(): void { root.close(true) } }
    MouseArea { id: backdrop; anchors.fill: parent; enabled: root.opened; onClicked: root.close() }
    Rectangle {
        id: surface
        readonly property int topChrome: ShellLayout.isDock
            ? PanelStyle.topChromeHeight
            : ShellLayout.layout === "classic"
                ? PanelStyle.barHeight + PanelStyle.outerGap
                : ShellLayout.dockEdgeClearanceFor(root.activeScreen?.name, "top")
        readonly property int topEdge: topChrome + Shared.DesktopStyle.space2
        readonly property int bottomChrome: ShellLayout.isDock
            ? (ShellLayout.dockPosition === "bottom"
                ? Math.max(Shared.DesktopStyle.px(10), ShellLayout.dockClearanceFor(root.activeScreen?.name ?? "")) : 0)
            : ShellLayout.layout === "classic"
                ? PanelStyle.barHeight + PanelStyle.outerGap
                : ShellLayout.dockEdgeClearanceFor(root.activeScreen?.name, "bottom")
        readonly property int bottomEdge: bottomChrome + Shared.DesktopStyle.space2
        readonly property int chrome: header.implicitHeight + column.spacing + 2 * Shared.DesktopStyle.cardPadding
        readonly property int tallest: Math.max(Shared.DesktopStyle.px(240), root.height - topEdge - bottomEdge)
        readonly property bool anchorLeft: (ShellLayout.isBeos && ShellLayout.beosEdge === "left")
            || (ShellLayout.isPlasma && ShellLayout.plasmaEdge === "left")
        readonly property int leftDockInset: ShellLayout.dockEdgeClearanceFor(root.activeScreen?.name, "left")
        readonly property int rightDockInset: ShellLayout.dockEdgeClearanceFor(root.activeScreen?.name, "right")
        readonly property int availW: root.width > 0 ? root.width : (root.activeScreen ? root.activeScreen.width : Shared.DesktopStyle.px(1920))
        width: Math.min(Shared.DesktopStyle.px(440), Math.max(Shared.DesktopStyle.px(280),
            availW - leftDockInset - rightDockInset - Shared.DesktopStyle.space6))
        height: Math.min(tallest, chrome + Math.ceil(center.implicitHeight))
        x: surface.anchorLeft
            ? surface.leftDockInset + Shared.DesktopStyle.space2
            : Math.max(Shared.DesktopStyle.space2, availW - width - surface.rightDockInset - Shared.DesktopStyle.space2)
        y: surface.topEdge
        enabled: root.opened
        MouseArea { anchors.fill: parent }
        radius: Shared.DesktopStyle.radiusCard
        color: Colors.surface; border.width: Shared.DesktopStyle.stroke; border.color: Colors.windowOutline
        opacity: root.opened ? 1 : 0
        transform: Translate {
            x: root.opened ? 0 : (surface.anchorLeft ? -Shared.DesktopStyle.px(24) : Shared.DesktopStyle.px(24))
            Behavior on x {
                id: slide
                enabled: !root.instant
                NumberAnimation {
                    duration: slide.targetValue === 0 ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Shared.DesktopStyle.easeOut
                }
            }
        }
        Behavior on opacity {
            id: fade
            enabled: !root.instant
            NumberAnimation {
                duration: fade.targetValue > 0 ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut
                easing.type: Easing.OutCubic
            }
        }
        FocusScope {
            id: content
            anchors.fill: parent
            Keys.onEscapePressed: root.close()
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
                    UiButton { subtle: true; glyph: "\u{F0156}"; Accessible.name: "Close notifications"; onClicked: root.close() }
                }
                ScrollView {
                    id: messages
                    Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 0
                    contentWidth: availableWidth; clip: true
                    NotificationCenter {
                        id: center
                        width: messages.availableWidth
                        onActionInvoked: root.close()
                        onSettingsRequested: target => { root.close(); DesktopData.notificationSettingsRequested(target) }
                    }
                }
            }
        }
    }
}
