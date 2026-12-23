import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Rectangle {
    id: row

    property bool reserveGlyph: true
    property string glyph: ""
    property string label: ""
    property string detail: ""
    property bool current: false
    property bool highlighted: false
    property bool header: false
    signal clicked()

    Layout.fillWidth: true
    Layout.topMargin: header ? Shared.DesktopStyle.px(6) : 0
    implicitHeight: header ? Shared.DesktopStyle.px(20) : Shared.DesktopStyle.controlHeightSmall
    color: !header && (highlighted || hover.containsMouse) ? Colors.selection : "transparent"

    RowLayout {
        anchors { fill: parent; leftMargin: Shared.DesktopStyle.space2; rightMargin: Shared.DesktopStyle.space2 }
        spacing: Shared.DesktopStyle.space2

        Text {
            visible: !row.header && (row.reserveGlyph || !!row.glyph)
            Layout.preferredWidth: Shared.DesktopStyle.px(16)
            text: row.glyph
            color: row.current ? Colors.accent : Colors.muted
            font.family: Colors.iconFont
            font.pixelSize: Shared.DesktopStyle.textLabel
        }
        Text {
            Layout.fillWidth: true
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: row.label
            color: row.header ? Colors.dim : (row.current ? Colors.bright : Colors.foreground)
            font.family: Colors.textFont
            font.pixelSize: row.header ? Shared.DesktopStyle.textCaption : Shared.DesktopStyle.textSmall
            font.capitalization: row.header ? Font.AllUppercase : Font.MixedCase
        }
        Text {
            visible: row.detail !== ""
            Layout.maximumWidth: row.width * 0.55
            elide: Text.ElideRight
            text: row.detail
            color: Colors.dim
            font.family: Colors.iconFont
            font.pixelSize: Shared.DesktopStyle.textCaption
        }
    }

    MouseArea {
        id: hover
        anchors.fill: parent
        enabled: !row.header
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: row.clicked()
    }
}
