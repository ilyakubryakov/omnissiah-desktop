pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell.Bluetooth
import "../shared" as Shared

ColumnLayout {
    id: root
    property bool editing: false
    signal settingsRequested(string page)
    function openSettings(page) { DesktopData.controlTab = page; settingsRequested(page) }
    property string dragging: ""
    spacing: Shared.DesktopStyle.space2
    function finish(id, point) {
        let before = "", matched = false
        const remaining = ShellPrefs.favorites.filter(item => item !== id)
        for (let i = 0; i < favorites.count; i++) {
            const item = favorites.itemAt(i), pos = item.mapToItem(root, 0, 0)
            if (item.modelData !== id && point.x >= pos.x && point.x < pos.x + item.width && point.y >= pos.y && point.y < pos.y + item.height) {
                before = point.x < pos.x + item.width / 2 ? item.modelData : (remaining[remaining.indexOf(item.modelData) + 1] || "")
                matched = true; break
            }
        }
        if (matched) ShellPrefs.moveFavorite(id, before)
        dragging = ""
    }
    readonly property var catalog: [
        {id:"network", title:"Connections", glyph:"\u{F059F}", page:"network"}, {id:"bluetooth", title:"Bluetooth", glyph:"\u{F00AF}"},
        {id:"dnd", title:"Do not disturb", glyph:"\u{F0376}"}, {id:"awake", title:"Keep awake", glyph:"\u{F0176}"},
        {id:"nightlight", title:"Night light", glyph:"\u{F0594}"}, {id:"microphone", title:"Microphone", glyph:"\u{F036C}"},
        {id:"output", title:"Audio output", glyph:"\u{F057E}", page:"audio"}
    ]
    function meta(id) {
        return catalog.find(t => t.id === id) || catalog[0]
    }
    function checked(id) {
        if (meta(id).page) return false
        if (id === "bluetooth") return !!Bluetooth.defaultAdapter?.enabled
        if (id === "microphone") return !!Shared.AudioState.input && !Shared.AudioState.input.muted
        return id === "awake" ? StatusState.awake : !!DesktopData.controls[id]
    }
    function subtitle(id) {
        if (id === "network") return "LAN · Wi-Fi"
        if (id === "output") return Shared.AudioState.sink?.description || "No output device"
        if (id === "bluetooth" && !Bluetooth.defaultAdapter) return "No adapter"
        if (id === "microphone" && !Shared.AudioState.input) return "No input device"
        return checked(id) ? "On" : "Off"
    }
    function invoke(id) {
        if (meta(id).page) openSettings(meta(id).page)
        else if (id === "bluetooth" && Bluetooth.defaultAdapter) Bluetooth.defaultAdapter.enabled = !Bluetooth.defaultAdapter.enabled
        else if (id === "microphone" && Shared.AudioState.input) Shared.AudioState.input.muted = !Shared.AudioState.input.muted
        else if (id === "awake") StatusState.toggleAwake()
        else DesktopData.act(id)
    }
    function detailPage(id) {
        return meta(id).page || (id === "microphone" ? "audio" : id === "bluetooth" ? "network" : "")
    }
    GridLayout {
        Layout.fillWidth: true; columns: 2
        rowSpacing: Shared.DesktopStyle.space2; columnSpacing: Shared.DesktopStyle.space2
        Repeater {
            id: favorites
            model: ShellPrefs.favorites.filter(id => root.catalog.some(tile => tile.id === id))
            Item {
                id: slot; required property string modelData
                Layout.fillWidth: true; Layout.preferredWidth: 1; implicitHeight: Shared.DesktopStyle.tileHeight
                z: root.dragging === modelData ? 10 : 0
                Tile {
                    id: tile
                    property string actionId: slot.modelData
                    width: slot.width; height: slot.height
                    title: root.meta(actionId).title; glyph: root.meta(actionId).glyph
                    subtitle: root.editing ? "Drag to reorder" : root.subtitle(actionId)
                    checked: !root.editing && root.checked(actionId)
                    enabled: root.editing || (!DesktopData.busy && (actionId !== "bluetooth" || !!Bluetooth.defaultAdapter))
                    hasDetail: !root.editing && root.detailPage(actionId) !== ""
                    onClicked: if (!root.editing) root.invoke(actionId)
                    onDetail: root.openSettings(root.detailPage(actionId))
                }
                MouseArea {
                    id: dragger; visible: root.editing
                    x: tile.x; y: tile.y; width: tile.width; height: tile.height
                    preventStealing: true; cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    property point start
                    onPressed: m => start = mapToItem(root, m.x, m.y)
                    onPositionChanged: m => {
                        if (!pressed) return
                        const p = mapToItem(root, m.x, m.y)
                        if (Math.hypot(p.x - start.x, p.y - start.y) > 6) root.dragging = slot.modelData
                        if (root.dragging) { tile.x = p.x - start.x; tile.y = p.y - start.y }
                    }
                    onReleased: m => { if (root.dragging) root.finish(slot.modelData, mapToItem(root, m.x, m.y)); tile.x = 0; tile.y = 0 }
                    onCanceled: { root.dragging = ""; tile.x = 0; tile.y = 0 }
                }
            }
        }
    }
    UiLabel { visible: root.editing; text: "Drag a tile to reorder. Select below what the card shows."; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall; Layout.fillWidth: true }
    Flow {
        visible: root.editing; Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
        Repeater {
            model: root.catalog
            UiButton {
                required property var modelData
                size: "small"
                text: modelData.title; glyph: modelData.glyph; selected: ShellPrefs.favorites.includes(modelData.id)
                onClicked: ShellPrefs.toggleFavorite(modelData.id)
            }
        }
    }
}
