pragma Singleton
import QtQml
import Quickshell
import Quickshell.Hyprland
import "PopupLogic.js" as Popup

Singleton {
    id: root
    property var current: null
    readonly property bool passiveCardOpen: Popup.passive(current)

    Connections {
        target: Hyprland
        enabled: root.passiveCardOpen
        function onRawEvent(event) {
            if (event.name === "custom" && event.data === "oninix-dismiss-passive-card") root.close()
        }
    }

    function claim(card, explicit) {
        if (!Popup.mayClaim(current, card, explicit)) return false
        if (current && current !== card) current.retire()
        current = card
        return true
    }
    function close() { if (current) current.dismiss(); current = null }
    function barPressed(source) { if (Popup.barPressCloses(current, source)) current.dismiss() }
}
