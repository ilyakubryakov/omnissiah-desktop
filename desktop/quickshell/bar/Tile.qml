pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Rectangle {
    id: root
    property string title: ""
    property string subtitle: ""
    property string glyph: ""
    property bool checked: false
    property bool hasDetail: false
    property var keys: []
    property bool dense: false
    property string toolTip: ""
    readonly property bool hovered: hit.containsMouse
    default property alias trailing: slot.data
    signal clicked()
    signal detail()
    readonly property color ink: checked ? Colors.onText : Colors.foreground
    implicitHeight: dense ? Shared.DesktopStyle.rowHeight : Shared.DesktopStyle.tileHeight
    implicitWidth: Shared.DesktopStyle.px(200)
    radius: Shared.DesktopStyle.radiusCard
    color: checked ? Colors.stateOn : Colors.surfaceRaised
    border.width: activeFocus ? Shared.DesktopStyle.focusWidth : Shared.DesktopStyle.stroke
    border.color: activeFocus ? Colors.accent : Colors.outline
    opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: title + (subtitle ? ". " + subtitle : "")
    Accessible.onPressAction: clicked()
    Keys.onReturnPressed: clicked()
    Keys.onSpacePressed: clicked()
    Keys.onRightPressed: if (hasDetail) detail()
    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: hit.pressed ? Colors.statePressed : hit.containsMouse ? Colors.stateHover : "transparent"
    }
    MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
    RowLayout {
        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space3; rightMargin: Shared.DesktopStyle.space2 }
        spacing: Shared.DesktopStyle.space3
        UiIcon { text: root.glyph; size: Shared.DesktopStyle.iconMedium; color: root.ink }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 0
            UiLabel {
                Layout.fillWidth: true; text: root.title; color: root.ink
                font.pixelSize: Shared.DesktopStyle.textLabel; font.weight: Font.DemiBold
                elide: Text.ElideRight; wrapMode: Text.NoWrap
            }
            UiLabel {
                visible: !root.dense && root.subtitle !== ""
                Layout.fillWidth: true; text: root.subtitle; color: root.checked ? Colors.mutedOnState : Colors.muted
                font.pixelSize: Shared.DesktopStyle.textCaption
                elide: Text.ElideRight; wrapMode: Text.NoWrap
            }
        }
        Row {
            visible: root.keys.length > 0
            spacing: Shared.DesktopStyle.gapHair
            Repeater {
                model: root.keys
                Rectangle {
                    id: keycap
                    required property string modelData
                    width: Math.max(height, cap.implicitWidth + Shared.DesktopStyle.space2)
                    height: Shared.DesktopStyle.px(18)
                    radius: Shared.DesktopStyle.radiusBadge
                    color: Colors.controlFill
                    Text {
                        id: cap; anchors.centerIn: parent
                        text: keycap.modelData; textFormat: Text.PlainText; color: Colors.muted
                        font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.textMicro
                    }
                }
            }
        }
        RowLayout { id: slot; visible: children.length > 0; spacing: Shared.DesktopStyle.space1 }
        UiButton {
            visible: root.hasDetail
            subtle: true; size: "small"; glyph: "\u{F0142}"
            Accessible.name: root.title + " settings"
            onClicked: root.detail()
        }
    }
    BarToolTip {
        target: root; shown: hit.containsMouse
        text: root.toolTip || root.title + (root.subtitle ? " · " + root.subtitle : "")
    }
}
