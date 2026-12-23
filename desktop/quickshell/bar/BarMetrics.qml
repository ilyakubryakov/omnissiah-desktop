import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Services.Mpris
import "../shared" as Shared

RowLayout {
    id: bar
    Component.onCompleted: Sys.users++
    Component.onDestruction: Sys.users--
    implicitHeight: PanelStyle.barHeight
    Layout.fillHeight: true
    required property var barWindow
    property real availableWidth: 1920
    property var cal: null
    property bool includeCare: true
    property bool showMaintenance: includeCare
    property bool includeAi: true
    property bool includeWeather: false
    property bool includeSessionEnd: true
    property bool quiet: false
    property bool cpuHot: false
    readonly property real cpuTemp: Sys.temp
    property bool gpuHot: false
    readonly property real gpuTemp: Sys.gpu.temp ?? -1
    onGpuTempChanged: gpuHot = gpuTemp >= 83 || (gpuHot && gpuTemp >= 78)
    onCpuTempChanged: cpuHot = cpuTemp >= 85 || (cpuHot && cpuTemp >= 80)
    readonly property int diskAlert: 85
    signal openCalendar()
    spacing: 0

    BarCluster {
        visible: bar.showMaintenance
        Loader { active: bar.showMaintenance; visible: active; Layout.fillHeight: true; sourceComponent: BarSystem { barWindow: bar.barWindow } }
        Loader { active: bar.showMaintenance; visible: active; Layout.fillHeight: true; sourceComponent: BarUpdates { barWindow: bar.barWindow } }
    }

    BarCluster {
        id: resourceCluster
        quiet: bar.quiet
        StatusChip {
            id: loadSeg
            visible: bar.quiet
            glyph: "\u{F029A}"
            bars: [
                { value: Math.max(0, Sys.cpu), color: Sys.temp >= 85 ? Colors.statusUrgent : Colors.accent },
                { value: Math.max(0, Sys.mem), color: Colors.cyan }
            ].concat(Sys.gpu.vramPct != null ? [{value: Sys.gpu.vramPct, color: bar.gpuHot ? Colors.statusUrgent : Colors.magenta}] : [])
            Accessible.name: "System load, CPU " + Sys.cpu + "%, memory " + Sys.mem + "%"
            onClicked: resourcePopup.togglePinned()
        }
        Seg {
            id: cpuSeg
            visible: resourceCluster.expanded || bar.cpuHot
            onClicked: resourcePopup.togglePinned()
            glyph: "\u{F0EE0}"
            label: (Sys.temp < 0 ? "--" : Sys.temp + "°C") + " " + (Sys.cpu < 0 ? "--" : Sys.cpu + "%")
            tint: Sys.temp >= 85 ? Colors.statusUrgent : Colors.foreground
            tabular: true
            Accessible.name: "CPU " + label
        }
        Seg { id: memSeg; visible: resourceCluster.expanded; onClicked: resourcePopup.togglePinned(); glyph: "\u{F035B}"; label: Sys.mem < 0 ? "--" : Sys.mem + "%"; tabular: true; Accessible.name: "Memory " + label }
        Seg {
            id: gpuSeg
            visible: Sys.gpu.temp != null && (resourceCluster.expanded || bar.gpuHot)
            glyph: "\u{F08AE}"
            label: visible ? Sys.gpu.temp + "°C" + (Sys.gpu.vramPct == null ? "" : " " + Math.round(Sys.gpu.vramPct) + "%") : ""
            tint: bar.gpuHot ? Colors.statusUrgent : Colors.foreground
            Accessible.name: "GPU " + label
            onClicked: resourcePopup.togglePinned()
        }
        Seg {
            id: diskSeg
            visible: Sys.disk >= bar.diskAlert
            onClicked: resourcePopup.togglePinned()
            glyph: "\u{F02CA}"; label: Sys.disk + "%"
            tint: Sys.disk >= 95 ? Colors.statusUrgent : Colors.statusWarning
            preserveTint: true
            Accessible.name: "Root disk " + label
        }
        Seg {
            id: draw
            readonly property var battery: (DesktopData.controls.laptop || {}).battery
            visible: !!battery && battery.status === "Discharging" && battery.watts > 0
            glyph: "\u{F0241}"
            label: visible ? battery.watts.toFixed(1) + " W" : ""
            toolTip: "Battery draw"
        }
    }


    IdleBriefing { barWindow: bar.barWindow; showAi: bar.includeAi; quiet: bar.quiet }

    BarCluster {
        visible: bar.includeWeather
        Loader { active: bar.includeWeather; visible: active; Layout.fillHeight: true; sourceComponent: WeatherChips { barWindow: bar.barWindow; quiet: bar.quiet } }
    }

    BarCluster {
        Seg {
            visible: bar.includeSessionEnd
            glyph: "\u{F030C}"
            label: Hypr.layoutShort
            Accessible.name: "Keyboard layout " + label
            onClicked: Hyprland.dispatch("hl.dsp.exec_cmd(\"hyprctl switchxkblayout all next\")")
        }
        Seg {
            id: powerSeg
            visible: bar.includeSessionEnd
            glyph: "\u{F0425}"
            toolTip: powerPopup.opened ? "" : "Lock, sleep, restart or shut down"
            onClicked: powerPopup.togglePinned()
        }
    }
    BarPopup {
        id: resourcePopup
        anchorItem: bar.quiet ? loadSeg : cpuSeg; barWindow: bar.barWindow; above: bar.barWindow.edge === "bottom"; cardWidth: Shared.DesktopStyle.cardDefault
        triggerHovered: loadSeg.hovered || cpuSeg.hovered || memSeg.hovered || diskSeg.hovered || gpuSeg.hovered
        ResourceCard { Layout.fillWidth: true }
    }
    BarPopup {
        id: powerPopup
        anchorItem: powerSeg; barWindow: bar.barWindow; above: bar.barWindow.edge === "bottom"; cardWidth: Shared.DesktopStyle.cardDefault
        tone: ShellLayout.toneColor(ShellLayout.toneName("metrics"))
        PowerMenu { Layout.fillWidth: true; active: powerPopup.opened; onDone: powerPopup.dismiss() }
    }
}
