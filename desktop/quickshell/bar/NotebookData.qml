pragma ComponentBehavior: Bound
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    property bool opened: false
    property bool ready: false
    property bool startSync: false
    property string syncMessage: ""
    property string vault: ""
    property bool available: false
    property var notes: []
    property var jobs: []
    property var note: ({})
    property string title: ""
    property string body: ""
    property string query: ""
    property string error: ""
    property string saveState: ""
    property bool dirty: false
    property bool conflict: false
    property bool unconfirmed: false
    readonly property string uncertainSave: "Save unconfirmed. Check Quick Notes before saving a copy."
    property bool saving: false
    property bool loading: false
    property int generation: 0
    property int sequence: 0
    property var pending: ({})
    property var outbox: []
    property string nextNote: ""
    property string externalId: ""
    function openExternal() {
        externalId = ""
        if (!note.url || deleting || loading) return
        if (conflict) { error = "Save a copy or reload before opening in Obsidian."; return }
        if (dirty || saving) {
            externalId = note.id
            save(false)
            return
        }
        const hidden = Minimized.windows.filter(c => ["obsidian", "md.obsidian.obsidian"].includes((c["class"] || "").toLowerCase()))
        if (hidden.length === 1) Minimized.show(hidden[0])
        if (!Qt.openUrlExternally(note.url)) error = "Could not open this note in Obsidian."
    }
    property string expression: ""
    property string result: ""
    property string calcError: ""
    property var history: []
    property bool initialized: false
    signal noteLoaded()
    signal captureFailed(string message)
    property bool deleting: false
    signal noteDeleted(string id, string title, bool wasOpen)

    readonly property var tasks: {
        const out = [], lines = body.split("\n")
        for (let i = 0; i < lines.length; i++) {
            const m = lines[i].match(/^\s*[-*+] \[([ xX])\] (.*)$/)
            if (m) out.push({line: i, done: m[1] !== " ", text: m[2]})
        }
        return out
    }
    function toggleTask(index) {
        if (conflict || loading || deleting) return
        const lines = body.split("\n")
        const line = lines[index]
        if (line === undefined) return
        const m = line.match(/^(\s*[-*+] \[)([ xX])(\] .*)$/)
        if (!m) return
        lines[index] = m[1] + (m[2] === " " ? "x" : " ") + m[3]
        edit(title, lines.join("\n")); noteLoaded()
    }
    function capture(text) {
        const clean = text.replace(/\s+$/, "")
        if (!clean.trim()) { captureFailed("Select some text first."); return false }
        if (loading || conflict || deleting) { captureFailed("Finish the open note first."); return false }
        if (!note.id && !title.trim() && !body.trim())
            title = "Captured " + Qt.formatDateTime(new Date(), "yyyy-MM-dd HH:mm")
        edit(title, body.trim() ? body.replace(/\s+$/, "") + "\n\n" + clean + "\n" : clean + "\n")
        noteLoaded()
        return true
    }

    function call(value) {
        if (value.op === "vault") loading = true
        value.requestId = ++sequence
        pending[value.requestId] = Object.assign({}, value, {generation: generation})
        const line = JSON.stringify(value) + "\n"
        if (ready) backend.write(line)
        else outbox = outbox.concat([line])
    }
    function refresh() {
        call({op:"status"})
    }
    function adopt(value) {
        externalId = ""
        note = value; title = value.title || ""; body = value.body || ""
        dirty = false; conflict = false; unconfirmed = false; saveState = value.id ? "Saved in Obsidian" : "Start typing to create a note"
        generation++; noteLoaded()
    }
    function edit(newTitle, newBody) {
        externalId = ""
        title = newTitle; body = newBody; dirty = true; generation++
        saveState = conflict ? "Saving local draft…" : "Saving…"
        autosave.restart()
    }
    function save(copy) {
        if (saving || loading || (!copy && !dirty)) return
        if (!copy && conflict) {
            autosave.stop()
            call({op:"draft", unconfirmed:unconfirmed, id:note.id || "", revision:note.revision || "", title:title, body:body})
            return
        }
        if (!note.id && !title.trim() && !body.trim()) { dirty = false; return }
        saving = true
        call({op:copy || !note.id ? "new" : "save", id:note.id || "", revision:note.revision || "", title:title, body:body})
    }
    // Deleting is refused while this note still holds text the vault has not accepted.
    function deleteBlocker(id) {
        if (!id) return "Open a saved note first."
        if (!ready || !available) return "Notebook is not connected to the vault."
        if (deleting) return "Another note is being moved to Trash."
        if (saving || loading) return "Wait for the note to finish saving."
        if (note.id === id && (dirty || conflict)) return "Save a copy or reload this note before deleting it."
        return ""
    }
    function canDelete(id) { return deleteBlocker(id) === "" }
    // `revision` is the version the confirmation showed; the backend refuses any other.
    function remove(id, revision) {
        const blocker = deleteBlocker(id)
        if (blocker) { error = blocker; return false }
        deleting = true
        call({op:"delete", id:id, revision:revision || ""})
        return true
    }
    function select(id) {
        externalId = ""
        if (deleting) return
        if (saving || dirty) { nextNote = id; save(false); return }
        if (id === "new") adopt({})
        else { loading = true; call({op:"read", id:id}) }
    }
    function reloadNote() {
        if (!note.id || loading || saving) return
        // Flush the latest conflict draft before attempting a destructive reload.
        // A missing original must leave all local edits recoverable.
        if (dirty && conflict) save(false)
        loading = true
        call({op:"reload", id:note.id})
    }
    function calculate() {
        calcError = ""
        if (expression.trim()) call({op:"calculate", expression:expression})
    }
    function handle(response) {
        const request = pending[response.requestId]
        if (!request) return
        delete pending[response.requestId]
        const writing = request.op === "save" || request.op === "new"
        if (request.background && (loading || saving || deleting || dirty || conflict || request.generation !== generation)) return
        if (request.op === "draft") {
            if (request.generation === generation && conflict && !saving)
                saveState = response.ok ? (unconfirmed ? uncertainSave : "Draft kept locally")
                    : "Unsaved. Copy this text before closing."
            return
        }
        if (writing) saving = false
        if (["read", "reload", "vault"].includes(request.op)) loading = false
        if (request.op === "reload" && dirty && request.generation !== generation) autosave.restart()
        if (request.op === "delete") deleting = false
        if (!response.ok) {
            if (request.op === "calculate") { calcError = response.message; result = ""; return }
            // A read that started before the note was replaced or deleted has nothing to report.
            if (request.op === "read" && request.generation !== generation) return
            if (request.background && response.code === "missing" && request.id === note.id) {
                adopt({})
                call({op:"list", query:query})
            }
            if (request.background && error) return
            error = response.message || "The action failed."
            if (writing) {
                externalId = ""; nextNote = ""
                conflict = true
                if (request.generation !== generation) autosave.restart()
                saveState = response.draftSaved && request.generation === generation
                    ? "Draft kept locally" : "Unsaved. Copy this text before closing."
            }
            if (request.op === "delete") {
                if (available) call({op:"list", query:query})
                if (response.code === "conflict" && request.id === note.id && !dirty && !saving) call({op:"read", id:note.id, background:true})
            }
            return
        }
        const value = response.data
        if (request.op === "status") {
            vault = value.vault; available = value.available; jobs = value.jobs || []
            if (!initialized) {
                initialized = true
                if (value.draft && (value.draft.body || value.draft.title)) {
                    note = value.draft; title = value.draft.title; body = value.draft.body
                    dirty = true; conflict = true; unconfirmed = value.draft.unconfirmed === true
                    saveState = unconfirmed ? uncertainSave : "Recovered draft"
                    error = "Recovered an unsaved draft. Save a copy, or reload the original."
                    noteLoaded()
                }
            }
            if (available && opened) call({op:"list", query:query})
            else if (!available) notes = []
        } else if (request.op === "list") {
            if (request.query === query) notes = value
        } else if (["read", "reload"].includes(request.op)) {
            if (request.generation === generation) {
                // Background refresh must not erase a rejected deletion warning.
                if (!request.background) error = ""
                if (value.id !== note.id || value.revision !== note.revision || conflict) adopt(value)
            }
        } else if (writing) {
            note = value; error = ""; conflict = false; unconfirmed = false
            if (request.generation === generation) {
                dirty = false; saveState = "Saved in Obsidian"
                if (!title.trim()) { title = value.title; noteLoaded() }
            } else { dirty = true; autosave.restart() }
            call({op:"list", query:query})
            if (!dirty && externalId && externalId === note.id && !nextNote) openExternal()
            if (!dirty && nextNote) { const id = nextNote; nextNote = ""; select(id) }
        } else if (request.op === "calculate") {
            if (request.expression === expression) { result = value; calcError = "" }
            history = [{expression:request.expression, result:value}].concat(history).slice(0, 8)
        } else if (request.op === "delete") {
            error = ""
            notes = notes.filter(item => item.id !== value.id)
            const wasOpen = note.id === value.id
            if (wasOpen && dirty) {
                // Text typed after the confirmation is never dropped with the note.
                note = ({}); conflict = true; generation++; saveState = "Unsaved. Save a copy before closing."
                error = "The note was moved to Trash. Save a copy to keep your newer edits."
            } else if (wasOpen) adopt({})
            noteDeleted(value.id, value.title || "", wasOpen)
            call({op:"list", query:query})
        } else if (request.op === "vault") {
            if (vault !== value.vault) { adopt({}); notes = [] }
            vault = value.vault; available = true; error = ""; refresh()
            call({op:"sync"})
        } else if (request.op === "sync") {
            startSync = value.enabled
            syncMessage = value.message
        } else if (["add", "done", "snooze", "pause", "resume"].includes(request.op)) {
            jobs = value; error = ""
        }
    }
    onOpenedChanged: {
        if (opened) { refresh(); call({op:"sync"}) }
        else { externalId = ""; save(false) }
    }
    onQueryChanged: search.restart()
    Process {
        id: backend
        command: ["oninix-notebook"]
        stdinEnabled: true
        running: true
        onStarted: {
            root.ready = true
            for (const line of root.outbox) write(line)
            root.outbox = []
            root.call({op:"status"})
            root.call({op:"sync"})
            if (root.dirty) autosave.restart()
        }
        stdout: SplitParser { onRead: line => {
            try { root.handle(JSON.parse(line)) } catch (_) { root.error = "Notebook response could not be read." }
        } }
        onExited: {
            root.externalId = ""
            if (root.saving) {
                // Publication may have succeeded. Never auto-replay a creation.
                root.conflict = true
                root.nextNote = ""
                root.unconfirmed = true
                root.saveState = root.uncertainSave
            }
            root.ready = false; root.saving = false; root.loading = false; root.deleting = false; root.pending = ({})
            root.error = "Notebook disconnected. Your text is still in the editor."
            reconnect.restart()
        }
    }
    Timer { id: reconnect; interval: 2000; onTriggered: backend.running = true }
    Timer { id: autosave; interval: 600; onTriggered: root.save(false) }
    Timer { id: search; interval: 180; onTriggered: { if (root.available) root.call({op:"list", query:root.query}) } }
    Timer { interval: 5000; running: root.opened; repeat: true; onTriggered: {
        root.refresh()
        if (root.note.id && !root.dirty && !root.saving && !root.deleting) root.call({op:"read", id:root.note.id, background:true})
    } }
}
