.pragma library

var LEGACY_FILE_MANAGER = "org.kde.dolphin"
var FILE_MANAGER = "dev.noctalia.luciole"

function migrateFileManager(ids, apps) {
    if (!Array.isArray(ids) || !apps) return ids
    var at = ids.indexOf(LEGACY_FILE_MANAGER)
    if (at === -1 || apps[LEGACY_FILE_MANAGER] || !apps[FILE_MANAGER]) return ids
    var out = []
    for (var i = 0; i < ids.length; i++) {
        var id = i === at ? FILE_MANAGER : ids[i]
        if (id === LEGACY_FILE_MANAGER) continue
        if (out.indexOf(id) === -1) out.push(id)
    }
    return out
}
