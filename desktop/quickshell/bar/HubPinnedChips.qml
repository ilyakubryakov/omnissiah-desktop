pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

// A single named public telemetry/maintenance widget or pinned chips run.
RowLayout {
    id: root
    required property var barWindow
    property string token: ""
    property bool compact: false
    property bool detailed: false
    function activate() {
        children.find(child => child.active)?.item?.activate()
    }
    function selected(id) {
        return token ? token === id : ShellPrefs.isHubPinned(id)
    }
    spacing: Shared.DesktopStyle.space1
    Layout.fillHeight: true

    Loader {
        active: root.selected("resources")
        visible: active
        Layout.fillHeight: true
        sourceComponent: StatusChip {
            id: resChip
            glyph: "\u{F0EE0}"
            readonly property string loadLabel: (Sys.cpu < 0 ? "--" : Sys.cpu + "%") + " · " + (Sys.mem < 0 ? "--" : Sys.mem + "%")
            tint: Sys.cpu >= 90 || Sys.mem >= 90 ? Colors.red : Sys.cpu >= 75 || Sys.mem >= 80 ? Colors.yellow : Colors.foreground
            value: root.compact ? "" : loadLabel
            Accessible.name: "System load " + loadLabel
            onClicked: resPopup.togglePinned()
            BarPopup {
                id: resPopup
                anchorItem: resChip
                barWindow: root.barWindow
                above: root.barWindow && root.barWindow.edge === "bottom"
                triggerHovered: resChip.hovered
                cardWidth: Shared.DesktopStyle.cardDefault
                Loader {
                    Layout.fillWidth: true
                    active: resChip.visible || resPopup.opened || resPopup.visible
                    sourceComponent: ResourceCard {}
                }
            }
        }
    }

    Loader {
        active: root.selected("weather")
        visible: active
        Layout.fillHeight: true
        sourceComponent: WeatherChips {
            barWindow: root.barWindow
            quiet: true
            compact: root.compact
            currentOnly: root.token !== ""
        }
    }

    Loader {
        active: root.selected("care")
        visible: active
        Layout.fillHeight: true
        sourceComponent: BarSystem {
            barWindow: root.barWindow
            compact: root.compact
            detailed: root.detailed
        }
    }

    Loader {
        active: root.selected("updates")
        visible: active
        Layout.fillHeight: true
        sourceComponent: BarUpdates {
            barWindow: root.barWindow
            compact: root.compact
            detailed: root.detailed
        }
    }
}
