import QtQuick
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared

ColumnLayout {
    id: root
    Component.onCompleted: Sys.users++
    Component.onDestruction: Sys.users--
    readonly property var gpu: Sys.gpu
    spacing: Shared.DesktopStyle.cardSpacing
    CardHeader { glyph: "\u{F0EE0}"; title: "This machine" }
    GridLayout {
        Layout.fillWidth: true; columns: 2; columnSpacing: Shared.DesktopStyle.space2; rowSpacing: Shared.DesktopStyle.space2
        StatMeter { label: "CPU"; value: Sys.cpu; tone: Colors.accent; detail: "Processor utilization" }
        StatMeter { label: "Memory"; value: Sys.mem; tone: Colors.cyan; detail: Sys.memTotalGiB ? Sys.memUsedGiB.toFixed(1) + " / " + Sys.memTotalGiB.toFixed(1) + " GiB" : "" }
        StatMeter { label: "Root disk"; value: Sys.disk; tone: Sys.disk >= 90 ? Colors.red : Colors.green; detail: Sys.diskTotalGiB ? Sys.diskUsedGiB.toFixed(0) + " / " + Sys.diskTotalGiB.toFixed(0) + " GiB" : "" }
        StatMeter { label: "CPU temp"; value: Sys.temp; suffix: "°C"; tone: Sys.temp >= 85 ? Colors.red : Colors.yellow; detail: "Hardware sensor" }
    }
    StatMeter { visible: root.gpu.load != null; label: "GPU"; value: root.gpu.load ?? 0; tone: Colors.magenta; detail: root.gpu.name || "" }
    StatMeter { visible: root.gpu.vramPct != null; label: "VRAM"; value: root.gpu.vramPct ?? 0; tone: Colors.cyan; detail: root.gpu.temp != null ? root.gpu.temp + "°C" : "" }
    UiButton { text: "Open system monitor"; Layout.fillWidth: true; onClicked: { PopupState.close(); Quickshell.execDetached(["oninix-app", "kitty", "-e", "btop"]) } }
}
