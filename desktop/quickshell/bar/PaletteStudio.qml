pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "PaletteStudioLogic.js" as Studio

SettingsGroup {
    id: root
    title: "Palette Studio"
    required property string wallpaperPath
    required property var palettes
    property string preferredMode: "dark"
    property bool actionBusy: false
    signal useNearest(string themeId)
    signal themeSaved(string themeId, bool applyNow)

    property string mode: preferredMode === "light" ? "light" : "dark"
    property string mood: "soft"
    property int blur: 0
    property string role: "accent"
    property var history: []
    property int cursor: -1
    property int generation: 0
    property string error: ""
    property string message: ""
    property bool saveNotice: false
    readonly property var result: history[cursor] || null
    readonly property var colors: result?.colors || ({})
    readonly property bool busy: worker.pending || worker.running
    readonly property bool changed: !!result && (result.mood !== mood || result.mode !== mode || result.blur !== blur)
    readonly property bool ready: !!result && !changed && !busy
    readonly property var lowContrast: !colors.background ? [] : Studio.roles.filter(name => name !== "background"
        && Studio.contrast(colors.background, colors[name]) < 4.5)
    readonly property bool canSave: ready && !lowContrast.length
    readonly property bool hasTheme: !!result && palettes.some(p => p.id === result.nearest && p.mode === result.mode)
    readonly property bool narrow: width < Shared.DesktopStyle.px(560)
    footer: "Preview uses the original wallpaper. Blur only affects the preview image. Local themes stay on this device. Export TOML saves a separate copy in Downloads."

    onWallpaperPathChanged: {
        generation++
        cursor = -1
        history = []
        if (!saveNotice) message = error = ""
    }
    function move(step) {
        const next = history[cursor + step]
        if (busy || !next) return
        cursor += step
        mood = next.mood
        mode = next.mode
        blur = next.blur
        saveNotice = false
        message = error = ""
    }
    function toggleLock(name) {
        if (busy || !result || !Studio.roles.includes(name)) return
        role = name
        if (!saveNotice) error = ""
        history = Studio.toggle(history, cursor, name)
    }
    function activateNearest() {
        if (ready && hasTheme && !actionBusy) useNearest(result.nearest)
    }
    function setTitle(value) {
        if (!result || busy) return
        const updated = history.slice()
        updated[cursor] = Object.assign({}, result, {title: value})
        history = updated
    }
    function send(operation, applyNow) {
        if (operation === "save" && actionBusy) return
        if (busy || (operation !== "preview" && !canSave)) return
        if (operation === "preview" && result?.locked.background && result.mode !== mode) {
            saveNotice = false
            message = ""
            error = "Unlock background to preview the other mode."
            return
        }
        const value = Studio.request(operation, wallpaperPath, mood, mode, blur, result)
        if (!value) return
        saveNotice = operation !== "preview"
        message = error = ""
        worker.applyAfterSave = operation === "save" && applyNow === true
        worker.revision = generation
        worker.request = value
        worker.reply = null
        worker.timedOut = false
        worker.exitCode = null
        worker.received = false
        worker.pending = true
        worker.stdinEnabled = true
        worker.running = true
    }
    function accept(request, reply, applyNow) {
        if (reply?.ok !== true) { error = reply?.error || "Could not read the palette response."; return }
        if (request.op === "save") {
            const id = Studio.savedId(reply, request)
            if (!id) { error = "Could not verify the saved theme."; return }
            message = reply.message || "Theme saved."
            themeSaved(id, applyNow)
            return
        }
        if (request.op !== "preview") { message = reply.message || "Palette saved."; return }
        const entry = Studio.candidate(reply, request)
        if (!entry) { error = "Incomplete palette or a locked color changed."; return }
        if (result?.title) entry.title = result.title
        history = Studio.append(history, cursor, entry)
        cursor = history.length - 1
    }
    Process {
        id: worker
        command: ["oninix-palette"]
        property var request: null
        property int revision: 0
        property bool pending: false
        property bool applyAfterSave: false
        property bool timedOut: false
        property var exitCode: null
        property bool received: false
        property var reply: null

        function finish() {
            if (!pending || exitCode === null || !received) return
            if (request.op !== "preview" || revision === root.generation) {
                if (timedOut) root.error = "Palette preview timed out."
                else if (exitCode !== 0) root.error = reply?.error || "Palette helper failed."
                else root.accept(request, reply, applyAfterSave)
            }
            request = null
            reply = null
            pending = false
        }
        onStarted: { write(JSON.stringify(request) + "\n"); stdinEnabled = false }
        stdout: StdioCollector {
            onStreamFinished: {
                try { worker.reply = JSON.parse(text) } catch (_) { worker.reply = null }
                worker.received = true
                worker.finish()
            }
        }
        onExited: (code, status) => { exitCode = status === 0 ? code : -1; finish() }
    }
    Timer {
        interval: 1500
        running: worker.pending && !worker.running
        onTriggered: {
            if (!worker.pending || worker.running) return
            worker.exitCode = -1
            worker.received = true
            worker.finish()
        }
    }
    Timer {
        interval: 30000
        running: worker.running && worker.request?.op === "preview"
        onTriggered: if (worker.running) { worker.timedOut = true; worker.signal(15) }
    }

    SettingsRow {
        stacked: true
        title: root.wallpaperPath ? "Current wallpaper" : "Choose a wallpaper on the Wallpaper tab first."
        GridLayout {
            Layout.fillWidth: true
            columns: root.narrow ? 1 : 2
            columnSpacing: Shared.DesktopStyle.space3
            rowSpacing: Shared.DesktopStyle.space2
            Segmented {
                Layout.fillWidth: true
                enabled: !root.busy
                model: [{id:"soft",title:"Soft"}, {id:"vivid",title:"Vivid"}, {id:"muted",title:"Muted"}]
                current: root.mood
                onChosen: id => root.mood = id
            }
            Segmented {
                Layout.fillWidth: true
                enabled: !root.busy
                model: [{id:"dark",title:"Dark"}, {id:"light",title:"Light"}]
                current: root.mode
                onChosen: id => root.mode = id
            }
            RowLayout {
                Layout.fillWidth: true
                UiLabel { text: "Blur" }
                UiSlider {
                    id: blurSlider
                    enabled: !root.busy
                    Layout.fillWidth: true
                    Layout.minimumWidth: Shared.DesktopStyle.px(55)
                    from: 0; to: 20; stepSize: 1
                    value: root.blur
                    Accessible.name: "Preview blur"
                    onMoved: root.blur = Math.round(value)
                }
                UiLabel { text: root.blur; font.features: ({ "tnum": 1 }) }
            }
            RowLayout {
                Layout.fillWidth: true
                UiButton {
                    text: "Preview"; primary: true
                    enabled: !root.busy && !!root.wallpaperPath
                    onClicked: root.send("preview")
                }
                Item { Layout.fillWidth: true }
                UiButton { text: "Undo"; subtle: true; enabled: !root.busy && root.cursor > 0; onClicked: root.move(-1) }
                UiButton { text: "Redo"; subtle: true; enabled: !root.busy && root.cursor + 1 < root.history.length; onClicked: root.move(1) }
            }
        }
    }
    SettingsRow {
        visible: !root.saveNotice || !root.result ? (root.busy || !!root.error || !!root.message || root.changed) : root.changed
        stacked: true
        UiLabel {
            Layout.fillWidth: true
            color: root.error ? Colors.statusUrgent : Colors.muted
            text: root.error || (root.busy ? "Working…" : root.changed ? "Settings changed. Preview again to update the colors." : root.message)
        }
    }
    SettingsRow {
        visible: !!root.result
        stacked: true
        title: root.result ? "Preview " + (root.cursor + 1) + " of " + root.history.length + " · " +
            root.result.mood + " · " + root.result.mode + " · blur " + root.result.blur : ""
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2
            Rectangle {
                id: scene
                Layout.fillWidth: true
                implicitHeight: samples.implicitHeight + 2 * Shared.DesktopStyle.space3
                color: root.colors.background || Colors.background
                radius: Shared.DesktopStyle.radiusSmall
                clip: true
                Image {
                    anchors.fill: parent
                    source: root.visible ? root.result?.preview || "" : ""
                    asynchronous: true; cache: false
                    fillMode: Image.PreserveAspectCrop
                }
                ColumnLayout {
                    id: samples
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.space3 }
                    spacing: Shared.DesktopStyle.space4
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: bar.implicitHeight + 2 * Shared.DesktopStyle.space1
                        color: scene.color
                        radius: Shared.DesktopStyle.radiusSmall
                        RowLayout {
                            id: bar
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Shared.DesktopStyle.space2 }
                            UiLabel { text: "1"; font.weight: Font.Bold; color: root.colors.accent || Colors.accent }
                            UiLabel { text: "2   3"; color: root.colors.foreground || Colors.foreground }
                            Item { Layout.fillWidth: true }
                            UiLabel { text: "12:45"; color: root.colors.foreground || Colors.foreground }
                        }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: root.narrow ? 1 : 2
                        columnSpacing: Shared.DesktopStyle.space3
                        rowSpacing: Shared.DesktopStyle.space2
                        Repeater {
                            model: root.result ? ["Kitty", "Emacs"] : []
                            delegate: Rectangle {
                                id: sample
                                required property string modelData
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                implicitHeight: code.implicitHeight + 2 * Shared.DesktopStyle.space2
                                color: scene.color
                                radius: Shared.DesktopStyle.radiusSmall
                                clip: true
                                Column {
                                    id: code
                                    anchors { left: parent.left; top: parent.top; margins: Shared.DesktopStyle.space2 }
                                    spacing: Shared.DesktopStyle.space1
                                    Rectangle {
                                        color: root.colors.accent || Colors.accent
                                        width: appTitle.implicitWidth + 2 * Shared.DesktopStyle.space2
                                        height: appTitle.implicitHeight + 2 * Shared.DesktopStyle.gapHair
                                        UiLabel { id: appTitle; anchors.centerIn: parent; text: sample.modelData; color: scene.color; font.pixelSize: Shared.DesktopStyle.textSmall }
                                    }
                                    Row {
                                        Repeater {
                                            model: sample.modelData === "Kitty" ? [["~/src ", "cyan"], ["$ ", "green"], ["git status", "foreground"]]
                                                : [["(", "foreground"], ["message ", "magenta"], ["\"Hello\"", "green"], [")", "foreground"]]
                                            delegate: UiLabel {
                                                required property var modelData
                                                text: modelData[0]
                                                color: root.colors[modelData[1]] || Colors.foreground
                                                font.family: "monospace"; font.pixelSize: Shared.DesktopStyle.textSmall
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            UiLabel {
                Layout.fillWidth: true
                font.pixelSize: Shared.DesktopStyle.textSmall
                color: Colors.muted
                text: "Select a color to inspect it. Lock it to keep it in the next preview."
            }
            GridLayout {
                Layout.fillWidth: true
                columns: root.narrow ? 2 : 3
                columnSpacing: Shared.DesktopStyle.space2
                rowSpacing: Shared.DesktopStyle.space1
                Repeater {
                    model: root.result ? Studio.roles : []
                    delegate: RowLayout {
                        id: swatch
                        required property string modelData
                        readonly property string hex: root.colors[modelData] || ""
                        readonly property bool locked: !!root.result?.locked[modelData]
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: Shared.DesktopStyle.gapHair
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            implicitHeight: Math.max(Shared.DesktopStyle.controlHeight, details.implicitHeight + 2 * Shared.DesktopStyle.space1)
                            radius: Shared.DesktopStyle.radiusControl
                            color: root.role === swatch.modelData ? Colors.stateOn : pointer.containsMouse ? Colors.stateHover : "transparent"
                            border.color: activeFocus ? Colors.accent : Colors.outline
                            activeFocusOnTab: true
                            Accessible.role: Accessible.Button
                            Accessible.name: "Inspect " + swatch.modelData + " " + swatch.hex
                            Accessible.onPressAction: root.role = swatch.modelData
                            Keys.onReturnPressed: root.role = swatch.modelData
                            Keys.onSpacePressed: root.role = swatch.modelData
                            RowLayout {
                                anchors { fill: parent; margins: Shared.DesktopStyle.space1 }
                                spacing: Shared.DesktopStyle.space2
                                Rectangle {
                                    Layout.preferredHeight: Shared.DesktopStyle.iconMedium
                                    Layout.preferredWidth: Layout.preferredHeight
                                    radius: Shared.DesktopStyle.radiusSmall
                                    color: swatch.hex || Colors.background
                                    border.color: Colors.outline
                                }
                                ColumnLayout {
                                    id: details
                                    spacing: 0
                                    Layout.fillWidth: true
                                    UiLabel {
                                        Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                        text: swatch.modelData
                                        font.pixelSize: Shared.DesktopStyle.textSmall
                                        color: root.lowContrast.includes(swatch.modelData) ? Colors.statusUrgent : Colors.foreground
                                    }
                                    UiLabel {
                                        Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                        text: swatch.hex.toUpperCase()
                                        font.pixelSize: Shared.DesktopStyle.textMicro
                                        color: Colors.muted
                                    }
                                }
                            }
                            MouseArea { id: pointer; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; hoverEnabled: true; onClicked: root.role = swatch.modelData }
                        }
                        UiButton {
                            glyph: swatch.locked ? "\u{F033E}" : "\u{F0340}"
                            subtle: true; selected: swatch.locked
                            enabled: !root.busy
                            Accessible.name: (swatch.locked ? "Unlock " : "Lock ") + swatch.modelData
                            onClicked: root.toggleLock(swatch.modelData)
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.gapHair
                id: tones
                readonly property color selected: root.colors[root.role] || Colors.accent
                readonly property color ink: root.colors.foreground || Colors.foreground
                Repeater {
                    model: root.result ? 9 : 0
                    delegate: Rectangle {
                        required property int index
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.space3
                        color: index <= 4 ? Colors.mix(scene.color, tones.selected, index / 4)
                            : Colors.mix(tones.selected, tones.ink, (index - 4) / 4)
                    }
                }
            }
            UiLabel {
                Layout.fillWidth: true; font.pixelSize: Shared.DesktopStyle.textSmall
                text: root.colors[root.role] ? root.role + "  " + root.colors[root.role].toUpperCase() + "   ·   " + Studio.inspect(root.colors[root.role]) : ""
            }
            UiLabel {
                Layout.fillWidth: true; font.pixelSize: Shared.DesktopStyle.textSmall
                color: root.lowContrast.length ? Colors.statusWarning : Colors.muted
                text: root.colors.background ? "Contrast on background · text " + Studio.contrast(root.colors.foreground, root.colors.background).toFixed(2) +
                    ":1 · accent " + Studio.contrast(root.colors.accent, root.colors.background).toFixed(2) + ":1" +
                    (!["background", "foreground", "accent"].includes(root.role) ? " · " + root.role + " " + Studio.contrast(root.colors[root.role], root.colors.background).toFixed(2) + ":1" : "") +
                    (root.lowContrast.length ? "\nBelow 4.5:1 · unlock and regenerate " + root.lowContrast.join(", ") + " or background." : "") : ""
            }
        }
    }
    SettingsRow {
        visible: !!root.result
        stacked: true
        title: "Save this preview as a local theme"
        subtitle: "Save & apply uses these colors and sets the schedule to Manual. You can select the theme again in Palette or Schedule."
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2
            TextField {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                enabled: !root.busy
                text: root.result?.title || ""
                maximumLength: 28
                validator: RegularExpressionValidator { regularExpression: /[\p{L}\p{N}_ .()-]{0,28}/ }
                placeholderText: "Theme name (optional)"
                Accessible.name: "Local theme name"
                onTextEdited: root.setTitle(text)
                font.family: Colors.textFont
                font.pixelSize: Shared.DesktopStyle.fontSize
                color: Colors.foreground
                placeholderTextColor: Colors.muted
                selectionColor: Colors.selection
                selectedTextColor: Colors.foreground
                background: Rectangle {
                    color: Colors.surface
                    border.color: parent.activeFocus ? Colors.accent : Colors.outline
                    radius: Shared.DesktopStyle.radiusControl
                }
            }
            GridLayout {
                Layout.fillWidth: true
                columns: root.narrow ? 2 : 3
                columnSpacing: Shared.DesktopStyle.space2
                rowSpacing: Shared.DesktopStyle.space2
                UiButton {
                    text: "Save theme"; Layout.fillWidth: true
                    enabled: root.canSave && !root.actionBusy
                    onClicked: root.send("save")
                }
                UiButton {
                    text: "Save & apply"; primary: true; Layout.fillWidth: true
                    enabled: root.canSave && !root.actionBusy
                    onClicked: root.send("save", true)
                }
                UiButton {
                    text: "Export TOML"; subtle: true; Layout.fillWidth: true
                    Layout.columnSpan: root.narrow ? 2 : 1
                    enabled: root.canSave
                    onClicked: root.send("export")
                }
            }
            UiLabel {
                Layout.fillWidth: true
                visible: root.saveNotice && (root.busy || !!root.message || !!root.error)
                color: root.error ? Colors.statusUrgent : Colors.muted
                text: root.error || (root.busy ? "Saving…" : root.message)
            }
        }
    }
    SettingsRow {
        visible: root.hasTheme
        stacked: root.narrow
        title: root.result ? "Closest system theme · " + root.result.nearest : ""
        subtitle: root.result ? "Applies the installed " + root.result.mode + " theme and sets the schedule to Manual." : ""
        UiButton {
            text: "Use nearest theme"
            enabled: root.ready && root.hasTheme && !root.actionBusy
            onClicked: root.activateNearest()
        }
    }
}
