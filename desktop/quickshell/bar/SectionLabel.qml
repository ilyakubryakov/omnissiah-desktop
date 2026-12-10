import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

UiLabel {
    Layout.fillWidth: true
    color: Colors.muted
    font.pixelSize: Shared.DesktopStyle.textSmall
    font.weight: Font.DemiBold
    topPadding: Math.ceil(font.pixelSize * 0.15)
    elide: Text.ElideRight
    wrapMode: Text.NoWrap
}
