pragma ComponentBehavior: Bound
import QtQuick
import "../shared" as Shared

Item {
    id: root
    property var model: []
    property string current: ""
    property bool fill: true
    property string size: ""
    signal chosen(string id)
    readonly property int inset: Shared.DesktopStyle.gapHair
    readonly property int count: model ? model.length : 0
    readonly property real widest: {
        let w = 0
        for (let i = 0; i < measures.count; i++) w = Math.max(w, measures.itemAt(i) ? measures.itemAt(i).advanceWidth : 0)
        return Math.ceil(w) + 2 * Shared.DesktopStyle.controlPadding
    }
    readonly property real naturalWidth: count * widest + 2 * inset
    implicitWidth: naturalWidth
    implicitHeight: size === "small" ? Shared.DesktopStyle.controlHeightSmall : Shared.DesktopStyle.controlHeight
    opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
    readonly property int trackWidth: Math.round(fill ? width : Math.min(width, naturalWidth))
    readonly property int segmentWidth: count > 0 ? Math.floor((trackWidth - 2 * inset) / count) : 0
    Repeater {
        id: measures
        model: root.model
        Item {
            id: measured
            required property var modelData
            readonly property real advanceWidth: metrics.advanceWidth
            visible: false
            TextMetrics {
                id: metrics; text: measured.modelData.title
                font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.buttonFontSize; font.weight: Font.DemiBold
            }
        }
    }
    Rectangle {
        id: track
        width: root.trackWidth; height: root.height
        radius: Shared.DesktopStyle.radiusControl
        color: Colors.controlFill
        Repeater {
            model: root.model
            Rectangle {
                id: segment
                required property var modelData
                required property int index
                readonly property bool active: root.current === modelData.id
                x: root.inset + index * root.segmentWidth
                y: root.inset
                width: index === root.count - 1 ? track.width - root.inset - x : root.segmentWidth
                height: track.height - 2 * root.inset
                radius: Math.max(0, track.radius - root.inset)
                color: active ? Colors.stateOn : "transparent"
                border.width: activeFocus ? Shared.DesktopStyle.focusWidth : 0; border.color: Colors.accent
                Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
                activeFocusOnTab: true
                Accessible.role: Accessible.RadioButton; Accessible.name: modelData.title
                Accessible.checked: active
                Accessible.onPressAction: root.chosen(modelData.id)
                Keys.onReturnPressed: root.chosen(modelData.id)
                Keys.onSpacePressed: root.chosen(modelData.id)
                Rectangle {
                    anchors.fill: parent; radius: parent.radius
                    color: mouse.pressed ? Colors.statePressed : mouse.containsMouse && !segment.active ? Colors.stateHover : "transparent"
                }
                Text {
                    anchors.centerIn: parent
                    width: Math.min(implicitWidth, parent.width - Shared.DesktopStyle.space1)
                    elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                    text: segment.modelData.title
                    textFormat: Text.PlainText
                    color: segment.active ? Colors.onText : Colors.foreground
                    font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.buttonFontSize
                    font.weight: segment.active ? Font.DemiBold : Font.Normal
                }
                MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.chosen(segment.modelData.id) }
            }
        }
    }
}
