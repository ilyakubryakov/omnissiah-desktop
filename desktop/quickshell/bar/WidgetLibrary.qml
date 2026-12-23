pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

// A library entry describes a widget across styles. Placement, grouping and
// overflow preferences live separately in Panels & windows > Panel widgets.
ColumnLayout {
    id: root
    signal panelLayoutRequested()
    signal scrollToTop()
    spacing: Shared.DesktopStyle.space3
    property string deferredEdit: ""
    property string editingId: ""
    property var draft: null
    Binding {
        target: WidgetData
        property: "preview"
        value: root.draft
        when: !!root.draft
    }
    readonly property bool builtIn: editingId !== "" && !editingId.startsWith("w_")
    readonly property var library: ShellPrefs.widgetLibrary
    readonly property var sourceNames: ({
        temperature: "CPU temperature", gpuTemp: "GPU temperature", cpu: "CPU usage",
        memory: "Memory usage", disk: "Disk usage", gpu: "GPU usage", battery: "Battery",
        draw: "Power draw", health: "System health", updates: "System updates"
    })
    readonly property var destinations: ({panel: "Panel", desktop: "Desktop", both: "Panel and desktop"})
    readonly property var icons: ["auto", "layers", "devices", "sound", "system", "tools",
        "cloud", "star", "heart", "thermometer", "battery", "cpu", "memory", "disk", "network", "shield", "power",
        "gear-heart", "gear-bolt", "gear-shield", "skull"]
    function title(key) { return key.charAt(0).toUpperCase() + key.slice(1).replace(/-/g, " ") }
    readonly property var builtIns: Widgets.defaults("omarchy").concat(["notebook"])
    readonly property var custom: Object.keys(library).filter(id => id.startsWith("w_"))
    readonly property string query: search.text.trim().toLowerCase()
    readonly property int control: Math.max(Shared.DesktopStyle.controlHeight, Shared.DesktopStyle.touchTarget)
    property string feedback: ""

    // Global search targets the stable ID even after the user renames a widget.
    function reveal(label) {
        const id = ({"System updates": "updates", "Machine Spirit": "care"})[label]
        if (!id || draft) return false
        WidgetData.editId = id
        return true
    }

    function openRequested() {
        const id = WidgetData.editId
        if (!id || !ShellPrefs.loaded) return
        // Preserve the draft during external edit requests and in-flight saves.
        if (draft) {
            deferredEdit = editingId === id ? "" : id
            WidgetData.editId = ""
            return
        }
        WidgetData.editId = ""
        if (builtIns.includes(id) || custom.includes(id)) {
            edit(id)
        }
    }
    Component.onCompleted: openRequested()
    Connections {
        target: WidgetData
        function onEditIdChanged() { root.openRequested() }
    }
    Connections {
        target: ShellPrefs
        function onReady() { root.openRequested() }
    }

    function filter(ids) {
        if (!query) return ids
        return ids.filter(id => {
            const spec = WidgetData.spec(id)
            return [spec.name, Widgets.meta(id).title, Widgets.aliases(id), sourceNames[spec.source], destinations[spec.target]]
                .join(" ").toLowerCase().includes(query)
        })
    }
    function edit(id) {
        if (Widgets.protectedItem(id)) return
        feedback = ""
        editingId = id
        draft = Object.assign({}, id ? WidgetData.spec(id) : WidgetData.defaultSpec("temperature"))
        scrollToTop()
    }
    function finish(message) {
        feedback = message
        draft = null
        scrollToTop()
        if (deferredEdit) {
            const requested = deferredEdit
            deferredEdit = ""
            Qt.callLater(() => { WidgetData.editId = requested })
        }
    }

    RowLayout {
        visible: !root.draft
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space2
        CalendarField {
            id: search
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredHeight: root.control
            placeholderText: "Find a widget"
            Accessible.name: placeholderText
            Keys.onEscapePressed: event => {
                event.accepted = !!text
                clear()
            }
        }
        UiButton {
            text: "Panel layout"
            Layout.preferredHeight: root.control
            onClicked: root.panelLayoutRequested()
        }
        UiButton {
            text: "New widget"
            primary: true
            glyph: "\u{F0415}"
            Layout.preferredHeight: root.control
            onClicked: root.edit("")
        }
    }
    UiLabel {
        visible: !!root.feedback
        Layout.fillWidth: true
        text: root.feedback
        color: Colors.statusAvailable
    }

    component Collection: GridLayout {
        id: collection
        required property var entries
        readonly property var matches: root.filter(entries)
        Layout.fillWidth: true
        columns: width < Shared.DesktopStyle.cardWide ? 1 : 2
        columnSpacing: Shared.DesktopStyle.space2
        rowSpacing: Shared.DesktopStyle.space2
        Repeater {
            model: collection.matches
            Rectangle {
                id: tile
                required property string modelData
                readonly property var spec: WidgetData.spec(modelData)
                readonly property bool custom: modelData.startsWith("w_")
                readonly property bool locked: Widgets.protectedItem(modelData)
                readonly property bool critical: !!WidgetData.alerts[modelData]
                readonly property string rule: spec.threshold === null ? "" : spec.source === "updates" ? "When due" : Widgets.sources[spec.source]?.[3] === 1
                    ? "On failure" : (spec.source === "battery" ? "≤ " : "≥ ") + spec.threshold + (Widgets.sources[spec.source]?.[2] ?? "")
                readonly property string note: locked ? "Protected" : custom
                    ? root.destinations[spec.target] + " · " + root.sourceNames[spec.source]
                    : root.library[modelData] ? "Customized · " + Widgets.meta(modelData).title
                    : root.sourceNames[spec.source] || "Panel"
                Layout.fillWidth: true
                Layout.preferredWidth: Shared.DesktopStyle.cardNarrow
                Layout.minimumWidth: 0
                implicitHeight: Math.max(Shared.DesktopStyle.tileHeight, lines.implicitHeight + 2 * Shared.DesktopStyle.space2)
                color: mouse.containsMouse && !locked ? Colors.controlFill : Colors.surfaceRaised
                border.width: activeFocus ? Shared.DesktopStyle.focusWidth : Shared.DesktopStyle.stroke
                border.color: activeFocus ? Colors.accent : critical ? Colors.statusUrgent : Colors.outline
                radius: Shared.DesktopStyle.radiusControl
                activeFocusOnTab: !locked
                Accessible.role: locked ? Accessible.StaticText : Accessible.Button
                Accessible.name: spec.name + ", " + note
                Accessible.onPressAction: root.edit(modelData)
                Keys.onSpacePressed: root.edit(modelData)
                Keys.onReturnPressed: root.edit(modelData)
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: Shared.DesktopStyle.space3
                    spacing: Shared.DesktopStyle.space3
                    WidgetIcon {
                        size: Shared.DesktopStyle.iconMedium
                        symbol: tile.custom ? WidgetData.glyph(tile.spec) : Widgets.meta(tile.modelData, root.library).glyph
                        color: tile.critical ? Colors.statusUrgent : tile.custom ? Colors.accent : Colors.foreground
                    }
                    ColumnLayout {
                        id: lines
                        Layout.fillWidth: true
                        spacing: Shared.DesktopStyle.gapHair
                        UiLabel {
                            Layout.fillWidth: true
                            text: tile.spec.name
                            font.weight: Font.DemiBold
                            wrapMode: Text.NoWrap
                            elide: Text.ElideRight
                        }
                        SectionLabel {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            wrapMode: Text.NoWrap
                            text: (tile.critical ? "Alert · " : "") + tile.note + (tile.rule ? " · " + tile.rule : "")
                            color: tile.critical ? Colors.statusUrgent : Colors.muted
                            font.weight: Font.Normal
                        }
                    }
                    UiIcon { text: tile.locked ? "\u{F033E}" : "\u{F0142}"; color: Colors.muted }
                }
                MouseArea {
                    id: mouse
                    anchors.fill: parent
                    enabled: !tile.locked
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.edit(tile.modelData)
                }
            }
        }
    }

    ColumnLayout {
        visible: !root.draft
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space2
        SectionLabel { text: "My widgets"; visible: mine.matches.length > 0 }
        UiLabel {
            visible: !root.custom.length && !root.query
            Layout.fillWidth: true
            text: "Create a panel or desktop widget from a description, or choose a metric and customize it yourself."
            color: Colors.muted
        }
        Collection { id: mine; entries: root.custom; visible: matches.length > 0 }
        SectionLabel { text: "Built-in widgets"; visible: stock.matches.length > 0 }
        Collection { id: stock; entries: root.builtIns; visible: matches.length > 0 }
        UiLabel {
            visible: !stock.matches.length && !mine.matches.length
            text: "No matching widgets"
            color: Colors.muted
        }
    }

    // Unloading the editor also clears prompt text and any generator response.
    Loader {
        active: !!root.draft
        visible: active
        Layout.fillWidth: true
        sourceComponent: editor
        onLoaded: item.forceActiveFocus()
    }
    Component {
        id: editor
        ColumnLayout {
            id: form
            spacing: Shared.DesktopStyle.space3
            readonly property var spec: root.draft || ({name: "", source: "native", icon: "auto", threshold: null})
            readonly property bool metric: spec.source !== "native"
            readonly property bool binary: Widgets.sources[spec.source]?.[3] === 1
            readonly property bool low: spec.source === "battery"
            readonly property bool temperature: ["temperature", "gpuTemp"].includes(spec.source)
            readonly property int limit: temperature ? 130 : low ? 99 : spec.source === "draw" ? 300 : 100
            readonly property string unit: temperature ? " °C" : spec.source === "draw" ? " W" : "%"
            readonly property bool alert: spec.threshold !== null
            readonly property bool valid: !!spec.name.trim() && !/[<>\x00-\x1f\x7f-\x9f\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/.test(spec.name)
            readonly property bool locked: ai.busy || saving || confirming
            // An earlier editor can have closed before its asynchronous save finished.
            readonly property bool pendingSave: ShellPrefs.activeTask?.[0] === "widget-save"
                || ShellPrefs.queue.some(task => task[0] === "widget-save")
            property bool saving: false
            property bool confirming: false
            property string error: ""
            property string changes: ""

            function describe(field, entry) {
                const value = entry[field]
                if (field === "name") return value
                if (field === "source") return root.sourceNames[value] || value
                if (field === "target") return root.destinations[value]
                if (field === "threshold") return value === null ? "Off" : Widgets.sources[entry.source]?.[3] === 1
                    ? "On" : String(value) + (Widgets.sources[entry.source]?.[2] ?? "")
                return root.title(value)
            }

            function patch(values) {
                if (locked) return
                changes = ""
                ai.error = ""
                root.draft = Object.assign({}, spec, values)
            }
            function sourceChanged(source) {
                if (source === spec.source || root.builtIn) return
                const next = WidgetData.defaultSpec(source)
                patch({source: source, threshold: next.threshold,
                    name: spec.name === WidgetData.defaultSpec(spec.source).name ? next.name : spec.name})
            }
            function generate() {
                if (locked || !valid || Shared.StationMode.gaming || !prompt.text.trim()) return
                error = ""
                changes = ""
                ai.generate(prompt.text.trim(), root.editingId, Object.assign({}, spec, {name: spec.name.trim()}))
            }
            function save(remove) {
                if (saving || pendingSave || ai.busy || (remove ? !confirming || !root.editingId : confirming || !valid)) return
                error = ""
                saving = true
                ShellPrefs.saveWidget(root.editingId, remove ? null : Object.assign({}, spec, {name: spec.name.trim()}))
            }
            function cancel() {
                if (ai.busy) ai.cancel()
                else if (confirming) confirming = false
                else if (!saving) root.finish("")
            }
            Keys.onEscapePressed: cancel()
            WidgetGenerator {
                id: ai
                provider: providerPicker.currentIndex === 1 ? "claude" : "local"
                Component.onDestruction: if (busy) cancel()
                onDraftReady: proposal => {
                    const before = Object.assign({}, form.spec, {name: form.spec.name.trim()})
                    const changed = Object.keys(before).filter(key => before[key] !== proposal[key])
                    if (!changed.length) {
                        ai.error = "No changes. Try a different icon or a more specific request."
                        return
                    }
                    form.changes = changed.map(key => root.title(key) + "  " + form.describe(key, before)
                        + " → " + form.describe(key, proposal)).join("   ·   ")
                    root.draft = Object.assign({}, proposal)
                }
            }
            Connections {
                target: ShellPrefs
                function onWidgetSaved(id, error) {
                    if (!form.saving || (root.editingId && id && id !== root.editingId)) return
                    form.saving = false
                    if (error) {
                        form.error = error
                        form.confirming = false
                        return
                    }
                    search.clear()
                    root.finish(form.confirming ? (root.builtIn ? "Defaults restored" : "Widget deleted") : "Widget saved")
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space2
                UiLabel {
                    Layout.fillWidth: true
                    text: form.confirming ? (root.builtIn ? "Restore defaults?" : "Delete this widget?")
                        : !root.editingId ? "New widget" : root.builtIn ? "Built-in widget" : "Edit widget"
                    font.pixelSize: Shared.DesktopStyle.textTitle
                    font.weight: Font.DemiBold
                }
                UiButton {
                    visible: !!root.library[root.editingId] && !form.confirming
                    enabled: !form.locked
                    text: root.builtIn ? "Reset" : "Delete"
                    danger: true
                    onClicked: form.confirming = true
                }
                UiButton {
                    text: "Cancel"
                    enabled: !form.saving && !ai.busy
                    onClicked: form.cancel()
                }
                UiButton {
                    text: form.saving ? "Saving…" : form.confirming ? (root.builtIn ? "Restore" : "Delete widget") : "Save"
                    enabled: !form.saving && !form.pendingSave && !ai.busy && (form.confirming || form.valid)
                    primary: !form.confirming
                    danger: form.confirming
                    onClicked: form.save(form.confirming)
                }
            }
            UiLabel {
                Layout.fillWidth: true
                visible: !!text
                text: form.error || ai.error || (root.deferredEdit ? "Save or cancel this draft to open the next widget." : "") || (!form.valid ? "Enter a plain text name without angle brackets."
                    : form.changes)
                color: form.error || ai.error || !form.valid ? Colors.statusUrgent : Colors.statusAvailable
            }
            SettingsGroup {
                SettingsRow {
                    title: "Live preview"
                    stacked: width < Shared.DesktopStyle.cardWide
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredWidth: Shared.DesktopStyle.cardNarrow
                        Layout.preferredHeight: Shared.DesktopStyle.px(72)
                        color: Colors.background
                        radius: Shared.DesktopStyle.radiusControl
                        Loader {
                            active: form.metric
                            anchors.fill: parent
                            anchors.margins: Shared.DesktopStyle.space3
                            sourceComponent: WidgetMetric {
                                spec: form.spec
                                nativeGlyph: root.builtIn ? Widgets.meta(root.editingId).glyph : ""
                                critical: WidgetData.critical(root.editingId, form.spec)
                            }
                        }
                        RowLayout {
                            visible: !form.metric
                            anchors.fill: parent
                            anchors.margins: Shared.DesktopStyle.space3
                            WidgetIcon {
                                symbol: form.spec.icon === "auto" ? Widgets.meta(root.editingId).glyph : WidgetData.glyph(form.spec)
                                size: Shared.DesktopStyle.iconMedium
                            }
                            UiLabel {
                                Layout.fillWidth: true
                                text: form.spec.name
                                wrapMode: Text.NoWrap
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
                SettingsRow {
                    visible: !Shared.StationMode.gaming
                    title: "Describe your widget"
                    subtitle: ai.provider === "claude" ? "Generate draft sends your description and widget settings to Claude."
                        : "Runs locally via Ollama. Choose from the available icons and settings."
                    UiComboBox {
                        id: providerPicker
                        Layout.preferredWidth: Shared.DesktopStyle.px(132)
                        Accessible.name: "AI provider"
                        model: ["Local", "Claude"]
                        enabled: !form.locked
                    }
                }
                SettingsRow {
                    visible: !Shared.StationMode.gaming
                    stacked: true
                    CalendarField {
                        id: prompt
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.preferredHeight: root.control
                        enabled: !form.locked
                        maximumLength: 1500
                        placeholderText: root.builtIn ? "Rename it and change the icon" : "Show CPU temperature as a trend. Alert at 90 °C."
                        Accessible.name: "Widget description"
                    }
                    UiButton {
                        Layout.preferredHeight: root.control
                        text: ai.busy ? "Stop" : "Generate draft"
                        enabled: ai.busy || (!form.locked && form.valid && !!prompt.text.trim())
                        onClicked: ai.busy ? ai.cancel() : form.generate()
                    }
                }
            }
            SettingsGroup {
                enabled: !form.locked
                SettingsRow {
                    title: "Name"
                    CalendarField {
                        Layout.fillWidth: true
                        Layout.preferredWidth: Shared.DesktopStyle.px(250)
                        Layout.minimumWidth: 0
                        Layout.preferredHeight: root.control
                        maximumLength: 40
                        text: form.spec.name
                        Accessible.name: "Widget name"
                        onTextEdited: form.patch({name: text})
                    }
                }
                SettingsRow {
                    title: "Icon"
                    UiComboBox {
                        Accessible.name: "Widget icon"
                        Layout.preferredWidth: Shared.DesktopStyle.px(174)
                        model: root.icons.map(key => root.title(key))
                        currentIndex: root.icons.indexOf(form.spec.icon)
                        onActivated: index => form.patch({icon: root.icons[index]})
                    }
                }
                SettingsRow {
                    visible: !root.builtIn
                    title: "Source"
                    UiComboBox {
                        Accessible.name: "Widget source"
                        model: Object.values(root.sourceNames)
                        currentIndex: Object.keys(root.sourceNames).indexOf(form.spec.source)
                        onActivated: index => form.sourceChanged(Object.keys(root.sourceNames)[index])
                    }
                }
                SettingsRow {
                    visible: !root.builtIn
                    title: "View"
                    stacked: width < Shared.DesktopStyle.cardWide
                    Segmented {
                        Layout.fillWidth: true
                        model: [{id: "value", title: "Value"}, {id: "meter", title: "Meter"}, {id: "trend", title: "Trend"}]
                        current: form.spec.view
                        onChosen: id => form.patch({view: id})
                    }
                }
                SettingsRow {
                    visible: !root.builtIn
                    title: "Show on"
                    stacked: width < Shared.DesktopStyle.cardWide
                    Segmented {
                        Layout.fillWidth: true
                        model: [{id: "panel", title: "Panel"}, {id: "desktop", title: "Desktop"}, {id: "both", title: "Both"}]
                        current: form.spec.target
                        onChosen: id => form.patch({target: id})
                    }
                }
                SettingsRow {
                    visible: form.metric
                    title: form.spec.source === "updates" ? "Alert when due" : form.binary ? "Alert on failure" : form.low ? "Alert at or below" : "Alert at or above"
                    subtitle: form.low ? "Only while discharging" : form.alert
                        ? "Alerts temporarily show hidden and grouped widgets." : ""
                    stacked: width < Shared.DesktopStyle.cardWide && !form.binary && form.alert
                    SettingSlider {
                        visible: form.alert && !form.binary
                        Layout.preferredWidth: Shared.DesktopStyle.px(250)
                        from: 1
                        to: form.limit
                        stepSize: 1
                        value: form.spec.threshold ?? 1
                        format: value => Math.round(value) + form.unit
                        onCommitted: value => form.patch({threshold: Math.round(value)})
                    }
                    UiSwitch {
                        name: "Critical alert"
                        checked: form.alert
                        onToggled: on => form.patch({threshold: on ? form.binary ? 1 :
                            form.low ? 8 : form.temperature ? 90 : Math.round(0.9 * form.limit) : null})
                    }
                }
            }
        }
    }
}
