import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import "../shared" as Shared

PopupWindow {
    id: drop

    required property Item anchorItem
    required property var barWindow
    property bool open: false
    property int cardWidth: Shared.DesktopStyle.cardNarrow
    default property alias content: column.data

    anchor.item: PopupState.panelAnchor(anchorItem)
    anchor.edges: barWindow.edge === "bottom" ? Edges.Top
        : barWindow.edge === "left" ? Edges.Right
        : barWindow.edge === "right" ? Edges.Left : Edges.Bottom
    anchor.gravity: anchor.edges
    anchor.margins.top: barWindow.edge === "top" ? Shared.DesktopStyle.px(4) : 0
    anchor.margins.bottom: barWindow.edge === "bottom" ? Shared.DesktopStyle.px(4) : 0
    anchor.margins.left: barWindow.edge === "left" ? Shared.DesktopStyle.px(4) : 0
    anchor.margins.right: barWindow.edge === "right" ? Shared.DesktopStyle.px(4) : 0
    readonly property int paintMargin: Shared.DesktopStyle.px(2)
    implicitWidth: cardWidth + 2 * paintMargin
    implicitHeight: column.implicitHeight + 2 * (Shared.DesktopStyle.space2 + paintMargin)
    visible: open
    color: "transparent"

    HyprlandFocusGrab {
        windows: [drop, drop.barWindow]
        active: drop.open
        onCleared: drop.open = false
    }

    Rectangle {
        anchors.fill: parent
        anchors.margins: drop.paintMargin
        color: Colors.background
        radius: Shared.DesktopStyle.radiusCard
        border.pixelAligned: false
        border.width: Shared.DesktopStyle.windowStroke(Screen.name, Screen.devicePixelRatio)
        border.color: Colors.windowOutline

        ColumnLayout {
            id: column
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.space2 }
            spacing: Shared.DesktopStyle.gapHair
        }
    }
}
