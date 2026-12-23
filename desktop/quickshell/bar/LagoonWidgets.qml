pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "../shared" as Shared
import "LagoonLogic.js" as Lagoon

// One input region per visible tile. A live wallpaper needs a right-click
// surface too, but only when the desktop cards surface is not providing it.
PanelWindow {
    id: root
    required property var modelData
    required property bool captureDesktop
    property var cal: null
    property var occupied: []
    property bool editingCards: false
    property var cutouts: []
    signal menuRequested(point position)
    signal openPanel(string page)
    property var placedOn: null
    function place() { placedOn = modelData }
    onModelDataChanged: { placedOn = null; Qt.callLater(root.place) }
    Component.onCompleted: Qt.callLater(root.place)

    screen: modelData
    visible: !!modelData && placedOn === modelData
    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusiveZone: 0
    WlrLayershell.layer: WlrLayer.Bottom
    WlrLayershell.namespace: "oninix-lagoon-widgets"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    mask: Region {
        Region { item: root.captureDesktop ? desk : null }
        Region { regions: root.editingCards ? [] : root.cutouts }
    }

    MouseArea {
        id: desk
        anchors.fill: parent
        acceptedButtons: Qt.RightButton
        onPressed: mouse => root.menuRequested(Qt.point(mouse.x, mouse.y))
    }

    readonly property int dockDepth: !ShellLayout.isDock || ShellLayout.dockVisibility === "always" ? 0
        : Shared.DesktopStyle.px(ShellLayout.dockIconSize + 25)
    readonly property int inset: Shared.DesktopStyle.px(24)
    readonly property int leftInset: inset + (ShellLayout.dockPosition === "left" ? dockDepth : 0)
    readonly property int rightInset: inset + (ShellLayout.dockPosition === "right" ? dockDepth : 0)
    readonly property int bottomInset: inset + (ShellLayout.dockPosition === "bottom" ? dockDepth : 0)
    property bool mainOutput: true
    readonly property var desktopDraft: Object.assign({}, ShellLayout.lagoon,
        {widgets: Lagoon.outputWidgets(ShellLayout.lagoon.widgets, mainOutput)})
    readonly property var pages: Lagoon.pages(desktopDraft, width - leftInset - rightInset,
        height - inset - bottomInset, Shared.DesktopStyle.px(368) / 368,
        occupied.map(r => Qt.rect(r.x - leftInset, r.y - inset, r.width, r.height)),
        ShellPrefs.desktopCardLayouts, leftInset, inset)
    readonly property var overflow: Lagoon.overflow(desktopDraft.widgets, pages)
    readonly property var currentTiles: pages[page] || []
    // Tools with native feeds and coverage tracking keep their own input
    // surfaces, but use the same page and placement as the preview.
    readonly property var toolSlots: {
        const result = {}
        for (const rect of currentTiles) {
            const id = Lagoon.toolId(rect.id)
            if (id) result[id] = Qt.rect(leftInset + rect.x, inset + rect.y, rect.width, rect.height)
        }
        return result
    }
    Connections {
        target: ShellLayout
        function onRevealWidget(id) {
            if (!root.mainOutput) return
            Qt.callLater(() => {
                const index = root.pages.findIndex(items => items.some(r => r.id === id))
                if (index >= 0) root.page = index
            })
        }
    }
    property int page: 0
    onPagesChanged: page = Math.max(0, Math.min(page, pages.length - 1))
    Repeater {
        id: tiles
        model: root.currentTiles.filter(r => !Lagoon.toolId(r.id))
        onItemAdded: (index, tile) => {
            const next = root.cutouts.slice()
            next.splice(index, 0, tile.cutout)
            root.cutouts = next
        }
        onItemRemoved: (index, tile) => root.cutouts = root.cutouts.filter(item => item !== tile.cutout)
        LagoonCard {
            id: tile
            required property var modelData
            readonly property Region cutout: Region { x: tile.x; y: tile.y; width: tile.width; height: tile.height }
            kind: modelData.id
            draft: ShellLayout.lagoon
            tint: ShellLayout.lagoonSurface
            wallpaper: ShellLayout.wallpaperImage(root.modelData?.name || "")
            cal: root.cal
            width: modelData.width
            height: width
            x: root.leftInset + modelData.x
            y: root.inset + modelData.y
            onOpenPanel: page => root.openPanel(page)
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: point => root.menuRequested(tile.mapToItem(root.contentItem, point.position))
            }
        }
    }
}
