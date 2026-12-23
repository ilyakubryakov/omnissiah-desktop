pragma Singleton
import QtQuick
import Quickshell
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

// One sampler per session, including for hidden widgets. No per-card timers
// or provider commands. History is session-local and never enters a draft.
Singleton {
    id: root
    property string editId: ""
    readonly property var library: ShellPrefs.widgetLibrary
    // Discard readings from before wake. Re-enable each sensor once fresh.
    property double wakeTime: 0
    readonly property var battery: DesktopData.batteryTime >= wakeTime ? DesktopData.controls.laptop?.battery : null
    readonly property bool discharging: battery?.status === "Discharging"
    readonly property bool screenOn: Shared.PowerState.screenOn
    readonly property var gpu: Sys.gpu
    property var preview: null
    readonly property var definitions: Object.keys(library).filter(id => id.startsWith("w_"))
        .map(id => library[id]).concat(preview ? [preview] : [])
    readonly property var sources: definitions.map(s => s.source)
    readonly property bool needSamples: screenOn && (
        Number.isFinite(spec("resources").threshold)
        || sources.some(s => ["temperature", "gpuTemp", "cpu", "memory", "disk", "gpu"].includes(s)))
    property bool subscribed: false
    function syncSamples() {
        if (needSamples === subscribed) return
        subscribed = needSamples
        Sys.users += subscribed ? 1 : -1
    }
    onNeedSamplesChanged: syncSamples()
    Component.onCompleted: {
        syncSamples()
        Qt.callLater(updateAlerts)
    }
    Component.onDestruction: { if (subscribed) Sys.users-- }

    function defaultSpec(source) {
        const name = Widgets.sources[source]?.[0] ?? "Widget"
        return {name: name, icon: "auto", source: source, view: "value", target: "panel", threshold: null}
    }
    function spec(id) {
        if (library[id]) return library[id]
        const defaults = {resources: Sys.cpuTjmaxKnown ? Sys.cpuTjmax - 5 : 90,
                          battery: 8, care: 1, updates: 1}
        return {name: Widgets.meta(id).title, source: Widgets.nativeSources[id] || "native",
                icon: "auto", view: "value", target: "panel", threshold: defaults[id] ?? null}
    }
    function glyph(definition) { return Widgets.glyph(definition) }

    readonly property string updateLevel: Shared.UpdatesData.effectiveLevel
    readonly property var samples: !screenOn ? ({}) : ({
        temperature: Sys.temperatureTime >= wakeTime ? Sys.temp : null,
        cpu: Sys.cpuTime >= wakeTime ? Sys.cpu : null,
        memory: Sys.memoryTime >= wakeTime ? Sys.mem : null,
        disk: Sys.diskTime >= wakeTime ? Sys.disk : null,
        gpu: Sys.gpuTime >= wakeTime ? gpu?.load : null,
        gpuTemp: Sys.gpuTime >= wakeTime ? gpu?.temp : null,
        battery: battery?.percent,
        draw: discharging ? battery.watts : null,
        updates: updateLevel === "due" ? 1 : ["current", "available"].includes(updateLevel) ? 0 : null,
        health: DoctorData.level === "fail" ? 1 : DoctorData.level === "ok" ? 0 : null
    })
    property var history: ({})
    readonly property var trends: Array.from(new Set(definitions.filter(s => s.view === "trend").map(s => s.source)))
    Timer {
        interval: 5000
        repeat: true
        triggeredOnStart: true
        running: root.screenOn && root.trends.length > 0
        onTriggered: {
            const next = {}
            for (const source of root.trends) {
                const v = root.samples[source]
                next[source] = Number.isFinite(v) && v >= 0
                    ? (root.history[source] || []).slice(-23).concat([v]) : root.history[source] || []
            }
            root.history = next
        }
    }
    function reading(source) {
        const value = samples[source]
        return {value: Number.isFinite(value) && value >= 0 ? value : null,
                unit: Widgets.sources[source]?.[2] || "", history: history[source] || []}
    }
    function critical(id, definition, previous) {
        if (!definition || !screenOn || !Number.isFinite(definition.threshold)) return false
        return Widgets.critical(definition, samples[definition.source], discharging, previous)
    }
    readonly property var candidates: Object.keys(Widgets.nativeSources).concat(Widgets.customIds(library, "panel"),
        Widgets.customIds(library, "desktop").filter(id => library[id].target === "desktop"))
    property var alerts: ({})
    property var rules: ({})
    function updateAlerts() {
        const next = {}, keys = {}
        for (const id of candidates) {
            const definition = spec(id)
            keys[id] = definition.source + "/" + definition.threshold
            if (critical(id, definition, rules[id] === keys[id] && alerts[id])) next[id] = true
        }
        rules = keys
        if (JSON.stringify(alerts) !== JSON.stringify(next)) alerts = next
    }
    onLibraryChanged: Qt.callLater(updateAlerts)
    onSamplesChanged: Qt.callLater(updateAlerts)
    onDischargingChanged: Qt.callLater(updateAlerts)
    onScreenOnChanged: {
        if (screenOn) wakeTime = Date.now() / 1000
        else { history = ({}); alerts = ({}) }
        Qt.callLater(updateAlerts)
    }
}
