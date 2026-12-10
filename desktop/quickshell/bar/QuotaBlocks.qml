pragma ComponentBehavior: Bound
import QtQuick
import "../shared" as Shared

Row {
    id: root
    property real fill: 0
    property int count: 5
    property int side: Shared.DesktopStyle.px(8)
    spacing: Shared.DesktopStyle.gapHair
    function ramp(t) {
        return t < 0.5 ? Colors.mix(Colors.accent, Colors.yellow, t * 2) : Colors.mix(Colors.yellow, Colors.red, (t - 0.5) * 2)
    }
    Repeater {
        model: root.count
        Rectangle {
            id: cell
            required property int index
            readonly property real part: Math.max(0, Math.min(1, root.fill * root.count - index))
            readonly property color ink: root.ramp(root.count > 1 ? index / (root.count - 1) : 0)
            width: root.side; height: root.side
            radius: Shared.DesktopStyle.gapHair
            color: Colors.outline
            Item {
                height: parent.height; clip: true
                width: Math.round(parent.width * cell.part)
                Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
                Rectangle {
                    width: cell.width; height: cell.height; radius: cell.radius
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.lighter(cell.ink, 1.25) }
                        GradientStop { position: 1; color: cell.ink }
                    }
                }
            }
        }
    }
}
