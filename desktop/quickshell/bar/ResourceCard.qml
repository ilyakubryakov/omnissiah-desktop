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

    function severity(value, warnAt, urgentAt) {
        if (typeof value !== "number" || !isFinite(value) || value < 0) return 0
        if (value >= urgentAt) return 2
        if (value >= warnAt) return 1
        return 0
    }
    function toneFor(level) {
        return level >= 2 ? Colors.statusUrgent : (level === 1 ? Colors.statusWarning : Colors.accent)
    }
    function formatCpuDetail() {
        const parts = []
        if (Sys.loadAvg1 != null) parts.push("load " + Sys.loadAvg1.toFixed(2))
        if (Sys.cpuFreqGhz != null) parts.push(Sys.cpuFreqGhz.toFixed(1) + " GHz")
        return parts.join(" · ")
    }
    function formatTempDetail() {
        if (Sys.temp < 0) return ""
        const parts = []
        if (Sys.cpuTctl != null) parts.push(Sys.cpuTctlLabel + " " + Math.round(Sys.cpuTctl) + "°")
        if (Sys.cpuTccd != null) parts.push(Sys.cpuTccdLabel + " " + Math.round(Sys.cpuTccd) + "°")
        if (Sys.cpuTjmaxKnown) parts.push("Tjmax " + Sys.cpuTjmax + "°")
        return parts.join(" · ")
    }
    function formatGpuDetail() {
        const parts = []
        if (root.gpu.temp != null) parts.push(Math.round(root.gpu.temp) + "°C")
        if (root.gpu.powerW != null) parts.push(Math.round(root.gpu.powerW) + " W")
        return parts.length > 0 ? parts.join(" · ") : (root.gpu.name || "")
    }
    function formatVramDetail() {
        if (root.gpu.used != null && root.gpu.total > 0) {
            const usedGiB = root.gpu.used / 1024
            const totalGiB = root.gpu.total / 1024
            return usedGiB.toFixed(1) + " / " + totalGiB.toFixed(0) + " GiB"
        }
        return ""
    }
    function formatDiskUsage(d) {
        if (typeof d.totalGb === "number" && d.totalGb > 0 && d.totalGb < 950)
            return Math.round(d.usedGb || 0) + " / " + Math.round(d.totalGb) + " GiB"
        if (typeof d.totalTb === "number" && d.totalTb > 0)
            return (d.usedTb || 0).toFixed(2) + " / " + d.totalTb.toFixed(2) + " TB"
        if (typeof d.totalGb === "number" && d.totalGb >= 950)
            return ((d.usedGb || 0) / 1024).toFixed(2) + " / " + (d.totalGb / 1024).toFixed(2) + " TiB"
        return ""
    }

    readonly property var diskRows: {
        if (Sys.disks && Sys.disks.length > 0) return Sys.disks
        if (Sys.disk >= 0) return [{ name: "Root", mount: "/", pct: Sys.disk, usedGb: Sys.diskUsedGiB, totalGb: Sys.diskTotalGiB }]
        return []
    }

    CardHeader { glyph: "\u{F0EE0}"; title: "This machine" }
    GridLayout {
        Layout.fillWidth: true; columns: 2; columnSpacing: Shared.DesktopStyle.space2; rowSpacing: Shared.DesktopStyle.space2
        StatMeter {
            readonly property int lvl: root.severity(Sys.cpu, 80, 92)
            label: "CPU"; value: Sys.cpu; tone: root.toneFor(lvl); valueTone: Colors.foreground; alertDot: lvl > 0
            sparklineSlot: true; history: Sys.cpuHistory; detail: root.formatCpuDetail()
        }
        StatMeter {
            readonly property int lvl: root.severity(Sys.mem, 80, 92)
            label: "Memory"; value: Sys.mem; tone: root.toneFor(lvl); valueTone: Colors.foreground; alertDot: lvl > 0
            sparklineSlot: true; history: Sys.memHistory
            detail: Sys.memTotalGiB ? Sys.memUsedGiB.toFixed(1) + " / " + Sys.memTotalGiB.toFixed(1) + " GiB" : ""
        }
        StatMeter {
            Layout.columnSpan: 2
            readonly property int lvl: root.severity(Sys.temp, 75, 85)
            label: "CPU temp"; value: Sys.temp; suffix: "°C"
            minValue: 30; maxValue: Sys.cpuTjmax
            tone: root.toneFor(lvl); valueTone: Colors.foreground; alertDot: lvl > 0
            sparklineSlot: true; history: Sys.tempHistory; detail: root.formatTempDetail()
        }
        StatMeter {
            visible: root.gpu.load != null
            readonly property int lvl: Math.max(root.severity(root.gpu.load, 90, 98), root.severity(root.gpu.temp, 75, 83))
            label: "GPU"; value: root.gpu.load ?? 0; tone: root.toneFor(lvl); valueTone: Colors.foreground; alertDot: lvl > 0
            sparklineSlot: true; history: Sys.gpuHistory; detail: root.formatGpuDetail()
        }
        StatMeter {
            visible: root.gpu.vramPct != null
            readonly property int lvl: root.severity(root.gpu.vramPct, 85, 95)
            label: "VRAM"; value: root.gpu.vramPct ?? 0; tone: root.toneFor(lvl); valueTone: Colors.foreground; alertDot: lvl > 0
            sparklineSlot: true; history: Sys.vramHistory; detail: root.formatVramDetail()
        }
    }
    Rectangle {
        visible: root.diskRows.length > 0
        Layout.fillWidth: true
        radius: Shared.DesktopStyle.radiusSmall
        color: Colors.lightBackground
        implicitHeight: diskCol.implicitHeight + Shared.DesktopStyle.space3 * 2
        ColumnLayout {
            id: diskCol
            anchors { fill: parent; margins: Shared.DesktopStyle.space3 }
            spacing: Shared.DesktopStyle.space2
            UiLabel { text: "Storage"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(11); font.weight: Font.DemiBold }
            GridLayout {
                Layout.fillWidth: true
                columns: root.diskRows.length > 1 ? 2 : 1
                columnSpacing: Shared.DesktopStyle.space3
                rowSpacing: Shared.DesktopStyle.space2
                Repeater {
                    model: root.diskRows.length
                    ColumnLayout {
                        required property int index
                        readonly property var disk: root.diskRows[index] || ({})
                        readonly property int pct: typeof disk.pct === "number" ? Math.round(disk.pct) : -1
                        readonly property int lvl: root.severity(pct, 85, 92)
                        readonly property color barTone: root.toneFor(lvl)
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: Shared.DesktopStyle.px(3)
                        RowLayout {
                            Layout.fillWidth: true; spacing: Shared.DesktopStyle.space1
                            UiLabel {
                                text: disk.mount || disk.name || "/"
                                color: Colors.foreground; font.pixelSize: Shared.DesktopStyle.px(11)
                                Layout.fillWidth: true; elide: Text.ElideRight
                            }
                            UiLabel {
                                text: pct >= 0 ? pct + "%" : "--"
                                color: Colors.foreground
                                font.pixelSize: Shared.DesktopStyle.px(11); font.weight: Font.DemiBold
                            }
                        }
                        Rectangle {
                            Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.px(4)
                            radius: Shared.DesktopStyle.radiusBadge; color: Colors.selection
                            Rectangle {
                                height: parent.height; radius: Shared.DesktopStyle.radiusBadge; color: barTone
                                width: parent.width * (pct >= 0 ? Math.max(0, Math.min(100, pct)) / 100 : 0)
                                Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.normal; easing.type: Easing.OutCubic } }
                            }
                        }
                        UiLabel {
                            text: root.formatDiskUsage(disk)
                            visible: text !== ""
                            color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(10)
                            Layout.fillWidth: true; elide: Text.ElideRight
                        }
                    }
                }
            }
        }
    }
    UiButton { text: "Open system monitor"; Layout.fillWidth: true; onClicked: { PopupState.close(); Quickshell.execDetached(["oninix-app", "kitty", "-e", "btop"]) } }
}
