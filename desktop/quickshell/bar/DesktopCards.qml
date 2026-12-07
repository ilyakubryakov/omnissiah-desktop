pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import "../shared" as Shared
import "CalendarLogic.js" as Calendar
import "DesktopCoverage.js" as Coverage

PanelWindow {
    id: root
    required property var screenTarget
    required property var cal
    signal menuRequested(point position)
    property string front: "today"
    readonly property rect visualizerRect: visible ? visualizer.inputRect : Qt.rect(0, 0, 0, 0)
    readonly property var monitor: Hypr.monitors.find(row => row.name === root.screenTarget?.name)
    readonly property var offset: {
        const reserved = monitor?.reserved || []
        return {x: reserved[0] || 0, y: reserved[1] || 0}
    }
    readonly property bool watchVisualizer: visible && visualizer.shown && !SessionLock.locked
        && !Shared.StationMode.gaming && Shared.PowerState.screenOn
    readonly property var viewClients: {
        if (!watchVisualizer || !monitor) return []
        const clients = Coverage.workspaceClients(monitor, Hypr.clients)
        const windows = new Map(Hyprland.toplevels.values.map(window => [Hypr.addressOf(window.address), window]))
        return Coverage.freshGeometry(clients, address => windows.get(address)?.lastIpcObject, true)
    }
    readonly property bool visualizerSeen: watchVisualizer && !!monitor && monitor.dpmsStatus !== false
        && !Coverage.covered(monitor, viewClients.concat(front === "today"
            ? Coverage.cardCovers(monitor, [todayRect], offset, Shared.DesktopStyle.radiusCard) : []),
            visualizerRect, offset)
    Timer {
        interval: 1000
        repeat: true
        running: root.watchVisualizer && MusicViz.playing && root.viewClients.length > 0
        onTriggered: Hyprland.refreshToplevels()
    }
    readonly property rect todayRect: visible ? today.inputRect : Qt.rect(0, 0, 0, 0)
    readonly property bool editing: visible && (today.visible && !today.locked || visualizer.visible && !visualizer.locked)
    property var placedOn: null

    readonly property int inset: Shared.DesktopStyle.px(24)
    readonly property int gridStep: Shared.DesktopStyle.px(24)
    readonly property size workArea: Qt.size(width, height)
    readonly property bool shown: DesktopCardPrefs.loaded && DesktopCardPrefs.cards.today?.enabled !== false

    screen: screenTarget
    visible: (shown || visualizer.shown) && screenTarget !== null && placedOn === screenTarget
    onScreenTargetChanged: Qt.callLater(() => { placedOn = screenTarget })
    Component.onCompleted: Qt.callLater(() => { placedOn = screenTarget })

    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusiveZone: 0
    WlrLayershell.layer: WlrLayer.Bottom
    WlrLayershell.namespace: "oninix-desktop-cards"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    mask: Region {
        Region { item: root.editing ? editArea : null }
        Region { item: today.visible && !root.editing ? today : null }
        Region { item: visualizer.visible && !root.editing ? visualizer : null }
    }

    Item { id: editArea; anchors.fill: parent }
    Item {
        id: grid
        anchors.fill: parent
        visible: opacity > 0
        opacity: today.editing || visualizer.editing ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.fast } }
        Repeater {
            model: grid.visible ? Math.floor(root.width / root.gridStep) : 0
            Rectangle {
                required property int index
                x: (index + 1) * root.gridStep; width: 1; height: grid.height
                color: Colors.foreground; opacity: (index + 1) % 4 === 0 ? 0.16 : 0.06
            }
        }
        Repeater {
            model: grid.visible ? Math.floor(root.height / root.gridStep) : 0
            Rectangle {
                required property int index
                y: (index + 1) * root.gridStep; height: 1; width: grid.width
                color: Colors.foreground; opacity: (index + 1) % 4 === 0 ? 0.16 : 0.06
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.RightButton
        onPressed: mouse => root.menuRequested(Qt.point(mouse.x, mouse.y))
    }

    DesktopCardFrame {
        id: today
        visible: root.visible && root.shown
        z: root.front === cardId ? 2 : 1
        onActivated: root.front = cardId
        cardId: "today"
        gridStep: root.gridStep
        workArea: root.workArea
        minimumSize: Qt.size(Shared.DesktopStyle.px(304), Shared.DesktopStyle.px(256))
        maximumSize: Qt.size(Shared.DesktopStyle.px(880), Shared.DesktopStyle.px(960))
        defaultGeometry: {
            const w = Math.min(Shared.DesktopStyle.px(392), Math.max(0, root.width - 2 * root.inset))
            const h = Math.min(Shared.DesktopStyle.px(384), Math.max(0, root.height - 2 * root.inset))
            return Qt.rect(root.width - root.inset - w, root.inset, w, h)
        }
        sourceComponent: DesktopTodayCard {
            feed: Calendar.today(root.cal.events, root.cal.now * 1000)
            calendarReady: root.cal.ready
            calendarStale: root.cal.stale
            actionsEnabled: today.locked
            lockInset: today.lockInset
        }
    }
    DesktopCardFrame {
        id: visualizer
        visible: root.visible && shown
        gridStep: root.gridStep
        workArea: root.workArea
        defaultGeometry: Qt.rect(root.inset, Math.max(root.inset, root.height - preferredHeight - root.inset), preferredWidth, preferredHeight)
        z: root.front === cardId ? 2 : 1
        onActivated: root.front = cardId
        cardId: "visualizer"
        removable: true
        removeLabel: "Unpin from desktop"
        onRemoveRequested: MusicViz.unpin()
        readonly property bool shown: root.screenTarget !== null && MusicViz.pinned
        readonly property int preferredWidth: Shared.DesktopStyle.px(480)
        readonly property int preferredHeight: Shared.DesktopStyle.px(240)
        minimumSize: Qt.size(Shared.DesktopStyle.px(280), Shared.DesktopStyle.px(144))
        maximumSize: Qt.size(Shared.DesktopStyle.px(1920), Shared.DesktopStyle.px(960))
        sourceComponent: MusicVizView {
            card: true
            actionsEnabled: visualizer.locked
            seen: root.visualizerSeen
            onUnpinRequested: MusicViz.unpin()
        }
    }
    Binding { target: MusicViz; property: "cardSeen"; value: root.visualizerSeen }
}
