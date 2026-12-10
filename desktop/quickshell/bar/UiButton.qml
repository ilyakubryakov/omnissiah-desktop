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
    property bool hasCursor: false
    property string size: ""
    readonly property bool hovered: mouse.containsMouse || hasCursor
    signal clicked()
    readonly property color ink: selected ? Colors.onText : primary ? Colors.onAccent : danger ? Colors.dangerText : Colors.foreground
    readonly property int reservedBorder: Shared.DesktopStyle.focusWidth
    readonly property real horizontalInset: text === "" ? reservedBorder : Math.max(Shared.DesktopStyle.controlPadding, reservedBorder)
    readonly property real naturalContentWidth: Math.ceil(labelMeasure.advanceWidth) + (glyph ? icon.implicitWidth + (text ? Shared.DesktopStyle.space2 : 0) : 0)
    implicitHeight: size === "small" ? Shared.DesktopStyle.controlHeightSmall : Shared.DesktopStyle.controlHeight
    implicitWidth: text === "" ? implicitHeight : naturalContentWidth + 2 * Shared.DesktopStyle.controlPadding
    radius: Shared.DesktopStyle.radiusControl
    color: selected ? Colors.stateOn : primary ? Colors.accent : subtle ? "transparent" : Colors.controlFill
    opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
    scale: mouse.pressed && enabled ? Shared.DesktopStyle.pressScale : 1
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: if (enabled) clicked()
    Keys.onReturnPressed: if (enabled) clicked()
    Keys.onSpacePressed: if (enabled) clicked()
    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.control; easing.type: Easing.InOutQuad } }
    Behavior on scale {
        NumberAnimation {
            duration: Shared.DesktopStyle.press
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Shared.DesktopStyle.easeOut
        }
    }
    TextMetrics { id: labelMeasure; text: root.text; font: label.font }
    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: mouse.pressed ? Colors.statePressed : root.hovered ? Colors.stateHover : "transparent"
        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad } }
    }
    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: "transparent"
        border.width: root.reservedBorder
        border.color: root.activeFocus ? (root.danger ? Colors.dangerText : Colors.accent) : "transparent"
        Behavior on border.color { ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad } }
    }
    RowLayout {
        anchors.verticalCenter: parent.verticalCenter
        x: root.alignLeft ? root.horizontalInset : (parent.width - width) / 2
        width: Math.min(root.naturalContentWidth, Math.max(0, parent.width - 2 * root.horizontalInset))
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
    MouseArea {
        id: mouse
        anchors.fill: parent
        scale: root.scale > 0 ? 1 / root.scale : 1
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
