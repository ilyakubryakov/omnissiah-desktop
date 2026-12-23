pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared

PanelWindow {
    id: root
    readonly property real viewportHeight: flick.height
    property string title: ""
    property bool showHeading: true
    property bool opened: false
    readonly property bool gaming: Shared.StationMode.gaming
    onGamingChanged: if (gaming) close()
    property int cardWidth: Shared.DesktopStyle.px(960)
    property int cardHeight: Shared.DesktopStyle.px(720)
    readonly property int leftInset: edgeInset("left")
    readonly property int rightInset: edgeInset("right")
    readonly property int topInset: edgeInset("top")
    readonly property int bottomInset: edgeInset("bottom")
    default property alias content: body.data
    function edgeInset(edge) {
        return ShellLayout.isSinglePanel ? ShellLayout.dockEdgeClearanceFor(screen?.name, edge) : 0
    }
    function open() { if (!gaming && screen) { PopupState.close(); opened = true } }
    function close() { opened = false }
    function toggle() { opened ? close() : open() }
    screen: Shared.Screens.main
    visible: opened && !gaming && Shared.Screens.main !== null
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    color: "transparent"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "oninix-tool"
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    Rectangle {
        anchors.fill: parent
        color: Qt.alpha(Colors.darkBackground, 0.55)
        MouseArea { anchors.fill: parent; onClicked: root.close() }
    }
    FocusScope {
        id: scope
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: (root.leftInset - root.rightInset) / 2
        anchors.verticalCenterOffset: (root.topInset - root.bottomInset) / 2
        width: Math.max(0, Math.min(root.cardWidth, root.width - root.leftInset - root.rightInset - Shared.DesktopStyle.px(80)))
        height: Math.max(0, Math.min(root.cardHeight, root.height - root.topInset - root.bottomInset - Shared.DesktopStyle.px(120)))
        focus: root.opened
        Keys.onEscapePressed: root.close()
        Rectangle {
            anchors.fill: parent
            radius: Shared.DesktopStyle.radiusWindow
            color: Colors.surface
            border.width: Shared.DesktopStyle.stroke; border.color: Colors.windowOutline
            MouseArea { anchors.fill: parent }
        }
        ColumnLayout {
            anchors { fill: parent; margins: Shared.DesktopStyle.space4 }
            spacing: Shared.DesktopStyle.space3
            RowLayout {
                visible: root.showHeading
                Layout.fillWidth: true
                UiLabel { text: root.title; font.pixelSize: Shared.DesktopStyle.textHeadline; font.weight: Font.DemiBold; Layout.fillWidth: true }
                UiButton { subtle: true; glyph: "󰅖"; Accessible.name: "Close " + root.title; onClicked: root.close() }
            }
            Flickable {
                id: flick
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true
                contentWidth: width; contentHeight: body.implicitHeight
                ColumnLayout { id: body; width: flick.width }
            }
        }
    }
}
