.pragma library

var providers = [{id: "claude", name: "Claude Code"}, {id: "codex", name: "Codex"}]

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
        const valid = typeof data.installed === "boolean" && typeof data.instructions === "boolean"
            && typeof data.notes === "string" && typeof data.notesExist === "boolean"
        return valid ? {installed: data.installed, instructions: data.instructions, notes: data.notes, notesExist: data.notesExist} : null
    } catch (_) { return null }
}

function harnessNotes(harness) {
    return harness.notesExist ? harness.notes : harness.notes + " (created at next login)"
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

function quotaWindows(providers, id, now) {
    const provider = providers.find(p => p.id === id)
    if (!provider || provider.stale || !Array.isArray(provider.windows)) return []
    return provider.windows.filter(w => Number.isFinite(w.usedPercent) && w.usedPercent >= 0
        && (!w.resetsAt || w.resetsAt > now))
}
