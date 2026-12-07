import "../shared" as Shared
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: root
    property string text: ""
    property string glyph: ""
    property bool selected: false
    property bool subtle: false
    property bool primary: false
    property bool alignLeft: false
    property bool danger: false
    property string size: ""
    readonly property bool hovered: mouse.containsMouse
    signal clicked()
    readonly property color ink: selected ? Colors.onText : primary ? Colors.onAccent : danger ? Colors.dangerText : Colors.foreground
    readonly property real naturalContentWidth: Math.ceil(labelMeasure.advanceWidth) + (glyph ? icon.implicitWidth + (text ? Shared.DesktopStyle.space2 : 0) : 0)
    implicitHeight: size === "small" ? Shared.DesktopStyle.controlHeightSmall : Shared.DesktopStyle.controlHeight
    implicitWidth: text === "" ? implicitHeight : naturalContentWidth + 2 * Shared.DesktopStyle.controlPadding
    radius: Shared.DesktopStyle.radiusControl
    color: selected ? Colors.stateOn : primary ? Colors.accent : subtle ? "transparent" : Colors.controlFill
    border.width: activeFocus ? Shared.DesktopStyle.focusWidth : 0
    border.color: danger ? Colors.dangerText : Colors.accent
    opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: clicked()
    Keys.onReturnPressed: clicked()
    Keys.onSpacePressed: clicked()
    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    TextMetrics { id: labelMeasure; text: root.text; font: label.font }
    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: mouse.pressed ? Colors.statePressed : mouse.containsMouse ? Colors.stateHover : "transparent"
        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    }
    RowLayout {
        anchors.verticalCenter: parent.verticalCenter
        x: root.alignLeft ? Shared.DesktopStyle.controlPadding : (parent.width - width) / 2
        width: Math.min(root.naturalContentWidth, Math.max(0, parent.width - (root.text === "" ? 0 : 2 * Shared.DesktopStyle.controlPadding)))
        spacing: Shared.DesktopStyle.space2
        UiIcon {
            id: icon
            visible: root.glyph !== ""
            text: root.glyph
            color: root.ink
            size: Shared.DesktopStyle.iconSmall
        }
        Text {
            id: label
            visible: root.text !== ""
            Layout.fillWidth: true
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignHCenter
            text: root.text
            textFormat: Text.PlainText
            color: root.ink
            font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.buttonFontSize
            font.weight: root.selected || root.primary ? Font.DemiBold : Font.Normal
        }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
}
