pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

SettingsGroup {
    id: root
    signal libraryRequested()
    readonly property string style: ShellLayout.layout
    readonly property string styleName: ({classic: "Classic", omarchy: "Omarchy", plasma: "Plasma", lagoon: "Lagoon"})[style] || ""
    readonly property var spec: ShellPrefs.widgetLayouts[style]
    readonly property var basePlan: Widgets.plan(style, spec, ShellPrefs.placed, ShellLayout.effectivePlasmaTrayInline, ShellPrefs.widgetLibrary)
    readonly property bool inHub: style === "omarchy" && ["hub", "compact"].includes(ShellLayout.dockTelemetry)
    readonly property var plan: inHub
        ? Widgets.hubPlan(basePlan, ShellPrefs.hubPins) : basePlan
    property string selection: ""
    property real viewportHeight: Shared.DesktopStyle.px(720)
    readonly property string filter: search.text.trim().toLowerCase()
    readonly property var matches: filter ? plan.order.filter(id => {
        const name = plan.groups[id] ? Widgets.groupTitle(plan, plan.groups[id]) : ""
        return [Widgets.meta(id, ShellPrefs.widgetLibrary).title, Widgets.meta(id).title, Widgets.aliases(id), name]
            .join(" ").toLowerCase().includes(filter)
    }) : Widgets.editorRows(basePlan)
    readonly property string current: matches.includes(selection) ? selection : (matches[0] || "")
    readonly property int position: matches.indexOf(current)
    readonly property var groupKeys: Widgets.groupList(plan)
    readonly property bool groupSelected: groupKeys.includes(current)
    readonly property string parentGroup: plan.groups[current] || ""
    readonly property var siblings: matches.filter(id => (basePlan.groups[id] || "") === parentGroup)
    readonly property int siblingIndex: siblings.indexOf(current)
    readonly property var slots: {
        const offsets = siblings.map(id => matches.indexOf(id))
        offsets.push(parentGroup ? offsets[offsets.length - 1] + 1 : matches.length)
        return offsets
    }
    property string editingGroup: ""
    readonly property string nameError: editingGroup === "new" || editingGroup === "rename"
        ? Widgets.nameError(plan, editingGroup === "rename" ? group : "", nameField.text) : ""
    onCurrentChanged: editingGroup = ""
    onGroupChanged: editingGroup = ""
    onFilterChanged: {
        list.cancelDrag()
        list.contentY = 0
        Qt.callLater(list.reveal)
    }
    readonly property bool protectedItem: Widgets.protectedItem(current)
    readonly property string mode: plan.modes[current] || "auto"
    readonly property string group: groupSelected ? current : parentGroup
    readonly property bool pinned: plan.pins.includes(current)
    readonly property int rowHeight: Math.max(Shared.DesktopStyle.touchTarget, Shared.DesktopStyle.controlHeight)
    property bool confirming: false
    title: "Panel widgets"
    footer: filter ? "Clear the search to reorder widgets."
        : style === "lagoon" ? "The first three pins appear on the Island when space allows. Open Widgets for all groups and pins."
        : "Drag a group or widget, or press Ctrl+↑ / ↓. Ctrl-drag on the panel."
    onStyleChanged: {
        editingGroup = ""
        search.clear()
        confirming = false
        selection = ""
        list.cancelDrag()
        list.contentY = 0
    }

    component Entry: TextField {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: root.rowHeight
        color: Colors.foreground
        placeholderTextColor: Colors.muted
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.fontSize
        selectionColor: Colors.accent
        background: Rectangle {
            radius: Shared.DesktopStyle.radiusControl
            color: Colors.background
            border.width: Shared.DesktopStyle.stroke
            border.color: parent.activeFocus ? Colors.accent : Colors.outline
        }
    }
    function editGroup(action) {
        confirming = false
        editingGroup = action
        nameField.text = action === "rename" ? Widgets.groupTitle(plan, group) : ""
        if (action !== "delete") {
            nameField.forceActiveFocus()
            nameField.selectAll()
        }
    }
    function finishGroupEdit() {
        editingGroup = ""
        list.forceActiveFocus()
    }
    function applyGroup() {
        if (!editingGroup || protectedItem || !current || nameError) return
        const base = Widgets.save(style, spec, basePlan)
        const next = editingGroup === "delete" ? Widgets.deleteGroup(base, group)
            : Widgets.nameGroup(base, editingGroup === "rename" ? group : "", nameField.text, current)
        finishGroupEdit()
        selection = groupSelected && !next.names?.[group]
            ? plan.order.find(id => plan.groups[id] === group) || "" : current
        search.clear()
        ShellPrefs.setWidgetLayout(style, next)
        Qt.callLater(list.reveal)
    }
    function change(key, value) {
        if (!current || (protectedItem && (key === "group" || (key === "mode" && value === "hidden")))) return
        confirming = false
        if (inHub && key === "mode" && ShellPrefs.hubPinIds.includes(current)
            && (value === "hidden" || mode === "hidden")) {
            ShellPrefs.setHubPin(current, value !== "hidden")
            if (value === "hidden" || value === "auto") return
        }
        const next = Widgets.change(basePlan, key === "icon" ? group : current, key, value)
        ShellPrefs.setWidgetLayout(style, Widgets.save(style, spec, next))
        if (key === "group") Qt.callLater(list.reveal)
    }
    function select(id) {
        selection = id
        list.forceActiveFocus()
        list.reveal()
    }
    function setShown(id, shown) {
        if (!plan.order.includes(id) || Widgets.protectedItem(id)) return
        select(id)
        change("mode", shown ? "auto" : "hidden")
    }
    function moveTo(slot) {
        if (filter || slot < 0 || slot > siblings.length || slot === siblingIndex || slot === siblingIndex + 1) return
        confirming = false
        selection = current
        const next = Widgets.moveRow(basePlan, current, siblings[slot] || "")
        ShellPrefs.setWidgetLayout(style, Widgets.save(style, spec, next))
        list.reveal()
    }

    SettingsRow {
        id: header
        stacked: true
        Entry {
            id: search
            visible: !root.confirming
            placeholderText: "Find a widget or group…"
            Accessible.name: "Find a widget or group"
            onAccepted: if (root.current) root.select(root.current)
            Keys.onEscapePressed: event => {
                event.accepted = text.length > 0
                if (event.accepted) clear()
            }
        }
        UiButton {
            visible: !!search.text && !root.confirming
            glyph: "\u{F0156}"
            Accessible.name: "Clear widget search"
            onClicked: search.clear()
        }
        UiLabel {
            visible: root.confirming
            Layout.fillWidth: true
            text: "Reset " + root.styleName + " widgets and groups?"
        }
        UiButton {
            visible: root.confirming
            text: "Cancel"
            onClicked: root.confirming = false
        }
        UiButton {
            enabled: !!root.spec
            danger: root.confirming
            text: root.confirming ? "Reset" : "Reset widgets"
            onClicked: {
                root.editingGroup = ""
                if (root.confirming) { search.clear(); ShellPrefs.setWidgetLayout(root.style, null) }
                root.confirming = !root.confirming
            }
        }
    }

    SettingsRow {
        stacked: true
        UiLabel {
            visible: !root.matches.length
            Layout.fillWidth: true
            text: "No matching widgets"
            color: Colors.muted
        }
        GridLayout {
            visible: root.matches.length > 0
            id: grid
            Layout.fillWidth: true
            readonly property bool narrow: width < Shared.DesktopStyle.px(620)
            columns: narrow ? 1 : 2
            columnSpacing: Shared.DesktopStyle.space4
            rowSpacing: Shared.DesktopStyle.space3

            Flickable {
                id: list
                Layout.fillWidth: true
                Layout.preferredWidth: Shared.DesktopStyle.px(320)
                readonly property real availableHeight: root.viewportHeight - header.implicitHeight
                    - Shared.DesktopStyle.space4 * 3 - Shared.DesktopStyle.textSmall * 4
                    - (grid.narrow ? root.rowHeight * 7 : 0)
                readonly property int rows: Math.max(grid.narrow ? 5 : 7, Math.floor(availableHeight / root.rowHeight))
                Layout.preferredHeight: Math.min(contentHeight, root.rowHeight * rows)
                onHeightChanged: Qt.callLater(reveal)
                Layout.alignment: Qt.AlignTop
                contentWidth: width
                contentHeight: root.matches.length * root.rowHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { id: scrollbar }
                activeFocusOnTab: true
                Accessible.role: Accessible.List
                Accessible.name: "Widget order"
                Accessible.description: "Up and Down select a group or widget. Ctrl+Up and Ctrl+Down move it. Space toggles a widget."
                Keys.onUpPressed: event => step(-1, event.modifiers)
                Keys.onDownPressed: event => step(1, event.modifiers)
                Keys.onSpacePressed: event => {
                    if (!event.isAutoRepeat && !dragging) root.setShown(root.current, root.mode === "hidden")
                }
                Keys.onEscapePressed: event => {
                    event.accepted = dragging !== ""
                    cancelDrag()
                }
                function step(delta, modifiers) {
                    if (dragging) return
                    if (modifiers & Qt.ControlModifier) root.moveTo(root.siblingIndex + (delta < 0 ? -1 : 2))
                    else if (root.matches[root.position + delta]) root.select(root.matches[root.position + delta])
                }
                function reveal() {
                    const y = root.position * root.rowHeight
                    contentY = Math.max(0, Math.min(y, Math.max(contentY, y + root.rowHeight - height)))
                }

                property string dragging: ""
                property point pointer
                property real pressY
                property bool moved: false
                readonly property bool inside: moved && dragging !== "" && pointer.x >= 0 && pointer.x < width
                    && pointer.y >= 0 && pointer.y < height
                readonly property int slot: {
                    if (!inside) return -1
                    const row = (contentY + pointer.y) / root.rowHeight
                    for (let i = 1; i < root.slots.length; i++)
                        if (row < (root.slots[i - 1] + root.slots[i]) / 2) return i - 1
                    return root.slots.length - 1
                }
                readonly property int scrollDirection: !inside ? 0 : pointer.y < root.rowHeight / 2 ? -1
                    : pointer.y > height - root.rowHeight / 2 ? 1 : 0
                function cancelDrag() { dragging = ""; moved = false }
                Timer {
                    interval: 35
                    repeat: true
                    running: list.scrollDirection !== 0
                    onTriggered: list.contentY = Math.max(0, Math.min(list.contentHeight - list.height,
                        list.contentY + list.scrollDirection * Shared.DesktopStyle.space3))
                }
                Repeater {
                    model: root.matches.length
                    Rectangle {
                        id: row
                        required property int index
                        readonly property string token: root.matches[index] || ""
                        readonly property bool isGroup: root.groupKeys.includes(token)
                        readonly property var meta: isGroup
                            ? { title: Widgets.groupTitle(root.plan, token), glyph: Widgets.icon(root.plan.icons[token]) }
                            : Widgets.meta(token, ShellPrefs.widgetLibrary)
                        readonly property bool selected: root.current === token
                        readonly property string group: root.plan.groups[token] || ""
                        readonly property bool hidden: root.plan.modes[token] === "hidden"
                        y: index * height
                        width: list.width - scrollbar.implicitWidth
                        height: root.rowHeight
                        radius: Shared.DesktopStyle.radiusRow
                        color: selected ? Colors.stateOn : hover.hovered ? Colors.stateHover : "transparent"
                        border.width: selected && list.activeFocus ? Shared.DesktopStyle.focusWidth : 0
                        border.color: Colors.accent
                        Accessible.role: Accessible.ListItem
                        Accessible.name: isGroup ? "Group " + meta.title : meta.title
                        Accessible.selected: selected
                        Accessible.onPressAction: root.select(token)
                        HoverHandler { id: hover }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.select(row.token)
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.rightMargin: Shared.DesktopStyle.space2
                            spacing: Shared.DesktopStyle.space2
                            MouseArea {
                                id: handle
                                visible: !root.filter
                                Layout.preferredWidth: root.rowHeight
                                Layout.fillHeight: true
                                preventStealing: true
                                cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                UiIcon {
                                    anchors.centerIn: parent
                                    text: "\u{F01DB}"
                                    color: handle.pressed ? Colors.accent : Colors.muted
                                }
                                onPressed: mouse => {
                                    list.cancelFlick()
                                    list.forceActiveFocus()
                                    root.selection = row.token
                                    list.pointer = mapToItem(list, mouse.x, mouse.y)
                                    list.pressY = list.pointer.y
                                    list.dragging = row.token
                                }
                                onPositionChanged: mouse => {
                                    if (!pressed || !list.dragging) return
                                    list.pointer = mapToItem(list, mouse.x, mouse.y)
                                    if (Math.abs(list.pointer.y - list.pressY) >= Qt.styleHints.startDragDistance)
                                        list.moved = true
                                }
                                onReleased: mouse => {
                                    list.pointer = mapToItem(list, mouse.x, mouse.y)
                                    const slot = list.dragging === root.current ? list.slot : -1
                                    list.cancelDrag()
                                    root.moveTo(slot)
                                }
                                onCanceled: list.cancelDrag()
                            }
                            WidgetIcon {
                                Layout.leftMargin: row.group && !root.filter ? Shared.DesktopStyle.space4 : 0
                                size: Shared.DesktopStyle.iconSmall
                                symbol: row.meta.glyph
                                color: row.hidden ? Colors.muted : row.selected ? Colors.onText : Colors.foreground
                            }
                            UiLabel {
                                Layout.fillWidth: true
                                text: row.meta.title
                                elide: Text.ElideRight
                                wrapMode: Text.NoWrap
                                color: row.hidden ? Colors.muted : row.selected ? Colors.onText : Colors.foreground
                                font.weight: row.selected || row.isGroup ? Font.DemiBold : Font.Normal
                            }
                            UiLabel {
                                visible: row.isGroup || (!!root.filter && !!row.group)
                                text: row.isGroup ? "Group" : Widgets.groupTitle(root.plan, row.group)
                                Layout.maximumWidth: row.width * 0.24
                                wrapMode: Text.NoWrap
                                elide: Text.ElideRight
                                color: Colors.muted
                                font.pixelSize: Shared.DesktopStyle.textSmall
                            }
                            UiIcon {
                                visible: Widgets.protectedItem(row.token) || (!row.hidden && root.plan.pins.includes(row.token))
                                text: Widgets.protectedItem(row.token) ? "\u{F033E}" : "\u{F0403}"
                                color: Colors.muted
                            }
                            UiSwitch {
                                visible: !row.isGroup
                                name: row.meta.title + " on panel"
                                checked: !row.hidden
                                enabled: !Widgets.protectedItem(row.token)
                                activeFocusOnTab: false
                                onToggled: on => root.setShown(row.token, on)
                            }
                        }
                    }
                }
                Rectangle {
                    visible: list.inside
                    y: Math.min(list.contentHeight - height, (root.slots[list.slot] ?? 0) * root.rowHeight)
                    width: list.width - scrollbar.implicitWidth
                    height: Shared.DesktopStyle.px(3)
                    color: Colors.accent
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: Shared.DesktopStyle.px(370)
                Layout.minimumWidth: 0
                Layout.alignment: Qt.AlignTop
                spacing: Shared.DesktopStyle.space2
                RowLayout {
                    Layout.fillWidth: true
                    UiLabel {
                        Layout.fillWidth: true
                        text: root.groupSelected ? Widgets.groupTitle(root.plan, root.group)
                            : root.current ? Widgets.meta(root.current, ShellPrefs.widgetLibrary).title : ""
                        elide: Text.ElideRight
                        wrapMode: Text.NoWrap
                        font.weight: Font.DemiBold
                        font.pixelSize: Shared.DesktopStyle.textTitle
                    }
                    UiButton {
                        visible: !root.groupSelected && !root.protectedItem
                        text: "Edit"
                        Accessible.name: "Edit in Widgets"
                        onClicked: { WidgetData.editId = root.current; root.libraryRequested() }
                    }
                    UiButton {
                        Layout.preferredHeight: root.rowHeight
                        Layout.preferredWidth: root.rowHeight
                        glyph: "\u{F005D}"
                        Accessible.name: root.groupSelected ? "Move group up" : "Move widget up"
                        enabled: !root.filter && root.siblingIndex > 0
                        onClicked: root.moveTo(root.siblingIndex - 1)
                    }
                    UiButton {
                        Layout.preferredHeight: root.rowHeight
                        Layout.preferredWidth: root.rowHeight
                        glyph: "\u{F0045}"
                        Accessible.name: root.groupSelected ? "Move group down" : "Move widget down"
                        enabled: !root.filter && root.siblingIndex < root.siblings.length - 1
                        onClicked: root.moveTo(root.siblingIndex + 2)
                    }
                }
                UiLabel {
                    visible: root.protectedItem
                    Layout.fillWidth: true
                    text: "Protected controls and privacy indicators stay separate and cannot be hidden."
                    color: Colors.muted
                    font.pixelSize: Shared.DesktopStyle.textSmall
                }
                RowLayout {
                    visible: !root.protectedItem && !root.groupSelected
                    Layout.fillWidth: true
                    UiButton {
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.rowHeight
                        text: root.mode === "hidden" ? "Show widget" : "Hide widget"
                        glyph: root.mode === "hidden" ? "\u{F0208}" : "\u{F0209}"
                        onClicked: root.change("mode", root.mode === "hidden" ? "auto" : "hidden")
                    }
                    UiButton {
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.rowHeight
                        text: root.style === "lagoon" ? "Pin to Island" : "Keep visible"
                        glyph: "\u{F0403}"
                        enabled: root.mode !== "hidden"
                        selected: root.pinned
                        Accessible.checked: selected
                        onClicked: root.change("pin", !selected)
                    }
                }
                SectionLabel { visible: !root.groupSelected; text: "Detail" }
                Segmented {
                    visible: !root.groupSelected
                    Layout.fillWidth: true
                    Layout.preferredHeight: root.rowHeight
                    enabled: root.mode !== "hidden"
                    model: [{id: "auto", title: "Auto"}, {id: "compact", title: "Compact"}, {id: "expanded", title: "Expanded"}]
                    current: root.mode
                    onChosen: id => root.change("mode", id)
                }
                SectionLabel { visible: !root.protectedItem && !root.groupSelected; text: "Group" }
                RowLayout {
                    visible: !root.protectedItem && !root.groupSelected && !root.editingGroup
                    Layout.fillWidth: true
                    UiComboBox {
                        Layout.preferredHeight: root.rowHeight
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Accessible.name: "Widget group"
                        model: ["None"].concat(root.groupKeys.map(id => Widgets.groupTitle(root.plan, id)))
                        Binding on currentIndex { value: root.groupKeys.indexOf(root.group) + 1 }
                        onActivated: index => root.change("group", root.groupKeys[index - 1] || "")
                    }
                    UiButton { text: "New group"; onClicked: root.editGroup("new") }
                }
                RowLayout {
                    visible: !!root.group && !root.editingGroup
                    Layout.fillWidth: true
                    UiButton { text: "Rename"; Layout.fillWidth: true; onClicked: root.editGroup("rename") }
                    UiButton { text: "Delete group"; Layout.fillWidth: true; onClicked: root.editGroup("delete") }
                }
                Entry {
                    id: nameField
                    visible: ["new", "rename"].includes(root.editingGroup)
                    placeholderText: "Group name"
                    Accessible.name: "Group name"
                    maximumLength: 40
                    onAccepted: root.applyGroup()
                    Keys.onEscapePressed: root.finishGroupEdit()
                }
                UiLabel {
                    visible: root.editingGroup === "delete" || (nameField.visible && !!nameField.text && !!root.nameError)
                    Layout.fillWidth: true
                    color: Colors.muted
                    text: root.editingGroup === "delete"
                        ? "Delete “" + Widgets.groupTitle(root.plan, root.group) + "”? Its widgets will be ungrouped."
                        : root.nameError
                }
                RowLayout {
                    visible: !!root.editingGroup
                    Layout.fillWidth: true
                    UiButton { text: "Cancel"; Layout.fillWidth: true; onClicked: root.finishGroupEdit() }
                    UiButton {
                        text: root.editingGroup === "delete" ? "Delete" : root.editingGroup === "new" ? "Create" : "Save"
                        Layout.fillWidth: true
                        danger: root.editingGroup === "delete"
                        enabled: !root.nameError
                        onClicked: root.applyGroup()
                    }
                }
                SectionLabel {
                    visible: !!root.group && !root.editingGroup
                    text: "Group icon"
                }
                GridLayout {
                    visible: !!root.group && !root.editingGroup
                    Layout.fillWidth: true
                    columns: width >= 8 * root.rowHeight + 7 * columnSpacing ? 8 : 4
                    columnSpacing: Shared.DesktopStyle.space1
                    rowSpacing: Shared.DesktopStyle.space1
                    Repeater {
                        model: Widgets.icons
                        UiButton {
                            required property string modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.rowHeight
                            glyph: Widgets.icon(modelData)
                            Accessible.name: "Group icon " + modelData
                            selected: (root.plan.icons[root.group] || "layers") === modelData
                            Accessible.checked: selected
                            onClicked: root.change("icon", modelData)
                        }
                    }
                }
            }
        }
    }
}
