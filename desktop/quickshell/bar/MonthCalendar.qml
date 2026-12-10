import QtQuick
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared

PanelWindow {
    id: root
    property bool opened: false
    property var cal: null
    signal accountsRequested()
    screen: Shared.Screens.main
    visible: (opened || conceal.running) && Shared.Screens.main !== null
    anchors { top: true; right: true }
    margins { top: Shared.DesktopStyle.px(42); right: ShellLayout.dockEdgeClearanceFor(screen?.name, "right") + Shared.DesktopStyle.px(20) }
    implicitWidth: Shared.DesktopStyle.px(396)
    implicitHeight: calendar.implicitHeight + Shared.DesktopStyle.px(36)
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-calendar"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    function toggle() {
        opened = !opened
        if (opened) { PopupState.close(); calendar.reset(); Qt.callLater(() => { if (root.opened) calendar.forceActiveFocus() }) }
    }
    onOpenedChanged: if (!opened && Shared.DesktopStyle.popupOut > 0) conceal.restart()
    Timer { id: conceal; interval: Shared.DesktopStyle.popupOut }
    Shared.ClickCatcher { active: root.opened; onClicked: root.opened = false }
    Rectangle {
        anchors.fill: parent
        radius: Shared.DesktopStyle.radiusWindow
        color: Colors.background
        border.color: Colors.windowOutline; border.width: 1
        opacity: root.opened ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: root.opened ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut; easing.type: Easing.OutCubic } }
        transform: Translate { y: root.opened ? 0 : -Shared.DesktopStyle.px(12); Behavior on y { NumberAnimation { duration: root.opened ? Shared.DesktopStyle.popupIn : Shared.DesktopStyle.popupOut; easing.type: Easing.OutCubic } } }
        CalendarCard {
            id: calendar
            anchors { top: parent.top; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.space4 }
            cal: root.cal
            onAccountsRequested: { root.opened = false; root.accountsRequested() }
            Keys.onEscapePressed: root.opened = false
        }
    }
}
