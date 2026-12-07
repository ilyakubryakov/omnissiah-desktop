pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "NotificationLogic.js" as Logic

ColumnLayout {
    id: root
    required property var stack
    property bool expanded: false
    property real now: Date.now()
    readonly property bool single: stack.rows.length === 1
    readonly property int edges: Logic.shadowEdges(stack)
    property string owner: ""
    property string editingKey: ""
    property bool editingWholeApp: false
    signal editRequested(string key)
    signal scopeRequested(bool wholeApp)
    signal toggled()
    signal actionInvoked()
    Layout.fillWidth: true
    spacing: Shared.DesktopStyle.space1
    function clear() { for (const part of Logic.chunks(stack.ids, 200)) DesktopData.act("dismiss", part) }

    Item {
        id: pile
        visible: root.single || !root.expanded
        Layout.fillWidth: true
        implicitHeight: top.implicitHeight + root.edges * Shared.DesktopStyle.space1
        Repeater {
            model: root.edges
            Rectangle {
                required property int index
                readonly property int level: root.edges - index
                x: level * Shared.DesktopStyle.space2
                width: pile.width - 2 * x
                height: Shared.DesktopStyle.space4
                y: pile.height - (root.edges - level) * Shared.DesktopStyle.space1 - height
                radius: Shared.DesktopStyle.radiusCard
                color: Colors.surfaceRaised
                border.width: Shared.DesktopStyle.stroke; border.color: Colors.outline
                opacity: level === 1 ? 0.8 : 0.55
            }
        }
        NotificationBody {
            id: top
            anchors { left: parent.left; right: parent.right; top: parent.top }
            notification: root.stack.rows[0].notification
            live: root.stack.rows[0].live
            count: root.stack.rows[0].count
            ids: root.stack.ids
            stackCount: root.single ? 0 : root.stack.count
            expandable: !root.single
            delivery: true
            editing: Logic.rowEdited(root.stack.rows[0], root.owner, root.editingKey)
            wholeApp: root.editingWholeApp
            onEditRequested: open => root.editRequested(open ? Logic.editorKey(root.owner, root.stack.rows[0].notification.id) : "")
            onScopeRequested: whole => root.scopeRequested(whole)
            now: root.now
            onExpandRequested: root.toggled()
            onActionInvoked: root.actionInvoked()
        }
    }

    RowLayout {
        visible: !root.single && root.expanded
        Layout.fillWidth: true; spacing: Shared.DesktopStyle.space1
        SectionLabel { text: root.stack.title + " · " + root.stack.count; color: Colors.foreground }
        UiButton { subtle: true; size: "small"; text: "Show less"; onClicked: root.toggled() }
        UiButton {
            subtle: true; size: "small"; text: "Clear"; enabled: !DesktopData.busy
            Accessible.name: "Clear " + root.stack.count + " notifications from " + root.stack.title
            onClicked: root.clear()
        }
    }
    Repeater {
        model: !root.single && root.expanded ? root.stack.rows : []
        NotificationBody {
            required property var modelData
            notification: modelData.notification
            ids: modelData.ids
            count: modelData.count
            live: modelData.live
            showSender: false
            delivery: true
            editing: Logic.rowEdited(modelData, root.owner, root.editingKey)
            wholeApp: root.editingWholeApp
            onEditRequested: open => root.editRequested(open ? Logic.editorKey(root.owner, modelData.notification.id) : "")
            onScopeRequested: whole => root.scopeRequested(whole)
            now: root.now
            onActionInvoked: root.actionInvoked()
        }
    }
}
