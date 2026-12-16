import QtQuick
import Quickshell
import Quickshell.Wayland

Scope {
    id: root
    property bool active: false
    property var exceptScreen: null
    property int topInset: 0
    property int bottomInset: 0
    property int leftInset: 0
    property int rightInset: 0
    property var bottomInsetFor: null
    property var leftInsetFor: null
    property var rightInsetFor: null
    signal clicked()

    Variants {
        model: root.active ? Quickshell.screens.filter(screen => screen !== root.exceptScreen) : []
        PanelWindow {
            required property var modelData
            screen: modelData
            color: "transparent"
            anchors { top: true; bottom: true; left: true; right: true }
            margins {
                top: root.topInset
                bottom: root.bottomInsetFor ? root.bottomInsetFor(modelData.name) : root.bottomInset
                left: root.leftInsetFor ? root.leftInsetFor(modelData.name) : root.leftInset
                right: root.rightInsetFor ? root.rightInsetFor(modelData.name) : root.rightInset
            }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Top
            WlrLayershell.namespace: "oninix-click-catcher"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.AllButtons
                onPressed: root.clicked()
            }
        }
    }
}
