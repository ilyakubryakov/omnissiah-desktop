pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "DockLogic.js" as Dock

Singleton {
    id: root
    property string style: "flat"
    readonly property var presets: [
        { id: "flat", name: "Full panel", detail: "Continuous · edge to edge" },
        { id: "islands", name: "Islands", detail: "Separate groups · clear backdrop" }
    ]
    readonly property int barHeight: typeof ShellLayout.state.panelHeight === "number" ? Math.max(28, Math.min(56, ShellLayout.state.panelHeight)) : (Shared.DesktopStyle.comfortable ? 40 : 36)
    readonly property int widthPercent: typeof ShellLayout.state.panelWidth === "number" ? Math.max(60, Math.min(100, ShellLayout.state.panelWidth)) : 100
    function sideGapFor(screenWidth) {
        const width = Math.max(Math.min(screenWidth, 1100), screenWidth * widthPercent / 100)
        return Math.round((screenWidth - width) / 2)
    }
    readonly property int outerGap: 0
    readonly property int topChromeHeight: ShellLayout.isDock
        ? Dock.topBarGeometry(ShellLayout.dockBarHeight, ShellLayout.dockBarStyle, n => Shared.DesktopStyle.px(n)).clearance
        : ShellLayout.isPlasma
            ? (ShellLayout.plasmaEdge === "top" ? ShellLayout.dockEdgeClearanceFor(Shared.Screens.main ? Shared.Screens.main.name : "", "top") : 0)
            : ShellLayout.isBeos
                ? (ShellLayout.beosEdge === "top" ? ShellLayout.dockEdgeClearanceFor(Shared.Screens.main ? Shared.Screens.main.name : "", "top") : 0)
                : barHeight + outerGap
    readonly property int bottomChromeHeight: ShellLayout.isDock
        ? (ShellLayout.dockPosition === "bottom"
            ? Math.max(Shared.DesktopStyle.px(10), ShellLayout.dockClearanceFor(Shared.Screens.main ? Shared.Screens.main.name : "")) : 0)
        : ShellLayout.isPlasma
            ? (ShellLayout.plasmaEdge === "bottom" ? ShellLayout.dockClearanceFor(Shared.Screens.main ? Shared.Screens.main.name : "") : 0)
            : ShellLayout.isBeos
                ? (ShellLayout.beosEdge === "bottom" ? ShellLayout.dockClearanceFor(Shared.Screens.main ? Shared.Screens.main.name : "") : 0)
                : barHeight + outerGap
    readonly property int osdInset: bottomChromeHeight + Shared.DesktopStyle.px(20)
    readonly property bool customCorners: typeof ShellLayout.state.panelRadius === "number"
    property bool missing: false
    Timer { interval: 2000; running: root.missing; repeat: true; onTriggered: store.reload() }
    readonly property bool squareBackgrounds: Shared.DesktopStyle.panelBackgroundsSquare
    readonly property int cornerRadius: squareBackgrounds ? 0 : Math.min(barHeight / 2, customCorners ? Math.max(0, Math.min(24, ShellLayout.state.panelRadius)) : style === "islands" ? 12 : 0)
    FileView {
        id: store
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/theme/panels.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            root.missing = false
            try {
                const next = JSON.parse(text()).style
                root.style = root.presets.some(p => p.id === next) ? next : "flat"
            } catch (_) { root.style = "flat" }
        }
        onLoadFailed: { root.missing = true; root.style = "flat" }
    }
}
