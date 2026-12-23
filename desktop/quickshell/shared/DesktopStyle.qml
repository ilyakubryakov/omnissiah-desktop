pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "UiMetricsDefaults.js" as MetricDefaults
import "RadiusLogic.js" as Radius

Singleton {
    id: root
    property var preferences: ({})
    readonly property bool comfortable: preferences.density === "comfortable"
    property var metrics: MetricDefaults.values
    property var liveMetrics: null
    readonly property var radii: Radius.radii(liveMetrics, preferences, MetricDefaults.values)
    readonly property bool unified: metrics.unified === true
    readonly property string fontFamily: metrics.font_family
    readonly property int fontSize: metrics.text_px
    readonly property int buttonFontSize: metrics.button_text_px
    readonly property int comboFontSize: metrics.combo_text_px
    function px(n) { return Math.max(1, Math.round(n * metrics.text_px / 15)) }
    readonly property int controlHeight: comfortable ? metrics.control_height_comfortable : metrics.control_height
    readonly property int focusWidth: metrics.focus_width
    readonly property int spaceUnit: metrics.space_unit
    readonly property int controlPadding: metrics.padding_x
    readonly property int cardPadding: metrics.card_padding
    readonly property int cardSpacing: metrics.card_spacing
    property bool fullscreen: false
    readonly property bool motion: ["subtle", "smooth"].includes(preferences.motion) && !fullscreen
    readonly property int touchTarget: Math.max(44, px(44))
    readonly property int radiusSmall: radii.soft_small
    readonly property int radiusControl: radii.soft_control
    readonly property int radiusCard: radii.soft_card
    readonly property int radiusWindow: radii.soft_panel
    readonly property int radiusBadge: Math.min(radiusSmall, px(6))
    readonly property int radiusCombo: unified ? radiusControl : metrics.combo_radius
    readonly property int radiusRow: unified ? radiusSmall : metrics.row_radius
    readonly property int radiusMenu: unified ? radiusCard : metrics.popup_radius
    readonly property int radiusPanel: Math.min(radii.panel_small, px(6))
    readonly property int radiusPanelControl: radii.panel_control
    readonly property int radiusPanelSurface: radii.panel_panel
    readonly property bool panelBackgroundsSquare: Radius.backgroundsSquare(preferences)
    readonly property bool panelCornersSquare: radii.panel_panel === 0
    readonly property int spacing: spaceUnit * (comfortable ? 4 : 3)
    readonly property int gapHair: px(spaceUnit / 2)
    readonly property int space1: px(spaceUnit)
    readonly property int space2: px(spaceUnit * 2)
    readonly property int space3: px(spaceUnit * 3)
    readonly property int space4: px(spaceUnit * 4)
    readonly property int space6: px(spaceUnit * 6)
    readonly property int space8: px(spaceUnit * 8)
    readonly property int controlHeightSmall: metrics.control_min_height + (comfortable ? spaceUnit : 0)
    readonly property int tileHeight: px(56)
    readonly property int rowHeight: px(40)
    readonly property int iconSmall: px(16)
    readonly property int iconMedium: px(20)
    readonly property int iconLarge: px(24)
    readonly property int iconHero: px(32)
    readonly property int stroke: metrics.border_width
    // A rounded window can lose its trailing edge if Qt rounds the stroke
    // down while the surface rounds up. Use with border.pixelAligned: false.
    function windowStroke(screenName, ratio) {
        const output = Hyprland.monitors.values.find(m => m.name === screenName)
        const scale = output?.lastIpcObject?.scale || ratio || 1
        return Math.ceil(stroke * scale) / scale
    }
    readonly property real disabledOpacity: 0.45
    readonly property int textMicro: px(10)
    readonly property int textCaption: px(11)
    readonly property int textSmall: px(12)
    readonly property int textLabel: px(13)
    readonly property int textTitle: px(16)
    readonly property int textHeadline: px(20)
    readonly property int cardNarrow: px(320)
    readonly property int cardDefault: px(420)
    readonly property int cardWide: px(560)
    readonly property bool smooth: preferences.motion === "smooth"
    readonly property int fast: motion ? (smooth ? 160 : 120) : 0
    readonly property int normal: motion ? (smooth ? 300 : 220) : 0
    readonly property int slow: motion ? (smooth ? 400 : 320) : 0
    readonly property int popupIn: motion ? 180 : 0
    readonly property int popupOut: motion ? 120 : 0
    readonly property int morph: motion ? 220 : 0
    readonly property int reflow: motion ? 200 : 0
    readonly property int toastIn: motion ? 250 : 0
    readonly property int toastOut: motion ? 200 : 0
    readonly property int hover: motion ? 60 : 0
    readonly property int control: motion ? 120 : 0
    readonly property int glide: motion ? 140 : 0
    readonly property int press: motion ? 160 : 0
    readonly property int cover: motion ? 420 : 0
    readonly property real pressScale: 0.97
    readonly property var easeOut: [0.23, 1, 0.32, 1, 1, 1]
    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/ui-metrics.json"
        watchChanges: true; printErrors: false
        onFileChanged: reload()
        onLoaded: {
            try {
                const live = JSON.parse(text())
                root.metrics = Object.assign({}, MetricDefaults.values, live)
                root.liveMetrics = live
            } catch (_) { root.metrics = MetricDefaults.values; root.liveMetrics = null }
        }
        onLoadFailed: { root.metrics = MetricDefaults.values; root.liveMetrics = null }
    }
    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/desktop.conf"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            const next = {}
            for (const line of text().split("\n")) {
                const eq = line.indexOf("=")
                if (eq > 0) next[line.slice(0, eq)] = line.slice(eq + 1)
            }
            root.preferences = next
        }
        onLoadFailed: root.preferences = ({})
    }
}
