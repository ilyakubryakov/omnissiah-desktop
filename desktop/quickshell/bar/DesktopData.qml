pragma Singleton
import QtQuick
import QtCore as Core
import Quickshell
import Quickshell.Io
import "../shared" as Shared

Singleton {
    id: root
    property alias batteryPercent: batteryPrefs.showPercent
    Core.Settings {
        id: batteryPrefs
        location: "file://" + (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix-battery.ini"
        property bool showPercent: true
    }
    property var scanOwner: null
    property var scanAdapter: null
    property bool scanActive: false
    function startBluetoothScan(owner, adapter) {
        if (!adapter?.enabled || adapter.discovering || scanAdapter) return
        scanOwner = owner
        scanAdapter = adapter
        scanActive = false
        discoveryStart.restart()
        discoveryTimeout.restart()
        adapter.discovering = true
    }
    function stopBluetoothScan(owner) {
        if (scanOwner !== owner) return
        discoveryTimeout.stop()
        discoveryStart.stop()
        scanOwner = null
        if (!scanAdapter) { finishScan(); return }
        if (scanAdapter.discovering) finishScan()
        else discoverySettle.restart()
    }
    onScanAdapterChanged: if (!scanAdapter && scanOwner) stopBluetoothScan(scanOwner)
    function finishScan() {
        discoveryStart.stop()
        discoveryTimeout.stop()
        discoverySettle.stop()
        scanActive = false
        scanOwner = null
        if (scanAdapter?.discovering) scanAdapter.discovering = false
        scanAdapter = null
    }
    Timer { id: discoveryStart; interval: 4000; onTriggered: if (!root.scanActive) root.stopBluetoothScan(root.scanOwner) }
    Timer { id: discoveryTimeout; interval: 60000; onTriggered: root.stopBluetoothScan(root.scanOwner) }
    Timer { id: discoverySettle; interval: 2000; onTriggered: root.finishScan() }
    Connections {
        target: root.scanAdapter
        ignoreUnknownSignals: true
        function onDiscoveringChanged() {
            if (discoverySettle.running && root.scanAdapter?.discovering) root.finishScan()
            else if (root.scanAdapter?.discovering) {
                root.scanActive = true
                discoveryStart.stop()
            } else if (root.scanActive) root.finishScan()
        }
    }
    property string page: ""
    property bool webcamActive: false
    signal backlightAdjusted(int level)
    FileView {
        id: captureFlags
        property bool watching: false
        path: (Quickshell.env("XDG_RUNTIME_DIR") || "/run/user/invalid") + "/oninix-desktop/capture-mic.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoadFailed: { watching = false; cameraOff.restart() }
        onLoaded: {
            watching = true
            const data = root.parse(text())
            const age = Date.now() - Number(data.ts) * 1000
            if (data.camera === true && age > -5000 && age < 90000) {
                cameraOff.stop()
                cameraStale.interval = Math.min(90000, Math.max(1000, Math.round(90000 - age)))
                cameraStale.restart()
                root.webcamActive = true
            } else cameraOff.restart()
        }
    }
    Timer {
        running: !captureFlags.watching && Shared.PowerState.screenOn
        interval: 30000
        repeat: true
        onTriggered: captureFlags.reload()
    }
    Timer { id: cameraOff; interval: 1000; onTriggered: { cameraStale.stop(); root.webcamActive = false } }
    Timer { id: cameraStale; interval: 90000; onTriggered: root.webcamActive = false }
    property string controlTab: ""
    property bool open: false
    property bool clipboardOpen: false
    readonly property bool clipsWanted: clipboardOpen || open && page === "clipboard"
    property bool notificationsOpen: false
    signal notificationsRequested()
    signal notificationSettingsRequested(string target)
    signal notificationsToggleRequested()
    signal shelfToggleRequested()
    signal displaySwitcherToggleRequested()
    property bool displaySwitcherOpen: false
    onOpenChanged: if (!open) cleanupDelay.restart()
    property var appearance: ({ palettes: [], wallpaper: {}, schedule: {} })
    property bool wallpapersOpen: false
    property string wallpaperSlot: "shared"
    signal wallpapersRequested()
    function showWallpapers(slot) {
        wallpaperSlot = slot; wallpapersOpen = true; wallpapersRequested()
    }
    function readAppearance() {
        if (appearanceRead.running) appearanceRead.again = true
        else appearanceRead.running = true
    }
    property bool choosingFile: false
    property var controls: ({})
    property double batteryTime: 0
    readonly property var vpnProfiles: controls.vpns || []
    readonly property var activeVpns: vpnProfiles.filter(c => c.active === "yes")
    readonly property string vpnStatus: controls.vpns === null ? "Unavailable" : activeVpns.length ? activeVpns.map(c => c.name).join(", ") : vpnProfiles.length ? "Disconnected" : "No profiles"
    readonly property var network: controls.network || ({})
    readonly property bool networkManager: network.manager === "NetworkManager"
    readonly property string networkManagement: network.manager === "systemd-networkd" ? "Managed by systemd-networkd"
        : network.manager === "system" ? "Use your system network settings" : "Network settings unavailable"
    onNetworkManagerChanged: if (networkOpen) readWifi()
    property var notifications: NotificationService.snapshot
    Binding { target: NotificationService; property: "wantSuggestions"; value: root.notificationsOpen || (root.open && root.page === "notifications") }
    property var clips: []
    property string error: ""
    property var actionQueue: []
    readonly property bool busy: action.running || actionQueue.length > 0
    readonly property int notificationCount: notifications.current.length
    readonly property int unreadCount: notifications.unread || 0
    readonly property string helper: "oninix-desktop"
    signal actionDone(string name)
    onActionDone: name => { if (name === "notification-rule") NotificationService.reloadRules() }
    property int brightnessTarget: -1
    property int brightnessQueued: -1
    function setBrightness(amount) {
        brightnessTarget = Math.max(5, Math.min(100, amount))
        brightnessQueued = brightnessTarget
        brightnessDelay.restart()
    }
    function flushBrightness() {
        if (brightnessWrite.running || brightnessQueued < 0) return
        brightnessWrite.command = [helper, "brightness", String(brightnessQueued)]
        brightnessQueued = -1
        brightnessWrite.running = true
    }
    Timer { id: brightnessDelay; interval: 80; onTriggered: root.flushBrightness() }
    Process {
        id: brightnessWrite
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (d.error) { root.error = d.error; root.brightnessTarget = -1 }
            else if (root.brightnessQueued < 0) root.backlightAdjusted(Number(brightnessWrite.command[2]))
        } }
        onExited: {
            if (root.brightnessQueued >= 0) Qt.callLater(root.flushBrightness)
            else root.refresh()
        }
    }
    property int kbdBrightnessTarget: -1
    property int kbdBrightnessQueued: -1
    function setKbdBrightness(amount) {
        kbdBrightnessTarget = Math.max(0, Math.min(100, amount))
        kbdBrightnessQueued = kbdBrightnessTarget
        kbdBrightnessDelay.restart()
    }
    function flushKbdBrightness() {
        if (kbdBrightnessWrite.running || kbdBrightnessQueued < 0) return
        kbdBrightnessWrite.command = [helper, "kbd-brightness", String(kbdBrightnessQueued)]
        kbdBrightnessQueued = -1
        kbdBrightnessWrite.running = true
    }
    Timer { id: kbdBrightnessDelay; interval: 80; onTriggered: root.flushKbdBrightness() }
    Process {
        id: kbdBrightnessWrite
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (d.error) { root.error = d.error; root.kbdBrightnessTarget = -1 }
        } }
        onExited: {
            if (root.kbdBrightnessQueued >= 0) Qt.callLater(root.flushKbdBrightness)
            else root.refresh()
        }
    }
    property var wifi: ({ device: null, enabled: false, networks: [] })
    property string wifiError: ""
    property bool scanning: false
    property string askSsid: ""
    property string askUuid: ""
    property bool reorderWifi: true
    property bool initialScan: false
    property bool wifiFrameReady: false
    property int networkSession: 0
    readonly property bool networkOpen: open && page === "controls" && controlTab === "network"
    readonly property string joining: wifiJoin.running ? wifiJoin.ssid : ""
    onNetworkOpenChanged: {
        askSsid = ""; wifiError = ""; networkSession++
        wifiFrameReady = false
        initialScan = networkOpen
        if (networkOpen) reorderWifi = true
    }
    function wifiShown() {
        if (!networkOpen || wifiFrameReady || !Shared.PowerState.screenOn) return
        wifiFrameReady = true
        readWifi()
    }
    function readWifi() {
        if (networkOpen && wifiFrameReady && !wifiRead.running) {
            wifiRead.session = networkSession
            wifiRead.running = true
        }
    }
    function scanWifi() { initialScan = false; scanning = true; act("wifi-scan"); scanDone.restart() }
    function connectWifi(ssid, password, uuid, auth) {
        if (wifiJoin.running || !auth) return
        wifiError = ""; askSsid = ""
        wifiJoin.ssid = ssid; wifiJoin.password = password
        wifiJoin.session = networkSession
        wifiJoin.command = [helper, "wifi-connect", ssid, uuid || "", auth]
        wifiJoin.running = true
    }
    Timer { interval: 5000; running: Shared.PowerState.screenOn && root.networkOpen && !root.scanning && root.askSsid === ""; repeat: true; onTriggered: root.readWifi() }
    Timer { id: scanDone; interval: 6000; onTriggered: {
        if (root.networkOpen && wifiRead.running) { restart(); return }
        root.scanning = false
        root.reorderWifi = true
        if (root.networkOpen && !root.askSsid) root.readWifi()
    } }
    Process {
        id: wifiRead
        property int session: -1
        command: [root.helper, "data", "wifi"]
        onExited: if (session !== root.networkSession && root.networkOpen && root.wifiFrameReady) Qt.callLater(root.readWifi)
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (!d.error && root.networkOpen && wifiRead.session === root.networkSession) {
                if (!root.reorderWifi && d.device === root.wifi.device) {
                    const order = new Map(root.wifi.networks.map((row, i) => [row.ssid, i]))
                    d.networks.sort((a, b) => (order.get(a.ssid) ?? 1000) - (order.get(b.ssid) ?? 1000))
                }
                if (!root.scanning) root.reorderWifi = false
                root.wifi = d
                if (root.initialScan) {
                    root.initialScan = false
                    if (d.enabled && !root.scanning && !root.askSsid && Shared.PowerState.screenOn) root.scanWifi()
                }
            }
        } }
    }
    Process {
        id: wifiJoin
        property string ssid: ""
        property int session: 0
        property string password: ""
        stdinEnabled: true
        onStarted: { write(password + "\n"); password = ""; stdinEnabled = false }
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (d.error && root.networkOpen && wifiJoin.session === root.networkSession) {
                root.wifiError = d.error
                if (typeof d.retryUuid === "string" && root.wifi.networks.some(n =>
                        !n.active && n.ssid === wifiJoin.ssid && (n.known || "") === d.retryUuid)) {
                    root.askUuid = d.retryUuid
                    root.askSsid = wifiJoin.ssid
                }
            }
        } }
        onExited: { password = ""; stdinEnabled = true; root.refresh() }
    }

    property var settings: ({})
    readonly property bool settingsOpen: open && page === "controls" && ["devices", "session", "system", "power", "displays"].includes(controlTab)
    onSettingsOpenChanged: if (settingsOpen) readSettings()
    function readSettings() { if (!settingsRead.running) settingsRead.running = true }
    Timer { interval: 15000; running: Shared.PowerState.screenOn && root.settingsOpen; repeat: true; onTriggered: root.readSettings() }
    Process {
        id: settingsRead; command: [root.helper, "data", "settings"]
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (!d.error) root.settings = d
        } }
    }

    property var displays: ({ displays: [], pending: null, prefs: { clamshell: true, workspaces: "main" }, profiles: [], audioSinks: [] })
    property string displayError: ""
    property var ddcMonitors: []
    property bool ddcBusy: ddcRead.running
    property var ddcPending: ({})
    readonly property string displayHelper: "oninix-display"
    readonly property bool displaysOpen: open && page === "controls" && controlTab === "displays"
    readonly property bool displayPending: displays.pending !== null && displays.pending !== undefined
    property int displayRevision: 0
    property var displayRead: null
    property bool displaySettling: false
    readonly property bool displayBusy: displayAct.running || displaySettling
    signal displaysApplied()
    onDisplaysOpenChanged: if (displaysOpen) { readDisplays(); readDdc() }
    onDisplaySwitcherOpenChanged: if (displaySwitcherOpen) { readDisplays(); readDdc() }
    function readDisplays() {
        if (displayAct.running || displayRead) return
        displayRead = displayReader.createObject(root, {revision: displayRevision})
        displayRead.running = true
    }
    function readDdc() { if (!ddcRead.running) ddcRead.running = true }
    function setDdcBrightness(bus, value) {
        const next = Object.assign({}, ddcPending)
        next[String(bus)] = Math.max(0, Math.min(100, Math.round(value)))
        ddcPending = next
        ddcDelay.restart()
    }
    function flushDdc() {
        if (ddcWrite.running) return
        const keys = Object.keys(ddcPending)
        if (!keys.length) return
        const bus = keys[0], level = ddcPending[bus]
        const next = Object.assign({}, ddcPending)
        delete next[bus]
        ddcPending = next
        ddcWrite.command = [displayHelper, "ddc-set", String(bus), String(level)]
        ddcWrite.running = true
    }
    function displayCommand(args, input) {
        if (displayBusy) { displayError = "Display change in progress. Try again when it finishes."; return }
        displayError = ""
        displayRevision++
        displayAct.input = input || ""
        displayAct.stdinEnabled = displayAct.input !== ""
        displayAct.command = [displayHelper].concat(args)
        displayAct.running = true
    }
    Timer { interval: 3000; running: (Shared.PowerState.screenOn && (root.displaysOpen || root.displaySwitcherOpen)) || root.displayPending; repeat: true; onTriggered: root.readDisplays() }
    Timer { id: ddcDelay; interval: 180; onTriggered: root.flushDdc() }
    Timer {
        interval: 1500
        running: !!root.displayRead && !root.displayRead.running
        onTriggered: if (root.displayRead) root.displayRead.finish(true)
    }
    Component {
        id: displayReader
        Process {
            id: job
            required property int revision
            property bool finished: false
            property int result: -1
            property var data: null
            command: [root.displayHelper, "data"]
            function finish(timeout) {
                if (root.displayRead !== job || (!timeout && (!finished || data === null))) return
                if (revision !== root.displayRevision) Qt.callLater(root.readDisplays)
                else {
                    if (result !== 0 || !data || data.error) root.displayError = data?.error || "Could not read displays."
                    else root.displays = data
                    root.displaySettling = false
                }
                root.displayRead = null
                job.destroy()
            }
            stdout: StdioCollector { onStreamFinished: {
                job.data = root.parse(text) || { error: "Could not read displays." }
                job.finish(false)
            } }
            onExited: code => { result = code; finished = true; finish(false) }
        }
    }
    Process {
        id: ddcRead; command: [root.displayHelper, "ddc-list"]
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (!d.error && Array.isArray(d.monitors)) root.ddcMonitors = d.monitors
        } }
    }
    Process {
        id: ddcWrite
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (d.error) root.displayError = d.error
        } }
        onExited: {
            if (Object.keys(root.ddcPending).length) Qt.callLater(root.flushDdc)
            else root.readDdc()
        }
    }
    Process {
        id: displayAct
        property string input: ""
        onStarted: if (input !== "") { write(input); input = ""; stdinEnabled = false }
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (d.error) root.displayError = d.error
            else root.displaysApplied()
        } }
        onExited: {
            root.displaySettling = true
            Qt.callLater(root.readDisplays)
        }
    }

    function refresh() {
        if (networkOpen) readWifi()
        if (settingsOpen) readSettings()
        if (wallpapersOpen || open && page === "appearance") readAppearance()
        controlRead.request()
        if (clipsWanted && !clipRead.running) clipRead.running = true
    }
    function act(name, args) {
        actionQueue = actionQueue.concat([[helper, name].concat(args || [])])
        runNextAction()
    }
    function runNextAction() {
        if (action.running || !actionQueue.length) return
        action.command = actionQueue[0]
        action.name = actionQueue[0][1]
        error = ""
        action.running = true
        actionQueue = actionQueue.slice(1)
    }
    function parse(text) {
        try { return JSON.parse(text) } catch (e) { return { error: "Service unavailable" } }
    }
    Component.onCompleted: refresh()
    readonly property int pollInterval: open || notificationsOpen ? 5000 : Shared.PowerState.onBattery ? 60000 : 15000
    Timer { interval: root.pollInterval; running: Shared.PowerState.screenOn; repeat: true; triggeredOnStart: true; onTriggered: {
        controlRead.request()
    } }
    Process {
        id: appearanceRead; command: [root.helper, "data", "appearance"]
        property bool again: false
        onExited: if (again) { again = false; Qt.callLater(root.readAppearance) }
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (d.error) root.error = d.error
            else root.appearance = d
        } }
    }
    Process {
        id: controlRead; command: [root.helper, "data", "controls"]
        property bool obsolete: false
        property double requestedAt: 0
        property bool collecting: false
        property bool processDone: true
        function request() {
            if (!running && !collecting && processDone) running = true
        }
        function retryAfterWake() {
            if (obsolete && Shared.PowerState.screenOn) Qt.callLater(controlRead.request)
        }
        onExited: {
            processDone = true
            retryAfterWake()
        }
        property int brightnessAtStart: -1
        property int kbdBrightnessAtStart: -1
        onStarted: {
            collecting = true
            processDone = false
            obsolete = !Shared.PowerState.screenOn
            requestedAt = Date.now() / 1000
            brightnessAtStart = !brightnessWrite.running && root.brightnessQueued < 0 && !brightnessDelay.running ? root.brightnessTarget : -1
            kbdBrightnessAtStart = !kbdBrightnessWrite.running && root.kbdBrightnessQueued < 0 && !kbdBrightnessDelay.running ? root.kbdBrightnessTarget : -1
        }
        stdout: StdioCollector { onStreamFinished: {
            controlRead.collecting = false
            if (controlRead.obsolete) { controlRead.retryAfterWake(); return }
            const d = root.parse(text); root.controls = d.error ? ({}) : d
            if (root.controls.laptop?.battery) root.batteryTime = controlRead.requestedAt
            if (controlRead.brightnessAtStart >= 0 && controlRead.brightnessAtStart === root.brightnessTarget && !brightnessWrite.running && root.brightnessQueued < 0 && !brightnessDelay.running) root.brightnessTarget = -1
            if (controlRead.kbdBrightnessAtStart >= 0 && controlRead.kbdBrightnessAtStart === root.kbdBrightnessTarget && !kbdBrightnessWrite.running && root.kbdBrightnessQueued < 0 && !kbdBrightnessDelay.running) root.kbdBrightnessTarget = -1
        } }
    }
    Connections {
        target: Shared.PowerState
        function onScreenOnChanged() { if (!Shared.PowerState.screenOn) controlRead.obsolete = true }
    }
    Process {
        id: clipRead; command: [root.helper, "data", "clipboard"]
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text); root.clips = root.clipsWanted && Array.isArray(d) ? d : []
            if (d.error) root.error = d.error
        } }
    }
    Timer {
        id: cleanupDelay; interval: 1000
        onTriggered: {
            if (root.open) return
            if (clipRead.running) restart()
            else cleanup.running = true
        }
    }
    Process { id: cleanup; command: [root.helper, "clear-previews"] }
    Process {
        id: action
        property string name: ""
        stdout: StdioCollector { onStreamFinished: {
            const d = root.parse(text)
            if (d.error) root.error = d.error
            else root.actionDone(action.name)
        } }
        onExited: root.refresh()
        onRunningChanged: if (!running) Qt.callLater(root.runNextAction)
    }
}
