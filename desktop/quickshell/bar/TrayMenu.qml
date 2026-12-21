import QtQuick
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared

Dropdown {
    id: menu

    property var item: null
    property var stack: []
    cardWidth: Shared.DesktopStyle.cardNarrow

    function show(trayItem, anchor) {
        if (open && item === trayItem) { open = false; return }
        item = trayItem
        anchorItem = anchor
        stack = [trayItem.menu]
        open = true
    }

    function plain(text) {
        return (text || "").replace(/__/g, "\u0000").replace(/_/g, "").replace(/\u0000/g, "_")
    }

    onOpenChanged: if (!open) { stack = []; item = null }
    Connections {
        target: menu.item
        function onHasMenuChanged() { if (!menu.item?.hasMenu) menu.open = false }
    }
    onItemChanged: if (!item && open) open = false

    TrayMenuOwners {
        id: openers
        stack: menu.stack
        onInvalidated: menu.open = false
    }
    function invoke(entry) {
        if (!entry || !entry.enabled || entry.isSeparator) return
        if (entry.hasChildren) { stack = stack.concat([entry]); return }
        entry.triggered()
        open = false
    }
    onVisibleChanged: if (visible) keyboard.forceActiveFocus()
    Item {
        id: keyboard
        focus: true
        Layout.preferredHeight: 0
        Keys.onPressed: event => {
            if (!menu.open) return
            switch (event.key) {
            case Qt.Key_Down: case Qt.Key_J: openers.step(1); break
            case Qt.Key_Up: case Qt.Key_K: openers.step(-1); break
            case Qt.Key_Left: case Qt.Key_H: case Qt.Key_Backspace:
                if (menu.stack.length > 1) menu.stack = menu.stack.slice(0, -1)
                else menu.open = false
                break
            case Qt.Key_Right: case Qt.Key_L:
                if (openers.rows[openers.cursor]?.hasChildren) menu.invoke(openers.rows[openers.cursor])
                break
            case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space:
                if (!event.isAutoRepeat) menu.invoke(openers.rows[openers.cursor])
                break
            case Qt.Key_Escape: menu.open = false; break
            default: return
            }
            event.accepted = true
        }
    }

    DropdownRow {
        visible: menu.stack.length > 1
        glyph: "\u{F0141}"
        label: "Back"
        onClicked: menu.stack = menu.stack.slice(0, -1)
    }

    Repeater {
        model: openers.entries

        Item {
            id: entry
            required property var modelData
            required property int index
            Layout.fillWidth: true
            implicitHeight: modelData.isSeparator ? Shared.DesktopStyle.px(9) : row.implicitHeight

            Rectangle {
                visible: entry.modelData.isSeparator
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: 1
                color: Colors.lightBackground
            }

            DropdownRow {
                id: row
                visible: !entry.modelData.isSeparator
                width: parent.width
                enabled: entry.modelData.enabled
                highlighted: entry.index === openers.cursor
                opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
                label: menu.plain(entry.modelData.text)
                current: entry.modelData.checkState === Qt.Checked
                glyph: entry.modelData.buttonType === QsMenuButtonType.CheckBox
                    ? (current ? "\u{F0132}" : "\u{F0131}")
                    : entry.modelData.buttonType === QsMenuButtonType.RadioButton
                    ? (current ? "\u{F043E}" : "\u{F043D}")
                    : ""
                detail: entry.modelData.hasChildren ? "\u{F0142}" : ""
                onClicked: menu.invoke(entry.modelData)
            }
        }
    }
}
