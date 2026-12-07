import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Rectangle {
    id: root
    property string label: ""
    property var value: null
    property string suffix: "%"
    property string detail: ""
    property color tone: Colors.accent
    readonly property bool known: typeof value === "number" && isFinite(value) && value >= 0
    Layout.fillWidth: true; Layout.preferredWidth: 1
    implicitHeight: Shared.DesktopStyle.px(86); radius: Shared.DesktopStyle.radiusSmall
    color: Colors.lightBackground
    ColumnLayout {
        anchors { fill: parent; margins: Shared.DesktopStyle.space3 }
        spacing: Shared.DesktopStyle.space2
        RowLayout {
            Layout.fillWidth: true
            UiLabel { text: root.label; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(12); Layout.fillWidth: true }
            UiLabel { text: root.known ? Math.round(root.value) + root.suffix : "--"; font.pixelSize: Shared.DesktopStyle.textTitle; color: root.known ? root.tone : Colors.muted }
        }
        Rectangle {
            Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.px(5); radius: Shared.DesktopStyle.radiusBadge; color: Colors.selection
            Rectangle {
                height: parent.height; radius: Shared.DesktopStyle.radiusBadge; color: root.tone
                width: parent.width * (root.known ? Math.max(0, Math.min(100, root.value)) / 100 : 0)
                Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
            }
        }
        UiLabel { text: root.detail || (root.known ? "" : "Unavailable"); visible: text !== ""; font.pixelSize: Shared.DesktopStyle.px(10); color: Colors.muted; Layout.fillWidth: true; elide: Text.ElideRight; maximumLineCount: 1 }
    }
}
