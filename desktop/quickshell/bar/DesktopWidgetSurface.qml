pragma ComponentBehavior: Bound
import QtQuick
import "../shared" as Shared

// One surface for automatic, hand-positioned and preview widgets.
Rectangle {
    id: card
    required property string kind
    required property var draft
    required property color tint
    readonly property var options: draft.cards[kind] || {}
    readonly property int design: Shared.DesktopStyle.px(368)
    readonly property string material: options.surface || (draft.frame === "open" ? "clear" : draft.frame)
    readonly property bool clear: material === "clear"
    readonly property color base: material === "solid" ? Colors.background
        : material === "tinted" ? Colors.mix(Colors.background, Colors.accent, 0.18) : tint
    color: clear ? "transparent" : Qt.alpha(base, material === "solid" ? 1 : (options.opacity ?? draft.opacity) / 100)
    readonly property int corner: Shared.DesktopStyle.px(options.radius ?? draft.radius)
    radius: corner * Math.min(design, width) / design
    border.color: Qt.alpha(Colors.foreground, 0.13)
    border.width: clear ? 0 : Shared.DesktopStyle.stroke
}
