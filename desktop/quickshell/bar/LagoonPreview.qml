pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "LagoonLogic.js" as Lagoon
import "DockLogic.js" as Dock
import "../shared" as Shared

// A scaled, non-interactive copy of the proposed desktop. Never move or
// reconfigure the live layers while the user is trying a different layout.
Item {
    id: view
    required property var draft
    required property string wallpaper
    property var cal: null
    property int page: 0
    signal configure(string kind)
    signal moveWidget(string kind, int anchor)
    property bool interactive: false
    readonly property bool fullEditor: ShellLayout.isLagoon
    readonly property var reserved: Hypr.monitors.find(m => m.name === Shared.Screens.main?.name)?.reserved || [0, 0, 0, 0]
    readonly property int leftInset: inset + (fullEditor ? (draft.dockPosition === "left" ? dockDepth : 0) : reserved[0] + sideSpace("left"))
    readonly property int rightInset: inset + (fullEditor ? (draft.dockPosition === "right" ? dockDepth : 0) : reserved[2] + sideSpace("right"))
    readonly property int bottomInset: inset + (fullEditor ? (draft.dockPosition === "bottom" ? dockDepth : 0) : reserved[3] + sideSpace("bottom"))
    readonly property int topInset: inset + (fullEditor ? Dock.topBarGeometry(ShellLayout.dockBarHeight,
        draft.island === "pill" ? "floating" : "full", n => Shared.DesktopStyle.px(n)).clearance : reserved[1])
    function sideSpace(edge) {
        return ShellLayout.isDock && ShellLayout.dockPosition === edge && ShellLayout.dockVisibility !== "always"
            ? Shared.DesktopStyle.px(ShellLayout.dockIconSize + 25) : 0
    }
    readonly property var pages: Lagoon.pages(draft, desktop.width - leftInset - rightInset,
        desktop.height - topInset - bottomInset,
        Shared.DesktopStyle.px(368) / 368,
        ShellLayout.desktopMetrics.map(r => Qt.rect(r.x - localLeft, r.y - inset, r.width, r.height)),
        ShellPrefs.desktopCardLayouts, localLeft, inset)
    readonly property int localLeft: leftInset - (fullEditor ? 0 : reserved[0])
    onPagesChanged: page = Math.max(0, Math.min(page, pages.length - 1))
    readonly property real aspect: Shared.Screens.main?.height
        ? Shared.Screens.main.width / Shared.Screens.main.height : 16 / 9
    readonly property bool ready: background.status === Image.Ready
    readonly property int corner: Shared.DesktopStyle.px(draft.radius)
    readonly property color tint: draft.tint === "wallpaper" && colors.colors.length
        ? ShellLayout.wallpaperSurface(colors.colors, Colors.background, Colors.foreground, Colors.muted)
        : Colors.mix(Colors.background, Colors.accent, draft.tint === "accent" ? 0.13 : 0)
    readonly property color glass: Qt.alpha(tint, draft.opacity / 100)
    readonly property int inset: Shared.DesktopStyle.space6
    readonly property int dockDepth: Shared.DesktopStyle.px(draft.dockIconSize + 25)

    ColorQuantizer {
        id: colors
        source: view.draft.tint === "wallpaper" ? ShellLayout.wallpaperPreview : ""
        depth: 3
        rescaleSize: 64
    }

    // Only the image needs a mask. Keep that layer at preview resolution.
    LagoonClip {
        id: screenFrame
        anchors.centerIn: parent
        width: Math.min(view.width, view.height * view.aspect)
        height: width / view.aspect
        radius: Shared.DesktopStyle.radiusWindow
        color: Colors.surfaceRaised
        enabled: false
        Image {
            id: background
            anchors.fill: parent
            source: width > 0 && height > 0 ? view.wallpaper : ""
            sourceSize: Qt.size(Math.min(3840, Math.ceil(width * Screen.devicePixelRatio)),
                                Math.min(2160, Math.ceil(height * Screen.devicePixelRatio)))
            mipmap: true
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
    }

    Item {
        id: desktop
        anchors.centerIn: parent
        width: height * view.aspect
        height: Shared.Screens.main?.height || Shared.DesktopStyle.px(1080)
        scale: screenFrame.width / width
        Repeater {
            model: view.pages[view.page] || []
            Item {
                id: tile
                required property var modelData
                z: handle.drag.active ? 1 : 0
                x: view.leftInset + modelData.x
                y: view.topInset + modelData.y
                width: modelData.width
                height: modelData.height
                LagoonCard {
                    id: plate
                    width: parent.width
                    height: parent.height
                    opacity: handle.drag.active ? 0.8 : 1
                    kind: tile.modelData.id
                    cal: view.cal
                    wallpaper: view.wallpaper
                    draft: view.draft
                    tint: view.tint
                    preview: true
                }
                MouseArea {
                    id: handle
                    objectName: "arrange-" + tile.modelData.id
                    enabled: view.interactive
                    anchors.fill: parent
                    cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    drag.target: plate
                    drag.minimumX: view.leftInset - tile.x
                    drag.maximumX: desktop.width - tile.x - tile.width - view.rightInset
                    drag.minimumY: view.topInset - tile.y
                    drag.maximumY: desktop.height - tile.y - tile.height - view.bottomInset
                    onCanceled: { plate.x = 0; plate.y = 0 }
                    onReleased: {
                        if (!drag.active) return
                        const column = (tile.x + plate.x + tile.width / 2 - view.leftInset) / (desktop.width - view.leftInset - view.rightInset)
                        const row = (tile.y + plate.y + tile.height / 2 - view.topInset) / (desktop.height - view.topInset - view.bottomInset)
                        const x = Math.max(0, Math.min(2, Math.floor(3 * column)))
                        const y = Math.max(0, Math.min(2, Math.floor(3 * row)))
                        plate.x = 0
                        plate.y = 0
                        view.moveWidget(tile.modelData.id, y * 3 + (view.draft.placement === "mirror" ? 2 - x : x))
                    }
                    onClicked: view.configure(tile.modelData.id)
                }
            }
        }

        Rectangle {
            visible: view.fullEditor
            x: view.draft.align === "left" ? view.inset : view.draft.align === "right"
                ? desktop.width - width - view.inset : (desktop.width - width) / 2
            y: view.draft.island === "pill" ? Shared.DesktopStyle.space2 : 0
            width: Shared.DesktopStyle.px(view.draft.width)
            height: Shared.DesktopStyle.px(42)
            color: view.glass
            radius: Math.min(height / 2, view.corner)
            topLeftRadius: view.draft.island === "notch" ? 0 : radius
            topRightRadius: topLeftRadius
            Row {
                anchors.centerIn: parent
                spacing: Shared.DesktopStyle.space4
                UiIcon { visible: view.draft.face !== "quiet"; anchors.verticalCenter: parent.verticalCenter; text: "\u{F075A}"; color: Colors.accent }
                UiLabel { text: view.draft.face === "music" ? "Now playing" : Qt.formatDateTime(new Date(), view.draft.face === "day" ? "ddd d · HH:mm" : "HH:mm"); font.pixelSize: Shared.DesktopStyle.textTitle }
                UiIcon { anchors.verticalCenter: parent.verticalCenter; text: "\u{F059F}" }
                UiIcon { visible: view.draft.face !== "quiet"; anchors.verticalCenter: parent.verticalCenter; text: "\u{F057E}"; color: Colors.accent }
            }
        }

        Rectangle {
            visible: view.fullEditor
            readonly property bool upright: view.draft.dockPosition !== "bottom"
            x: !upright ? (desktop.width - width) / 2 : view.draft.dockPosition === "left"
                ? Shared.DesktopStyle.space2 : desktop.width - width - Shared.DesktopStyle.space2
            y: upright ? (desktop.height - height) / 2 : desktop.height - height - Shared.DesktopStyle.space2
            width: apps.width + Shared.DesktopStyle.space6
            height: apps.height + Shared.DesktopStyle.space6
            color: view.glass
            radius: Math.min(width, height) / 2
            Grid {
                id: apps
                readonly property int size: Shared.DesktopStyle.px(view.draft.dockIconSize)
                anchors.centerIn: parent
                columns: parent.upright ? 1 : 8
                spacing: Shared.DesktopStyle.space4
                UiIcon { width: apps.size; height: width; size: Shared.DesktopStyle.iconHero; text: "\u{F003B}" }
                Repeater {
                    model: PinnedApps.visibleIds.slice(0, 7)
                    Image {
                        required property string modelData
                        width: apps.size; height: width
                        source: AppIcons.icon(AppIcons.apps[modelData])
                        sourceSize: Qt.size(width, height)
                        asynchronous: true
                    }
                }
            }
        }
    }
    Rectangle {
        anchors.fill: screenFrame
        color: "transparent"
        radius: screenFrame.radius
        border.width: Shared.DesktopStyle.stroke
        border.color: Qt.alpha(Colors.foreground, 0.16)
    }
}
