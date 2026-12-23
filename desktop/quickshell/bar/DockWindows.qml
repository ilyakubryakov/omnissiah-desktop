pragma Singleton
import QtQuick
import Quickshell
import "DockLogic.js" as Dock

// One session-local order and set of labels for every display, including new outputs.
Singleton {
    property var ranks: ({ order: {}, sequence: 0 })
    property var model: ({ pinned: [], extra: [], tags: {} })
    readonly property var inputs: {
        if (!ShellLayout.isDock) return null
        const titles = {}
        if (ShellLayout.dockGrouping !== "grouped") {
            const apps = AppIcons.apps
            const index = Dock.classIndex(apps)
            for (const c of Hypr.clients) {
                if (!Dock.isDockClient(c)) continue
                const id = Dock.dockClientId(c, PinnedApps.visibleIds, apps, index)
                if (Dock.isTerminalApp(id, c, apps)) titles[c.address] = Hypr.title(c)
            }
        }
        return { clients: Hypr.clients, pinned: PinnedApps.visibleIds, apps: AppIcons.apps,
                 minimized: Minimized.order, running: ShellLayout.dockRunning,
                 grouping: ShellLayout.dockGrouping, titles: titles }
    }
    function refresh() {
        const input = inputs
        if (!input) return
        ranks = Dock.updateWindowOrder(ranks.order, ranks.sequence, input.clients)
        model = Dock.dockSlots(input.clients, input.pinned, input.apps, input.minimized,
            input.running, input.grouping, ranks.order, c => input.titles[c.address] || c.title, model.tags)
    }
    onInputsChanged: refresh()
    Component.onCompleted: refresh()
}
