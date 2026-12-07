import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Rectangle {
    id: root
    property string text: ""
    property string glyph: ""
    property color tone: Colors.accent
    property bool selected: false
    signal clicked()
    implicitHeight: Shared.DesktopStyle.controlHeight
    radius: Shared.DesktopStyle.radiusControl
    color: selected ? Colors.stateOn : "transparent"
    border.width: activeFocus ? Shared.DesktopStyle.focusWidth : 0; border.color: Colors.accent
    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: clicked()
    Keys.onReturnPressed: clicked()
    Keys.onSpacePressed: clicked()
    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: mouse.pressed ? Colors.statePressed : mouse.containsMouse && !root.selected ? Colors.stateHover : "transparent"
    }
    RowLayout {
        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
        spacing: Shared.DesktopStyle.space2
        Rectangle {
            implicitWidth: Shared.DesktopStyle.iconLarge; implicitHeight: implicitWidth
            radius: Shared.DesktopStyle.radiusBadge
            color: root.tone
            UiIcon { anchors.centerIn: parent; text: root.glyph; color: Colors.background; size: Shared.DesktopStyle.iconSmall }
        }
        UiLabel {
            Layout.fillWidth: true
            text: root.text; elide: Text.ElideRight; wrapMode: Text.NoWrap
            color: root.selected ? Colors.onText : Colors.foreground
            font.weight: root.selected ? Font.DemiBold : Font.Normal
        }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
}
