pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../shared" as Shared

ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.space6
    property string query: ""
    readonly property var results: Object.values(AppIcons.apps).filter(e =>
        (e.name + " " + e.id + " " + e.genericName).toLowerCase().includes(query.toLowerCase()))
        .sort((a, b) => Number(PinnedApps.contains(b.id)) - Number(PinnedApps.contains(a.id)) || a.name.localeCompare(b.name))
    SettingsGroup {
        title: "Icon theme"
        footer: "One icon family for GTK, Qt and Launchpad; light and dark variants follow your palette, and some open applications need a restart. Papirus folders follow the palette; Tela, Colloid and Fluent use calm grey folders; Retrosmart brings Haiku-inspired 3D isometric icons. Panel icons stay monochrome and follow your chosen group accent."
        SettingsRow {
            stacked: true
            GridLayout {
                columns: 3; Layout.fillWidth: true; columnSpacing: Shared.DesktopStyle.space3; rowSpacing: Shared.DesktopStyle.space3
                Repeater {
                    model: AppIcons.data.families
                    Rectangle {
                        id: card
                        required property var modelData
                        readonly property bool active: AppIcons.data.family === modelData.id
                        Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.px(96); radius: Shared.DesktopStyle.radiusSmall
                        color: Colors.background; border.width: active ? Shared.DesktopStyle.px(2) : 1
                        border.color: active ? Colors.accent : Colors.selection
                        opacity: modelData.available ? 1 : 0.45
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: Shared.DesktopStyle.space3; spacing: Shared.DesktopStyle.space2
                            Row {
                                spacing: Shared.DesktopStyle.space2
                                Repeater {
                                    model: card.modelData.preview
                                    Image { required property string modelData; source: modelData; width: Shared.DesktopStyle.px(28); height: width; sourceSize: Qt.size(Shared.DesktopStyle.px(64), Shared.DesktopStyle.px(64)); fillMode: Image.PreserveAspectFit; mipmap: true }
                                }
                            }
                            UiLabel { text: card.modelData.name + (card.active ? " · active" : card.modelData.available ? "" : " · not installed"); font.weight: card.active ? Font.DemiBold : Font.Normal }
                        }
                        MouseArea {
                            anchors.fill: parent; enabled: card.modelData.available && !DesktopData.busy
                            cursorShape: Qt.PointingHandCursor
                            onClicked: DesktopData.act("appearance", ["icons", card.modelData.id])
                        }
                    }
                }
            }
        }
    }

    SettingsGroup {
        id: tint
        title: "Icon tint"
        footer: "Monochrome redraws application icons in one palette color. Duotone keeps each icon's light and dark areas and maps them between two palette colors; the darker one always takes the shadows. Colors follow the active palette. Panel launchers are flat symbols, so they take the tint color instead of their group accent. The dock is tinted while it shows app theme icons."
        readonly property var roleTitles: IconTint.roleNames.map(r => r.name)
        function roleIndex(id) { return IconTint.roleNames.findIndex(r => r.id === id) }

        SettingsRow {
            title: "Icon tint"
            subtitle: "Recolor application icons to match the palette"
            Segmented {
                model: [{id: "off", title: "Off"}, {id: "mono", title: "Monochrome"}, {id: "duotone", title: "Duotone"}]
                current: IconTint.mode
                onChosen: id => IconTint.setMode(id)
            }
        }
        SettingsRow {
            visible: IconTint.mode !== "off"
            title: "Tint preview"
            Row {
                spacing: Shared.DesktopStyle.space3
                Repeater {
                    model: root.results.slice(0, 6)
                    TintedIcon {
                        required property var modelData
                        width: Shared.DesktopStyle.px(32); height: width
                        source: AppIcons.icon(modelData)
                        sourceSize: Qt.size(Shared.DesktopStyle.px(64), Shared.DesktopStyle.px(64))
                        tinted: IconTint.mode !== "off"
                    }
                }
            }
        }
        SettingsRow {
            visible: IconTint.mode === "mono"
            title: "Tint color"
            SettingCombo {
                Layout.preferredWidth: Shared.DesktopStyle.px(220)
                model: tint.roleTitles
                currentIndex: tint.roleIndex(IconTint.roles.mono)
                onActivated: IconTint.setRole("mono", IconTint.roleNames[currentIndex].id)
            }
        }
        SettingsRow {
            visible: IconTint.mode === "duotone"
            title: "Duotone shadows"
            SettingCombo {
                Layout.preferredWidth: Shared.DesktopStyle.px(220)
                model: tint.roleTitles
                currentIndex: tint.roleIndex(IconTint.roles.shadow)
                onActivated: IconTint.setRole("shadow", IconTint.roleNames[currentIndex].id)
            }
        }
        SettingsRow {
            visible: IconTint.mode === "duotone"
            title: "Duotone highlights"
            SettingCombo {
                Layout.preferredWidth: Shared.DesktopStyle.px(220)
                model: tint.roleTitles
                currentIndex: tint.roleIndex(IconTint.roles.highlight)
                onActivated: IconTint.setRole("highlight", IconTint.roleNames[currentIndex].id)
            }
        }
        SettingsRow {
            title: "Tint Launchpad icons"
            UiSwitch {
                name: "Tint Launchpad icons"
                enabled: IconTint.mode !== "off"
                checked: IconTint.launchpadScope
                onToggled: on => IconTint.setScope("launchpad", on)
            }
        }
        SettingsRow {
            title: "Tint dock icons"
            UiSwitch {
                name: "Tint dock icons"
                enabled: IconTint.mode !== "off"
                checked: IconTint.dockScope
                onToggled: on => IconTint.setScope("dock", on)
            }
        }
        SettingsRow {
            title: "Tint panel launchers"
            UiSwitch {
                name: "Tint panel launchers"
                enabled: IconTint.mode !== "off"
                checked: IconTint.panelScope
                onToggled: on => IconTint.setScope("panel", on)
            }
        }
        SettingsRow { visible: ShellLayout.error !== ""; title: ShellLayout.error }
    }

    SettingsGroup {
        title: "Pinned applications"
        footer: "Drag icons on the top panel to reorder. Scroll the strip if it fills up. Pin any application here or use its pin button in Launchpad."
        SettingsRow {
            title: "Find"
            TextField {
                id: search
                Layout.preferredWidth: Shared.DesktopStyle.px(300); placeholderText: "Find an application…"
                color: Colors.foreground; selectionColor: Colors.accent
                onTextChanged: root.query = text
                background: Rectangle { radius: Shared.DesktopStyle.radiusSmall; color: Colors.background; border.width: 1; border.color: search.activeFocus ? Colors.accent : Colors.selection }
            }
        }
        SettingsRow {
            stacked: true
            ListView {
                Layout.fillWidth: true; Layout.preferredHeight: Shared.DesktopStyle.px(330)
                clip: true; spacing: 0; model: root.results
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    id: app
                    required property var modelData
                    required property int index
                    width: ListView.view.width - Shared.DesktopStyle.px(16); height: Shared.DesktopStyle.px(48)
                    Rectangle { visible: app.index > 0; anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: Shared.DesktopStyle.px(42) } height: 1; color: Colors.selection }
                    RowLayout {
                        anchors.fill: parent; anchors.topMargin: Shared.DesktopStyle.space2; anchors.bottomMargin: Shared.DesktopStyle.space2; spacing: Shared.DesktopStyle.space3
                        Image { source: AppIcons.icon(app.modelData); Layout.preferredWidth: Shared.DesktopStyle.px(28); Layout.preferredHeight: Shared.DesktopStyle.px(28); sourceSize: Qt.size(Shared.DesktopStyle.px(64), Shared.DesktopStyle.px(64)); fillMode: Image.PreserveAspectFit; mipmap: true }
                        UiLabel { Layout.fillWidth: true; text: app.modelData.name; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                        UiButton {
                            text: PinnedApps.contains(app.modelData.id) ? "Unpin" : "Pin"
                            glyph: "\u{F0403}"; selected: PinnedApps.contains(app.modelData.id)
                            onClicked: PinnedApps.toggle(app.modelData.id)
                        }
                    }
                }
            }
        }
        SettingsRow { visible: !root.results.length; title: "No matching applications" }
    }
}
