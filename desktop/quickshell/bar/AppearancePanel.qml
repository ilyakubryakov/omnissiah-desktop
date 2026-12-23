pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared

ColumnLayout {
    id: root
    property var cal: null
    property real viewportHeight: Shared.DesktopStyle.px(760)
    signal panelTabSelected()
    signal libraryRequested()
    spacing: Shared.DesktopStyle.space6
    readonly property var appearance: DesktopData.appearance
    property string section: "themes"
    property string themeTab: "palette"
    property string removingPalette: ""
    readonly property var pendingPalette: removingPalette
        ? appearance.palettes.find(p => p.local && p.id === removingPalette) : null
    onVisibleChanged: if (!visible) removingPalette = ""
    onThemeTabChanged: removingPalette = ""
    onSectionChanged: removingPalette = ""
    property string panelTab: "layout"
    property bool advancedMetrics: false
    property string wallpaperVariant: ""
    readonly property bool liveWallpaperAvailable: LiveWallpaperData.servicePresent
    readonly property bool liveWallpaperView: liveWallpaperAvailable && (LiveWallpaperData.open || LiveWallpaperData.status.mode === "live")
    readonly property string liveWallpaperId: liveWallpaperView && LiveWallpaperData.status.mode === "live"
        ? LiveWallpaperData.status.item?.id || "" : ""
    readonly property var livePlacement: LiveWallpaperData.status.item?.placement
    readonly property bool showLivePlacement: !!liveWallpaperId && !!livePlacement
    readonly property var wallpaper: appearance.wallpaper || ({})
    readonly property var desktop: appearance.desktop || ({})
    readonly property string effects: {
        const preset = desktop.effects || Quickshell.env("ONINIX_HYPR_EFFECTS")
        return ["omarchy", "haiku", "breeze"].includes(preset) ? preset : "classic"
    }
    readonly property string activeVariant: (appearance.palettes.find(p => p.id === appearance.schedule.palette) || {}).mode || "dark"
    readonly property string targetSlot: wallpaper.mode === "variant" ? (wallpaperVariant || activeVariant) : "shared"
    readonly property string selectedWallpaper: wallpaper[targetSlot] || wallpaper.shared || ""
    readonly property int sliderWidth: Shared.DesktopStyle.px(300)
    readonly property int wideGridWidth: Shared.DesktopStyle.px(560)
    readonly property int paletteTileWidth: Shared.DesktopStyle.px(168)
    property string chatPaletteFeedback: ""
    function title(id) {
        return ({"tesla-day":"Tesla Day", "tesla-night":"Tesla Night", "graphite":"Graphite", "omnissiah":"Omnissiah", "kanagawa-lotus":"Lotus", "kanagawa-dragon":"Dragon"})[id] || id.split("-").map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(" ")
    }
    function act(args) { DesktopData.act("appearance", args) }
    function copyChatPalette(format) {
        if (chatPaletteCopy.running) return
        chatPaletteFeedback = ""
        chatPaletteCopy.format = format
        chatPaletteCopy.running = true
    }
    readonly property var targetTabs: ({
        "Palette": ["themeTab", "palette"], "Palette Studio": ["themeTab", "palette"],
        "Telegram": ["themeTab", "palette"], "Slack": ["themeTab", "palette"],
        "Schedule": ["themeTab", "schedule"], "Day palette": ["themeTab", "schedule"],
        "Wallpaper": ["themeTab", "wallpaper"], "Open wallpaper gallery": ["themeTab", "wallpaper"],
        "Generate wallpaper": ["themeTab", "wallpaper"],
        "Dim & blur behind windows": ["themeTab", "wallpaper"],
        "Saved looks": ["themeTab", "looks"],
        "Desktop style": ["panelTab", "layout"], "Panel mode": ["panelTab", "layout"],
        "Panel widgets": ["panelTab", "widgets"], "Widget library": ["panelTab", "widgets"],
        "Panel size": ["panelTab", "look"], "Panel opacity": ["panelTab", "look"], "Rounded corners": ["panelTab", "look"],
        "Panel shape": ["panelTab", "look"], "Group colors": ["panelTab", "look"], "Button accents": ["panelTab", "look"],
        "Island": ["panelTab", "look"], "Clock and status": ["panelTab", "look"], "Open to": ["panelTab", "look"], "Shape": ["panelTab", "look"], "Alignment": ["panelTab", "look"], "Island width": ["panelTab", "look"],
        "Dock visibility": ["panelTab", "layout"], "Window grouping": ["panelTab", "layout"], "Dock icons": ["panelTab", "layout"], "Dock magnification": ["panelTab", "layout"],
        "Dock corner radius": ["panelTab", "layout"], "Position": ["panelTab", "layout"],
        "Deskbar": ["panelTab", "layout"], "Deskbar replicants": ["panelTab", "widgets"],
        "Window tab double-click": ["panelTab", "layout"],
        "Plasma panel": ["panelTab", "layout"], "Application launcher": ["panelTab", "layout"],
        "Task Manager style": ["panelTab", "layout"], "Inline System Tray": ["panelTab", "look"],
        "Peek at Desktop button": ["panelTab", "layout"],
        "Top bar style": ["panelTab", "look"], "Top bar corner radius": ["panelTab", "look"], "Clock position": ["panelTab", "look"], "Frosted glass popups": ["panelTab", "look"],
        "Compositor effects": ["panelTab", "windows"], "Hyprland effects": ["panelTab", "windows"],
        "Windows & motion": ["panelTab", "windows"], "Panel corners": ["panelTab", "windows"],
        "App window corners": ["panelTab", "windows"], "Between tiled windows": ["panelTab", "windows"],
        "Terminal opacity": ["panelTab", "windows"], "Terminal blur": ["panelTab", "windows"],
        "Compositor blur strength": ["panelTab", "windows"],
        "UI font": ["panelTab", "text"], "Font size (pt)": ["panelTab", "text"], "UI metrics": ["panelTab", "text"],
        "Spacing unit": ["panelTab", "text"], "Focus ring width": ["panelTab", "text"],
        "Desktop widgets": ["panelTab", "cards"], "Widget gallery": ["panelTab", "cards"],
        "Widget presets": ["panelTab", "cards"], "Widget surface": ["panelTab", "cards"],
        "Desktop cards": ["panelTab", "cards"], "Show Today card": ["panelTab", "cards"], "Show agent office": ["panelTab", "cards"], "Show music visualizer": ["panelTab", "cards"]
    })
    function reveal(target) {
        const toolTitles = {"Show Today card": "Meeting agenda", "Show agent office": "Agent office", "Show music visualizer": "Visualizer"}
        const tab = targetTabs[target]
        let changed = false
        if (["UI metrics", "Spacing unit", "Focus ring width"].includes(target) && !root.advancedMetrics) {
            root.advancedMetrics = true
            changed = true
        }
        if (tab && root[tab[0]] !== tab[1]) {
            root[tab[0]] = tab[1]
            changed = true
        }
        if (toolTitles[target]) {
            const title = toolTitles[target]
            Qt.callLater(() => { if (widgetLoader.item) widgetLoader.item.showTool(title) })
        }
        return changed
    }

    Segmented {
        visible: root.section === "themes"
        Layout.alignment: Qt.AlignHCenter
        model: [{id: "palette", title: "Palette"}, {id: "schedule", title: "Schedule"}, {id: "wallpaper", title: "Wallpaper"}, {id: "looks", title: "Saved looks"}]
        current: root.themeTab
        onChosen: id => root.themeTab = id
    }

    SettingsGroup {
        visible: root.section === "themes" && root.themeTab === "palette"
        title: "Palette"
        footer: "Applies to panels, terminals, GTK/Qt apps and Chrome. Set day and night colors in Schedule. To delete a local palette, switch away from it and remove it from Schedule and Saved looks first."
        SettingsRow {
            stacked: true
            GridLayout {
                Layout.fillWidth: true
                columns: Math.max(2, Math.min(4, Math.floor((width + columnSpacing) / (root.paletteTileWidth + columnSpacing))))
                columnSpacing: Shared.DesktopStyle.space3; rowSpacing: Shared.DesktopStyle.space3
                Repeater {
                    model: root.appearance.palettes
                    Rectangle {
                        id: paletteCard
                        required property var modelData
                        readonly property bool active: root.appearance.schedule.palette === modelData.id
                        readonly property bool confirming: !!root.pendingPalette && root.removingPalette === modelData.id && !active
                        readonly property bool scheduled: [root.appearance.schedule.light_palette,
                                                           root.appearance.schedule.dark_palette].includes(modelData.id)
                        readonly property var dots: [
                            modelData.surface || modelData.background,
                            modelData.foreground,
                            modelData.accent,
                            modelData.warn || modelData.accent,
                            modelData.error || modelData.accent
                        ]
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        implicitHeight: swatch.implicitHeight + 2 * Shared.DesktopStyle.space3
                        color: modelData.background
                        radius: Shared.DesktopStyle.radiusSmall
                        border.width: active ? Shared.DesktopStyle.px(2) : 1
                        border.color: active || activeFocus || paletteMouse.containsMouse ? modelData.accent : Colors.selection
                        Behavior on border.color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
                        activeFocusOnTab: true
                        enabled: !DesktopData.busy
                        opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
                        function choose() {
                            if (confirming || !enabled) return
                            root.removingPalette = ""
                            root.act(["palette", modelData.id])
                        }
                        Accessible.role: Accessible.Button
                        Accessible.name: modelData.title || root.title(modelData.id)
                        Accessible.onPressAction: choose()
                        function cancelRemoval() {
                            root.removingPalette = ""
                            deleteButton.forceActiveFocus()
                        }
                        Keys.onReturnPressed: if (activeFocus) choose()
                        Keys.onSpacePressed: if (activeFocus) choose()
                        Keys.onEscapePressed: event => {
                            event.accepted = confirming
                            if (confirming) cancelRemoval()
                        }
                        MouseArea { id: paletteMouse; enabled: !paletteCard.confirming; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: paletteCard.choose() }
                        Column {
                            id: swatch
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Shared.DesktopStyle.space3 }
                            spacing: Shared.DesktopStyle.space1
                            Row {
                                spacing: Shared.DesktopStyle.px(5)
                                Repeater {
                                    model: paletteCard.dots
                                    Rectangle {
                                        required property var modelData
                                        required property int index
                                        width: Shared.DesktopStyle.px(10); height: Shared.DesktopStyle.px(10)
                                        radius: width / 2
                                        color: modelData
                                        border.width: index === 0 ? 1 : 0
                                        border.color: Qt.alpha(paletteCard.modelData.foreground, 0.28)
                                    }
                                }
                            }
                            Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: paletteCard.modelData.title || root.title(paletteCard.modelData.id); color: paletteCard.modelData.foreground; font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.fontSize }
                            RowLayout {
                                visible: !paletteCard.confirming
                                width: parent.width
                                spacing: Shared.DesktopStyle.space1
                                Text {
                                    text: (paletteCard.modelData.mode === "light" ? "Light" : "Dark") + (paletteCard.modelData.local ? " · Local" : "")
                                    color: paletteCard.modelData.muted || paletteCard.modelData.foreground
                                    font.family: Colors.textFont
                                    font.pixelSize: Shared.DesktopStyle.px(11)
                                    Layout.fillWidth: true
                                }
                                Text {
                                    visible: paletteCard.active
                                    text: "✓ Active"
                                    color: paletteCard.modelData.accent
                                    font.family: Colors.textFont
                                    font.weight: Font.DemiBold
                                    font.pixelSize: Shared.DesktopStyle.px(11)
                                }
                                UiButton {
                                    id: deleteButton
                                    visible: !!paletteCard.modelData.local && !paletteCard.active
                                    text: "Delete"
                                    size: "small"
                                    enabled: !ShellPrefs.busy
                                    Accessible.name: "Delete " + (paletteCard.modelData.title || root.title(paletteCard.modelData.id))
                                    onClicked: {
                                        root.removingPalette = paletteCard.modelData.id
                                        cancelButton.forceActiveFocus()
                                    }
                                }
                            }
                            ColumnLayout {
                                visible: paletteCard.confirming
                                width: parent.width
                                spacing: Shared.DesktopStyle.space1
                                Text {
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    text: paletteCard.scheduled ? "Choose another palette in Schedule first."
                                        : "Delete this palette? Undo is cleared if it uses these colors."
                                    color: paletteCard.modelData.foreground
                                    font.family: Colors.textFont
                                    font.pixelSize: Shared.DesktopStyle.textSmall
                                }
                                UiButton {
                                    id: cancelButton
                                    Layout.fillWidth: true
                                    text: "Cancel"
                                    size: "small"
                                    onClicked: paletteCard.cancelRemoval()
                                }
                                UiButton {
                                    visible: !paletteCard.scheduled
                                    Layout.fillWidth: true
                                    text: "Move to Trash"
                                    size: "small"
                                    danger: true
                                    enabled: paletteCard.confirming && !ShellPrefs.busy
                                    onClicked: {
                                        root.act(["palette-delete", paletteCard.modelData.id])
                                        root.removingPalette = ""
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Process {
        id: chatPaletteCopy
        property string format: ""
        command: ["oninix-theme", format, "--copy"]
        onExited: (code, status) => {
            if (code !== 0 || status !== 0) root.chatPaletteFeedback = "Could not copy the active palette."
            else root.chatPaletteFeedback = format === "telegram-palette" ? "Telegram theme path copied." : "Slack colors copied."
        }
    }

    SettingsGroup {
        visible: root.section === "themes" && root.themeTab === "palette"
        title: "Messaging apps"
        footer: root.chatPaletteFeedback
        SettingsRow {
            title: "Telegram"
            subtitle: "Set Chat Settings → Auto-night mode to Off. In Settings, type loadcolors, open the copied path, then select Keep Changes."
            UiButton {
                text: "Copy Telegram theme path"
                enabled: !chatPaletteCopy.running && !DesktopData.busy
                onClicked: root.copyChatPalette("telegram-palette")
            }
        }
        SettingsRow {
            title: "Slack"
            subtitle: "Paste these colors in Slack Preferences → Appearance → Custom theme → Import theme. Importing changes your colors for the active Slack workspace on all devices."
            UiButton {
                text: "Copy Slack colors"
                enabled: !chatPaletteCopy.running && !DesktopData.busy
                onClicked: root.copyChatPalette("slack-colors")
            }
        }
    }

    PaletteStudio {
        visible: root.section === "themes" && root.themeTab === "palette"
        wallpaperPath: root.wallpaper.current || root.selectedWallpaper
        palettes: root.appearance.palettes
        preferredMode: root.activeVariant
        actionBusy: DesktopData.busy
        onUseNearest: themeId => root.act(["palette", themeId])
        onThemeSaved: (themeId, applyNow) => {
            DesktopData.readAppearance()
            if (applyNow) root.act(["palette", themeId])
        }
    }

    SettingsGroup {
        visible: root.section === "themes" && root.themeTab === "schedule"
        title: "Schedule"
        footer: root.appearance.schedule.next_human && root.appearance.schedule.mode !== "manual"
            ? "Next transition · " + root.appearance.schedule.next_human + (root.appearance.schedule.override_until ? " · manual hold" : "")
            : "Manual keeps the palette you choose until you change it."
        SettingsRow {
            title: "Switch"
            subtitle: "Night light follows the same schedule"
            Segmented {
                model: [{id: "manual", title: "Manual"}, {id: "sun", title: "Sunrise / sunset"}, {id: "fixed", title: "Schedule"}]
                current: root.appearance.schedule.mode || "manual"
                enabled: !DesktopData.busy
                onChosen: id => root.act(["schedule", id])
            }
        }
        Repeater {
            model: ["light", "dark"]
            SettingsRow {
                id: scheduleChoice
                required property string modelData
                readonly property var choices: root.appearance.palettes.filter(p => p.mode === modelData)
                title: modelData === "light" ? "Day palette" : "Night palette"
                SettingCombo {
                    Layout.preferredWidth: Shared.DesktopStyle.px(220)
                    model: scheduleChoice.choices.map(p => p.title ? p.title + " · Local" : root.title(p.id))
                    currentIndex: scheduleChoice.choices.findIndex(p => p.id === root.appearance.schedule[scheduleChoice.modelData + "_palette"])
                    enabled: !DesktopData.busy
                    Accessible.name: scheduleChoice.title
                    onActivated: index => root.act(["schedule-palette", scheduleChoice.modelData, scheduleChoice.choices[index].id])
                }
            }
        }
        Repeater {
            model: root.appearance.schedule.mode === "fixed" ? ["light", "dark"] : []
            SettingsRow {
                id: boundary
                required property string modelData
                title: modelData === "light" ? "Light from" : "Dark from"
                TextField {
                    id: timeField
                    Layout.preferredWidth: Shared.DesktopStyle.px(82)
                    text: root.appearance.schedule[boundary.modelData + "_at"] || ""
                    placeholderText: "HH:MM"
                    validator: RegularExpressionValidator { regularExpression: /([01][0-9]|2[0-3]):[0-5][0-9]/ }
                    color: Colors.foreground; selectionColor: Colors.accent
                    background: Rectangle { radius: Shared.DesktopStyle.radiusSmall; color: Colors.background; border.color: timeField.activeFocus ? Colors.accent : Colors.selection; border.width: 1 }
                    onAccepted: if (acceptableInput) root.act(["time", boundary.modelData, text])
                }
                UiButton { text: "Save"; enabled: timeField.acceptableInput && !DesktopData.busy; onClicked: root.act(["time", boundary.modelData, timeField.text]) }
            }
        }
    }

    SettingsGroup {
        id: wallpaperGroup
        visible: root.section === "themes" && root.themeTab === "wallpaper"
        title: "Wallpaper"
        footer: root.liveWallpaperView ? "" : "Lock screen follows the current wallpaper with blur. Startup and sign-in use the dark OniNix Relay artwork."
        Timer {
            interval: 15000
            repeat: true
            triggeredOnStart: true
            running: wallpaperGroup.visible && !LiveWallpaperData.open
            onTriggered: LiveWallpaperData.refresh()
        }
        SettingsRow {
            visible: root.liveWallpaperAvailable
            title: "Wallpaper type"
            Segmented {
                model: [{id: "static", title: "Static"}, {id: "live", title: "Live"}]
                current: root.liveWallpaperView ? "live" : "static"
                enabled: !LiveWallpaperData.busy
                onChosen: id => {
                    LiveWallpaperData.open = id === "live"
                    if (id === "static" && LiveWallpaperData.status.mode === "live")
                        LiveWallpaperData.run(["set", "static"])
                }
            }
        }
        SettingsRow {
            visible: root.liveWallpaperView
            title: LiveWallpaperData.status.item?.title || "No live wallpaper selected"
            subtitle: LiveWallpaperData.statusText
            UiButton {
                visible: LiveWallpaperData.properties.length > 0
                text: "Customize"
                enabled: !LiveWallpaperData.busy
                onClicked: LiveWallpaperData.openCustomize()
            }
            UiButton { text: "Live wallpapers"; onClicked: LiveWallpaperData.open = true }
        }
        SettingsRow {
            visible: root.showLivePlacement
            title: "Placement"
            Segmented {
                model: [{id: "fill", title: "Fill"}, {id: "fit", title: "Fit"}]
                current: root.livePlacement?.fit || "fill"
                enabled: !LiveWallpaperData.busy
                onChosen: id => {
                    if (id !== current) LiveWallpaperData.place(root.liveWallpaperId, ["--fit", id])
                }
            }
            UiButton {
                text: "Center"
                enabled: !LiveWallpaperData.busy
                    && (root.livePlacement?.x !== 0.5 || root.livePlacement?.y !== 0.5)
                onClicked: LiveWallpaperData.place(root.liveWallpaperId, ["--x", "0.5", "--y", "0.5"])
            }
        }
        Repeater {
            model: [
                {axis: "y", title: "Vertical position", start: "Top", end: "Bottom"},
                {axis: "x", title: "Horizontal position", start: "Left", end: "Right"}
            ]
            SettingsRow {
                id: positionRow
                required property var modelData
                readonly property real savedValue: root.livePlacement?.[modelData.axis] ?? 0.5
                visible: root.showLivePlacement
                title: modelData.title
                RowLayout {
                    Layout.preferredWidth: root.sliderWidth
                    spacing: Shared.DesktopStyle.cardSpacing
                    UiLabel { text: positionRow.modelData.start; color: Colors.muted }
                    UiSlider {
                        Layout.fillWidth: true
                        from: 0
                        to: 1
                        stepSize: 0.01
                        value: positionRow.savedValue
                        enabled: root.livePlacement?.fit === "fill" && !LiveWallpaperData.busy
                        Accessible.name: positionRow.title
                        property string itemOnPress: ""

                        function commit(itemId) {
                            const next = value.toFixed(2)
                            const changed = value !== positionRow.savedValue && Number(next) !== positionRow.savedValue
                            value = Qt.binding(() => positionRow.savedValue)
                            if (enabled && changed)
                                LiveWallpaperData.place(itemId, ["--" + positionRow.modelData.axis, next])
                        }

                        onPressedChanged: {
                            if (pressed) itemOnPress = root.liveWallpaperId
                            else commit(itemOnPress)
                        }
                        onMoved: if (!pressed) commit(root.liveWallpaperId)
                    }
                    UiLabel { text: positionRow.modelData.end; color: Colors.muted }
                }
            }
        }
        SettingsRow {
            visible: !!LiveWallpaperData.actionError
            subtitle: LiveWallpaperData.actionError
        }
        SettingsRow {
            visible: !root.liveWallpaperView
            title: "Use wallpaper"
            Segmented {
                model: [{id: "shared", title: "Same for all themes"}, {id: "variant", title: "Light / dark"}]
                current: root.wallpaper.mode === "variant" ? "variant" : "shared"
                enabled: !DesktopData.busy
                onChosen: id => root.act(["wallpaper-mode", id])
            }
        }
        SettingsRow {
            visible: !root.liveWallpaperView && root.wallpaper.mode === "variant"
            title: "Choose for"
            Segmented {
                model: [{id: "light", title: "Light themes"}, {id: "dark", title: "Dark themes"}]
                current: root.targetSlot
                onChosen: id => root.wallpaperVariant = id
            }
        }
        SettingsRow {
            visible: !root.liveWallpaperView
            title: "Image"
            subtitle: root.selectedWallpaper ? root.selectedWallpaper.split("/").pop() : "No image selected"
            UiButton { text: "Open wallpaper gallery"; glyph: "\u{F02E9}"; onClicked: DesktopData.showWallpapers(root.targetSlot) }
        }
        SettingsRow {
            visible: !root.liveWallpaperView
            title: "Generate wallpaper"
            stacked: true
            Loader {
                Layout.fillWidth: true
                // Keep a started request and its preview when navigating between tabs.
                objectName: "wallpaperGenerator"
                readonly property bool requested: wallpaperGroup.visible && !root.liveWallpaperView
                active: false
                onRequestedChanged: if (requested) active = true
                Component.onCompleted: if (requested) active = true
                sourceComponent: WallpaperStudio {
                    slot: root.targetSlot
                    onApplyImage: (slot, path) => root.act(["wallpaper", slot, path])
                }
            }
        }
        SettingsRow {
            title: "Dim & blur behind windows"
            subtitle: "Soften static wallpaper when windows are open on that screen"
            UiSwitch {
                name: "Dim & blur behind windows"
                checked: ShellLayout.wallpaperDimOnWindows
                enabled: !ShellLayout.busy
                onToggled: on => ShellLayout.change(["wallpaper-dim", on ? "on" : "off"])
            }
        }
    }

    AppearancePresets { visible: root.section === "themes" && root.themeTab === "looks" }

    Segmented {
        id: panelTabs
        objectName: "panelTabs"
        visible: root.section === "panels"
        Layout.alignment: Qt.AlignHCenter
        Layout.maximumWidth: root.width
        readonly property bool narrow: root.width < Shared.DesktopStyle.px(720)
        model: [{id: "layout", title: "Layout"}, {id: "widgets", title: narrow ? "Panel" : "Panel widgets"}, {id: "look", title: "Look"},
            {id: "windows", title: "Windows"}, {id: "text", title: narrow ? "Text" : "Text & metrics"},
            {id: "cards", title: narrow ? "Desktop" : "Desktop widgets"}]
        current: root.panelTab
        onChosen: id => {
            root.panelTab = id
            root.panelTabSelected()
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "layout"
        title: "Desktop style"
        footer: "Each style keeps its layout. Colors, wallpaper and icons stay independent."
        SettingsRow {
            stacked: true
            GridLayout {
                id: styleGrid
                columns: panelTabs.narrow ? 3 : 5
                Layout.fillWidth: true
                columnSpacing: Shared.DesktopStyle.space2
                rowSpacing: Shared.DesktopStyle.space2
                Repeater {
                    model: [
                        { id: "classic", name: "Classic", detail: "Two panels · current layout and groups" },
                        { id: "omarchy", name: "Omarchy Dock", detail: "Top glass bar · floating bottom dock" },
                        { id: "lagoon", name: "Lagoon", detail: "Island · desktop widgets · floating dock" },
                        { id: "beos", name: "BeOS / Haiku", detail: "Vertical Deskbar · replicants · yellow tabs" },
                        { id: "plasma", name: "Plasma Breeze", detail: "Floating panel · Kickoff · Task Manager" }
                    ]
                    DesktopStyleCard {
                        compact: true
                        onChosen: id => ShellLayout.change(["layout", id])
                    }
                }
            }
        }
        SettingsRow {
            title: "Panel mode"
            subtitle: "Auto adapts each display by width (Laptop below 2200 px, Desktop on wide screens)"
            Segmented {
                model: [{id: "auto", title: "Auto"}, {id: "laptop", title: "Laptop"}, {id: "desktop", title: "Desktop"}]
                current: ShellLayout.panelMode
                onChosen: id => ShellLayout.change(["panel-mode", id])
            }
        }
    }

    Loader {
        active: root.section === "panels" && root.panelTab === "widgets" && !ShellLayout.isBeos
        visible: active
        Layout.fillWidth: true
        sourceComponent: WidgetEditor {
            viewportHeight: root.viewportHeight - panelTabs.height - root.spacing
            onLibraryRequested: root.libraryRequested()
        }
    }

    PanelEditor { visible: root.section === "panels" && ShellLayout.layout === "classic" && root.panelTab === "layout"; Layout.fillWidth: true }
    DockSettings {
        visible: root.section === "panels" && ShellLayout.isDock && (root.panelTab === "layout" || (root.panelTab === "look" && !ShellLayout.isLagoon))
        tab: root.panelTab === "look" ? "topbar" : "dock"
        Layout.fillWidth: true
    }
    IslandSettings { visible: root.section === "panels" && ShellLayout.isLagoon && root.panelTab === "look" }
    BeosSettings {
        visible: root.section === "panels" && ShellLayout.isBeos && ["layout", "look", "widgets"].includes(root.panelTab)
        tab: root.panelTab === "widgets" ? "replicants" : root.panelTab === "look" ? "surface" : "deskbar"
        Layout.fillWidth: true
    }
    PlasmaSettings { visible: root.section === "panels" && ShellLayout.isPlasma && (root.panelTab === "layout" || root.panelTab === "look"); tab: root.panelTab === "look" ? "tray" : "panel"; Layout.fillWidth: true }

    Loader {
        id: widgetLoader
        Layout.fillWidth: true
        active: root.section === "panels" && root.panelTab === "cards"
        visible: active
        sourceComponent: DesktopWidgetSettings {
            cal: root.cal
            viewportHeight: root.viewportHeight
            onLibraryRequested: root.libraryRequested()
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && ShellLayout.layout === "classic" && root.panelTab === "look"
        title: "Panel shape"
        footer: "Panel shape applies to both bars. Islands join when tiled windows fill this display, or a window is maximized; floating windows keep islands."
        SettingsRow {
            stacked: true
            GridLayout {
                columns: width < root.wideGridWidth ? 2 : 4
                Layout.fillWidth: true; columnSpacing: Shared.DesktopStyle.space3; rowSpacing: Shared.DesktopStyle.space3
                Repeater {
                    model: PanelStyle.presets
                    Rectangle {
                        id: styleCard
                        required property var modelData
                        readonly property bool active: PanelStyle.style === modelData.id
                        Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.px(124)
                        radius: Shared.DesktopStyle.radiusSmall
                        color: Colors.background
                        border.width: active ? Shared.DesktopStyle.px(2) : 1
                        border.color: active || activeFocus ? Colors.accent : Colors.selection
                        activeFocusOnTab: true
                        enabled: !DesktopData.busy
                        function choose() { root.act(["panels", modelData.id]) }
                        Accessible.role: Accessible.Button
                        Accessible.name: modelData.name + " panels"
                        Accessible.onPressAction: choose()
                        Keys.onReturnPressed: choose()
                        Keys.onSpacePressed: choose()
                        Rectangle {
                            anchors { top: parent.top; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.space3 }
                            height: Shared.DesktopStyle.px(54); color: Colors.darkBackground; clip: true; radius: Shared.DesktopStyle.radiusBadge
                            Repeater {
                                model: [true, false]
                                Rectangle {
                                    required property bool modelData
                                    readonly property bool flat: styleCard.modelData.id === "flat"
                                    readonly property bool floating: styleCard.modelData.id === "floating"
                                    x: flat ? 0 : Shared.DesktopStyle.px(7); width: styleCard.modelData.id === "islands" ? parent.width * 0.35 : parent.width - 2 * x; height: Shared.DesktopStyle.px(9)
                                    y: modelData ? (floating ? Shared.DesktopStyle.px(6) : 0) : parent.height - height - (floating ? Shared.DesktopStyle.px(6) : 0)
                                    color: Colors.accent
                                    topLeftRadius: flat || (!floating && modelData) ? 0 : Shared.DesktopStyle.px(4)
                                    topRightRadius: topLeftRadius
                                    bottomLeftRadius: flat || (!floating && !modelData) ? 0 : Shared.DesktopStyle.px(4)
                                    bottomRightRadius: bottomLeftRadius
                                }
                            }
                        }
                        Column {
                            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Shared.DesktopStyle.space3 }
                            spacing: Shared.DesktopStyle.space1
                            UiLabel { width: parent.width; text: styleCard.modelData.name; font.pixelSize: Shared.DesktopStyle.px(13); font.weight: styleCard.active ? Font.DemiBold : Font.Normal }
                            UiLabel { width: parent.width; text: styleCard.modelData.detail; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(11); elide: Text.ElideRight; wrapMode: Text.NoWrap }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: styleCard.choose() }
                    }
                }
            }
        }
        SettingsRow {
            title: "Filled workspace"
            subtitle: "The solid panel follows the shared theme of the focused tiled app"
            Segmented {
                model: [{id: "on", title: "Adapt panels"}, {id: "off", title: "Keep my style"}]
                current: ShellLayout.adaptivePanels ? "on" : "off"
                onChosen: id => ShellLayout.change(["adaptive-panels", id])
            }
        }
    }

    LayoutSettings { visible: root.section === "panels" && ShellLayout.layout === "classic" && root.panelTab === "look"; Layout.fillWidth: true }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "windows"
        title: "Compositor effects"
        footer: "Independent of desktop panel style. Omarchy adds eased window scaling and fades, gradient borders, squircle corners and frosted glass blur (disabled automatically on laptop battery). Haiku uses crisp 1 px borders, zero rounding and partial-width yellow titlebar tabs. Breeze uses 1 px accent borders, 6 px rounding, soft shadows and subtle blur."
        SettingsRow {
            title: "Hyprland effects"
            Segmented {
                model: [{id: "classic", title: "Classic"}, {id: "omarchy", title: "Omarchy"}, {id: "haiku", title: "Haiku"}, {id: "breeze", title: "Breeze"}]
                current: root.effects
                enabled: !DesktopData.busy
                onChosen: id => root.act(["desktop", "effects", id])
            }
        }
        SettingsRow {
            id: matchEffectsRow
            readonly property string matchedEffect: ({ classic: "classic", omarchy: "omarchy", lagoon: "omarchy", beos: "haiku", plasma: "breeze" })[ShellLayout.layout] || "classic"
            readonly property string matchedTitle: ({ classic: "Classic", omarchy: "Omarchy", haiku: "Haiku", breeze: "Breeze" })[matchedEffect] || "Classic"
            title: "Sync with desktop style"
            subtitle: "Apply the " + matchedTitle + " Hyprland effects preset for the current desktop style"
            UiButton {
                text: "Match desktop style"
                enabled: !DesktopData.busy && root.effects !== matchEffectsRow.matchedEffect
                onClicked: root.act(["desktop", "effects", matchEffectsRow.matchedEffect])
            }
        }
        Repeater {
            model: root.effects === "omarchy" ? [
                {key: "effects_anim", name: "Window animations", choices: [{id: "spring", title: "Expressive"}, {id: "subtle", title: "Subtle"}, {id: "off", title: "Off"}]},
                {key: "effects_border", name: "Active border", choices: [{id: "gradient", title: "Gradient"}, {id: "accent", title: "Accent"}, {id: "thin", title: "Thin 1 px"}]},
                {key: "effects_blur", name: "Glass blur", choices: [{id: "glass", title: "Frosted"}, {id: "soft", title: "Soft"}, {id: "off", title: "Off"}]},
                {key: "effects_squircle", name: "Squircle corners", choices: [{id: "on", title: "On"}, {id: "off", title: "Off"}]},
                {key: "effects_dim", name: "Dim inactive windows", choices: [{id: "subtle", title: "Subtle"}, {id: "off", title: "Off"}]}
            ] : []
            SettingsRow {
                id: fxSetting
                required property var modelData
                title: modelData.name
                Segmented {
                    model: fxSetting.modelData.choices
                    current: root.desktop[fxSetting.modelData.key] || ""
                    enabled: !DesktopData.busy
                    onChosen: id => root.act(["desktop", fxSetting.modelData.key, id])
                }
            }
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "windows"
        title: "Windows & motion"
        footer: "Panel corners shapes the bars, their chips and the dock bar; Square overrides Rounded corners and the floating top bar once you choose it here. App window corners sets the frames of application windows in Hyprland (Soft adds a shadow) and, in Unified geometry, GTK controls. Shell windows, cards, popups and overlays are always softly rounded."
        Repeater {
            model: [
                {key: "panel_corners", name: "Panel corners", choices: [{id:"flat",title:"Square"},{id:"soft",title:"Soft"}]},
                {key: "window_corners", name: "App window corners", choices: [{id:"flat",title:"Square"},{id:"soft",title:"Soft + shadow"}]},
                {key: "motion", name: "Animations", choices: [{id:"off",title:"Off"},{id:"subtle",title:"Subtle"},{id:"smooth",title:"Smooth"}]},
                {key: "density", name: "Interface density", choices: [{id:"compact",title:"Compact"},{id:"comfortable",title:"Comfortable"}]}
            ]
            SettingsRow {
                id: setting
                required property var modelData
                title: modelData.name
                Segmented {
                    model: setting.modelData.choices
                    current: root.desktop[setting.modelData.key] || ""
                    enabled: !DesktopData.busy
                    onChosen: id => root.act(["desktop", setting.modelData.key, id])
                }
            }
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "windows"
        title: "Terminal"
        footer: "Terminal opacity applies live to kitty windows launched with dynamic opacity enabled (restart older kitty windows once). Terminal blur = Off removes blur only behind terminals. Compositor blur strength tunes Hyprland blur across windows and panels (overrides Omarchy Soft/Frosted radius when not Default; Haiku and Glass blur = Off stay crisp; on laptop battery, check Power -> Turn off blur on battery)."
        SettingsRow {
            title: "Terminal opacity"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth; from: 50; to: 100; stepSize: 5
                value: Number(root.desktop.terminal_opacity || 85)
                format: v => Math.round(v) + "%"
                enabled: !DesktopData.busy
                onCommitted: v => root.act(["desktop", "terminal_opacity", String(Math.round(v / 5) * 5)])
            }
        }
        SettingsRow {
            title: "Terminal blur"
            subtitle: "Disable blur only behind terminals while keeping panel blur intact"
            UiSwitch {
                name: "Terminal blur"
                checked: root.desktop.terminal_blur !== "off"
                enabled: !DesktopData.busy
                onToggled: on => root.act(["desktop", "terminal_blur", on ? "on" : "off"])
            }
        }
        SettingsRow {
            title: "Compositor blur strength"
            Segmented {
                model: [{id: "default", title: "Default"}, {id: "soft", title: "Soft"}, {id: "glass", title: "Glass"}, {id: "strong", title: "Strong"}]
                current: root.desktop.blur_strength || "default"
                enabled: !DesktopData.busy
                onChosen: id => root.act(["desktop", "blur_strength", id])
            }
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "windows"
        title: "Gaps"
        footer: "Logical pixels. Window style, gaps and motion stay independent of your panel shape and palette."
        Repeater {
            model: [{key:"gap", name:"Between tiled windows"}, {key:"outer", name:"Around tiled windows"}]
            SettingsRow {
                id: gapSetting
                required property var modelData
                title: modelData.name
                SettingSlider {
                    Layout.preferredWidth: root.sliderWidth; from: 0; to: 24; stepSize: 2
                    value: Number(root.desktop[gapSetting.modelData.key] || 0)
                    format: v => Math.round(v) + " px"
                    enabled: !DesktopData.busy
                    onCommitted: v => root.act(["desktop", gapSetting.modelData.key, String(Math.round(v / 2) * 2)])
                }
            }
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "text"
        title: "Text"
        footer: "Larger fonts can increase the minimum control height. GTK4/libadwaita and custom application interfaces may retain their own layout. Some apps need reopening."
        SettingsRow {
            title: "UI font"
            UiComboBox {
                readonly property string chosenFont: root.desktop.ui_font || Shared.DesktopStyle.fontFamily
                Layout.preferredWidth: Shared.DesktopStyle.px(220)
                model: Array.from(new Set([chosenFont, "Inter", "Noto Sans"]))
                currentIndex: model.indexOf(chosenFont)
                enabled: !DesktopData.busy
                onActivated: root.act(["desktop", "ui_font", currentText])
            }
        }
        SettingsRow {
            title: "Font size (pt)"
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth; from: 8; to: 20; stepSize: 1
                value: Number(root.desktop.ui_font_size || ((root.appearance.metrics || {}).settings || {}).font_size || 0)
                format: v => String(Math.round(v))
                enabled: !DesktopData.busy
                onCommitted: v => root.act(["desktop", "ui_font_size", String(Math.round(v))])
            }
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "text"
        title: "UI metrics"
        footer: "Native keeps the current toolkit geometry. Unified shares control metrics across GTK and the shell; GTK controls then follow App window corners. Shell windows, cards and popups always use these radii. Breeze keeps its own widget geometry."
        SettingsRow {
            title: "Control geometry"
            Segmented {
                model: [{id: "native", title: "Native"}, {id: "unified", title: "Unified"}]
                current: root.desktop.ui_geometry || "native"
                enabled: !DesktopData.busy
                onChosen: id => root.act(["desktop", "ui_geometry", id])
            }
        }
        SettingsRow {
            title: "Advanced metrics"
            subtitle: "Fine-tune individual radii, spacing unit, control height and focus ring"
            UiButton {
                size: "small"
                text: root.advancedMetrics ? "Hide" : "Show"
                selected: root.advancedMetrics
                onClicked: root.advancedMetrics = !root.advancedMetrics
            }
        }
        Repeater {
            model: root.advancedMetrics ? [
                {key: "ui_radius_small", token: "radius_small", name: "Small radius", low: 0, high: 24},
                {key: "ui_radius_control", token: "radius_control", name: "Control radius", low: 0, high: 24},
                {key: "ui_radius_card", token: "radius_card", name: "Card radius", low: 0, high: 32},
                {key: "ui_radius_window", token: "radius_window", name: "Window radius (Soft)", low: 0, high: 24},
                {key: "ui_space_unit", token: "space_unit", name: "Spacing unit", low: 2, high: 8},
                {key: "ui_control_height", token: "control_height", name: "Control height", low: 28, high: 56},
                {key: "ui_focus_width", token: "focus_width", name: "Focus ring width", low: 1, high: 3}
            ] : []
            SettingsRow {
                id: metricSetting
                required property var modelData
                title: modelData.name
                SettingSlider {
                    Layout.preferredWidth: root.sliderWidth
                    from: metricSetting.modelData.low; to: metricSetting.modelData.high; stepSize: 1
                    value: Number(root.desktop[metricSetting.modelData.key]
                        || (((root.appearance.metrics || {}).settings || {})[metricSetting.modelData.token]) || 0)
                    format: v => String(Math.round(v))
                    enabled: !DesktopData.busy
                    onCommitted: v => root.act(["desktop", metricSetting.modelData.key, String(Math.round(v))])
                }
            }
        }
    }

    ApplicationSettings { visible: root.section === "apps"; Layout.fillWidth: true }
}
