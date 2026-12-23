pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "LagoonLogic.js" as Lagoon

ColumnLayout {
    id: gallery
    required property var context
    required property var preview
    property var cal: null
    property alias query: search.text
    property int offset: 0
    property string hiddenOutput: ""
    readonly property var hiddenWidgets: ShellLayout.desktopOverflow.find(r => r.name === hiddenOutput)?.widgets || []
    onHiddenWidgetsChanged: if (group === "Hidden" && !hiddenWidgets.length) group = "All"
    readonly property int pageSize: width >= Shared.DesktopStyle.px(740) ? 8 : width >= Shared.DesktopStyle.px(500) ? 6 : 4
    readonly property var matches: Lagoon.catalog.filter(item => (gallery.group === "All" || gallery.group === item.group
                    || (gallery.group === "Active" && gallery.draft.widgets.includes(item.id))
                    || (gallery.group === "Hidden" && gallery.hiddenWidgets.includes(item.id)))
                    && (item.title + " " + item.id).toLowerCase().includes(search.text.trim().toLowerCase()))
    onGroupChanged: offset = 0
    onPageSizeChanged: offset = 0
    onMatchesChanged: if (offset >= matches.length) offset = matches.length ? Math.floor((matches.length - 1) / pageSize) * pageSize : 0
    property string group: "All"
    property string selected: ""
    readonly property var catalogIds: Lagoon.catalog.map(item => item.id)
    readonly property var draft: context.draft
    readonly property var options: draft.cards[selected] || {}
    readonly property string effectiveSurface: options.surface || (draft.frame === "open" ? "clear" : draft.frame)
    readonly property var current: Lagoon.catalog.find(item => item.id === selected)
    spacing: Shared.DesktopStyle.space2
    function reviewHidden(output) {
        selected = ""
        query = ""
        hiddenOutput = output
        group = "Hidden"
        offset = 0
    }
    function configure(id) {
        selected = id
        const index = matches.findIndex(item => item.id === id)
        if (index >= 0) offset = Math.floor(index / pageSize) * pageSize
        reveal(id)
    }
    function reveal(id) {
        const index = preview.pages.findIndex(page => page.some(r => r.id === id))
        if (index >= 0) preview.page = index
    }
    function update(values) {
        const cards = Object.assign({}, draft.cards)
        cards[selected] = values ? Object.assign({}, options, values) : {}
        context.patch({cards: cards})
        reveal(selected)
    }
    onDraftChanged: if (selected && !draft.widgets.includes(selected)) selected = ""
    ColumnLayout {
        visible: !!gallery.current
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space3
        RowLayout {
            Layout.fillWidth: true
            UiButton {
                glyph: "\u{F0141}"
                Accessible.name: "Back to gallery"
                onClicked: gallery.selected = ""
            }
            UiLabel {
                Layout.fillWidth: true
                font.pixelSize: Shared.DesktopStyle.textTitle
                text: gallery.current?.title || ""
            }
            UiButton { text: "Reset"; onClicked: gallery.update(null) }
            UiButton {
                glyph: "\u{F01B4}"
                Accessible.name: "Remove widget"
                onClicked: gallery.context.patch({widgets: gallery.draft.widgets.filter(id => id !== gallery.selected)})
            }
        }
        SectionLabel { text: "Size" }
        Segmented {
            Layout.fillWidth: true
            current: gallery.options.size || "large"
            model: [{id: "small", title: "Small"}, {id: "medium", title: "Medium"}, {id: "large", title: "Large"}]
            onChosen: id => gallery.update({size: id})
        }
        SectionLabel { text: "Preferred position" }
        RowLayout {
            Layout.fillWidth: true
            GridLayout {
                columns: 3
                Layout.fillWidth: true
                rowSpacing: Shared.DesktopStyle.space1
                columnSpacing: Shared.DesktopStyle.space1
                Repeater {
                    model: 9
                    UiButton {
                        required property int index
                        readonly property int anchorIndex: gallery.draft.placement === "mirror" ? index + 2 - 2 * (index % 3) : index
                        Layout.fillWidth: true
                        selected: gallery.options.anchor === anchorIndex
                        Accessible.name: ["Top left", "Top", "Top right", "Left", "Center", "Right", "Bottom left", "Bottom", "Bottom right"][index]
                        glyph: selected ? "\u{F012C}" : "\u{F0764}"
                        onClicked: gallery.update({anchor: anchorIndex})
                    }
                }
            }
            UiButton {
                text: "Auto"
                selected: gallery.options.anchor === undefined
                onClicked: gallery.update({anchor: undefined})
            }
        }
        SectionLabel { text: "Surface" }
        Segmented {
            Layout.fillWidth: true
            current: gallery.options.surface || "shared"
            model: [{id: "shared", title: "Shared"}, {id: "solid", title: "Solid"}, {id: "tinted", title: "Tint"}, {id: "clear", title: "None"}]
            onChosen: id => gallery.update({surface: id})
        }
        SettingSlider {
            visible: !["clear", "solid"].includes(gallery.effectiveSurface)
            label: "Opacity"
            from: 40; to: 100; stepSize: 1
            value: gallery.options.opacity ?? gallery.draft.opacity
            format: n => Math.round(n) + "%"
            onCommitted: n => gallery.update({opacity: n})
        }
        SettingSlider {
            visible: gallery.effectiveSurface !== "clear"
            label: "Corners"
            from: 0; to: 36; stepSize: 1
            value: gallery.options.radius ?? gallery.draft.radius
            format: n => Math.round(n) + " px"
            onCommitted: n => gallery.update({radius: n})
        }
    }
    ColumnLayout {
        visible: !gallery.current
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space2
        CalendarField {
            id: search
            onTextChanged: gallery.offset = 0
            Layout.fillWidth: true
            placeholderText: "Search " + Lagoon.catalog.length + " widgets"
            Accessible.name: placeholderText
        }
        Flow {
            Layout.fillWidth: true
            Layout.preferredHeight: childrenRect.height
            spacing: Shared.DesktopStyle.space1
            Repeater {
                model: ["All", "Active", "Desktop", "Today", "Media", "System", "Notes", "Decor"]
                UiButton {
                    required property string modelData
                    size: "small"
                    subtle: true
                    text: modelData === "Active" ? "Active · " + gallery.draft.widgets.length : modelData
                    selected: gallery.group === modelData
                    onClicked: gallery.group = modelData
                }
            }
        }
        UiLabel {
            Layout.fillWidth: true
            text: !widgetList.count ? "No matching widgets" : gallery.group === "Hidden"
                ? "Hidden on " + gallery.hiddenOutput + " · Changes apply to all screens."
                : "Drag in the preview or select an active widget to edit."
            font.pixelSize: Shared.DesktopStyle.textSmall
            color: Colors.muted
        }
        GridLayout {
            Layout.fillWidth: true
            columns: gallery.pageSize / 2
            rowSpacing: Shared.DesktopStyle.space2
            columnSpacing: Shared.DesktopStyle.space2
            Repeater {
                id: widgetList
                model: gallery.matches.slice(gallery.offset, gallery.offset + gallery.pageSize)
                UiButton {
                    id: entry
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.preferredHeight: Shared.DesktopStyle.px(120)
                    selected: gallery.draft.widgets.includes(modelData.id)
                    Accessible.name: modelData.title
                    Accessible.checked: selected
                    onClicked: {
                        if (selected) gallery.configure(modelData.id)
                        else {
                            gallery.context.patch({widgets: gallery.draft.widgets.concat([modelData.id])})
                            gallery.reveal(modelData.id)
                        }
                    }
                    LagoonClip {
                        anchors.fill: parent
                        anchors.margins: Shared.DesktopStyle.focusWidth
                        radius: Shared.DesktopStyle.radiusSmall
                        color: Colors.surfaceRaised
                        Image {
                            anchors.fill: parent
                            source: gallery.context.image
                            sourceSize: Qt.size(380, 240)
                            asynchronous: true
                            fillMode: Image.PreserveAspectCrop
                            opacity: entry.hovered ? 0.6 : 0.32
                        }
                        Loader {
                            active: entry.visible
                            width: Shared.DesktopStyle.px(86)
                            height: width
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: Shared.DesktopStyle.space1
                            sourceComponent: LagoonCard {
                                kind: entry.modelData.id
                                draft: gallery.draft
                                tint: gallery.preview.tint
                                wallpaper: gallery.context.image
                                cal: gallery.cal
                                preview: true
                            }
                        }
                        UiLabel {
                            anchors { top: parent.top; left: parent.left; right: indicator.left; margins: Shared.DesktopStyle.space2 }
                            elide: Text.ElideRight
                            text: entry.modelData.title
                            font.pixelSize: Shared.DesktopStyle.textLabel
                        }
                        UiIcon {
                            id: indicator
                            anchors { right: parent.right; top: parent.top; margins: Shared.DesktopStyle.space2 }
                            text: entry.selected ? "\u{F012C}" : "\u{F0415}"
                            color: entry.selected ? Colors.accent : Colors.foreground
                        }
                    }
                }
            }
        }
        RowLayout {
            visible: gallery.matches.length > gallery.pageSize
            Layout.alignment: Qt.AlignHCenter
            UiButton {
                glyph: "\u{F0141}"
                Accessible.name: "Previous widgets"
                enabled: gallery.offset > 0
                onClicked: gallery.offset -= gallery.pageSize
            }
            UiLabel { text: (gallery.offset + 1) + "-" + Math.min(gallery.matches.length, gallery.offset + gallery.pageSize) + " of " + gallery.matches.length }
            UiButton {
                glyph: "\u{F0142}"
                Accessible.name: "Next widgets"
                enabled: gallery.offset + gallery.pageSize < gallery.matches.length
                onClicked: gallery.offset += gallery.pageSize
            }
        }
    }
}
