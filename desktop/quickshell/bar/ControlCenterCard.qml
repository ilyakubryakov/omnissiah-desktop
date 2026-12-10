pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import "../shared" as Shared

ColumnLayout {
    id: root
    signal settingsRequested(string page)
    property bool opened: false
    required property real heightLimit
    onOpenedChanged: if (!opened) favorites.editing = false
    spacing: Shared.DesktopStyle.space3
    readonly property var laptop: DesktopData.controls.laptop || ({})

    ScrollView {
        id: controlScroll
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, Math.max(Shared.DesktopStyle.tileHeight, root.heightLimit - footer.implicitHeight - 2 * root.spacing - rule.height))
        contentWidth: availableWidth
        contentHeight: controlBody.implicitHeight
        clip: true
        ColumnLayout {
            id: controlBody
            width: controlScroll.availableWidth
            spacing: Shared.DesktopStyle.space2
            FavoriteActions {
                id: favorites
                Layout.fillWidth: true
                onSettingsRequested: page => root.settingsRequested(page)
            }

            SectionLabel {
                visible: brightnessRow.visible
                Layout.topMargin: Shared.DesktopStyle.space2
                text: "Display"
            }
            RowLayout {
                id: brightnessRow
                visible: root.laptop.brightness !== undefined && root.laptop.brightness !== null
                Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                UiIcon { text: "\u{F00DE}"; size: Shared.DesktopStyle.iconSmall; Layout.preferredWidth: Shared.DesktopStyle.controlHeightSmall }
                UiSlider {
                    id: brightness; Layout.fillWidth: true; from: 5; to: 100; stepSize: 1
                    Accessible.name: "Brightness"
                    onMoved: DesktopData.setBrightness(Math.round(value))
                    Binding {
                        target: brightness; property: "value"
                        value: DesktopData.brightnessTarget >= 0 ? DesktopData.brightnessTarget : root.laptop.brightness ?? 50
                        when: !brightness.pressed
                        restoreMode: Binding.RestoreNone
                    }
                }
                UiLabel {
                    Layout.preferredWidth: Shared.DesktopStyle.px(40)
                    horizontalAlignment: Text.AlignRight
                    text: Math.round(brightness.value) + "%"
                    font.pixelSize: Shared.DesktopStyle.textSmall; font.features: { "tnum": 1 }
                    color: Colors.foreground
                }
            }

            RowLayout {
                Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space2
                SectionLabel { text: "Sound" }
                UiButton { subtle: true; size: "small"; glyph: "\u{F0142}"; Accessible.name: "Sound settings"; onClicked: root.settingsRequested("audio") }
            }
            AudioChannel { Layout.fillWidth: true; title: "Output"; showTitle: false; node: Shared.AudioState.sink }
            AudioChannel { Layout.fillWidth: true; title: "Microphone"; showTitle: false; node: Shared.AudioState.source; microphone: true }

            SectionLabel { Layout.topMargin: Shared.DesktopStyle.space2; text: "Work mode" }
            Segmented {
                Layout.fillWidth: true
                model: (Quickshell.env("ONINIX_LAPTOP") === "1" ? ["normal", "work", "call"] : ["normal", "work", "call", "game", "music"])
                    .map(id => ({id: id, title: id === "music" ? "Recording" : id.charAt(0).toUpperCase() + id.slice(1)}))
                current: DesktopData.controls.mode || "normal"
                enabled: !DesktopData.busy
                onChosen: id => DesktopData.act("mode", [id])
            }
        }
    }

    Rectangle { id: rule; Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.stroke; color: Colors.outline }
    RowLayout {
        id: footer
        Layout.fillWidth: true
        UiButton { subtle: true; text: "Settings…"; glyph: "\u{F0493}"; onClicked: root.settingsRequested("") }
        Item { Layout.fillWidth: true }
        UiButton {
            subtle: true; glyph: "\u{F03EB}"
            text: favorites.editing ? "Done" : ""
            selected: favorites.editing
            Accessible.name: favorites.editing ? "Finish editing tiles" : "Edit tiles"
            onClicked: favorites.editing = !favorites.editing
        }
    }
}
