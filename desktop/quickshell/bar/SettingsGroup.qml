import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

ColumnLayout {
    id: root
    property string title: ""
    property string footer: ""
    default property alias rows: box.data
    Layout.fillWidth: true
    spacing: Shared.DesktopStyle.space2
    SectionLabel {
        visible: root.title !== ""
        Layout.leftMargin: Shared.DesktopStyle.space1
        text: root.title
    }
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: box.implicitHeight
        radius: Shared.DesktopStyle.radiusCard
        color: Colors.surfaceRaised
        border.width: Shared.DesktopStyle.stroke; border.color: Colors.outline
        ColumnLayout { id: box; anchors { left: parent.left; right: parent.right; top: parent.top } spacing: 0 }
    }
    UiLabel {
        visible: root.footer !== ""
        Layout.fillWidth: true; Layout.leftMargin: Shared.DesktopStyle.space1; Layout.rightMargin: Shared.DesktopStyle.space1
        text: root.footer; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall
    }
}
