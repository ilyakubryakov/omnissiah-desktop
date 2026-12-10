pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import "../shared" as Shared

Singleton {
    id: root
    readonly property var player: {
        const ps = Mpris.players.values.filter(p => p.trackTitle)
        return ps.find(p => p.playbackState === MprisPlaybackState.Playing)
            || ps.find(p => p.playbackState === MprisPlaybackState.Paused) || null
    }
    readonly property bool active: Shared.PowerState.screenOn
    property var viewers: ({ai: []})
    function watch(kind, viewer, active) {
        const current = viewers[kind] || []
        if (current.includes(viewer) === active) return
        const next = Object.assign({}, viewers)
        next[kind] = current.filter(item => item !== viewer)
        if (active) next[kind].push(viewer)
        viewers = next
        if (active && next[kind].length === 1) refresh()
    }
    function wanted(kind) { return active && (viewers[kind] || []).length > 0 }
    property var usage: []
    property double clock: Date.now() / 1000
    readonly property var providers: [
        { id: 'google', label: 'Antigravity', glyph: '\u{F0674}' },
        { id: 'claude', label: 'Claude', glyph: '\u{EC82}' },
        { id: 'codex', label: 'Codex', glyph: '\u{EC81}' },
        { id: 'ollama', label: 'Ollama', glyph: '\u{F06A9}' },
        { id: 'opencode', label: 'OpenCode', glyph: '\u{F0121}' }
    ]
    readonly property var chipProviders: providers.filter(p => ['google', 'claude', 'codex'].includes(p.id))
    function provider(id) { return usage.find(p => p.id === id) || {} }
    function visibleWindows(data) {
        const windows = ((data && data.windows) || []).filter(w => !!w)
        if (!windows.length) return []
        const activeGroups = new Set(windows.filter(w => w.unused !== true).map(w => w.label || ''))
        if (activeGroups.size) return windows.filter(w => activeGroups.has(w.label || ''))
        const preferred = windows.some(w => w.label === 'Gemini') ? 'Gemini' : (windows[0].label || '')
        return windows.filter(w => (w.label || '') === preferred)
    }
    function tightest(data) {
        return (data.windows || []).reduce((best, w) => !best || w.usedPercent > best.usedPercent ? w : best, null)
    }
    function chipLimit(data, kind) {
        const windows = visibleWindows(data)
        const wanted = windows.filter(w => kind === 'long' ? w.windowMinutes >= 1440 : kind === 'short' ? w.windowMinutes > 0 && w.windowMinutes < 1440 : true)
        return tightest({ windows: wanted.length ? wanted : windows })
    }
    function period(minutes) {
        if (!minutes) return 'Quota'
        if (minutes % 1440 === 0) return (minutes / 1440) + 'd'
        if (minutes % 60 === 0) return (minutes / 60) + 'h'
        return minutes + 'm'
    }
    function windowTitle(window) {
        if (!window) return ''
        const span = period(window.windowMinutes)
        return !window.label || ['codex', 'All models'].includes(window.label) ? span : span + ' · ' + window.label
    }
    function usageStale(data) {
        return stale(data, 300) || (data.windows || []).some(w => w.resetsAt && w.resetsAt <= clock)
    }
    function chipStale(data, limit) {
        return stale(data, 300) || !!(limit && limit.resetsAt && limit.resetsAt <= clock)
    }
    function resetText(window) {
        if (!window.resetsAt) return window.unused === true ? 'Starts on first use' : 'Reset time unavailable'
        const mins = Math.ceil((window.resetsAt - clock) / 60)
        if (mins <= 0) return 'Reset due · waiting for an update'
        const left = mins >= 1440 ? Math.floor(mins / 1440) + 'd ' + Math.floor(mins % 1440 / 60) + 'h'
            : mins >= 60 ? Math.floor(mins / 60) + 'h ' + mins % 60 + 'm' : mins + 'm'
        return 'Resets in ' + left + ' · ' + Qt.formatDateTime(new Date(window.resetsAt * 1000), 'ddd HH:mm')
    }
    function stale(data, seconds) { return !data.updatedAt || data.stale === true || clock - data.updatedAt > seconds }
    function stamp(data) { return data.updatedAt ? Qt.formatDateTime(new Date(data.updatedAt * 1000), 'dd MMM HH:mm') : 'Not checked yet' }
    function refresh() {
        if (wanted("ai") && !usageFetch.running) usageFetch.running = true
    }
    onActiveChanged: if (active) refresh()
    Component.onCompleted: if (active) refresh()
    Timer { interval: 30000; running: root.active; repeat: true; onTriggered: root.clock = Date.now() / 1000 }
    Timer { interval: 120000; running: root.wanted("ai"); repeat: true; onTriggered: if (!usageFetch.running) usageFetch.running = true }
    Process {
        id: usageFetch
        command: ['oninix-briefing', 'ai']
        stdout: StdioCollector { onStreamFinished: {
            try { root.usage = JSON.parse(text).providers || [] } catch (_) { root.usage = root.usage.map(p => Object.assign({}, p, { stale: true, error: 'Usage update unavailable' })) }
        } }
        onExited: code => { if (code !== 0) root.usage = root.usage.map(p => Object.assign({}, p, { stale: true, error: 'Usage update unavailable' })) }
    }
}
