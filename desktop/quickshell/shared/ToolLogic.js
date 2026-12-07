function visibleToolGroups(groups, mode) {
    return groups.map(group => Object.assign({}, group, {tiles: group.tiles.filter(tile => !tile.mode || tile.mode === mode)}))
        .filter(group => group.tiles.length > 0)
}

function toolGroupRows(group) {
    return 1 + group.tiles.reduce((sum, tile) => sum + (tile.rows || 1), 0)
}

function toolColumns(groups, count) {
    if (count < 2 || groups.length < 2) return groups.length ? [groups] : []
    const rows = groups.map(toolGroupRows)
    const total = rows.reduce((sum, value) => sum + value, 0)
    let best = 1, bestHeight = Infinity, left = 0
    for (let split = 1; split < groups.length; split++) {
        left += rows[split - 1]
        const height = Math.max(left, total - left)
        if (height < bestHeight) { best = split; bestHeight = height }
    }
    return [groups.slice(0, best), groups.slice(best)]
}
