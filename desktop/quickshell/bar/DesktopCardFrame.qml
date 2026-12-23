pragma ComponentBehavior: Bound
import QtQuick
import "../shared" as Shared
import "DesktopCardGeometry.js" as Geometry

Item {
    id: root
    required property string cardId
    required property rect defaultGeometry
    required property size minimumSize
    required property size maximumSize
    required property size workArea
    property alias sourceComponent: body.sourceComponent
    property real aspectRatio: 0
    property int heightInset: 0
    signal activated()
    property bool removable: false
    property string removeLabel: "Remove from desktop"
    signal removeRequested()

    readonly property var shellStored: ShellPrefs.desktopCardLayouts[cardId] || null
    readonly property var legacyStored: DesktopCardPrefs.cards[cardId] || null
    readonly property var stored: shellStored || legacyStored || ({})
    readonly property bool locked: stored.locked !== false
    readonly property var savedGeometry: Geometry.valid(shellStored?.geometry)
        ? shellStored.geometry
        : (Geometry.valid(legacyStored?.geometry) ? legacyStored.geometry : null)
    readonly property var geometry: draft ?? slot ?? Geometry.fit(savedGeometry ?? defaultGeometry,
        workArea, minimumSize, maximumSize, aspectRatio, heightInset)
    readonly property size dragMinimum: slot ? Qt.size(Math.min(slot.width, minimumSize.width),
        Math.min(slot.height, minimumSize.height)) : minimumSize
    readonly property rect inputRect: visible ? Qt.rect(x, y, width, height) : Qt.rect(0, 0, 0, 0)
    property var slot: null
    property var draft: null
    property int gridStep: 0
    readonly property bool editing: draft !== null
    readonly property int controlSize: Shared.DesktopStyle.px(26)
    readonly property int controlMargin: Shared.DesktopStyle.px(9)
    readonly property int lockInset: controlSize + controlMargin

    x: geometry.x
    y: geometry.y
    width: geometry.width
    height: geometry.height

    DesktopWidgetSurface {
        id: surface
        anchors.fill: parent
        visible: root.slot !== null
        kind: "oninix" + root.cardId
        draft: ShellLayout.lagoon
        tint: ShellLayout.lagoonSurface
    }
    Loader {
        id: body
        active: root.visible
        anchors.centerIn: parent
        readonly property real factor: Math.min(1, root.width / root.minimumSize.width, root.height / root.minimumSize.height)
        width: root.width / Math.max(0.01, factor)
        height: root.height / Math.max(0.01, factor)
        scale: factor
        onLoaded: {
            if (root.slot && "radius" in item)
                item.radius = Qt.binding(() => surface.radius / Math.max(0.01, body.factor))
        }
    }
    HoverHandler { id: hover }

    component EditArea: MouseArea {
        id: gesture
        required property int axes          // 0 move, 1 width, 2 height, 3 both
        property point pressPoint
        property var startRect: null
        acceptedButtons: Qt.LeftButton
        preventStealing: true
        function updateGeometry(mouseX: real, mouseY: real) {
            const point = mapToItem(root.parent, mouseX, mouseY)
            const dx = axes === 0 || axes & 1 ? point.x - pressPoint.x : 0
            const dy = axes === 0 || axes & 2 ? point.y - pressPoint.y : 0
            const resize = axes !== 0
            if (resize && root.aspectRatio > 0) {
                const horizontal = axes === 1 || (axes === 3 && Math.abs(dx) >= Math.abs(dy) * root.aspectRatio)
                root.draft = Geometry.resizeAspect(startRect, horizontal, horizontal ? dx : dy,
                    root.gridStep, root.workArea, root.dragMinimum, root.maximumSize, root.aspectRatio, root.heightInset)
            } else {
                const rect = Geometry.edit(startRect, dx, dy, resize, root.workArea, root.dragMinimum, root.maximumSize)
                root.draft = Geometry.snap(rect, root.gridStep, resize, root.workArea, root.dragMinimum, root.maximumSize)
            }
        }
        onPressed: mouse => {
            startRect = root.geometry
            pressPoint = mapToItem(root.parent, mouse.x, mouse.y)
            root.activated()
        }
        onPositionChanged: mouse => {
            if (pressed && startRect) updateGeometry(mouse.x, mouse.y)
        }
        onReleased: mouse => {
            if (!startRect) return
            updateGeometry(mouse.x, mouse.y)
            const rect = root.geometry
            if (rect.width > 0 && rect.height > 0 && JSON.stringify(rect) !== JSON.stringify(startRect)) {
                ShellPrefs.send("desktop-card-layout", {id: root.cardId, geometry: rect})
                if (!root.cardId.startsWith("w_")) DesktopCardPrefs.update(root.cardId, {geometry: rect})
                const id = "oninix" + root.cardId
                if (root.slot) ShellLayout.revealWidget(id)
                const opts = ShellLayout.lagoon.cards[id]
                if (opts && (opts.size || opts.anchor !== undefined)) {
                    const cards = Object.assign({}, ShellLayout.lagoon.cards)
                    cards[id] = Object.assign({}, opts, {anchor: undefined, size: undefined})
                    ShellLayout.patchDesktop({cards: cards})
                }
            }
            root.draft = null
            startRect = null
        }
        onCanceled: { root.draft = null; startRect = null }
    }

    EditArea {
        anchors.fill: parent
        visible: !root.locked
        axes: 0
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
    }

    readonly property int edgeBand: Shared.DesktopStyle.px(14)
    readonly property int cornerSize: Shared.DesktopStyle.px(44)
    EditArea {
        visible: !root.locked
        anchors { top: parent.top; right: parent.right; bottom: parent.bottom
                  topMargin: root.lockInset + root.controlMargin; bottomMargin: root.cornerSize }
        width: root.edgeBand
        axes: 1
        cursorShape: Qt.SizeHorCursor
    }
    EditArea {
        visible: !root.locked
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; rightMargin: root.cornerSize }
        height: root.edgeBand
        axes: 2
        cursorShape: Qt.SizeVerCursor
    }

    Rectangle {
        visible: !root.locked
        anchors.fill: parent
        color: "transparent"
        radius: Shared.DesktopStyle.radiusCard
        border.width: 1
        border.color: Colors.accent
    }

    Rectangle {
        visible: hover.hovered || !root.locked
        anchors { top: parent.top; right: parent.right; margins: root.controlMargin }
        width: root.controlSize
        height: width
        radius: Shared.DesktopStyle.radiusControl
        color: lockMouse.containsMouse ? Colors.selection : Colors.lightBackground
        border.width: 1
        border.color: Colors.selection
        UiLabel {
            anchors.centerIn: parent
            text: root.locked ? "\u{F033E}" : "\u{F0340}"
            font.family: Colors.iconFont
            font.pixelSize: Shared.DesktopStyle.px(15)
            color: root.locked ? Colors.muted : Colors.accent
        }
        MouseArea {
            id: lockMouse
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton
            cursorShape: Qt.PointingHandCursor
            hoverEnabled: true
            Accessible.role: Accessible.Button
            Accessible.name: root.locked ? "Unlock widget" : "Lock widget"
            function toggleLock() {
                root.activated()
                ShellPrefs.send("desktop-card-layout", {id: root.cardId, locked: !root.locked})
                if (!root.cardId.startsWith("w_")) DesktopCardPrefs.update(root.cardId, {locked: !root.locked})
            }
            Accessible.onPressAction: toggleLock()
            onClicked: toggleLock()
        }
    }

    Rectangle {
        visible: root.removable && (hover.hovered || !root.locked)
        anchors { top: parent.top; right: parent.right; margins: root.controlMargin; rightMargin: root.controlMargin + root.lockInset }
        width: root.controlSize
        height: width
        radius: Shared.DesktopStyle.radiusControl
        color: removeMouse.containsMouse ? Colors.selection : Colors.lightBackground
        border.width: 1
        border.color: Colors.selection
        UiLabel {
            anchors.centerIn: parent
            text: "\u{F0404}"
            font.family: Colors.iconFont
            font.pixelSize: Shared.DesktopStyle.px(15)
            color: removeMouse.containsMouse ? Colors.accent : Colors.muted
        }
        MouseArea {
            id: removeMouse
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton
            cursorShape: Qt.PointingHandCursor
            hoverEnabled: true
            Accessible.role: Accessible.Button
            Accessible.name: root.removeLabel
            Accessible.onPressAction: root.removeRequested()
            onClicked: root.removeRequested()
        }
    }

    Rectangle {
        visible: !root.locked
        anchors { right: parent.right; bottom: parent.bottom; margins: root.controlMargin }
        width: root.controlSize
        height: width
        radius: Shared.DesktopStyle.radiusControl
        color: grip.pressed ? Colors.selection : Colors.lightBackground
        border.width: 1
        border.color: Colors.selection
        UiLabel {
            anchors.centerIn: parent
            text: "↘"
            font.pixelSize: Shared.DesktopStyle.px(16)
            color: Colors.accent
        }
    }
    EditArea {
        id: grip
        visible: !root.locked
        anchors { right: parent.right; bottom: parent.bottom }
        width: root.cornerSize
        height: root.cornerSize
        axes: 3
        cursorShape: Qt.SizeFDiagCursor
    }
}
