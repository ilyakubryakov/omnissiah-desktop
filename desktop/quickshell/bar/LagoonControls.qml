pragma ComponentBehavior: Bound
import QtQuick
import "../shared" as Shared

Column {
    id: root
    property bool discs: false
    property bool preview: false
    signal openPanel(string page)
    spacing: Shared.DesktopStyle.space4
    Grid {
        width: parent.width
        columns: root.discs ? 4 : 2
        spacing: Shared.DesktopStyle.space2
        Repeater {
            model: ["network", "bluetooth", "dnd", "nightlight", "awake", "game", "microphone", "dark"]
            LagoonTile {
                required property string modelData
                preview: root.preview
                actionId: modelData
                round: root.discs
                width: (parent.width - (parent.columns - 1) * parent.spacing) / parent.columns
                onOpenPanel: page => root.openPanel(page)
            }
        }
    }
    LagoonSlider { width: parent.width; preview: root.preview; channel: "output" }
    LagoonSlider {
        preview: root.preview
        width: parent.width
        channel: DesktopData.controls.laptop?.brightness != null ? "brightness" : "microphone"
    }
}
