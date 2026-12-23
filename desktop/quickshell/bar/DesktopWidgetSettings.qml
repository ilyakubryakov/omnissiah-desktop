pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

ColumnLayout {
    id: editor
    signal libraryRequested()
    property var cal: null
    property real viewportHeight: Shared.DesktopStyle.px(760)
    readonly property var draft: ShellLayout.lagoon
    readonly property string image: ShellLayout.wallpaperImage(ShellLayout.wallpaperOutput)
    readonly property bool wide: width >= Shared.DesktopStyle.px(760)
    readonly property int sliderWidth: Shared.DesktopStyle.px(300)
    readonly property var sources: ["lagoon", "classic", "omarchy", "plasma", "beos"].filter(id =>
        id !== ShellLayout.layout && ShellLayout.desktopSettings(id).widgets.length)
    function showTool(title) {
        gallery.selected = ""
        gallery.offset = 0
        gallery.group = "Desktop"
        gallery.query = title
    }
    function patch(fields) { ShellLayout.patchDesktop(fields) }
    function copyWidgets(style) {
        const source = ShellLayout.desktopSettings(style)
        patch({widgets: source.widgets, cards: source.cards, placement: source.placement,
            tint: source.tint, opacity: source.opacity, radius: source.radius,
            frame: source.frame, controlShape: source.controlShape})
    }
    spacing: Shared.DesktopStyle.space6
    Binding { target: ShellLayout; property: "galleryOpen"; value: editor.visible }
    SettingsGroup {
        footer: "Drag a widget to position it. Desktop tools stay on the main screen."
        SettingsRow {
            title: "Widget gallery"
            subtitle: editor.draft.widgets.length + " selected · Each style keeps its own selection and placement."
            stacked: true
            GridLayout {
                Layout.fillWidth: true
                columns: editor.wide && preview.aspect < 2 ? 2 : 1
                rowSpacing: Shared.DesktopStyle.space3
                columnSpacing: Shared.DesktopStyle.space4
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    LagoonPreview {
                        id: preview
                        objectName: "desktopPreview"
                        interactive: true
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.min(width / aspect, editor.viewportHeight * (preview.aspect >= 2 ? 0.46 : 0.4))
                        draft: editor.draft
                        cal: editor.cal
                        wallpaper: editor.image
                        onConfigure: kind => gallery.configure(kind)
                        onMoveWidget: (kind, anchor) => {
                            gallery.configure(kind)
                            gallery.update({anchor: anchor})
                        }
                    }
                    RowLayout {
                        visible: preview.pages.length > 1
                        Layout.alignment: Qt.AlignHCenter
                        UiButton { glyph: "\u{F0141}"; Accessible.name: "Previous page"; enabled: preview.page > 0; onClicked: preview.page-- }
                        UiLabel { text: "Page " + (preview.page + 1) + " of " + preview.pages.length }
                        UiButton { glyph: "\u{F0142}"; Accessible.name: "Next page"; enabled: preview.page + 1 < preview.pages.length; onClicked: preview.page++ }
                    }
                    Repeater {
                        model: ShellLayout.desktopOverflow
                        RowLayout {
                            id: warning
                            required property var modelData
                            Layout.fillWidth: true
                            UiLabel {
                                Layout.fillWidth: true
                                color: Colors.warnText
                                text: "No space on " + warning.modelData.name + " for "
                                    + warning.modelData.widgets.length + (warning.modelData.widgets.length === 1
                                        ? " saved widget. It will return when space is available."
                                        : " saved widgets. They will return when space is available.")
                            }
                            UiButton {
                                objectName: "review-hidden-" + warning.modelData.name
                                text: "Review"
                                Accessible.name: "Review hidden widgets on " + warning.modelData.name
                                onClicked: gallery.reviewHidden(warning.modelData.name)
                            }
                        }
                    }
                }
                LagoonGallery {
                    id: gallery
                    objectName: "widgetGallery"
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    context: editor
                    preview: preview
                    cal: editor.cal
                }
            }
        }
        SettingsRow {
            visible: ShellPrefs.cardMode !== ""
            title: "Separate set for " + ShellPrefs.cardMode + " mode"
            subtitle: ShellLayout.ownWidgets ? "Turning this off restores the shared selection." : "Editing this style across modes"
            UiSwitch {
                name: "Separate widgets for this mode"
                checked: ShellLayout.ownWidgets
                enabled: ShellPrefs.loaded && !ShellLayout.busy
                onToggled: on => ShellLayout.separateWidgets(on)
            }
        }
        SettingsRow {
            title: "Widget presets"
            stacked: true
            Segmented {
                Layout.fillWidth: true
                model: [{id: "default", title: "Essentials"}, {id: "focus", title: "Focus"}, {id: "today", title: "Today"},
                        {id: "monitor", title: "Monitor"}, {id: "studio", title: "Studio"}]
                onChosen: id => editor.patch({widgets: ({
                    default: ["controls", "calendar", "weather"], focus: [], today: ["clock", "upnext", "day", "tasks"],
                    monitor: ["vitals", "network", "storage", "batteries"], studio: ["controls", "vinyl"]
                })[id]})
            }
        }
        SettingsRow {
            visible: editor.sources.length > 0
            title: "Copy widgets from"
            subtitle: "Replace this set with a copy. Later changes stay separate."
            SettingCombo {
                id: source
                Layout.preferredWidth: Shared.DesktopStyle.px(130)
                model: editor.sources.map(id => ({classic: "Classic", omarchy: "Omarchy", beos: "BeOS", plasma: "Plasma", lagoon: "Lagoon"})[id])
            }
            UiButton {
                text: "Copy"
                enabled: !!editor.sources[source.currentIndex]
                onClicked: editor.copyWidgets(editor.sources[source.currentIndex])
            }
        }
        SettingsRow {
            title: "Placement"
            Segmented {
                current: editor.draft.placement
                model: [{id: "corners", title: "Corners"}, {id: "mirror", title: "Mirror"}]
                onChosen: id => editor.patch({placement: id})
            }
        }
        SettingsRow {
            title: "Show on"
            Segmented {
                current: editor.draft.screens
                model: [{id: "main", title: "Main screen"}, {id: "all", title: "All screens"}]
                onChosen: id => editor.patch({screens: id})
            }
        }
    }
    SettingsGroup {
        title: "Widget surface"
        footer: ShellLayout.isLagoon ? "The Island shares the tint, opacity and corners." : ""
        SettingsRow {
            title: "Background"
            Segmented {
                current: editor.draft.frame
                model: [{id: "glass", title: "Glass"}, {id: "solid", title: "Solid"}, {id: "open", title: "None"}]
                onChosen: id => editor.patch({frame: id})
            }
        }
        SettingsRow {
            title: "Quick controls"
            Segmented {
                current: editor.draft.controlShape
                model: [{id: "tiles", title: "Tiles"}, {id: "discs", title: "Discs"}]
                onChosen: id => editor.patch({controlShape: id})
            }
        }
        SettingsRow {
            title: "Surface tint"
            Segmented {
                current: editor.draft.tint
                model: [{id: "wallpaper", title: "Wallpaper"}, {id: "theme", title: "Theme"}, {id: "accent", title: "Accent"}]
                onChosen: id => editor.patch({tint: id})
            }
        }
        SettingsRow {
            title: "Opacity"
            SettingSlider {
                Layout.preferredWidth: editor.sliderWidth
                from: 65; to: 100; stepSize: 1
                value: editor.draft.opacity
                format: v => Math.round(v) + "%"
                onCommitted: v => editor.patch({opacity: Math.round(v)})
            }
        }
        SettingsRow {
            title: "Corners"
            SettingSlider {
                Layout.preferredWidth: editor.sliderWidth
                from: 8; to: 32; stepSize: 1
                value: editor.draft.radius
                format: v => Math.round(v) + " px"
                onCommitted: v => editor.patch({radius: Math.round(v)})
            }
        }
    }
    SettingsGroup {
        title: "Custom metrics"
        SettingsRow {
            title: "Create a widget"
            subtitle: "Choose a data source, design a meter or trend and set an alert."
            UiButton { text: "Widget library"; onClicked: editor.libraryRequested() }
        }
    }
}
