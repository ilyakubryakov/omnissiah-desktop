import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

RowLayout {
    id: header
    property string glyph
    property string title
    property string note
    property color tone: Colors.accent
    default property alias actions: slot.data
    Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
    UiIcon { visible: header.glyph !== ""; text: header.glyph; size: Shared.DesktopStyle.iconMedium; color: header.tone }
    UiLabel {
        text: header.title; Layout.fillWidth: true
        font.pixelSize: Shared.DesktopStyle.textTitle; font.weight: Font.DemiBold
        elide: Text.ElideRight; wrapMode: Text.NoWrap
    }
    UiLabel { visible: header.note !== ""; text: header.note; color: Colors.dim; font.pixelSize: Shared.DesktopStyle.textCaption }
    RowLayout { id: slot; visible: children.length > 0; spacing: Shared.DesktopStyle.space1 }
}
