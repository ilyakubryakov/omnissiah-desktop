import QtQuick
import "../shared" as Shared

Rectangle {
    id: root
    property bool checked: false
    property string name: ""
    signal toggled(bool checked)
    readonly property int inset: Shared.DesktopStyle.gapHair
    implicitWidth: Shared.DesktopStyle.px(44)
    implicitHeight: Shared.DesktopStyle.px(24)
    radius: Math.min(height / 2, Shared.DesktopStyle.radiusControl)
    color: checked ? Colors.accent : Colors.controlFill
    border.width: checked ? 0 : Shared.DesktopStyle.stroke
    border.color: Colors.outline
    opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
    activeFocusOnTab: true
    Accessible.role: Accessible.CheckBox
    Accessible.name: name
    Accessible.checked: checked
    Accessible.onPressAction: if (enabled) toggled(!checked)
    Keys.onReturnPressed: if (enabled) toggled(!checked)
    Keys.onSpacePressed: if (enabled) toggled(!checked)
    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    Rectangle {
        visible: root.activeFocus
        anchors.fill: parent; anchors.margins: -(root.inset + border.width)
        radius: root.radius ? root.radius + root.inset + border.width : root.radius
        color: "transparent"
        border.width: Math.max(2, Shared.DesktopStyle.focusWidth); border.color: Colors.foreground
    }
    Rectangle {
        id: knob
        width: height; height: parent.height - 2 * root.inset - 2 * (root.checked ? 0 : root.border.width)
        anchors.verticalCenter: parent.verticalCenter
        x: root.checked ? parent.width - width - root.inset : root.inset + root.border.width
        radius: Math.max(0, parent.radius - root.inset)
        color: root.checked ? Colors.onAccent : mouse.containsMouse ? Colors.foreground : Colors.muted
        Behavior on x { NumberAnimation { duration: Shared.DesktopStyle.fast; easing.type: Easing.OutCubic } }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.toggled(!root.checked) }
}
