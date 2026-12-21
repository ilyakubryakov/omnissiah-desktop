pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared
import "DeviceLogic.js" as Devices

ColumnLayout {
    id: page
    spacing: Shared.DesktopStyle.space6
    property var draft: []
    property string primary: ""
    property string selectedKey: ""
    property bool dirty: false
    property int revertLeft: 0
    readonly property var server: DesktopData.displays
    readonly property var prefs: server.prefs || ({ clamshell: true, workspaces: "main" })
    readonly property var profiles: server.profiles || []
    readonly property var activeProfile: profiles.find(p => p.active) || null
    readonly property var desktops: draft.filter(d => !appliance(d))
    readonly property var selected: draft.find(d => d.key === selectedKey) || null
    readonly property var placed: draft.filter(d => d.enabled && !d.mirror)
    readonly property var scaleChoices: [1, 1.25, 4 / 3, 1.5, 1.6, 5 / 3, 1.75, 2, 2.25, 2.5, 3]
    readonly property var rotations: ["Normal", "90°", "180°", "270°"]

    onServerChanged: {
        if (!dirty) load()
        revertLeft = server.pending === null || server.pending === undefined ? 0 : server.pending
    }
    Component.onCompleted: { load(); DesktopData.readDisplays(); DesktopData.readDdc() }
    Connections {
        target: DesktopData
        function onDisplaysApplied() { page.dirty = false }
    }
    Timer { interval: 1000; repeat: true; running: page.revertLeft > 0; onTriggered: page.revertLeft = Math.max(0, page.revertLeft - 1) }

    function load() {
        draft = (server.displays || []).map(d => Object.assign({}, d, {
            cm: d.cm || "srgb",
            sdrbrightness: d.sdrBrightness ?? 1,
            sdrsaturation: d.sdrSaturation ?? 1
        }))
        primary = (draft.find(d => d.primary) || {}).key || ""
        if (!draft.some(d => d.key === selectedKey))
            selectedKey = draft.length ? (draft.find(d => d.primary) || draft[0]).key : ""
    }
    function update(key, changes) {
        draft = draft.map(d => d.key === key ? Object.assign({}, d, changes) : d)
        dirty = true
    }
    function title(d) { return Devices.displayName(d) }
    function placeSelected(direction) {
        const d = selected
        if (!d || d.mirror || !d.enabled || placed.length < 2 || appliance(d)) return
        const others = placed.filter(o => o.key !== d.key && !appliance(o))
        if (!others.length) return
        const [w, h] = logical(d)
        let x = d.x, y = d.y
        if (direction === "left") x = Math.min(...others.map(o => o.x)) - w
        if (direction === "right") x = Math.max(...others.map(o => o.x + logical(o)[0]))
        if (direction === "up") y = Math.min(...others.map(o => o.y)) - h
        if (direction === "down") y = Math.max(...others.map(o => o.y + logical(o)[1]))
        const [sx, sy] = snap(d.key, x, y)
        update(d.key, {x: sx, y: sy})
        normalize()
    }
    function appliance(d) { return d.role === "edge" || d.role === "tv" }
    function logical(d) {
        const w = d.transform % 2 ? d.height : d.width
        const h = d.transform % 2 ? d.width : d.height
        return [Math.round(w / d.scale), Math.round(h / d.scale)]
    }
    function validScale(w, h, s) {
        return Math.abs(s * 120 - Math.round(s * 120)) < 0.01 && [w, h].every(n => Math.abs(n / s - Math.round(n / s)) < 0.01)
    }
    function scalesFor(d) { return scaleChoices.filter(s => validScale(d.width, d.height, s)) }
    function scaleLabel(s) { return (Math.round(s * 100) / 100).toString() + "×" }
    function overlaps(x, y, w, h, others) {
        return others.some(o => {
            const [ow, oh] = logical(o)
            return x < o.x + ow && o.x < x + w && y < o.y + oh && o.y < y + h
        })
    }
    function align(p, size, o, osize) {
        const v = Math.max(o - size + 1, Math.min(o + osize - 1, p))
        for (const t of [o, o + osize - size, o + Math.round((osize - size) / 2)])
            if (Math.abs(v - t) < Math.max(size, osize) * 0.08) return t
        return v
    }
    function snap(key, px, py) {
        const me = draft.find(d => d.key === key)
        const [w, h] = logical(me)
        const others = placed.filter(d => d.key !== key)
        if (!others.length) return [0, 0]
        let best = null
        for (const o of others) {
            const [ow, oh] = logical(o)
            const ay = align(py, h, o.y, oh), ax = align(px, w, o.x, ow)
            for (const c of [[o.x - w, ay], [o.x + ow, ay], [ax, o.y - h], [ax, o.y + oh]]) {
                if (overlaps(c[0], c[1], w, h, others)) continue
                const dist = Math.hypot(c[0] - px, c[1] - py)
                if (!best || dist < best.dist) best = { x: c[0], y: c[1], dist: dist }
            }
        }
        return best ? [best.x, best.y] : [me.x, me.y]
    }
    function normalize() {
        if (!placed.length) return
        const mx = Math.min(...placed.map(d => d.x)), my = Math.min(...placed.map(d => d.y))
        if (mx !== 0 || my !== 0)
            draft = draft.map(d => d.enabled && !d.mirror ? Object.assign({}, d, { x: d.x - mx, y: d.y - my }) : d)
    }
    function placeRight(key) {
        const others = placed.filter(d => d.key !== key)
        const right = others.length ? Math.max(...others.map(o => o.x + logical(o)[0])) : 0
        update(key, { x: right, y: 0 })
    }
    function setMode(d, width, height, refresh) {
        const scale = validScale(width, height, d.scale) ? d.scale
            : scalesFor({ width: width, height: height }).reduce((a, b) => Math.abs(b - d.scale) < Math.abs(a - d.scale) ? b : a, 1)
        update(d.key, { width: width, height: height, refresh: refresh, scale: scale })
        relayout()
    }
    function relayout() {
        const d = selected
        if (d && d.enabled && !d.mirror) {
            const [x, y] = snap(d.key, d.x, d.y)
            update(d.key, { x: x, y: y })
        }
        normalize()
    }
    function otherDesktop(excludeKey) {
        return draft.find(o => o.key !== excludeKey && o.enabled && !o.mirror && !appliance(o)) || null
    }
    function apply() {
        const request = {
            primary: primary,
            displays: draft.map(d => ({
                key: d.key, enabled: d.enabled, mode: d.width + "x" + d.height + "@" + d.refresh,
                position: d.x + "x" + d.y, scale: d.scale, transform: d.transform, vrr: d.vrr,
                cm: d.cm || "srgb", hdr: d.hdr, sdrbrightness: d.sdrbrightness, sdrsaturation: d.sdrsaturation,
                mirror: d.mirror || ""
            }))
        }
        DesktopData.displayCommand(["apply"], JSON.stringify(request))
    }

    readonly property int controlWidth: Shared.DesktopStyle.px(220)

    SettingsGroup {
        visible: page.revertLeft > 0
        SettingsRow {
            title: "Keep these display settings?"
            subtitle: "Reverting in " + page.revertLeft + " s."
            UiButton { text: "Keep"; selected: true; enabled: !DesktopData.displayBusy; onClicked: DesktopData.displayCommand(["confirm"]) }
            UiButton { text: "Revert"; enabled: !DesktopData.displayBusy; onClicked: { page.dirty = false; DesktopData.displayCommand(["revert"]) } }
        }
    }

    UiLabel {
        visible: DesktopData.displayError !== ""
        Layout.fillWidth: true
        color: Colors.red
        text: DesktopData.displayError
    }

    SettingsGroup {
        visible: page.desktops.length > 1
        title: "Quick layouts"
        footer: "Presets apply immediately with a 20 s Keep/Revert check. Open anytime with Super+Shift+D."
        SettingsRow {
            stacked: true
            GridLayout {
                Layout.fillWidth: true
                columns: 3
                columnSpacing: Shared.DesktopStyle.space2
                rowSpacing: Shared.DesktopStyle.space2
                Repeater {
                    model: Quickshell.env("ONINIX_LAPTOP") === "1" ? [
                        { id: "extend-right", label: "Extend Right" },
                        { id: "extend-left", label: "Extend Left" },
                        { id: "extend-above", label: "Extend Above" },
                        { id: "mirror", label: "Mirror" },
                        { id: "external-only", label: "External Only" },
                        { id: "laptop-only", label: "Built-in Only" }
                    ] : [
                        { id: "extend-right", label: "Extend Right" },
                        { id: "extend-left", label: "Extend Left" },
                        { id: "extend-above", label: "Extend Above" },
                        { id: "mirror", label: "Mirror" }
                    ]
                    UiButton {
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData.label
                        enabled: !DesktopData.displayBusy
                        onClicked: { page.dirty = false; DesktopData.displayCommand(["preset", modelData.id]) }
                    }
                }
            }
        }
    }

    SettingsGroup {
        title: "Multi-monitor behavior"
        SettingsRow {
            title: "Workspaces on multiple displays"
            subtitle: "Split puts workspaces 1-5 on primary and 6-10 on the second display."
            Segmented {
                model: [{ id: "main", title: "All on primary" }, { id: "split", title: "Split (1-5 / 6-10)" }]
                current: page.prefs.workspaces || "main"
                enabled: !DesktopData.displayBusy
                onChosen: id => DesktopData.displayCommand(["set-pref", "workspaces", id])
            }
        }
        SettingsRow {
            visible: Quickshell.env("ONINIX_LAPTOP") === "1"
            title: "Clamshell mode"
            subtitle: "Turn off the built-in screen when closing the lid with an external display attached."
            UiSwitch {
                name: "Clamshell mode"
                checked: page.prefs.clamshell !== false
                enabled: !DesktopData.displayBusy
                onToggled: on => DesktopData.displayCommand(["set-pref", "clamshell", on ? "true" : "false"])
            }
        }
    }

    SettingsGroup {
        visible: Quickshell.env("ONINIX_LAPTOP") === "1"
        title: "Saved display profiles"
        footer: "On laptops, saved profiles are matched automatically by connected monitors (EDID)."
        SettingsRow {
            title: page.activeProfile ? "Current setup: " + page.activeProfile.name : "Current setup not saved yet"
            subtitle: page.desktops.map(d => d.model || d.name).join(" + ")
            RowLayout {
                spacing: Shared.DesktopStyle.space2
                TextField {
                    id: profileNameField
                    Layout.preferredWidth: Shared.DesktopStyle.px(160)
                    placeholderText: "Office / Home / TV…"
                    color: Colors.foreground
                    placeholderTextColor: Colors.muted
                    font.family: Colors.textFont
                    font.pixelSize: Shared.DesktopStyle.textSmall
                    background: Rectangle {
                        radius: Shared.DesktopStyle.radiusSmall
                        color: Colors.darkBackground
                        border.width: 1
                        border.color: profileNameField.activeFocus ? Colors.accent : Colors.outline
                    }
                }
                UiButton {
                    text: page.activeProfile ? "Update" : "Save"
                    enabled: !DesktopData.displayBusy && page.desktops.length > 0 && page.revertLeft === 0
                    onClicked: {
                        const label = profileNameField.text.trim()
                        DesktopData.displayCommand(label ? ["save-profile", label] : ["save-profile"])
                        profileNameField.text = ""
                    }
                }
            }
        }
        Repeater {
            model: page.profiles
            SettingsRow {
                id: profRow
                required property var modelData
                title: modelData.name + (modelData.active ? " · active" : "")
                subtitle: modelData.displays + (modelData.displays === 1 ? " display" : " displays")
                UiButton {
                    text: "Remove"
                    size: "small"
                    danger: true
                    enabled: !DesktopData.displayBusy
                    onClicked: DesktopData.displayCommand(["delete-profile", profRow.modelData.combo])
                }
            }
        }
    }

    SettingsGroup {
        title: "Arrangement"
        footer: "Drag to snap · Right-click or R to rotate · Ctrl + arrows or H/J/K/L to place · ★ primary display"
        enabled: !DesktopData.displayBusy && !DesktopData.displayPending
        SettingsRow {
        stacked: true
        Item {
            id: canvas
            activeFocusOnTab: true
            Keys.onPressed: event => {
                if (!page.selected?.enabled || page.selected.mirror || dragging || rotationMenu.opened) return
                if (event.key === Qt.Key_R && event.modifiers === Qt.NoModifier) {
                    showRotations(width / 2, height / 2)
                    event.accepted = true
                } else if (event.modifiers === Qt.ControlModifier) {
                    const keys = [Qt.Key_Left, Qt.Key_Down, Qt.Key_Up, Qt.Key_Right, Qt.Key_H, Qt.Key_J, Qt.Key_K, Qt.Key_L]
                    const index = keys.indexOf(event.key)
                    if (index < 0) return
                    page.placeSelected(["left", "down", "up", "right"][index % 4])
                    event.accepted = true
                }
            }
            function showRotations(px, py) {
                rotationMenu.key = page.selectedKey
                rotationMenu.choice = page.selected.transform
                rotationMenu.x = Math.max(0, Math.min(px, width - rotationMenu.width))
                rotationMenu.y = Math.max(0, Math.min(py, height - rotationMenu.height))
                rotationMenu.open()
            }
            Popup {
                id: rotationMenu
                property int choice: 0
                property string key: ""
                focus: true
                padding: Shared.DesktopStyle.space2
                background: Rectangle { color: Colors.background; radius: Shared.DesktopStyle.radiusSmall; border.color: Colors.selection }
                function choose(index) {
                    close()
                    if (page.selectedKey !== key || DesktopData.displayBusy || DesktopData.displayPending) return
                    page.update(key, {transform: index})
                    page.relayout()
                }
                contentItem: ColumnLayout {
                    focus: true
                    Keys.onPressed: event => {
                        if ([Qt.Key_Down, Qt.Key_J].includes(event.key)) rotationMenu.choice = (rotationMenu.choice + 1) % 4
                        else if ([Qt.Key_Up, Qt.Key_K].includes(event.key)) rotationMenu.choice = (rotationMenu.choice + 3) % 4
                        else if ([Qt.Key_Enter, Qt.Key_Return].includes(event.key)) rotationMenu.choose(rotationMenu.choice)
                        else if (event.key === Qt.Key_Escape) rotationMenu.close()
                        else return
                        event.accepted = true
                    }
                    Repeater {
                        model: page.rotations
                        UiButton {
                            required property int index
                            required property string modelData
                            Layout.fillWidth: true
                            selected: rotationMenu.choice === index
                            text: modelData
                            onClicked: rotationMenu.choose(index)
                        }
                    }
                }
            }
            Layout.fillWidth: true
            implicitHeight: Shared.DesktopStyle.px(230)
            clip: true
            property bool dragging: false
            property real frozenK: 1
            readonly property var bounds: {
                const list = page.placed
                if (!list.length) return { x: 0, y: 0, w: 1, h: 1 }
                const xs = list.map(d => d.x), ys = list.map(d => d.y)
                const x2 = list.map(d => d.x + page.logical(d)[0]), y2 = list.map(d => d.y + page.logical(d)[1])
                const x = Math.min(...xs), y = Math.min(...ys)
                return { x: x, y: y, w: Math.max(...x2) - x, h: Math.max(...y2) - y }
            }
            readonly property real fitK: Math.min((width - Shared.DesktopStyle.px(40)) / bounds.w, (height - Shared.DesktopStyle.px(40)) / bounds.h)
            readonly property real k: dragging ? frozenK : fitK
            readonly property real ox: (width - bounds.w * k) / 2 - bounds.x * k
            readonly property real oy: (height - bounds.h * k) / 2 - bounds.y * k
            Rectangle { anchors.fill: parent; radius: Shared.DesktopStyle.radiusSmall; color: Colors.darkBackground }
            Repeater {
                model: page.placed
                Rectangle {
                    id: box
                    required property var modelData
                    readonly property var size: page.logical(modelData)
                    readonly property bool current: modelData.key === page.selectedKey
                    x: canvas.ox + modelData.x * canvas.k
                    y: canvas.oy + modelData.y * canvas.k
                    width: Math.max(Shared.DesktopStyle.px(8), size[0] * canvas.k)
                    height: Math.max(Shared.DesktopStyle.px(8), size[1] * canvas.k)
                    radius: Shared.DesktopStyle.radiusBadge
                    color: current ? Colors.selection : Colors.background
                    border.width: current ? Shared.DesktopStyle.px(2) : 1
                    border.color: current ? Colors.accent : Colors.dim
                    Accessible.role: Accessible.Button
                    Accessible.name: page.title(modelData)
                    ColumnLayout {
                        anchors.centerIn: parent
                        width: parent.width - Shared.DesktopStyle.px(8)
                        spacing: 0
                        Text {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            elide: Text.ElideRight
                            text: (box.modelData.key === page.primary ? "★ " : "") + page.title(box.modelData)
                            color: Colors.foreground
                            font.family: Colors.textFont
                            font.pixelSize: Shared.DesktopStyle.px(12)
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: box.height > Shared.DesktopStyle.px(44)
                            horizontalAlignment: Text.AlignHCenter
                            elide: Text.ElideRight
                            text: box.modelData.name + " · " + box.size[0] + "×" + box.size[1]
                            color: Colors.muted
                            font.family: Colors.textFont
                            font.pixelSize: Shared.DesktopStyle.px(11)
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        drag.target: page.placed.length > 1 && !(pressedButtons & Qt.RightButton) ? box : null
                        drag.threshold: Shared.DesktopStyle.px(4)
                        onPressed: { canvas.forceActiveFocus(); page.selectedKey = box.modelData.key; canvas.frozenK = canvas.k }
                        onClicked: mouse => {
                            if (mouse.button !== Qt.RightButton) return
                            const point = mapToItem(canvas, mouse.x, mouse.y)
                            canvas.showRotations(point.x, point.y)
                        }
                        drag.onActiveChanged: {
                            if (drag.active) { canvas.dragging = true; return }
                            const [x, y] = page.snap(box.modelData.key,
                                Math.round((box.x - canvas.ox) / canvas.k), Math.round((box.y - canvas.oy) / canvas.k))
                            canvas.dragging = false
                            page.update(box.modelData.key, { x: x, y: y })
                            page.normalize()
                        }
                    }
                }
            }
        }
        }
        SettingsRow {
            title: "Display"
            Segmented {
                model: page.draft.map(d => ({id: d.key, title: d.name + (d.enabled ? (d.mirror ? " · mirror" : "") : " · off")}))
                current: page.selectedKey
                onChosen: id => page.selectedKey = id
            }
        }
    }

    SettingsGroup {
        id: settings
        enabled: !DesktopData.displayBusy && !DesktopData.displayPending
        visible: page.selected !== null
        readonly property var d: page.selected || ({ key: "", name: "", description: "", make: "", model: "", modes: [], width: 0, height: 0, scale: 1, transform: 0, vrr: 0,
            enabled: false, hdr: false, hdrCapable: false, saved: false, mirror: "", role: "" })
        readonly property var mode: d.modes.find(m => m.width === d.width && m.height === d.height) || ({ rates: [] })
        title: page.title(settings.d)
        SettingsRow {
            title: settings.d.name
            subtitle: [settings.d.ppi ? settings.d.ppi + " ppi" : "", settings.d.saved ? "Saved for this machine" : ""].filter(Boolean).join(" · ")
            UiButton {
                text: settings.d.key === page.primary ? "Primary" : "Make primary"
                glyph: "\u{F04CE}"
                selected: settings.d.key === page.primary
                enabled: settings.d.enabled && !settings.d.mirror && !page.appliance(settings.d) && settings.d.key !== page.primary
                onClicked: { page.primary = settings.d.key; page.dirty = true }
            }
        }
        SettingsRow {
            title: "Display"
            subtitle: settings.d.key === page.primary && !page.otherDesktop(settings.d.key) ? "At least one desktop display must stay on" : ""
            UiSwitch {
                name: "Display " + settings.d.name
                checked: !!settings.d.enabled
                enabled: !(settings.d.enabled && settings.d.key === page.primary && !page.otherDesktop(settings.d.key))
                onToggled: on => {
                    if (settings.d.enabled === on) return
                    if (!on && settings.d.key === page.primary) {
                        const fallback = page.otherDesktop(settings.d.key)
                        if (!fallback) return
                        page.primary = fallback.key
                    }
                    page.update(settings.d.key, { enabled: on })
                    if (on && !settings.d.mirror) page.placeRight(settings.d.key)
                    page.normalize()
                }
            }
        }
        SettingsRow {
            title: "Position (X × Y)"
            subtitle: "Exact logical coordinates; drag above or type values."
            visible: settings.d.enabled && !settings.d.mirror
            RowLayout {
                spacing: Shared.DesktopStyle.space2
                TextField {
                    id: posXField
                    Layout.preferredWidth: Shared.DesktopStyle.px(84)
                    validator: IntValidator { bottom: -16384; top: 16384 }
                    color: Colors.foreground
                    font.family: Colors.textFont
                    font.pixelSize: Shared.DesktopStyle.textSmall
                    Binding {
                        target: posXField; property: "text"
                        value: String(settings.d.x ?? 0)
                        when: !posXField.activeFocus
                        restoreMode: Binding.RestoreNone
                    }
                    background: Rectangle {
                        radius: Shared.DesktopStyle.radiusSmall
                        color: Colors.darkBackground
                        border.width: 1
                        border.color: posXField.activeFocus ? Colors.accent : Colors.outline
                    }
                    onEditingFinished: {
                        const v = parseInt(text, 10)
                        if (!isNaN(v) && v !== settings.d.x) page.update(settings.d.key, { x: v })
                    }
                }
                UiLabel { text: "×"; color: Colors.muted }
                TextField {
                    id: posYField
                    Layout.preferredWidth: Shared.DesktopStyle.px(84)
                    validator: IntValidator { bottom: -16384; top: 16384 }
                    color: Colors.foreground
                    font.family: Colors.textFont
                    font.pixelSize: Shared.DesktopStyle.textSmall
                    Binding {
                        target: posYField; property: "text"
                        value: String(settings.d.y ?? 0)
                        when: !posYField.activeFocus
                        restoreMode: Binding.RestoreNone
                    }
                    background: Rectangle {
                        radius: Shared.DesktopStyle.radiusSmall
                        color: Colors.darkBackground
                        border.width: 1
                        border.color: posYField.activeFocus ? Colors.accent : Colors.outline
                    }
                    onEditingFinished: {
                        const v = parseInt(text, 10)
                        if (!isNaN(v) && v !== settings.d.y) page.update(settings.d.key, { y: v })
                    }
                }
            }
        }
        SettingsRow {
            readonly property var presets: Devices.quickModes(settings.d)
            id: resolutionRow
            title: "Quick resolutions"
            stacked: true
            visible: settings.d.enabled && presets.length > 1
            Flow {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space1
                Repeater {
                    model: resolutionRow.presets
                    UiButton {
                        required property var modelData
                        size: "small"
                        text: modelData.width + " × " + modelData.height
                        selected: modelData.width === settings.d.width && modelData.height === settings.d.height
                        onClicked: if (!selected) page.setMode(settings.d, modelData.width, modelData.height, modelData.rates[0])
                    }
                }
            }
        }
        SettingsRow {
            title: "Resolution"
            visible: settings.d.enabled
            SettingCombo {
                Layout.preferredWidth: page.controlWidth
                model: settings.d.modes.map(m => m.width + " × " + m.height)
                currentIndex: settings.d.modes.findIndex(m => m.width === settings.d.width && m.height === settings.d.height)
                onActivated: i => {
                    const m = settings.d.modes[i]
                    page.setMode(settings.d, m.width, m.height, m.rates[0])
                }
            }
        }
        SettingsRow {
            title: "Refresh rate"
            visible: settings.d.enabled
            SettingCombo {
                Layout.preferredWidth: page.controlWidth
                model: settings.mode.rates.map(r => r.toFixed(2).replace(/\.?0+$/, "") + " Hz")
                currentIndex: settings.mode.rates.findIndex(r => Math.abs(r - settings.d.refresh) < 0.02)
                onActivated: i => page.update(settings.d.key, { refresh: settings.mode.rates[i] })
            }
        }
        SettingsRow {
            title: "Scale"
            visible: settings.d.enabled
            SettingCombo {
                Layout.preferredWidth: page.controlWidth
                readonly property var choices: page.scalesFor(settings.d)
                model: choices.map(s => page.scaleLabel(s))
                currentIndex: choices.findIndex(s => Math.abs(s - settings.d.scale) < 0.001)
                displayText: currentIndex >= 0 ? currentText : page.scaleLabel(settings.d.scale)
                onActivated: i => { page.update(settings.d.key, { scale: choices[i] }); page.relayout() }
            }
        }
        SettingsRow {
            title: "Rotation"
            visible: settings.d.enabled
            SettingCombo {
                Layout.preferredWidth: page.controlWidth
                model: page.rotations
                currentIndex: settings.d.transform
                onActivated: i => { page.update(settings.d.key, { transform: i }); page.relayout() }
            }
        }
        SettingsRow {
            title: "Variable refresh"
            visible: settings.d.enabled
            Segmented {
                model: [{id: "0", title: "Off"}, {id: "1", title: "On"}, {id: "2", title: "Fullscreen"}]
                current: String(settings.d.vrr)
                onChosen: id => page.update(settings.d.key, { vrr: Number(id) })
            }
        }
        SettingsRow {
            title: "Color profile"
            subtitle: settings.d.hdr
                ? "Accurate (EDID) uses the panel's EDID primaries for HDR; others use BT.2020 HDR."
                : "Accurate (EDID) tames oversaturated wide-gamut OLED colors; Wide uses 10-bit BT.2020."
            visible: settings.d.enabled
            Segmented {
                model: (settings.d.wideCapable === false ? [
                    { id: "edid", title: "Accurate (EDID)" },
                    { id: "srgb", title: "Standard" },
                    { id: "auto", title: "Auto" }
                ] : [
                    { id: "edid", title: "Accurate (EDID)" },
                    { id: "srgb", title: "Standard" },
                    { id: "wide", title: "Wide (BT.2020)" },
                    { id: "auto", title: "Auto" }
                ])
                current: settings.d.cm || "srgb"
                onChosen: id => page.update(settings.d.key, { cm: id })
            }
        }
        SettingsRow {
            title: "HDR"
            subtitle: settings.d.hdrBlockReason === "edp"
                ? "Disabled on built-in eDP (breaks backlight and SDR restore in Hyprland 0.57.2)"
                : settings.d.hdrCapable === false ? "Not reported by the display"
                : settings.d.hdrCapable === null ? "Support unknown"
                : "10-bit PQ HDR; unlocks SDR brightness and saturation below."
            visible: settings.d.enabled
            Segmented {
                model: [{id: "off", title: "Off"}, {id: "on", title: "On"}]
                current: settings.d.hdr ? "on" : "off"
                onChosen: id => { if (id === "on" && settings.d.hdrCapable === false) return; page.update(settings.d.key, { hdr: id === "on" }) }
            }
        }
        SettingsRow {
            title: "Color saturation"
            subtitle: "Adjusts SDR color vividness while HDR is active (below 100% softens colors)."
            visible: settings.d.enabled && settings.d.hdr
            SettingSlider {
                Layout.preferredWidth: Shared.DesktopStyle.px(300)
                from: 0.5; to: 1.5; stepSize: 0.05
                value: settings.d.sdrsaturation ?? 1
                format: v => Math.round(v * 100) + "%"
                onCommitted: v => page.update(settings.d.key, { sdrsaturation: Number(v.toFixed(2)) })
            }
        }
        SettingsRow {
            title: "SDR brightness"
            visible: settings.d.enabled && settings.d.hdr
            SettingSlider {
                Layout.preferredWidth: Shared.DesktopStyle.px(300)
                from: 0.5; to: 2; stepSize: 0.05
                value: settings.d.sdrbrightness ?? 1
                format: v => Math.round(v * 100) + "%"
                onCommitted: v => page.update(settings.d.key, { sdrbrightness: Number(v.toFixed(2)) })
            }
        }
        SettingsRow {
            title: "Mirror"
            visible: settings.d.enabled && !page.appliance(settings.d)
            SettingCombo {
                Layout.preferredWidth: page.controlWidth
                readonly property var targets: page.draft.filter(o => o.key !== settings.d.key && o.enabled && !o.mirror && !page.appliance(o))
                model: ["Off (extend)"].concat(targets.map(o => "Mirror " + o.name))
                currentIndex: settings.d.mirror ? targets.findIndex(o => o.key === settings.d.mirror) + 1 : 0
                enabled: targets.length > 0
                onActivated: i => {
                    const targetKey = i === 0 ? "" : targets[i - 1].key
                    if (targetKey && settings.d.key === page.primary)
                        page.primary = targetKey
                    page.update(settings.d.key, { mirror: targetKey })
                    if (i === 0) page.placeRight(settings.d.key)
                    page.normalize()
                }
            }
        }
        SettingsRow {
            visible: settings.d.saved === true
            title: "Saved settings"
            subtitle: "Stored on this machine, over the defaults in monitors.conf."
            UiButton {
                text: "Reset to defaults"
                enabled: !DesktopData.displayBusy && !page.dirty
                onClicked: DesktopData.displayCommand(["forget", settings.d.key])
            }
        }
    }

    SettingsGroup {
        SettingsRow {
            title: page.dirty ? "Unapplied changes" : "Apply"
            subtitle: "Changes apply to all displays at once and revert after 20 s unless kept."
            UiButton { text: "Discard"; enabled: page.dirty; onClicked: { page.dirty = false; page.load() } }
            UiButton {
                text: DesktopData.displayBusy ? "Applying…" : "Apply"
                selected: page.dirty
                enabled: page.dirty && !DesktopData.displayBusy
                onClicked: page.apply()
            }
        }
    }

    SettingsGroup {
        visible: DesktopData.ddcMonitors.length > 0
        title: "External monitor brightness (DDC/CI)"
        footer: "Hardware backlight over I2C/DDC."
        Repeater {
            model: DesktopData.ddcMonitors
            SettingsRow {
                id: ddcRow
                required property var modelData
                title: modelData.model || ("Display " + modelData.bus)
                subtitle: "I2C bus " + modelData.bus
                SettingSlider {
                    Layout.preferredWidth: Shared.DesktopStyle.px(300)
                    from: 0; to: 100; stepSize: 5
                    value: ddcRow.modelData.brightness ?? 50
                    format: v => Math.round(v) + "%"
                    onCommitted: v => DesktopData.setDdcBrightness(ddcRow.modelData.bus, v)
                }
            }
        }
    }

    NightLightSettings {}
}
