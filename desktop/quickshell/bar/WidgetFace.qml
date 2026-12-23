pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "WidgetLogic.js" as Widgets

// A single live widget can move between a panel and its overflow window.
Item {
    id: face
    required property string token
    required property var bar
    readonly property var definition: ShellPrefs.widgetLibrary[token] ?? null
    readonly property bool urgent: !!WidgetData.alerts[token]
    readonly property var meta: Widgets.meta(token, ShellPrefs.widgetLibrary)
    readonly property string alertLabel: {
        if (!urgent) return ""
        const rule = WidgetData.spec(token)
        const sample = WidgetData.reading(rule.source)
        if (sample.value === null || Widgets.sources[rule.source]?.[3] === 1) return "Critical · " + meta.title
        return "Critical · " + Widgets.sources[rule.source][0] + " " + sample.value + sample.unit
    }
    property Item outlet: null
    property Item popupAnchor: null
    property bool compact: false
    property bool detailed: false
    property real trayLimit: 0
    readonly property bool iconOnly: compact || !!bar?.vertical
    readonly property bool showName: detailed && !iconOnly
    readonly property bool shown: !!content.item && (content.item.shown ?? true)
    visible: shown
    implicitWidth: Math.ceil(content.item?.implicitWidth ?? 0)
    implicitHeight: Math.ceil(content.item?.implicitHeight ?? 0)

    function activate() {
        if (shown) content.item.activate()
    }

    Loader {
        id: content
        readonly property Item panelWidget: face
        readonly property Item panelPopupAnchor: face.popupAnchor
        parent: face.outlet || face
        height: face.outlet ? face.outlet.height : face.height
        sourceComponent: {
            if (face.token.startsWith("w_")) return custom
            switch (face.token) {
            case "care": case "updates": case "resources": case "weather":
                return pinned
            case "ai": return quotas
            case "power": return session
            case "tray": case "network": case "battery": case "draw": case "displays":
            case "recording": case "awake": case "capture":
            case "microphone": case "notifications": case "volume":
            case "notebook": case "controls": return applet
            default: return null
            }
        }
    }

    Component {
        id: custom
        Seg {
            id: chip
            readonly property var sample: WidgetData.reading(face.definition?.source)
            readonly property string valueText: sample.value === null ? "Unavailable"
                : face.definition?.source === "updates" ? (sample.value ? "Due" : "Not due")
                : Widgets.sources[face.definition?.source]?.[3] === 1 ? sample.value ? "Failure" : "OK"
                : Math.round(sample.value * 10) / 10 + sample.unit
            glyph: face.meta.glyph
            label: face.iconOnly ? "" : (face.showName ? face.meta.title + " " : "") + valueText
            maximumLabelWidth: Shared.DesktopStyle.px(160)
            toolTip: details.opened ? "" : face.meta.title + " · " + valueText
            onClicked: details.togglePinned()
            function edit() {
                PopupState.close()
                WidgetData.editId = face.token
                face.bar.openPanel("widgetLibrary")
            }
            onRightClicked: edit()
            BarPopup {
                id: details
                anchorItem: chip
                barWindow: face.bar
                triggerHovered: chip.hovered
                cardWidth: Shared.DesktopStyle.cardNarrow
                WidgetMetric {
                    Layout.fillWidth: true
                    spec: face.definition
                    critical: face.urgent
                }
                UiButton {
                    text: "Edit widget"
                    glyph: "\u{F03EB}"
                    size: "small"
                    onClicked: chip.edit()
                }
            }
        }
    }
    Component {
        id: applet
        BarApplet {
            token: face.token
            bar: face.bar
            compact: face.iconOnly
            detailed: face.showName
            trayLimit: face.trayLimit
        }
    }
    Component {
        id: pinned
        HubPinnedChips {
            token: face.token
            barWindow: face.bar
            compact: face.iconOnly
            detailed: face.showName
        }
    }
    Component {
        id: quotas
        IdleBriefing {
            barWindow: face.bar
            showAi: true
            compact: face.iconOnly
            detailed: face.showName
        }
    }
    Component {
        id: session
        Seg {
            id: power
            glyph: "\u{F0425}"
            label: face.showName ? "Power" : ""
            toolTip: popup.opened ? "" : "Lock, sleep, restart or shut down"
            onClicked: popup.togglePinned()
            BarPopup {
                id: popup
                anchorItem: power
                barWindow: face.bar
                cardWidth: Shared.DesktopStyle.cardDefault
                PowerMenu { Layout.fillWidth: true; active: popup.opened; onDone: popup.dismiss() }
            }
        }
    }
}
