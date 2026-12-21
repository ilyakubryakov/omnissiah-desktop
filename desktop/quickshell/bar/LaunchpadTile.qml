import QtQuick
import "../shared" as Shared

Item {
    id: tile

    required property var pad
    required property string key
    property bool selected: false
    readonly property bool isFolder: key.startsWith("folder:")
    readonly property string itemId: key.slice(key.indexOf(":") + 1)
    readonly property var entry: isFolder ? null : pad.apps[itemId] || null
    readonly property var folder: isFolder ? pad.st.folders[itemId] || null : null
    readonly property bool hovered: pad.hover !== null && pad.hover.target === key
    readonly property bool dropInto: hovered && pad.hover.into

    width: pad.cellW
    height: pad.cellH
    opacity: pad.drag === key ? 0.25 : 1

    Rectangle {
        anchors.fill: parent
        anchors.margins: Shared.DesktopStyle.px(6)
        radius: Shared.DesktopStyle.radiusCard
        color: Colors.bright
        opacity: tile.selected ? 0.16 : mouse.containsMouse && pad.drag === "" ? 0.07 : 0
    }

    Rectangle {
        visible: tile.hovered && !tile.dropInto
        x: pad.hover && pad.hover.after ? parent.width - width : 0
        y: art.y
        width: Shared.DesktopStyle.px(3)
        height: Shared.DesktopStyle.px(72)
        radius: Shared.DesktopStyle.radiusBadge
        color: Colors.accent
    }

    Item {
        id: art
        width: Shared.DesktopStyle.px(72)
        height: Shared.DesktopStyle.px(72)
        y: Shared.DesktopStyle.px(20)
        anchors.horizontalCenter: parent.horizontalCenter
        scale: tile.dropInto ? 1.1 : 1
        Behavior on scale { NumberAnimation { duration: Shared.DesktopStyle.control; easing.type: Easing.BezierSpline; easing.bezierCurve: Shared.DesktopStyle.easeOut } }

        LaunchpadIcon {
            visible: !tile.isFolder
            anchors.fill: parent
            entry: tile.entry
            sourceSize: Qt.size(Shared.DesktopStyle.px(128), Shared.DesktopStyle.px(128))
        }
        Rectangle {
            visible: tile.isFolder
            anchors.fill: parent
            radius: Shared.DesktopStyle.radiusCard
            color: Qt.rgba(Colors.lightBackground.r, Colors.lightBackground.g, Colors.lightBackground.b, 0.72)
            border.width: tile.dropInto ? Shared.DesktopStyle.px(2) : 1
            border.color: tile.dropInto ? Colors.accent : Colors.outline

            Grid {
                anchors.centerIn: parent
                columns: 3
                spacing: Shared.DesktopStyle.spaceUnit
                Repeater {
                    model: tile.isFolder ? pad.folderApps(tile.itemId).slice(0, 9) : []
                    LaunchpadIcon {
                        required property var modelData
                        width: Shared.DesktopStyle.px(16)
                        height: Shared.DesktopStyle.px(16)
                        entry: pad.apps[modelData] || null
                        sourceSize: Qt.size(Shared.DesktopStyle.px(32), Shared.DesktopStyle.px(32))
                        mipmap: false
                    }
                }
            }
        }
        Rectangle {
            visible: !tile.isFolder && tile.dropInto
            anchors.fill: parent
            anchors.margins: -Shared.DesktopStyle.px(6)
            radius: Shared.DesktopStyle.radiusWindow
            color: "transparent"
            border.width: Shared.DesktopStyle.px(2)
            border.color: Colors.accent
        }
    }

    Text {
        id: titleLabel
        textFormat: Text.PlainText
        anchors.top: art.bottom
        anchors.topMargin: Shared.DesktopStyle.px(10)
        anchors.horizontalCenter: parent.horizontalCenter
        width: parent.width - Shared.DesktopStyle.px(12)
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        text: tile.isFolder ? (tile.folder ? tile.folder.name : "") : (tile.entry ? tile.entry.name : "")
        color: Colors.bright
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textLabel
    }

    Text {
        visible: tile.selected && !tile.isFolder && text !== ""
        anchors.top: titleLabel.bottom
        anchors.horizontalCenter: parent.horizontalCenter
        width: titleLabel.width
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        elide: Text.ElideRight
        text: pad.heldModifiers & Qt.AltModifier ? (PinnedApps.contains(tile.itemId) ? "Enter to unpin" : "Enter to pin")
            : pad.heldModifiers & Qt.ControlModifier ? "Enter to copy name"
            : pad.heldModifiers & Qt.ShiftModifier ? "Enter to copy ID" : pad.versions[tile.itemId] || ""
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textMicro
        color: Colors.muted
    }
    PointHandler {
        id: directPointer
        acceptedDevices: PointerDevice.TouchScreen | PointerDevice.Stylus | PointerDevice.Airbrush
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        property bool armed: false
        preventStealing: armed
        cursorShape: Qt.PointingHandCursor
        property point start
        property bool moved: false
        onPressed: m => {
            start = Qt.point(m.x, m.y)
            moved = false
            armed = !directPointer.active && m.source === Qt.MouseEventNotSynthesized && pad.canDrag
        }
        onPressAndHold: if (pad.canDrag && !armed) {
            armed = true
            moved = true
            pad.beginDrag(tile.key)
            const p = mapToItem(null, mouseX, mouseY)
            pad.moveDrag(p.x, p.y)
        }
        onCanceled: {
            if (moved && pad.drag === tile.key) pad.beginDrag("")
            armed = false
        }
        onPositionChanged: m => {
            if (!pressed || !armed) return
            if (!moved && pad.canDrag && Math.hypot(m.x - start.x, m.y - start.y) > Shared.DesktopStyle.px(8)) {
                moved = true
                pad.beginDrag(tile.key)
            }
            if (moved) {
                const p = mapToItem(null, m.x, m.y)
                pad.moveDrag(p.x, p.y)
            }
        }
        onReleased: m => {
            armed = false
            if (!moved) return
            const p = mapToItem(null, m.x, m.y)
            pad.endDrag(p.x, p.y)
        }
        onClicked: if (!moved) pad.activate(tile.key)
    }
    Rectangle {
        visible: !tile.isFolder && (tile.selected || mouse.containsMouse || pinMouse.containsMouse || PinnedApps.contains(tile.itemId))
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: Shared.DesktopStyle.px(7)
        width: Shared.DesktopStyle.px(28); height: Shared.DesktopStyle.px(28); radius: width / 2
        color: Colors.background
        Text { anchors.centerIn: parent; text: "\u{F0403}"; font.family: Colors.iconFont; font.pixelSize: Shared.DesktopStyle.px(15); color: PinnedApps.contains(tile.itemId) ? Colors.accent : Colors.muted }
        MouseArea { id: pinMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: PinnedApps.toggle(tile.itemId) }
        BarToolTip { target: parent; shown: pinMouse.containsMouse; text: PinnedApps.contains(tile.itemId) ? "Unpin from panel" : "Pin to panel" }
    }

}
