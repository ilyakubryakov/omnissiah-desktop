import QtQuick
import "../shared" as Shared

Rectangle {
    id: root
    property bool hasCursor: false
    property bool current: false
    property bool bordered: false
    property color restingFill: "transparent"
    property color cursorFill: Colors.stateOn
    property color currentFill: Colors.surfaceRaised
    property color cursorBorder: Colors.accent
    property color restingBorder: Colors.outline

    radius: Shared.DesktopStyle.radiusRow
    color: hasCursor ? cursorFill : current ? currentFill : restingFill
    border.width: Shared.DesktopStyle.stroke
    border.color: hasCursor ? cursorBorder : bordered ? restingBorder : "transparent"

    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad } }
    Behavior on border.color { ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad } }
}
