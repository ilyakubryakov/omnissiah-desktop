pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "ResourceLogic.js" as Resource

Singleton {
    id: root
    property int users: 0
    readonly property bool laptop: Quickshell.env("ONINIX_LAPTOP") === "1"

    property int cpu: -1
    property int mem: -1
    property int temp: -1
    property int disk: -1
    property double temperatureTime: 0
    property double cpuTime: 0
    property double memoryTime: 0
    property double diskTime: 0
    property double gpuTime: 0
    property var gpu: ({})
    readonly property bool sampling: users > 0 && Shared.PowerState.screenOn

    property real memTotalGiB: 0
    property real memUsedGiB: 0
    property real diskTotalGiB: 0
    property real diskUsedGiB: 0
    readonly property var loadAvg1: null
    readonly property var cpuFreqGhz: null
    readonly property var cpuTctl: null
    readonly property string cpuTctlLabel: "Pkg"
    readonly property var cpuTccd: null
    readonly property string cpuTccdLabel: "Core"
    readonly property bool cpuTjmaxKnown: false
    readonly property int cpuTjmax: 95
    readonly property var disks: []

    readonly property int historyMax: Shared.PowerState.onBattery ? 24 : 60
    property double lastSampleAt: 0
    property var cpuHistory: []
    property var memHistory: []
    property var tempHistory: []
    property var gpuHistory: []
    property var vramHistory: []

    function clearHistory() {
        cpuHistory = []
        memHistory = []
        tempHistory = []
        gpuHistory = []
        vramHistory = []
        lastSampleAt = 0
    }

    function pushSample(list, value) {
        if (typeof value !== "number" || !isFinite(value) || value < 0) return list
        const next = list.length >= historyMax ? list.slice(list.length - historyMax + 1) : list.slice()
        next.push(value)
        return next
    }

    function recordHistory(cpuVal, memVal, tempVal, gpuLoadVal, vramPctVal) {
        const now = Date.now()
        if (lastSampleAt > 0 && now - lastSampleAt > 20000) clearHistory()
        lastSampleAt = now
        cpuHistory = pushSample(cpuHistory, cpuVal)
        memHistory = pushSample(memHistory, memVal)
        tempHistory = pushSample(tempHistory, tempVal)
        gpuHistory = pushSample(gpuHistory, gpuLoadVal)
        vramHistory = pushSample(vramHistory, vramPctVal)
    }

    property var lastIdle: 0
    property var lastTotal: 0
    function rounded(value) { return Number.isFinite(value) ? Math.round(value) : -1 }

    onSamplingChanged: if (!sampling) clearHistory()

    Timer {
        interval: 2000
        running: root.sampling
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            stat.reload()
            meminfo.reload()
            if (hwmon.path !== "") hwmon.reload()
        }
    }

    Timer {
        interval: 60000
        running: root.sampling
        repeat: true
        triggeredOnStart: true
        onTriggered: df.running = true
    }

    FileView {
        id: stat
        path: "/proc/stat"
        onLoaded: {
            const f = text().split("\n")[0].trim().split(/\s+/).slice(1).map(Number)
            const idle = f[3] + f[4]
            const total = f.reduce((a, b) => a + b, 0)
            if (root.lastTotal > 0 && total > root.lastTotal)
                root.cpu = Math.round(100 * (1 - (idle - root.lastIdle) / (total - root.lastTotal)))
            root.cpuTime = Date.now() / 1000
            root.lastIdle = idle
            root.lastTotal = total
            if (root.sampling && root.cpu >= 0)
                root.recordHistory(root.cpu, root.mem, root.temp, root.gpu.load ?? -1, root.gpu.vramPct ?? -1)
        }
    }

    FileView {
        id: meminfo
        path: "/proc/meminfo"
        onLoaded: {
            const v = {}
            for (const line of text().split("\n")) {
                const m = line.match(/^(\w+):\s+(\d+)/)
                if (m) v[m[1]] = Number(m[2])
            }
            if (v.MemTotal && v.MemAvailable !== undefined) {
                root.mem = Math.round(100 * (1 - v.MemAvailable / v.MemTotal))
                root.memoryTime = Date.now() / 1000
                root.memTotalGiB = v.MemTotal / 1048576
                root.memUsedGiB = (v.MemTotal - v.MemAvailable) / 1048576
            }
        }
    }

    FileView {
        id: hwmon
        printErrors: false
        onLoaded: { root.temp = root.rounded(parseInt(text()) / 1000); root.temperatureTime = Date.now() / 1000 }
        onLoadFailed: {
            root.temp = -1
            path = ""
        }
    }
    Timer {
        interval: 30000
        running: root.sampling && hwmon.path === ""
        repeat: true
        triggeredOnStart: true
        onTriggered: if (!findHwmon.running) findHwmon.running = true
    }
    Process {
        id: findHwmon
        command: ["sh", "-c", "for d in /sys/class/hwmon/hwmon*; do read -r n < \"$d/name\" || continue; case $n in k10temp|coretemp|cpu_thermal) [ -r \"$d/temp1_input\" ] && printf '%s\\n' \"$d/temp1_input\" && exit;; esac; done"]
        stdout: StdioCollector { onStreamFinished: hwmon.path = text.trim() }
    }

    Timer {
        interval: Object.keys(root.gpu).length ? 10000 : 60000
        running: root.sampling
        repeat: true
        triggeredOnStart: true
        onTriggered: if (!gpuRead.running) gpuRead.running = true
    }
    Process {
        id: gpuRead
        command: ["sh", "-c", [
            'if command -v nvidia-smi >/dev/null 2>&1; then',
            '  rows=$(timeout 3s nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits 2>/dev/null) && [ -n "$rows" ] && { printf "%s\\n" "$rows" | tr "," "|"; exit; }',
            'fi',
            'for busy in /sys/class/drm/card*/device/gpu_busy_percent; do',
            '  [ -r "$busy" ] || continue',
            '  device=${busy%/*}; temp=; used=; total=',
            '  for sensor in "$device"/hwmon/hwmon*/temp1_input; do [ -r "$sensor" ] && { read -r temp < "$sensor"; temp=$((temp/1000)); break; }; done',
            '  read -r load < "$busy" || continue',
            '  [ ! -r "$device/mem_info_vram_used" ] || { read -r used < "$device/mem_info_vram_used"; used=$((used/1048576)); }',
            '  [ ! -r "$device/mem_info_vram_total" ] || { read -r total < "$device/mem_info_vram_total"; total=$((total/1048576)); }',
            '  printf "AMD GPU|%s|%s|%s|%s\\n" "$temp" "$load" "$used" "$total"',
            'done'
        ].join("\n")]
        stdout: StdioCollector { id: gpuOutput }
        onExited: code => {
            root.gpu = code === 0 ? Resource.gpu(gpuOutput.text) : ({})
            if (code === 0 && Object.keys(root.gpu).length) root.gpuTime = Date.now() / 1000
        }
    }

    Process {
        id: df
        command: ["df", "-B1", "--output=pcent,size,used", "/"]
        stdout: StdioCollector {
            onStreamFinished: {
                const values = (text.split("\n")[1] || "").trim().split(/\s+/)
                const t = parseInt(values[0])
                if (!isNaN(t)) {
                    root.disk = t
                    root.diskTime = Date.now() / 1000
                    root.diskTotalGiB = Number(values[1]) / 1073741824
                    root.diskUsedGiB = Number(values[2]) / 1073741824
                }
            }
        }
    }
}
