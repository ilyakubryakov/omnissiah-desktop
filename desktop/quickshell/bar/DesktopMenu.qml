pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import "../shared" as Shared

Scope {
    id: root
    required property var screens
    required property var cal
    readonly property var installer: AppIcons.apps["oninix-installer"]
    signal openPanel(string page)
    property var menuScreen: null
    property point at: Qt.point(0, 0)
    readonly property bool opened: menuScreen !== null
    readonly property string cardOutput: Shared.Screens.main?.name ?? ""
    readonly property var lagoonOutputs: ShellLayout.lagoonWidgets.length
        ? screens.filter(s => ShellLayout.lagoonScreens === "all" || s.name === cardOutput) : []
    function lagoonFor(output) { return lagoonSurfaces.instances.find(w => w.modelData === output) ?? null }
    property rect workArea
    function show(surface, position) {
        const screen = surface.screen
        if (!screen) return
        const reserved = Hyprland.monitorFor(screen)?.lastIpcObject?.reserved
            ?? Hypr.monitors.find(m => m.name === screen.name)?.reserved
        const left = surface.width < screen.width ? reserved?.[0] ?? 0 : 0
        const top = surface.height < screen.height ? reserved?.[1] ?? 0 : 0
        workArea = Qt.rect(left, top, surface.width, surface.height)
        at = Qt.point(position.x + left, position.y + top)
        menuScreen = screen
    }
    function place(pointer, size, origin, extent, gap) {
        return pointer + size + gap > origin + extent ? Math.max(origin + gap, pointer - size) : pointer
    }
    function close() { menuScreen = null }
    function run(action) { close(); action() }

    Variants {
        model: root.screens
        PanelWindow {
            id: surface
            required property var modelData
            screen: modelData
            color: "transparent"
            anchors { top: true; bottom: true; left: true; right: true }
            exclusiveZone: 0
            WlrLayershell.layer: WlrLayer.Bottom
            WlrLayershell.namespace: "oninix-desktop"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            mask: Region {
                id: desktopMask
                readonly property bool cardScreen: cards.visible && surface.modelData === cards.placedOn
                intersection: Intersection.Subtract
                Region { item: desktopMask.cardScreen && cards.editing ? desktopArea : null }
                Region {
                    readonly property rect bounds: desktopMask.cardScreen ? cards.todayRect : Qt.rect(0, 0, 0, 0)
                    x: bounds.x; y: bounds.y; width: bounds.width; height: bounds.height
                }
                Region {
                    readonly property rect bounds: desktopMask.cardScreen ? cards.visualizerRect : Qt.rect(0, 0, 0, 0)
                    x: bounds.x; y: bounds.y; width: bounds.width; height: bounds.height
                }
                Region {
                    readonly property rect bounds: desktopMask.cardScreen ? cards.officeRect : Qt.rect(0, 0, 0, 0)
                    x: bounds.x; y: bounds.y; width: bounds.width; height: bounds.height
                }
                Region { regions: desktopMask.cardScreen ? cards.widgetCards.map(card => card.inputRegion) : [] }
                Region { regions: root.lagoonFor(surface.modelData)?.cutouts ?? [] }
            }
            MouseArea {
                id: desktopArea
                anchors.fill: parent
                acceptedButtons: Qt.RightButton
                onPressed: m => root.show(surface, Qt.point(m.x, m.y))
            }
            UiButton {
                visible: !!root.installer
                x: Shared.DesktopStyle.px(24)
                y: Shared.DesktopStyle.px(60)
                glyph: "\u{F0193}"
                text: root.installer?.name || ""
                onClicked: PinnedApps.start(root.installer.id)
            }
        }
    }

    DesktopCards {
        id: cards
        cal: root.cal
        screenTarget: root.screens.find(screen => screen.name === root.cardOutput) ?? null
        unified: true
        toolSlots: root.lagoonFor(screenTarget)?.toolSlots ?? ({})
        captureDesktop: false
        cutouts: editing ? root.lagoonFor(screenTarget)?.cutouts ?? [] : []
        onMenuRequested: position => root.show(cards, position)
        onEditWidgetRequested: widgetId => {
            WidgetData.editId = widgetId
            root.openPanel("widgetLibrary")
        }
    }

    Binding {
        target: ShellLayout
        property: "desktopMetrics"
        value: cards.widgetCards.filter(card => card.shown).map(card => card.geometry)
    }
    Binding {
        target: ShellLayout
        property: "desktopOverflow"
        value: lagoonSurfaces.instances.filter(w => w.modelData && w.width > 0 && w.height > 0 && w.overflow.length)
            .map(w => ({name: w.modelData.name, widgets: w.overflow}))
    }

    Variants {
        id: lagoonSurfaces
        model: root.lagoonOutputs
        LagoonWidgets {
            id: widgets
            cal: root.cal
            readonly property bool sharesCards: cards.visible && cards.placedOn === modelData
            mainOutput: modelData?.name === root.cardOutput
            occupied: mainOutput ? ShellLayout.desktopMetrics : []
            editingCards: sharesCards && !!cards.movingCard
            captureDesktop: false
            onMenuRequested: position => root.show(widgets, position)
            onOpenPanel: page => root.openPanel(page)
        }
    }

    Shared.ClickCatcher { active: root.opened; exceptScreen: root.menuScreen; onClicked: root.close() }

    LazyLoader {
        active: root.opened
        PanelWindow {
            id: menu
            screen: root.menuScreen
            color: "transparent"
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.namespace: "oninix-desktop-menu"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
            readonly property string role: Shared.Screens.main && root.menuScreen && root.menuScreen.name === Shared.Screens.main.name ? "primary" : "secondary"
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.AllButtons
                onPressed: root.close()
            }
            Rectangle {
                id: card
                readonly property int edgeGap: Shared.DesktopStyle.px(8)
                width: Shared.DesktopStyle.px(260)
                height: column.implicitHeight + Shared.DesktopStyle.px(16)
                x: root.place(root.at.x, width, root.workArea.x, root.workArea.width, edgeGap)
                y: root.place(root.at.y, height, root.workArea.y, root.workArea.height, edgeGap)
                color: ShellLayout.glassPopups
                    ? Qt.rgba(Colors.background.r, Colors.background.g, Colors.background.b, 0.88)
                    : Colors.background
                radius: Shared.DesktopStyle.radiusCard
                border.pixelAligned: false
                border.width: Shared.DesktopStyle.windowStroke(Screen.name, Screen.devicePixelRatio)
                border.color: Colors.windowOutline
                focus: true
                Keys.onEscapePressed: root.close()
                MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
                ColumnLayout {
                    id: column
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.px(8) }
                    spacing: Shared.DesktopStyle.px(2)

                    DropdownRow { header: true; label: "Desktop" }
                    DropdownRow {
                        readonly property int hiddenCount: root.lagoonFor(root.menuScreen)?.overflow.length ?? 0
                        glyph: "\u{F0493}"
                        label: "Desktop widgets"
                        detail: hiddenCount ? hiddenCount + " hidden" : ""
                        onClicked: root.run(() => root.openPanel("cards"))
                    }
                    DropdownRow {
                        readonly property var surface: root.lagoonFor(root.menuScreen)
                        visible: (surface?.pages.length ?? 0) > 1
                        glyph: "\u{F0142}"
                        label: visible ? "Next widget page · " + (surface.page + 1) + "/" + surface.pages.length : ""
                        onClicked: {
                            const current = surface
                            root.run(() => { if (current?.pages.length) current.page = (current.page + 1) % current.pages.length })
                        }
                    }
                    DropdownRow { glyph: "\u{F02E9}"; label: "Change wallpaper…"; onClicked: root.run(() => root.openPanel("wallpaper")) }
                    DropdownRow { glyph: "\u{F03D8}"; label: "Themes & appearance"; onClicked: root.run(() => root.openPanel("appearance")) }
                    DropdownRow {
                        glyph: "\u{F056E}"; label: ShellLayout.layout === "classic" ? "Edit panels" : "Desktop style & panels"
                        onClicked: {
                            const role = menu.role
                            root.run(() => {
                                if (ShellLayout.layout === "classic") { ShellPrefs.editRole = role; ShellPrefs.editingPanels = true }
                                root.openPanel("panels")
                            })
                        }
                    }
                    DropdownRow { glyph: "\u{F0379}"; label: "Display settings"; onClicked: root.run(() => root.openPanel("displays")) }

                    DropdownRow { glyph: "\u{F0493}"; label: "Control Station"; onClicked: root.run(() => root.openPanel("controls")) }
                }
            }
        }
    }
}
