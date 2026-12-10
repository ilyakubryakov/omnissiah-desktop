pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "AgentsLogic.js" as Logic

ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.space6
    property var status: null
    property string error: ""
    property string pending: ""
    property string confirm: ""
    readonly property var accounts: status?.accounts || []
    property var models: null
    property var harness: null

    function refresh() {
        if (!reader.running && !writer.running) reader.running = true
        if (!localRead.running) localRead.running = true
        if (!harnessRead.running) harnessRead.running = true
    }
    function login(id) {
        if (id !== "agy" && id !== "claude" && id !== "codex") return
        confirm = ""
        DesktopData.act("agent-login", [id])
    }
    function choose(id) {
        if (writer.running || reader.running || pending || id === status?.agent) return
        pending = id
        error = ""
        writer.running = true
    }
    Component.onCompleted: {
        refresh()
        PanelBriefing.watch("ai", root, true)
    }
    Component.onDestruction: PanelBriefing.watch("ai", root, false)

    Process {
        id: reader
        command: [DesktopData.helper, "data", "agents"]
        stdout: StdioCollector { id: statusReply }
        onExited: code => {
            const next = code === 0 ? Logic.readStatus(statusReply.text) : null
            if (next) root.status = next
            if (!next) root.error = "Could not read agent status."
            else if (root.pending && root.pending !== next.agent) root.error = "The default agent did not change."
            else root.error = ""
            root.pending = ""
        }
    }
    Process {
        id: writer
        command: [DesktopData.helper, "agent-default", root.pending]
        onExited: code => {
            if (code !== 0) {
                root.pending = ""
                root.error = "Could not change the default agent."
            } else Qt.callLater(root.refresh)
        }
    }

    Process {
        id: localRead
        command: [DesktopData.helper, "data", "agent-budget"]
        stdout: StdioCollector { id: localReply }
        onExited: code => root.models = code === 0 ? Logic.localModels(localReply.text) : null
    }

    Process {
        id: harnessRead
        command: [DesktopData.helper, "data", "agents-harness"]
        stdout: StdioCollector { id: harnessReply }
        onExited: code => root.harness = code === 0 ? Logic.readHarness(harnessReply.text) : null
    }

    SettingsGroup {
        title: "Accounts"
        footer: root.error || "After finishing sign-in in the terminal, select Check again."
        Repeater {
            model: root.accounts
            SettingsRow {
                id: account
                required property var modelData
                title: modelData.name
                subtitle: Logic.accountStatus(modelData)
                UiButton {
                    text: root.confirm === account.modelData.id ? "Confirm sign-in"
                        : account.modelData.signedIn ? "Sign in again…" : "Sign in…"
                    enabled: account.modelData.installed
                    onClicked: {
                        const id = account.modelData.id
                        if (root.confirm === id || !Logic.needsConfirm(account.modelData)) root.login(id)
                        else root.confirm = id
                    }
                }
                UiButton {
                    visible: root.confirm === account.modelData.id
                    text: "Cancel"
                    onClicked: root.confirm = ""
                }
            }
        }
        SettingsRow {
            title: "Account status"
            UiButton {
                text: reader.running ? "Checking…" : "Check again"
                enabled: !reader.running && !writer.running
                onClicked: root.refresh()
            }
        }
    }
    SettingsGroup {
        title: "Default agent"
        footer: "The machine spirit uses this agent for system changes."
        SettingsRow {
            title: "Machine spirit"
            Segmented {
                model: root.accounts.filter(account => account.installed).map(account => ({id: account.id, title: account.name}))
                current: root.status?.agent || ""
                enabled: !reader.running && !writer.running && root.pending === ""
                onChosen: id => root.choose(id)
            }
        }
    }
    SettingsGroup {
        title: "Panel AI chip"
        footer: "Choose which subscription quotas appear on the bar and which limit window they show."
        SettingsRow {
            title: "Panel quota window"
            Segmented {
                model: [{ id: "short", title: "5h" }, { id: "long", title: "7d" }, { id: "max", title: "Fullest" }]
                current: ShellPrefs.aiChip.window
                onChosen: id => { if (id !== current) ShellPrefs.setAiChip({ window: id }) }
            }
        }
        Repeater {
            model: PanelBriefing.chipProviders
            SettingsRow {
                id: chipSub
                required property var modelData
                readonly property bool pinned: ShellPrefs.aiChip.pinned.includes(modelData.id)
                title: modelData.label
                subtitle: pinned ? "Shown on the panel chip" : "Hidden from the panel chip"
                UiSwitch {
                    name: "Pin " + chipSub.modelData.label + " to panel"
                    checked: chipSub.pinned
                    onToggled: on => {
                        const cur = ShellPrefs.aiChip.pinned || []
                        const next = on ? (cur.includes(chipSub.modelData.id) ? cur : cur.concat([chipSub.modelData.id]))
                            : cur.filter(id => id !== chipSub.modelData.id)
                        ShellPrefs.setAiChip({ pinned: next })
                    }
                }
            }
        }
    }
    SettingsGroup {
        title: "Budget"
        footer: "Usage is read from existing sign-ins. Unavailable or stale data is not treated as zero."
        Repeater {
            model: root.accounts.filter(account => account.installed)
            SettingsRow {
                id: budget
                required property var modelData
                readonly property var windows: Logic.quotaWindows(PanelBriefing.usage, modelData.id, PanelBriefing.clock)
                title: modelData.name
                subtitle: windows.length ? windows.map(w => PanelBriefing.period(w.windowMinutes) + " · " + Math.round(w.usedPercent) + "% used").join("  /  ")
                    : PanelBriefing.provider(Logic.usageId(modelData.id)).error || "Usage unavailable"
                StatMeter {
                    visible: budget.windows.length > 0
                    label: "Used"
                    value: budget.windows.reduce((maximum, window) => Math.max(maximum, window.usedPercent), 0)
                    tone: value >= 95 ? Colors.statusUrgent : value >= 80 ? Colors.statusWarning : Colors.accent
                }
            }
        }
    }
    SettingsGroup {
        title: "Local models"
        SettingsRow {
            title: "Ollama"
            subtitle: root.models === null ? "Local model status unavailable"
                : root.models.length ? root.models.join(", ") : "No local models installed"
        }
    }
    SettingsGroup {
        title: "Agent harness"
        visible: root.harness !== null && (root.harness.installed || root.harness.references || root.harness.claude || root.harness.codex)
        footer: "The notes folder is read from the Fleetwright config. Run agent in a terminal to start or reattach a session."
        SettingsRow {
            title: "Fleetwright"
            subtitle: root.harness?.installed ? "Installed" : "Not installed"
        }
        SettingsRow {
            title: "Claude Code instructions"
            subtitle: root.harness ? Logic.harnessInstructions(root.harness, "claude") : ""
        }
        SettingsRow {
            title: "Codex instructions"
            subtitle: root.harness ? Logic.harnessInstructions(root.harness, "codex") : ""
        }
        SettingsRow {
            title: "Reference pages"
            subtitle: root.harness ? Logic.harnessReferences(root.harness) : ""
        }
        SettingsRow {
            title: "Notes folder"
            subtitle: root.harness ? Logic.harnessNotes(root.harness) : ""
        }
    }
}
