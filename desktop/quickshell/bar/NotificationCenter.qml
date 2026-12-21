pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "NotificationLogic.js" as Logic
import "../shared" as Shared

ColumnLayout {
    id: root
    signal actionInvoked()
    signal settingsRequested(string target)
    spacing: Shared.DesktopStyle.space2
    property bool active: true
    property real now: Date.now()
    Timer { interval: 60000; repeat: true; running: root.visible && root.active; triggeredOnStart: true; onTriggered: root.now = Date.now() }
    readonly property var model: Logic.stacks(DesktopData.notifications.current || [], DesktopData.notifications.history || [], now)
    readonly property bool empty: model.count === 0
    readonly property bool historyUnavailable: DesktopData.notifications.historyUnavailable === true
    readonly property var suggestions: DesktopData.notifications.suggestions || []
    property string expandedKey: ""
    property bool quietOpen: false
    readonly property int quietCount: model.quiet.reduce((sum, stack) => sum + stack.count, 0)
    function toggle(key) { expandedKey = expandedKey === key ? "" : key }
    property string editingKey: ""
    property bool editingWholeApp: false
    property string editedLast: ""
    function edit(key) { if (key !== "" && key !== editedLast) editingWholeApp = false; if (key !== "") editedLast = key; editingKey = key }
    readonly property string clearHome: model.attention.length ? "attention" : model.today.length ? "today"
        : model.earlier.length ? "earlier" : quietCount > 0 ? "quiet" : ""

    component Section: ColumnLayout {
        id: section
        property string title: ""
        property var stacks: []
        property bool clearAll: false
        visible: stacks.length > 0
        Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space2
        spacing: Shared.DesktopStyle.space2
        RowLayout {
            visible: section.title !== "" || section.clearAll
            Layout.fillWidth: true
            SectionLabel { text: section.title }
            UiButton {
                visible: section.clearAll
                enabled: !root.historyUnavailable
                subtle: true; size: "small"; text: "Clear all"
                onClicked: NotificationService.clear()
            }
        }
        Repeater {
            model: section.stacks
            NotificationStack {
                required property var modelData
                stack: modelData
                expanded: root.expandedKey === modelData.key
                owner: String(DesktopData.notifications.owner || "")
                editingKey: root.editingKey
                editingWholeApp: root.editingWholeApp
                historyUnavailable: root.historyUnavailable
                onEditRequested: key => root.edit(key)
                onScopeRequested: whole => root.editingWholeApp = whole
                now: root.now
                onToggled: root.toggle(modelData.key)
                onActionInvoked: root.actionInvoked()
            }
        }
    }

    RowLayout {
        visible: !!DesktopData.controls.dnd
        Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
        UiIcon { text: "\u{F0376}"; size: Shared.DesktopStyle.iconSmall; color: Colors.muted }
        UiLabel { Layout.fillWidth: true; text: "Do not disturb is on"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall }
        UiButton { subtle: true; size: "small"; text: "Turn off"; enabled: !DesktopData.busy; onClicked: DesktopData.act("dnd") }
    }
    UiLabel {
        visible: !!DesktopData.error
        Layout.fillWidth: true; text: DesktopData.error; color: Colors.statusUrgent
        font.pixelSize: Shared.DesktopStyle.textSmall
    }
    UiLabel {
        visible: root.historyUnavailable
        Layout.fillWidth: true; text: "History is unavailable"; color: Colors.statusUrgent
        font.pixelSize: Shared.DesktopStyle.textSmall
    }

    ColumnLayout {
        visible: root.empty && !root.historyUnavailable
        Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space8; Layout.bottomMargin: Shared.DesktopStyle.space8
        spacing: Shared.DesktopStyle.space2
        UiIcon { Layout.alignment: Qt.AlignHCenter; text: "\u{F11E6}"; size: Shared.DesktopStyle.iconHero; color: Colors.dim }
        UiLabel { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; text: "No notifications"; color: Colors.muted }
    }

    Section { title: "Needs attention"; stacks: root.model.attention; clearAll: root.clearHome === "attention" }
    Section { title: root.model.flat ? "Recent" : "Today"; stacks: root.model.today; clearAll: root.clearHome === "today" }
    Section { title: "Earlier"; stacks: root.model.earlier; clearAll: root.clearHome === "earlier" }

    RowLayout {
        visible: root.quietCount > 0
        Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space2
        UiButton {
            Layout.fillWidth: true
            subtle: true; alignLeft: true
            text: "Quiet · " + root.quietCount
            glyph: root.quietOpen ? "\u{F0140}" : "\u{F0142}"
            Accessible.name: (root.quietOpen ? "Hide " : "Show ") + root.quietCount + " quiet notifications"
            onClicked: root.quietOpen = !root.quietOpen
        }
        UiButton {
            visible: root.clearHome === "quiet"
            enabled: !root.historyUnavailable
            subtle: true; size: "small"; text: "Clear all"
            onClicked: NotificationService.clear()
        }
    }
    Section { stacks: root.quietOpen ? root.model.quiet : []; Layout.topMargin: 0 }

    RowLayout {
        visible: root.suggestions.length > 0
        Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space2
        UiLabel {
            Layout.fillWidth: true; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall
            text: root.suggestions.length === 1 ? "1 sender is often ignored" : root.suggestions.length + " senders are often ignored"
        }
        UiButton { subtle: true; size: "small"; text: "Review"; onClicked: root.settingsRequested("Often ignored") }
    }
}
