pragma Singleton
import QtQml
import Quickshell
import Quickshell.Hyprland
import "../shared" as Shared
import "PopupLogic.js" as Popup

Singleton {
    id: root
    property var current: null
    property var outgoing: null
    property bool instant: false
    signal panelPressed(var source)
    readonly property bool passiveCardOpen: current?.interactive && Popup.passive(current) || false

    Connections {
        target: Hyprland
        enabled: root.passiveCardOpen
        function onRawEvent(event) {
            if (event.name === "custom" && event.data === "oninix-dismiss-passive-card") root.close()
        }
    }

    function withoutMotion(action) {
        const previous = instant
        instant = true
        try { return action() } finally { instant = previous }
    }

    function panelAnchor(item) {
        for (let node = item; node; node = node.parent)
            if (node.panelPopupAnchor) return node.panelPopupAnchor
        return item
    }

    function section(card, anchor) {
        const bar = card.barWindow
        if (!bar) return null
        const frame = bar.mask?.item
        if (!frame) return bar.dockInput !== undefined ? bar : null
        let item = anchor
        while (item && item.parent !== frame) item = item.parent
        return item
    }

    function claim(card, explicit, targetSection) {
        if (!Popup.mayClaim(current, card, explicit)) return false
        if (current === card) return null
        const previous = current
        const sameSection = previous?.visible && targetSection
            && previous.popupSection === targetSection && previous.barWindow === card.barWindow
            && previous.screen === card.screen
        const drawn = !instant && Shared.DesktopStyle.morph && sameSection && previous.opened
            ? previous.drawnRect : null
        const from = drawn ? { x: drawn.x, y: drawn.y, width: drawn.width, height: drawn.height } : null
        const bridge = previous?.waitingForFrame ? outgoing : null
        if (bridge) {
            current = card
            previous.retire()
            if (bridge === card) {
                outgoing = null
                card.resumeHandoff()
                return null
            }
            if (from) return from
            outgoing = null
            if (instant) bridge.retire()
            else { bridge.dismiss(); bridge.yielding = false }
            return null
        }
        finishHandoff()
        if (previous) {
            if (instant || (sameSection && !previous.opened)) previous.retire()
            else if (from) {
                outgoing = previous
                previous.yielding = true
            } else previous.dismiss()
        }
        current = card
        return from
    }
    function finishHandoff(card) {
        if (card && current !== card) return
        const previous = outgoing
        outgoing = null
        if (previous) previous.retire()
    }
    function forgotten(card) {
        if (outgoing === card) outgoing = null
        if (current === card) { finishHandoff(); current = null }
    }
    function close() { finishHandoff(); if (current) current.dismiss(); current = null }
    function closeForScreen(screenName) {
        if (!screenName) return
        if (outgoing && (outgoing.screen?.name === screenName || outgoing.barWindow?.modelData?.name === screenName))
            finishHandoff()
        if (current && (current.screen?.name === screenName || current.barWindow?.modelData?.name === screenName)) {
            finishHandoff()
            current.dismiss()
            current = null
        }
    }
    function barPressed(source) {
        panelPressed(source)
        if (Popup.barPressCloses(current, source)) current.dismiss()
    }
}
