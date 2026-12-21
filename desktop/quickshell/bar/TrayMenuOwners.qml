pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "PanelInput.js" as InputLogic

QtObject {
    id: root
    required property var stack
    signal invalidated()
    property var owners: []
    readonly property var current: owners.length ? owners[owners.length - 1] : null
    readonly property var entries: current?.children || null
    readonly property var rows: entries?.values || []
    property int cursor: -1
    property Component factory: Component {
        QsMenuOpener {
            onMenuChanged: if (!menu) Qt.callLater(root.checkHandles)
        }
    }
    function checkHandles() {
        if (owners.some(owner => !owner?.menu)) invalidated()
    }
    function sync() {
        if (stack.some(item => !item)) { invalidated(); return }
        let common = 0
        while (common < owners.length && common < stack.length && owners[common].menu === stack[common]) common++
        const next = owners.slice(0, common)
        for (let i = common; i < stack.length; i++) {
            next.push(factory.createObject(root, {menu: stack[i]}))
        }
        const previous = owners
        cursor = -1
        owners = next
        for (let i = previous.length - 1; i >= common; i--) previous[i].destroy()
    }
    function step(direction) {
        cursor = InputLogic.nextEnabled(rows.map(r => r?.isSeparator ? null : r), cursor, direction)
    }
    onRowsChanged: if (cursor >= 0 && (!rows[cursor]?.enabled || rows[cursor]?.isSeparator)) step(1)
    property bool ready: false
    onStackChanged: if (ready) sync()
    Component.onCompleted: { ready = true; sync() }
}
