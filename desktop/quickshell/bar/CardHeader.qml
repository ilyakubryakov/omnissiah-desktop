import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

RowLayout {
    id: header
    property string glyph: ""
    property string title: ""
    property string note: ""
    property string meta: ""
    property string detail: ""
    property color tone: Colors.accent
    property real iconSize: Shared.DesktopStyle.iconMedium
    readonly property string metaText: meta !== "" ? meta : note
    readonly property int iconSlot: Math.max(
        Math.round(Shared.DesktopStyle.iconLarge * 7 / 6),
        Math.round(iconSize * 7 / 6)
    )
    default property alias actions: slot.data
    Layout.fillWidth: true
    spacing: Shared.DesktopStyle.space3

    Item {
        id: iconFrame
        visible: header.glyph !== ""
        Layout.preferredWidth: header.iconSlot
        Layout.preferredHeight: Math.max(header.iconSlot, Math.ceil(header.iconSize * 1.2))
        Layout.alignment: Qt.AlignVCenter
        UiIcon {
            anchors.centerIn: parent
            text: header.glyph
            size: header.iconSize
            color: header.tone
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.alignment: Qt.AlignVCenter
        spacing: Shared.DesktopStyle.gapHair

        RowLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2
            UiLabel {
                text: header.title
                Layout.fillWidth: true
                font.pixelSize: Shared.DesktopStyle.textTitle
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
            UiLabel {
                visible: header.detail !== ""
                text: header.detail
                color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.textSmall
                font.weight: Font.DemiBold
                font.features: ({ "tnum": 1 })
                wrapMode: Text.NoWrap
            }
        }

        UiLabel {
            visible: header.metaText !== ""
            text: header.metaText.toUpperCase()
            Layout.fillWidth: true
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.textCaption
            font.weight: Font.DemiBold
            font.letterSpacing: Shared.DesktopStyle.textCaption * 0.11
            elide: Text.ElideRight
            wrapMode: Text.NoWrap
        }
    }

    RowLayout {
        id: slot
        visible: children.length > 0
        Layout.alignment: Qt.AlignVCenter
        spacing: Shared.DesktopStyle.space1
    }
}
