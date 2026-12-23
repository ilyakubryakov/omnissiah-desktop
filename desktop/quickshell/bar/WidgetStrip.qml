pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

// The same faces own their actions in the bar, in groups and in More.
Item {
    id: root
    required property var bar
    required property string style
    required property real budget
    property bool vertical: false
    property string preset: "auto"
    property bool separateMetrics: false
    property bool separateMaintenance: false
    property var attention: ({})
    readonly property int gap: Shared.DesktopStyle.space1
    readonly property int button: Math.max(Shared.DesktopStyle.px(38), Shared.DesktopStyle.iconMedium + Shared.DesktopStyle.space2 * 2)
    readonly property int thickness: bar.barHeight ?? PanelStyle.barHeight
    readonly property var library: ShellPrefs.widgetLibrary
    readonly property var urgent: Object.keys(WidgetData.alerts)
    readonly property var stored: ShellPrefs.widgetLayouts[style]
    readonly property var plan: Widgets.plan(style, stored, ShellPrefs.placed,
        style === "plasma" ? ShellLayout.effectivePlasmaTrayInline : [], library)
    readonly property string signature: JSON.stringify(plan)
    readonly property var rendered: {
        let current = style === "omarchy" && preset === "hub" ? Widgets.hubPlan(plan, pins) : plan
        if (style === "plasma" && alerts.length) {
            current = Widgets.resolve(plan, plan.order)
            for (const id of alerts)
                if (!Widgets.maintenance.includes(id) && current.modes[id] === "hidden") delete current.modes[id]
        }
        return Widgets.promote(current, urgent)
    }
    readonly property var pins: style === "omarchy" && preset === "hub" ? ShellPrefs.hubPins : []
    readonly property var alerts: {
        const ids = Object.keys(attention).filter(id => attention[id] && !Widgets.maintenance.includes(id))
        if (DoctorData.level === "warn") ids.push("care")
        if (Shared.UpdatesData.level === "error" || (Shared.UpdatesData.unreachable || []).length) ids.push("updates")
        return ids
    }
    readonly property string tokenList: Widgets.defaults(style).concat(
        Object.keys(Widgets.nativeSources), Object.keys(library).filter(id => id.startsWith("w_")))
        .filter((id, i, all) => all.indexOf(id) === i).join(",")
    readonly property var ids: tokenList.split(",")
    property var sizes: ({})
    property var drag: null
    property var drop: null
    property string menu: ""
    readonly property var fit: Widgets.fit(rendered, sizes, budget, gap, button, vertical, pins, alerts, urgent)
    readonly property real naturalWidth: fit.wanted
    readonly property real extent: Math.min(fit.used, Math.max(0, Math.floor(budget)))
    implicitWidth: vertical ? thickness : extent
    implicitHeight: vertical ? extent : thickness
    clip: true

    function allowed(id) {
        if (separateMaintenance && Widgets.maintenance.includes(id)) return false
        if (urgent.includes(id)) return true
        if (!plan.order.includes(id) || rendered.modes[id] === "hidden") return false
        if (style !== "omarchy") return true
        if (separateMetrics && Widgets.telemetry.includes(id)) return false
        return true
    }
    property bool refreshing: false
    function measure() {
        const updated = {}
        for (let i = 0; i < faces.count; i++) {
            const cell = faces.itemAt(i)
            if (!cell?.active || !cell.item?.shown) continue
            if (!refreshing && cell.item.outlet && sizes[cell.modelData]) {
                updated[cell.modelData] = sizes[cell.modelData]
                continue
            }
            const value = Math.ceil(vertical ? cell.item.implicitHeight : cell.item.implicitWidth)
            if (!(value > 0)) continue
            const id = cell.modelData
            const previous = refreshing ? null : sizes[id]
            updated[id] = vertical ? {small: value, large: value}
                : cell.item.compact ? {small: value, large: Math.max(value, previous?.large ?? value)}
                : {small: Math.min(value, previous?.small ?? button), large: value}
        }
        if (JSON.stringify(updated) !== JSON.stringify(sizes)) sizes = updated
        refreshing = false
    }
    function invalidate() {
        refreshing = true
        Qt.callLater(measure)
    }
    onVerticalChanged: {
        if (drawer?.opened) drawer.dismiss()
        invalidate()
    }
    onButtonChanged: invalidate()
    onSignatureChanged: {
        if (menu) drawer.dismiss()
        invalidate()
    }
    Connections {
        target: ShellPrefs
        function onAiChipChanged() { if (root.style === "omarchy") root.invalidate() }
    }
    function activate(id) {
        const i = ids.indexOf(id)
        const widget = i >= 0 ? faces.itemAt(i)?.item : null
        drawer.dismiss()
        if (widget?.shown) widget.activate()
    }
    function openMenu(id, anchor) {
        if (drawer.opened && menu === id) { drawer.dismiss(); return }
        menu = id
        drawer.anchorItem = anchor
        list.contentY = 0
        drawer.reveal(true)
    }
    function begin(cell) {
        if (!cell || cell.id === "more" || urgent.includes(cell.id)) return
        PopupState.close()
        drag = cell
        drop = null
    }
    function hoverDrop(point) {
        if (!drag) return
        const local = band.mapFromItem(null, point.x, point.y)
        const axis = vertical ? local.y : local.x
        const cross = vertical ? local.x : local.y
        if (cross < -gap || cross > thickness + gap || axis < -gap || axis > fit.used + gap) {
            drop = null
            return
        }
        for (const cell of fit.cells) {
            if (cell.id === "more" || !plan.order.includes(cell.members[0])) continue
            if (axis < cell.start + cell.size / 2) {
                drop = {before: cell.members[0], pos: cell.start}
                return
            }
        }
        drop = {before: "", pos: fit.used}
    }
    function finish() {
        const source = drag, dest = drop
        drag = null
        drop = null
        if (!source || !dest) return
        const next = Widgets.moveBlock(plan, source.members, dest.before)
        if (next.order.join() !== plan.order.join()) ShellPrefs.setWidgetLayout(style, Widgets.save(style, stored, next))
    }
    Connections {
        target: root.style === "classic" ? root.bar : null
        function onIconDropped(token) {
            const point = band.mapFromItem(null, root.bar.dragPoint.x, root.bar.dragPoint.y)
            if (point.x < 0 || point.x > band.width || point.y < 0 || point.y > band.height) return
            const target = root.fit.cells.find(c => c.id !== "more" && point.x < c.start + c.size / 2)
            const before = target?.members[0] ?? ""
            if (root.plan.order.includes(token)) {
                const next = Widgets.moveBlock(root.plan, [token], before)
                if (next.order.join() !== root.plan.order.join())
                    Qt.callLater(() => ShellPrefs.setWidgetLayout("classic", Widgets.save("classic", root.stored, next)))
            } else Qt.callLater(() => ShellPrefs.moveItem(token, "status", before || "clock"))
        }
    }
    component MoveHandle: DragHandler {
        required property string token
        target: null
        acceptedButtons: Qt.LeftButton
        acceptedModifiers: Qt.ControlModifier
        dragThreshold: Shared.DesktopStyle.px(5)
        cursorShape: Qt.ClosedHandCursor
        onActiveChanged: {
            if (active) { root.begin(root.fit.byId[token]); root.hoverDrop(centroid.scenePosition) }
            else Qt.callLater(root.finish)
        }
        onCentroidChanged: if (active) root.hoverDrop(centroid.scenePosition)
        onCanceled: { root.drag = null; root.drop = null }
    }

    Item {
        id: band
        width: root.vertical ? root.width : root.fit.used
        height: root.vertical ? root.fit.used : root.height
        transformOrigin: root.vertical ? Item.Top : Item.Left
        scale: root.fit.used > 0 ? Math.min(1, root.extent / root.fit.used) : 1
        Repeater {
            id: faces
            model: root.ids
            onItemAdded: Qt.callLater(root.measure)
            Loader {
                id: face
                required property string modelData
                readonly property var cell: root.fit.byId[modelData]
                readonly property bool inlineCell: cell?.id === modelData
                active: root.allowed(modelData)
                visible: inlineCell && !!item?.shown
                x: root.vertical ? (band.width - width) / 2 : (cell?.start ?? 0)
                y: root.vertical ? (cell?.start ?? 0) : 0
                height: root.vertical ? implicitHeight : band.height
                opacity: root.drag?.id === modelData ? 0.4 : 1
                onActiveChanged: Qt.callLater(root.measure)
                onLoaded: Qt.callLater(root.measure)
                sourceComponent: WidgetFace {
                    bar: root.bar
                    token: face.modelData
                    popupAnchor: !face.inlineCell && face.cell && folds.count
                        ? folds.itemAt(folds.model.indexOf(face.cell.id)) : null
                    compact: root.vertical || (!root.refreshing && !!face.cell?.compact)
                    detailed: root.plan.modes[token] === "expanded"
                    trayLimit: outlet ? Math.floor(Shared.DesktopStyle.cardNarrow * 0.42)
                        : Math.max(root.button, Math.min(Shared.DesktopStyle.px(220), Math.floor(root.budget * 0.3)))
                    onImplicitWidthChanged: Qt.callLater(root.measure)
                    onImplicitHeightChanged: Qt.callLater(root.measure)
                    onShownChanged: Qt.callLater(root.measure)
                    onCompactChanged: Qt.callLater(root.measure)
                }
                MoveHandle { token: face.modelData }
                DragHandler {
                    enabled: root.style === "classic" && Widgets.applets.concat(["notebook"]).includes(face.modelData) && face.modelData !== "controls" && !root.urgent.includes(face.modelData)
                    target: null
                    dragThreshold: Shared.DesktopStyle.px(6)
                    acceptedButtons: Qt.LeftButton
                    acceptedModifiers: Qt.NoModifier
                    cursorShape: Qt.ClosedHandCursor
                    onActiveChanged: active ? root.bar.beginIconDrag(face.modelData) : root.bar.endIconDrag()
                    onCentroidChanged: if (active) root.bar.dragPoint = centroid.scenePosition
                }
            }
        }
        Repeater {
            id: folds
            readonly property string keys: ["more"].concat(Widgets.groupList(root.plan)).join(",")
            model: keys.split(",")
            Seg {
                id: fold
                required property string modelData
                readonly property var cell: root.fit.byId[modelData]
                readonly property bool overflow: modelData === "more"
                visible: !!cell
                x: root.vertical ? (band.width - width) / 2 : (cell?.start ?? 0)
                y: root.vertical ? (cell?.start ?? 0) : 0
                width: root.vertical ? Math.min(root.button, band.width) : root.button
                height: root.vertical ? root.button : band.height
                glyph: criticalCount ? "\u{F0026}" : overflow ? "\u{F01D8}" : Widgets.icon(root.plan.icons[modelData] || "layers")
                readonly property int criticalCount: (cell?.members ?? []).filter(id => root.urgent.includes(id)).length
                tint: criticalCount ? Colors.statusUrgent : Colors.foreground
                preserveTint: criticalCount > 0
                badge: criticalCount ? Colors.statusUrgent : cell?.members.some(id => root.alerts.includes(id)) ? Colors.yellow : "transparent"
                opacity: root.drag?.id === modelData ? 0.4 : 1
                toolTip: (criticalCount ? criticalCount + " critical" : overflow ? "More" : Widgets.groupTitle(root.plan, modelData)) + " · " +
                    (cell?.members ?? []).map(id => Widgets.meta(id, root.library).title).join(", ")
                Accessible.name: toolTip
                onClicked: root.openMenu(modelData, fold)
                onRightClicked: root.bar.openPanel("widgets")
                onVisibleChanged: if (!visible && root.menu === modelData) drawer.dismiss()
                MoveHandle { token: fold.modelData; enabled: !fold.overflow }
            }
        }
        Rectangle {
            visible: !!root.drag && !!root.drop
            readonly property int line: Shared.DesktopStyle.px(2)
            x: root.vertical ? 0 : Math.max(0, (root.drop?.pos ?? 0) - line)
            y: root.vertical ? Math.max(0, (root.drop?.pos ?? 0) - line) : 0
            width: root.vertical ? parent.width : line
            height: root.vertical ? line : parent.height
            color: Colors.accent
            z: 2
        }
    }

    BarPopup {
        id: drawer
        anchorItem: root
        barWindow: root.bar
        compactMenu: true
        cardWidth: Shared.DesktopStyle.px(268)
        RowLayout {
            Layout.fillWidth: true
            UiLabel {
                text: root.menu === "more" ? "More widgets" : Widgets.groupTitle(root.plan, root.menu)
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }
            UiButton {
                id: edit
                size: "small"
                subtle: true
                Accessible.name: "Edit widgets"
                BarToolTip { target: edit; text: edit.Accessible.name; shown: edit.hovered }
                glyph: "\u{F03EB}"
                onClicked: { drawer.dismiss(); root.bar.openPanel("widgets") }
            }
        }
        Flickable {
            id: list
            Layout.fillWidth: true
            implicitHeight: Math.min(contentHeight, Math.max(Shared.DesktopStyle.controlHeight,
                drawer.viewBottom - drawer.viewTop - Shared.DesktopStyle.px(116)))
            contentWidth: width
            contentHeight: choices.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            ScrollBar.vertical: ScrollBar {}
            ColumnLayout {
                id: choices
                width: parent.width
                spacing: Shared.DesktopStyle.gapHair
                Repeater {
                    readonly property string members: drawer.opened ? (root.fit.byId[root.menu]?.members ?? []).slice().sort((a, b) => Number(root.urgent.includes(b)) - Number(root.urgent.includes(a))).join(",") : ""
                    model: members ? members.split(",") : []
                    RowLayout {
                        id: entry
                        required property string modelData
                        readonly property var widget: faces.itemAt(root.ids.indexOf(modelData))?.item ?? null
                        Layout.fillWidth: true
                        spacing: 0
                        Item {
                            id: outlet
                            Layout.preferredWidth: entry.widget?.implicitWidth ?? 0
                            Layout.preferredHeight: Shared.DesktopStyle.controlHeightSmall
                            Binding {
                                target: entry.widget
                                property: "outlet"
                                value: outlet
                                when: drawer.opened && !!entry.widget
                            }
                        }
                        DropdownRow {
                            readonly property string modelData: entry.modelData
                            reserveGlyph: false
                            label: Widgets.meta(modelData, root.library).title
                            detail: root.urgent.includes(modelData) ? "Critical" : root.alerts.includes(modelData) ? "Attention" : ""
                            onClicked: root.activate(modelData)
                        }
                    }
                }
            }
        }
    }
}
