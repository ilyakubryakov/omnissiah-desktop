pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects

// Quickshell's ClippingRectangle hides its source even on the software
// renderer, where there is no shader to paint it. Fall back to square edges.
Item {
    id: root
    default property alias content: frame.data
    property alias color: frame.color
    property alias radius: frame.radius
    readonly property bool rounded: GraphicsInfo.api !== GraphicsInfo.Software && radius > 0

    Rectangle {
        id: frame
        anchors.fill: parent
        clip: true
        layer.enabled: root.rounded
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: mask
        }
    }
    Rectangle {
        id: mask
        anchors.fill: parent
        radius: frame.radius
        visible: false
        layer.enabled: root.rounded
    }
}
