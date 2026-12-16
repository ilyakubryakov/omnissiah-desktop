import QtQuick
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared

PanelWindow {
    id: root
    property bool opened: false
    property var cal: null
    signal accountsRequested()
    readonly property var targetScreen: Shared.Screens.main
    readonly property bool anchorLeft: (ShellLayout.isBeos && ShellLayout.beosEdge === "left")
        || (ShellLayout.isPlasma && ShellLayout.plasmaEdge === "left")
    readonly property bool anchorBottom: (ShellLayout.isBeos && ShellLayout.beosEdge === "bottom")
        || (ShellLayout.isPlasma && ShellLayout.plasmaEdge === "bottom")
    readonly property int topInset: ShellLayout.isDock
        ? PanelStyle.topChromeHeight
        : ShellLayout.layout === "classic"
            ? PanelStyle.barHeight + PanelStyle.outerGap
            : ShellLayout.dockEdgeClearanceFor(targetScreen?.name, "top")
    readonly property int bottomInset: ShellLayout.dockEdgeClearanceFor(targetScreen?.name, "bottom")
    readonly property int leftInset: ShellLayout.dockEdgeClearanceFor(targetScreen?.name, "left")
    readonly property int rightInset: ShellLayout.dockEdgeClearanceFor(targetScreen?.name, "right")
    screen: targetScreen
    visible: (opened || conceal.running) && targetScreen !== null
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-calendar"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    mask: Region { item: root.opened ? backdrop : null }
    function toggle() {
        opened = !opened
        if (opened) { PopupState.close(); calendar.reset(); Qt.callLater(() => { if (root.opened) calendar.forceActiveFocus() }) }
    }
    onOpenedChanged: if (!opened && Shared.DesktopStyle.popupOut > 0) conceal.restart()
    Timer { id: conceal; interval: Shared.DesktopStyle.popupOut }
    Shared.ClickCatcher { active: root.opened; exceptScreen: root.targetScreen; onClicked: root.opened = false }
    MouseArea { id: backdrop; anchors.fill: parent; enabled: root.opened; onClicked: root.opened = false }
    Rectangle {
        id: calendarCard
        width: Math.min(Shared.DesktopStyle.px(396), Math.max(Shared.DesktopStyle.px(240), root.width - Shared.DesktopStyle.px(24)))
        height: calendar.implicitHeight + Shared.DesktopStyle.px(36)
        x: root.anchorLeft
            ? root.leftInset + Shared.DesktopStyle.px(12)
            : Math.max(Shared.DesktopStyle.px(12), root.width - width - root.rightInset - Shared.DesktopStyle.px(20))
        y: root.anchorBottom
            ? Math.max(Shared.DesktopStyle.px(12), root.height - height - root.bottomInset - Shared.DesktopStyle.px(12))
            : (root.topInset + Shared.DesktopStyle.px(12))
        enabled: root.opened
        MouseArea { anchors.fill: parent }
        radius: Shared.DesktopStyle.radiusWindow
        color: Colors.background
        border.color: Colors.windowOutline; border.width: 1
        opacity: root.opened ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: root.opened ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut; easing.type: Easing.OutCubic } }
        transform: Translate {
            y: root.opened ? 0 : (root.anchorBottom ? Shared.DesktopStyle.px(12) : -Shared.DesktopStyle.px(12))
            Behavior on y { NumberAnimation { duration: root.opened ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut; easing.type: Easing.OutCubic } }
        }
        CalendarCard {
            id: calendar
            anchors { top: parent.top; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.space4 }
            cal: root.cal
            onAccountsRequested: { root.opened = false; root.accountsRequested() }
            Keys.onEscapePressed: root.opened = false
        }
    }
}
