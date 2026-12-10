pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared

ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.space6
    readonly property var appearance: DesktopData.appearance
    property string section: "themes"
    property string themeTab: "palette"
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
    readonly property string effects: desktop.effects || (Quickshell.env("ONINIX_HYPR_EFFECTS") === "omarchy" ? "omarchy" : "classic")
    readonly property string activeVariant: (appearance.palettes.find(p => p.id === appearance.schedule.palette) || {}).mode || "dark"
    readonly property string targetSlot: wallpaper.mode === "variant" ? (wallpaperVariant || activeVariant) : "shared"
    readonly property string selectedWallpaper: wallpaper[targetSlot] || wallpaper.shared || ""
    readonly property int sliderWidth: Shared.DesktopStyle.px(300)
    readonly property int wideGridWidth: Shared.DesktopStyle.px(560)
    readonly property int paletteTileWidth: Shared.DesktopStyle.px(168)
    function title(id) {
        return ({"tesla-day":"Tesla Day", "tesla-night":"Tesla Night", "graphite":"Graphite", "omnissiah":"Omnissiah", "kanagawa-lotus":"Lotus", "kanagawa-dragon":"Dragon"})[id] || id.split("-").map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(" ")
    }
    function act(args) { DesktopData.act("appearance", args) }
    readonly property var targetTabs: ({
        "Schedule": ["themeTab", "schedule"], "Day palette": ["themeTab", "schedule"],
        "Wallpaper": ["themeTab", "wallpaper"], "Open wallpaper gallery": ["themeTab", "wallpaper"],
        "Dim & blur behind windows": ["themeTab", "wallpaper"],
        "Saved looks": ["themeTab", "looks"],
        "Panel size": ["panelTab", "look"], "Panel opacity": ["panelTab", "look"], "Rounded corners": ["panelTab", "look"],
        "Panel shape": ["panelTab", "look"], "Group colors": ["panelTab", "look"], "Button accents": ["panelTab", "look"],
        "Dock visibility": ["panelTab", "layout"], "Dock icons": ["panelTab", "layout"], "Dock magnification": ["panelTab", "layout"],
        "Position": ["panelTab", "layout"],
        "Top bar style": ["panelTab", "look"], "Frosted glass popups": ["panelTab", "look"],
        "Compositor effects": ["panelTab", "windows"], "Hyprland effects": ["panelTab", "windows"],
        "Windows & motion": ["panelTab", "windows"], "Panel corners": ["panelTab", "windows"],
        "App window corners": ["panelTab", "windows"], "Between tiled windows": ["panelTab", "windows"],
        "UI font": ["panelTab", "text"], "Font size (pt)": ["panelTab", "text"], "UI metrics": ["panelTab", "text"],
        "Spacing unit": ["panelTab", "text"], "Focus ring width": ["panelTab", "text"],
        "Desktop cards": ["panelTab", "cards"], "Show Today card": ["panelTab", "cards"], "Show agent office": ["panelTab", "cards"], "Show music visualizer": ["panelTab", "cards"]
    })
    function reveal(target) {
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
        footer: "Applies to the panels, terminals, GTK/Qt apps and Chrome. Day / night switching is on the Schedule tab."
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
                        function choose() { root.act(["palette", modelData.id]) }
                        Accessible.role: Accessible.Button
                        Accessible.name: root.title(modelData.id)
                        Accessible.onPressAction: choose()
                        Keys.onReturnPressed: choose()
                        Keys.onSpacePressed: choose()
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
                            Text { width: parent.width; wrapMode: Text.Wrap; text: root.title(paletteCard.modelData.id); color: paletteCard.modelData.foreground; font.family: Colors.textFont; font.pixelSize: Shared.DesktopStyle.fontSize }
                            RowLayout {
                                width: parent.width
                                spacing: Shared.DesktopStyle.space1
                                Text {
                                    text: paletteCard.modelData.mode === "light" ? "Light" : "Dark"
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
                            }
                        }
                        MouseArea { id: paletteMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: paletteCard.choose() }
                    }
                }
            }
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
                    model: scheduleChoice.choices.map(p => root.title(p.id))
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
        footer: root.liveWallpaperView ? "" : "Lock screen follows the current wallpaper with blur. The login screen and boot keep the dark Mechanicus artwork."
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

    SettingsGroup {
        visible: root.section === "panels"
        title: "Desktop style"
        footer: "Switching styles preserves all settings of both Classic and Omarchy Dock."
        SettingsRow {
            stacked: true
            GridLayout {
                columns: 2
                Layout.fillWidth: true
                columnSpacing: Shared.DesktopStyle.space3
                rowSpacing: Shared.DesktopStyle.space3
                Repeater {
                    model: [
                        { id: "classic", name: "Classic", detail: "Two panels · current layout and groups" },
                        { id: "omarchy", name: "Omarchy Dock", detail: "Top glass bar · floating bottom dock" }
                    ]
                    Rectangle {
                        id: desktopCard
                        required property var modelData
                        readonly property bool active: ShellLayout.layout === modelData.id
                        readonly property bool dockPreview: modelData.id === "omarchy"
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.px(136)
                        radius: Shared.DesktopStyle.radiusSmall
                        color: Colors.background
                        border.width: active ? Shared.DesktopStyle.px(2) : 1
                        border.color: active || activeFocus || desktopMouse.containsMouse ? Colors.accent : Colors.selection
                        Behavior on border.color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
                        activeFocusOnTab: true
                        enabled: !DesktopData.busy
                        function choose() { ShellLayout.change(["layout", modelData.id]) }
                        Accessible.role: Accessible.Button
                        Accessible.name: modelData.name + " desktop style"
                        Accessible.onPressAction: choose()
                        Keys.onReturnPressed: choose()
                        Keys.onSpacePressed: choose()

                        Rectangle {
                            id: previewBox
                            anchors { top: parent.top; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.space3 }
                            height: Shared.DesktopStyle.px(64)
                            color: Colors.darkBackground
                            radius: Shared.DesktopStyle.radiusBadge
                            clip: true

                            Rectangle {
                                x: desktopCard.dockPreview ? Shared.DesktopStyle.px(8) : 0
                                y: desktopCard.dockPreview ? Shared.DesktopStyle.px(5) : 0
                                width: parent.width - 2 * x
                                height: Shared.DesktopStyle.px(9)
                                radius: desktopCard.dockPreview ? Shared.DesktopStyle.radiusBadge : 0
                                color: desktopCard.active ? Colors.accent : Colors.selection
                            }
                            Rectangle {
                                anchors.horizontalCenter: parent.horizontalCenter
                                width: desktopCard.dockPreview ? Math.round(parent.width * 0.56) : parent.width
                                height: desktopCard.dockPreview ? Shared.DesktopStyle.px(13) : Shared.DesktopStyle.px(9)
                                y: parent.height - height - (desktopCard.dockPreview ? Shared.DesktopStyle.px(5) : 0)
                                radius: desktopCard.dockPreview ? Shared.DesktopStyle.radiusBadge : 0
                                color: desktopCard.active ? Colors.accent : Colors.selection
                                Row {
                                    visible: desktopCard.dockPreview
                                    anchors.centerIn: parent
                                    spacing: Shared.DesktopStyle.space1
                                    Repeater {
                                        model: 6
                                        Rectangle {
                                            width: Shared.DesktopStyle.px(6)
                                            height: width
                                            radius: Shared.DesktopStyle.radiusBadge
                                            color: Colors.background
                                            opacity: 0.85
                                        }
                                    }
                                }
                            }
                        }

                        Column {
                            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Shared.DesktopStyle.space3 }
                            spacing: Shared.DesktopStyle.space1
                            RowLayout {
                                width: parent.width
                                UiLabel {
                                    text: desktopCard.modelData.name
                                    font.pixelSize: Shared.DesktopStyle.fontSize
                                    font.weight: desktopCard.active ? Font.DemiBold : Font.Normal
                                    Layout.fillWidth: true
                                }
                                UiLabel {
                                    visible: desktopCard.active
                                    text: "Active"
                                    color: Colors.accent
                                    font.pixelSize: Shared.DesktopStyle.px(11)
                                }
                            }
                            UiLabel {
                                width: parent.width
                                text: desktopCard.modelData.detail
                                color: Colors.muted
                                font.pixelSize: Shared.DesktopStyle.px(11)
                                elide: Text.ElideRight
                                wrapMode: Text.NoWrap
                            }
                        }

                        MouseArea {
                            id: desktopMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: desktopCard.choose()
                        }
                    }
                }
            }
        }
    }

    Segmented {
        visible: root.section === "panels"
        Layout.alignment: Qt.AlignHCenter
        model: ShellLayout.isDock
            ? [{id: "layout", title: "Dock"}, {id: "look", title: "Top bar"}, {id: "windows", title: "Windows"},
               {id: "text", title: "Text & metrics"}, {id: "cards", title: "Desktop cards"}]
            : [{id: "layout", title: "Layout"}, {id: "look", title: "Panels"}, {id: "windows", title: "Windows"},
               {id: "text", title: "Text & metrics"}, {id: "cards", title: "Desktop cards"}]
        current: root.panelTab
        onChosen: id => root.panelTab = id
    }

    PanelEditor { visible: root.section === "panels" && !ShellLayout.isDock && root.panelTab === "layout"; Layout.fillWidth: true }
    DockSettings { visible: root.section === "panels" && ShellLayout.isDock && (root.panelTab === "layout" || root.panelTab === "look"); tab: root.panelTab === "look" ? "topbar" : "dock"; Layout.fillWidth: true }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "cards"
        title: "Desktop cards"
        footer: "Shown behind windows on the main display."
        Repeater {
            model: [{id: "today", title: "Show Today card", detail: "Today’s calendar on the main display"},
                    {id: "office", title: "Show agent office", detail: "Live agents on a sci-fi command bridge"},
                    {id: "visualizer", title: "Show music visualizer", detail: "Pin the spectrum to the desktop"}]
                .filter(card => card.id !== "visualizer" || MusicViz.available)
            SettingsRow {
                id: cardSetting
                required property var modelData
                title: modelData.title
                subtitle: modelData.detail
                UiSwitch {
                    name: cardSetting.modelData.title
                    checked: (DesktopCardPrefs.cards[cardSetting.modelData.id]?.enabled ?? (cardSetting.modelData.id === "today")) === true
                    enabled: DesktopCardPrefs.loaded
                    onToggled: on => {
                        if (on !== checked)
                            DesktopCardPrefs.update(cardSetting.modelData.id, {enabled: on})
                    }
                }
            }
        }
    }

    SettingsGroup {
        visible: root.section === "panels" && !ShellLayout.isDock && root.panelTab === "look"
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

    LayoutSettings { visible: root.section === "panels" && !ShellLayout.isDock && root.panelTab === "look"; Layout.fillWidth: true }

    SettingsGroup {
        visible: root.section === "panels" && root.panelTab === "windows"
        title: "Compositor effects"
        footer: "Independent of Classic or Omarchy Dock panels. Omarchy adds eased window scaling and fades, gradient borders, squircle corners and frosted glass blur (disabled automatically on laptop battery). Workspace changes are instant."
        SettingsRow {
            title: "Hyprland effects"
            Segmented {
                model: [{id: "classic", title: "Classic"}, {id: "omarchy", title: "Omarchy"}]
                current: root.effects
                enabled: !DesktopData.busy
                onChosen: id => root.act(["desktop", "effects", id])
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
