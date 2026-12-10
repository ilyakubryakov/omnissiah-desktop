.pragma library

var providers = [{id: "agy", name: "Antigravity"}, {id: "claude", name: "Claude Code"}, {id: "codex", name: "Codex"}]

function readStatus(text) {
    try {
        const data = JSON.parse(text), selected = data.default
        if (typeof selected !== "string" || (selected && !providers.some(p => p.id === selected))) return null
        if (!Array.isArray(data.accounts)) return null
        const accounts = providers.map(p => {
            const row = data.accounts.find(a => a && a.id === p.id)
            if (!row || typeof row.installed !== "boolean" || (row.signedIn !== null && typeof row.signedIn !== "boolean")) return null
            return Object.assign({}, p, {installed: row.installed, signedIn: row.signedIn, method: typeof row.method === "string" ? row.method : ""})
        })
        return accounts.every(Boolean) ? {agent: selected, accounts} : null
    } catch (_) { return null }
}

function readHarness(text) {
    try {
        const data = JSON.parse(text)
        const flags = ["installed", "references", "claude", "codex", "notesExist", "configInvalid"]
        if (!flags.every(key => typeof data[key] === "boolean") || typeof data.notes !== "string") return null
        return {installed: data.installed, references: data.references, claude: data.claude, codex: data.codex,
                notes: data.notes, notesExist: data.notesExist, configInvalid: data.configInvalid}
    } catch (_) { return null }
}

function harnessNotes(harness) {
    if (harness.configInvalid) return "The Fleetwright config is not valid. Fix it, then check again."
    return harness.notesExist ? harness.notes : harness.notes + " (not created yet)"
}

function harnessInstructions(harness, cli) {
    if (harness[cli]) return "Installed"
    return harness.installed ? "Off. Set oninix.agents.instructions.enable to true in settings.nix" : "Off"
}

function harnessReferences(harness) {
    return harness.references ? "Available in /etc/oninix/agents" : "Not installed"
}

function localModels(text) {
    try {
        const data = JSON.parse(text)
        if (!Array.isArray(data.local)) return null
        const row = data.local.find(node => node && node.node === "Ollama")
        return row?.status === "listed" && Array.isArray(row.listed) ? row.listed.filter(name => typeof name === "string") : null
    } catch (_) { return null }
}

function accountStatus(account) {
    if (!account.installed) return "Not installed"
    if (account.signedIn === null) return "Sign-in status unknown"
    if (!account.signedIn) return "Not signed in"
    return account.method ? "Signed in · " + account.method : "Signed in"
}

function needsConfirm(account) {
    return account.installed && (account.id === "codex" || account.signedIn !== false)
}

function usageId(id) {
    return id === "agy" ? "google" : id
}

function quotaWindows(providers, id, now) {
    const target = usageId(id)
    const provider = providers.find(p => p.id === target)
    if (!provider || provider.stale || !Array.isArray(provider.windows)) return []
    return provider.windows.filter(w => Number.isFinite(w.usedPercent) && w.usedPercent >= 0
        && (!w.resetsAt || w.resetsAt > now))
}
