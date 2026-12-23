pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

// Waiting updates stay quiet. The full count and actions live in the card.
StatusChip {
    id: chip
    required property var barWindow
    property bool compact: false
    property bool detailed: false
    readonly property var updates: Shared.UpdatesData
    readonly property string level: updates.level
    readonly property bool warning: level === "error" || level === "unverified" || (updates.unreachable || []).length > 0
    glyph: "\u{F06B0}"
    readonly property string indicator: level === "stale" || level === "unverified" || level === "uninspectable" ? "?"
        : level === "older" ? "\u2193" : level === "checking" ? "…" : ""
    value: compact || barWindow?.vertical ? "" : detailed
        ? (widget?.definition?.name || "Updates") + (indicator ? " " + indicator : "") : indicator
    maximumLabelWidth: Shared.DesktopStyle.px(160)
    valueColor: Colors.muted
    tint: updates.effectiveLevel === "due" ? Colors.statusUrgent : "transparent"
    badge: warning ? Colors.statusWarning : "transparent"
    Accessible.name: "System updates " + updates.summary
    toolTip: updatesPopup.opened ? "" : updates.summary || "System updates"
    onClicked: updatesPopup.togglePinned()
    BarPopup {
        id: updatesPopup
        anchorItem: chip
        barWindow: chip.barWindow
        above: chip.barWindow.edge === "bottom"
        cardWidth: Shared.DesktopStyle.cardWide
        triggerHovered: chip.hovered
        UpdatesCard {
            Layout.fillWidth: true
            maxHeight: (chip.barWindow.screen ? chip.barWindow.screen.height : Shared.DesktopStyle.px(1080)) * 0.6
        }
    }
}
