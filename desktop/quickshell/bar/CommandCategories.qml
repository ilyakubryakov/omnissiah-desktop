pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtCore as Core
import Quickshell
import "../shared" as Shared
import "CommandLogic.js" as Logic

Item {
    id: root
    required property string selected
    signal choose(string category)
    property var order: Logic.orderedIds("")
    Component.onCompleted: order = Logic.orderedIds(String(prefs.value("ids", "")))
    property bool narrow: false
    implicitWidth: Shared.DesktopStyle.px(narrow ? 46 : 164)
    readonly property real step: Math.min(Math.max(Shared.DesktopStyle.rowHeight, Shared.DesktopStyle.controlHeight), height / order.length)
    property int dragging: -1
    property int destination: -1

    Core.Settings {
        id: prefs
        location: "file://" + (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix-command-order.ini"
    }

    function targetAt(x, y) {
        if (x < 0 || y < 0 || x >= width || y >= step * order.length) return -1
        return Math.floor(y / step)
    }
    function finish(commit) {
        const next = Logic.moveId(order, dragging, destination)
        dragging = destination = -1
        if (commit && next !== order) {
            order = next
            prefs.setValue("ids", next.join(","))
            prefs.sync()
        }
    }

    Repeater {
        model: Logic.scopes
        delegate: Item {
            id: tab
            required property var modelData
            readonly property int position: root.order.indexOf(modelData[0])
            readonly property string digit: Logic.scopeNumber(position)
            readonly property color ink: chosen ? Colors.onText :
                moving || pointer.containsMouse ? Colors.foreground : Colors.muted
            readonly property bool chosen: root.selected === modelData[0]
            readonly property bool moving: root.dragging === position
            y: Math.round(position * root.step)
            width: root.width
            height: Math.round((position + 1) * root.step) - y
            z: moving ? 1 : 0
            objectName: "category-" + modelData[0]
            Accessible.role: Accessible.PageTab
            Accessible.name: modelData[1]
            Accessible.selected: chosen
            Accessible.description: (digit ? "Ctrl+" + digit + " · " : "") + "Drag to reorder"
            ToolTip.visible: pointer.containsMouse && root.dragging < 0
            ToolTip.delay: root.narrow ? 250 : 700
            ToolTip.text: modelData[1] + " · " + Accessible.description
            Accessible.onPressAction: root.choose(modelData[0])
            Rectangle {
                width: parent.width; height: parent.height - Shared.DesktopStyle.gapHair
                x: tab.moving ? pointer.mouseX - pointer.start.x : 0
                y: tab.moving ? pointer.mouseY - pointer.start.y : 0
                radius: Shared.DesktopStyle.radiusControl
                color: tab.moving ? Colors.surfaceRaised : tab.chosen ? Colors.stateOn :
                    pointer.containsMouse ? Colors.stateHover : "transparent"
                border.width: tab.moving ? Shared.DesktopStyle.stroke : 0
                border.color: Colors.accent
                Rectangle {
                    visible: tab.chosen
                    anchors.verticalCenter: parent.verticalCenter
                    width: Shared.DesktopStyle.focusWidth
                    height: parent.height * 0.56
                    radius: width / 2
                    color: Colors.accent
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Shared.DesktopStyle.space3
                    anchors.rightMargin: Shared.DesktopStyle.space3
                    spacing: Shared.DesktopStyle.space3
                    UiIcon {
                        Layout.alignment: Qt.AlignCenter
                        text: tab.modelData[2]
                        color: tab.ink
                    }
                    UiLabel {
                        Layout.fillWidth: true
                        visible: !root.narrow
                        text: tab.modelData[1]
                        color: tab.chosen ? Colors.onText : Colors.foreground
                        font.weight: tab.chosen ? Font.DemiBold : Font.Normal
                        font.pixelSize: Shared.DesktopStyle.textLabel
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }
                    UiLabel {
                        visible: !root.narrow && !!tab.digit
                        text: tab.digit
                        color: tab.ink
                        font.pixelSize: Shared.DesktopStyle.textSmall
                    }
                }
            }
            Rectangle {
                visible: tab.position === root.destination && !tab.moving
                y: root.destination < root.dragging ? 0 : parent.height - height
                width: parent.width
                height: Shared.DesktopStyle.focusWidth
                radius: height / 2
                color: Colors.accent
            }
            MouseArea {
                id: pointer
                anchors.fill: parent
                hoverEnabled: true
                preventStealing: true
                cursorShape: tab.moving ? Qt.ClosedHandCursor : Qt.PointingHandCursor
                property point start
                onPressed: mouse => { start = Qt.point(mouse.x, mouse.y) }
                onPositionChanged: mouse => {
                    if (!pressed) return
                    if (!tab.moving && Math.hypot(mouse.x - start.x, mouse.y - start.y) >= Qt.styleHints.startDragDistance)
                        root.dragging = tab.position
                    if (tab.moving) root.destination = root.targetAt(tab.x + mouse.x, tab.y + mouse.y)
                }
                onReleased: mouse => {
                    if (tab.moving) {
                        root.destination = root.targetAt(tab.x + mouse.x, tab.y + mouse.y)
                        root.finish(true)
                    } else if (containsMouse) root.choose(tab.modelData[0])
                }
                onCanceled: root.finish(false)
            }
        }
    }
}
