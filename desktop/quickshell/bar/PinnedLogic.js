.pragma library

var FILE_MANAGER = "folio"
var OLD_MANAGERS = ["org.kde.dolphin", "dev.noctalia.luciole"]

function migrateFileManager(ids, apps) {
    if (!Array.isArray(ids) || !apps || !apps[FILE_MANAGER]) return ids
    const next = ids.map(id => OLD_MANAGERS.includes(id) && !apps[id] ? FILE_MANAGER : id)
    return Array.from(new Set(next))
}
