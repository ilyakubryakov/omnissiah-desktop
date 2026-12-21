pragma ComponentBehavior: Bound
import QtQuick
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
    readonly property int gap: Shared.DesktopStyle.gapHair
    readonly property int buttonHeight: Shared.DesktopStyle.controlHeight
    readonly property int iconSize: Shared.DesktopStyle.iconSmall
    readonly property var boxes: Logic.tabRects(order.map(id =>
        Math.ceil(metrics.advanceWidth(Logic.scopes.find(s => s[0] === id)[1]))
        + Math.ceil(iconSize * 1.2) + 3 * Shared.DesktopStyle.space1),
        Math.max(1, width), buttonHeight, gap)
    implicitHeight: boxes[boxes.length - 1].y + buttonHeight
    property int dragging: -1
    property int destination: -1

    Core.Settings {
        id: prefs
        location: "file://" + (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix-command-order.ini"
    }
    FontMetrics {
        id: metrics
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textLabel
        font.weight: Font.Medium
    }

    function targetAt(x, y) {
        if (x < 0 || y < 0 || x > width || y > height) return -1
        return boxes.findIndex(b => x <= b.x + b.width + gap / 2 && y >= b.y - gap / 2 && y <= b.y + buttonHeight + gap / 2)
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
            readonly property var box: root.boxes[position]
            readonly property bool chosen: root.selected === modelData[0]
            readonly property bool moving: root.dragging === position
            x: box.x; y: box.y
            width: box.width; height: root.buttonHeight
            z: moving ? 1 : 0
            objectName: "category-" + modelData[0]
            Accessible.role: Accessible.PageTab
            Accessible.name: modelData[1]
            Accessible.selected: chosen
            Accessible.description: "Drag to reorder"
            Accessible.onPressAction: root.choose(modelData[0])
            Rectangle {
                width: parent.width; height: parent.height
                x: tab.moving ? pointer.mouseX - pointer.start.x : 0
                y: tab.moving ? pointer.mouseY - pointer.start.y : 0
                radius: Shared.DesktopStyle.radiusControl
                color: tab.moving ? Colors.surfaceRaised : tab.chosen ? Colors.stateOn :
                    pointer.containsMouse ? Colors.stateHover : "transparent"
                border.width: tab.moving ? Shared.DesktopStyle.stroke : 0
                border.color: Colors.accent
                Row {
                    anchors.centerIn: parent
                    spacing: Shared.DesktopStyle.space1
                    UiIcon {
                        anchors.verticalCenter: parent.verticalCenter
                        size: root.iconSize
                        text: tab.modelData[2]
                        color: tab.chosen || tab.moving ? Colors.accent : Colors.muted
                    }
                    UiLabel {
                        anchors.verticalCenter: parent.verticalCenter
                        font: metrics.font
                        text: tab.modelData[1]
                        color: tab.chosen ? Colors.onText : Colors.foreground
                        wrapMode: Text.NoWrap
                    }
                }
            }
            Rectangle {
                visible: tab.position === root.destination && !tab.moving
                x: root.destination < root.dragging ? 0 : parent.width - width
                anchors.verticalCenter: parent.verticalCenter
                width: Shared.DesktopStyle.focusWidth
                height: parent.height - Shared.DesktopStyle.space2
                radius: width / 2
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
