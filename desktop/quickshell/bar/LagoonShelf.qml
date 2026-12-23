pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

// The shelf lends the Island anchor to each native face. Filtering only
// hides tiles, so a popup can outlive the drawer that launched it.
Column {
    id: root
    required property var bar
    required property Item anchorItem
    readonly property var library: ShellPrefs.widgetLibrary
    readonly property var plan: Widgets.plan("lagoon", ShellPrefs.widgetLayouts.lagoon, ShellPrefs.placed, [], library)
    readonly property string query: search.text.trim().toLowerCase()
    readonly property int gap: Shared.DesktopStyle.space2
    readonly property int half: Math.floor((width - gap) / 2)
    spacing: Shared.DesktopStyle.space3
    onVisibleChanged: if (!visible) search.clear()

    // Keep a named group together at its first slot. A pin lifts its group
    // and precedes unpinned members, preserving order within each run.
    readonly property string sectionKeys: {
        const blocks = []
        const groups = {}
        for (const id of plan.order) {
            const group = plan.groups[id] || ""
            const block = group && groups[group] || { group: group, ids: [], pinned: false }
            if (!block.ids.length) blocks.push(block)
            if (group) groups[group] = block
            block.ids.push(id)
            if (plan.pins.includes(id)) block.pinned = true
        }
        const sections = []
        for (const block of blocks.filter(b => b.pinned).concat(blocks.filter(b => !b.pinned))) {
            const last = sections[sections.length - 1]
            if (!block.group && last && !last.group && last.pinned === block.pinned)
                last.ids.push(block.ids[0])
            else sections.push(block)
        }
        const pinned = id => plan.pins.includes(id)
        return sections.map(block => (block.group || (block.pinned ? "pins" : "all")) + ":" +
            block.ids.filter(pinned).concat(block.ids.filter(id => !pinned(id))).join(",")).join("|")
    }

    RowLayout {
        width: parent.width
        spacing: root.gap
        CalendarField {
            id: search
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredHeight: Shared.DesktopStyle.rowHeight
            placeholderText: "Find a widget or group"
            Accessible.name: placeholderText
            font.pixelSize: Shared.DesktopStyle.textLabel
            leftPadding: Shared.DesktopStyle.space8
            background: Rectangle {
                radius: Shared.DesktopStyle.radiusControl
                color: Colors.controlFill
                border.width: Shared.DesktopStyle.stroke
                border.color: search.activeFocus ? Colors.accent : "transparent"
                UiIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    x: root.gap
                    text: "\u{F0349}"
                    color: Colors.muted
                }
            }
        }
        UiButton {
            visible: !!search.text
            glyph: "\u{F0156}"
            Accessible.name: "Clear search"
            subtle: true
            onClicked: search.clear()
        }
        UiButton {
            glyph: "\u{F03EB}"
            text: "Edit"
            Accessible.name: "Edit widgets"
            onClicked: root.bar.openPanel("widgets")
        }
    }

    Column {
        id: catalog
        width: parent.width
        spacing: root.spacing
        Repeater {
            model: root.sectionKeys ? root.sectionKeys.split("|") : []
            Column {
                id: section
                required property string modelData
                readonly property string key: modelData.split(":")[0]
                readonly property string title: key === "pins" ? "Pinned" : key === "all" ? "Widgets"
                    : Widgets.groupTitle(root.plan, key)
                width: root.width
                spacing: root.gap
                Row {
                    visible: tiles.implicitHeight > 0
                    spacing: root.gap
                    UiIcon {
                        color: Colors.accent
                        text: section.key === "pins" ? "\u{F0403}" : section.key === "all" ? "\u{F072C}"
                            : Widgets.icon(root.plan.icons[section.key])
                    }
                    UiLabel {
                        width: Math.max(0, section.width - Shared.DesktopStyle.space8)
                        text: section.title
                        font.pixelSize: Shared.DesktopStyle.textLabel
                        font.weight: Font.DemiBold
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }
                }
                Flow {
                    id: tiles
                    width: parent.width
                    spacing: root.gap
                    Repeater {
                        model: section.modelData.split(":")[1].split(",")
                        Rectangle {
                            id: tile
                            required property string modelData
                            readonly property string mode: root.plan.modes[modelData] || "auto"
                            readonly property bool urgent: !!WidgetData.alerts[modelData]
                            readonly property bool pinned: root.plan.pins.includes(modelData)
                            readonly property string title: Widgets.meta(modelData, root.library).title
                            readonly property bool match: !root.query ||
                                [title, modelData, section.title, Widgets.aliases(modelData)].join(" ").toLowerCase().includes(root.query)
                            readonly property bool wide: modelData === "tray" || mode === "expanded"
                                || face.implicitWidth + Shared.DesktopStyle.px(94) > root.half
                            visible: match && !!face.item?.shown
                            width: wide ? root.width : root.half
                            height: Shared.DesktopStyle.px(48)
                            radius: Shared.DesktopStyle.radiusControl
                            color: hit.pressed ? Colors.statePressed : hover.hovered ? Qt.alpha(Colors.foreground, 0.13)
                                : pinned ? Qt.alpha(Colors.accent, 0.13) : Colors.controlFill
                            border.width: Shared.DesktopStyle.stroke
                            border.color: activeFocus ? Colors.accent : urgent ? Colors.statusUrgent : "transparent"
                            activeFocusOnTab: true
                            Accessible.role: Accessible.Button
                            Accessible.name: title
                            Accessible.onPressAction: face.item?.activate()
                            Keys.onReturnPressed: event => { if (!event.isAutoRepeat) face.item?.activate() }
                            Keys.onSpacePressed: event => { if (!event.isAutoRepeat) face.item?.activate() }

                            MouseArea {
                                id: hit
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: face.item?.activate()
                            }
                            HoverHandler { id: hover }
                            Loader {
                                id: face
                                active: tile.mode !== "hidden" || tile.urgent
                                anchors.verticalCenter: parent.verticalCenter
                                x: Shared.DesktopStyle.space1
                                height: Shared.DesktopStyle.rowHeight
                                transformOrigin: Item.Left
                                scale: Math.min(1, Math.max(0, tile.width - 2 * x) / Math.max(1, implicitWidth))
                                sourceComponent: WidgetFace {
                                    token: tile.modelData
                                    bar: root.bar
                                    popupAnchor: root.anchorItem
                                    detailed: tile.mode === "expanded"
                                    compact: tile.mode === "compact"
                                    trayLimit: Math.max(Shared.DesktopStyle.rowHeight, root.width - Shared.DesktopStyle.px(112))
                                }
                            }
                            UiLabel {
                                x: face.x + face.width * face.scale + Shared.DesktopStyle.space1
                                width: Math.max(0, parent.width - x - root.gap)
                                visible: width > Shared.DesktopStyle.px(48)
                                anchors.verticalCenter: parent.verticalCenter
                                text: tile.title
                                color: tile.urgent ? Colors.statusUrgent : Colors.foreground
                                font.pixelSize: Shared.DesktopStyle.textSmall
                                wrapMode: Text.NoWrap
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
        }
    }
    UiLabel {
        visible: root.query !== "" && !catalog.implicitHeight
        text: "No matching widgets"
        color: Colors.muted
        font.pixelSize: Shared.DesktopStyle.textLabel
    }
}
