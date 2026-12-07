import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../shared" as Shared

ComboBox {
    id: control
    Layout.fillWidth: true
    implicitHeight: Shared.DesktopStyle.metrics.control_height
    font.family: Colors.textFont
    font.pixelSize: Shared.DesktopStyle.comboFontSize
    leftPadding: Shared.DesktopStyle.controlPadding
    background: Rectangle {
        radius: Shared.DesktopStyle.radiusControl
        color: Colors.surface
        border.width: control.activeFocus ? Shared.DesktopStyle.focusWidth : Shared.DesktopStyle.stroke
        border.color: control.activeFocus || control.popup.visible ? Colors.accent : Colors.outline
        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    }
    palette.button: Colors.selection
    palette.buttonText: Colors.foreground
    palette.base: Colors.background
    palette.text: Colors.foreground
    palette.window: Colors.background
    palette.windowText: Colors.foreground
    palette.highlight: Colors.accent
    palette.highlightedText: Colors.background
}
