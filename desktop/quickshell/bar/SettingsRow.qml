import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Item {
    id: row
    property string title: ""
    property string subtitle: ""
    property bool stacked: false
    default property alias control: slot.data
    Layout.fillWidth: true
    implicitHeight: Math.max(Shared.DesktopStyle.controlHeight + 2 * Shared.DesktopStyle.space1, grid.implicitHeight + 2 * Shared.DesktopStyle.space2)
    readonly property bool first: {
        const kids = parent ? parent.children : []
        for (let i = 0; i < kids.length; i++) if (kids[i].visible && ("stacked" in kids[i])) return kids[i] === row
        return true
    }
    Rectangle {
        visible: !row.first
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: Shared.DesktopStyle.space4; rightMargin: Shared.DesktopStyle.space4 }
        height: Shared.DesktopStyle.stroke; color: Colors.outline
    }
    GridLayout {
        id: grid
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Shared.DesktopStyle.space4; rightMargin: Shared.DesktopStyle.space4 }
        columns: row.stacked ? 1 : 2
        columnSpacing: Shared.DesktopStyle.space4; rowSpacing: Shared.DesktopStyle.space2
        ColumnLayout {
            visible: row.title !== "" || row.subtitle !== ""
            Layout.fillWidth: true; spacing: Shared.DesktopStyle.gapHair
            UiLabel { visible: row.title !== ""; Layout.fillWidth: true; text: row.title }
            UiLabel { visible: row.subtitle !== ""; Layout.fillWidth: true; text: row.subtitle; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall }
        }
        RowLayout {
            id: slot
            Layout.fillWidth: row.stacked
            Layout.alignment: row.stacked ? Qt.AlignLeft : Qt.AlignRight | Qt.AlignVCenter
            spacing: Shared.DesktopStyle.space2
        }
    }
}
