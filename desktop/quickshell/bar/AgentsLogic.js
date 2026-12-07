.pragma library

var providers = [{id: "claude", name: "Claude"}, {id: "codex", name: "Codex"}]

function readStatus(text) {
    try {
        const data = JSON.parse(text)
        if (!providers.some(p => p.id === data.agent)) return null
        if (!providers.every(p => typeof data[p.id]?.installed === "boolean" && typeof data[p.id]?.signedIn === "boolean")) return null
        return {agent: data.agent, accounts: providers.map(p => Object.assign({}, p, data[p.id]))}
    } catch (_) { return null }
}

function accountStatus(account) {
    return !account.installed ? "Not installed" : account.signedIn ? "Signed in" : "Not signed in"
}

function needsConfirm(account) {
    return account.installed && (account.id === "codex" || account.signedIn)
}

function quotaWindows(providers, id) {
    const provider = providers.find(p => p.id === id)
    if (!provider || provider.stale || !Array.isArray(provider.windows)) return []
    return provider.windows.filter(w => Number.isFinite(w.usedPercent) && w.usedPercent >= 0)
}
