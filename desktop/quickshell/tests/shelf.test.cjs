const assert = require("node:assert/strict")
const fs = require("node:fs")
const path = require("node:path")
const { test } = require("node:test")
const vm = require("node:vm")
const shelf = require("../bar/ShelfLogic.js")

test("+ Text delegates clipboard reads to the shelf backend", () => {
    const source = fs.readFileSync(path.join(__dirname, "../bar/ShelfChip.qml"), "utf8")
    const click = source.match(/text: "\+ Text"[^]*?onClicked: ([^\n]+)/)[1]
    const calls = []
    const ui = vm.createContext({
        helper: "oninix-shelf", visible: true, session: 1, notice() {},
        action: { start(command, job, payload) { calls.push({ command, job, payload }) } }
    })
    vm.runInContext(source.match(/^    function run\([^\n]*\) \{[\s\S]*?^    \}/m)[0], ui)
    ui.root = { run: ui.run }
    vm.runInContext(click, ui)
    assert.equal(calls.length, 1)
    assert.deepEqual(Array.from(calls[0].command),
        ["timeout", "--kill-after=2s", "15s", "oninix-shelf", "add-text", "--from-clipboard", "--quiet"])
    assert.equal(calls[0].payload, undefined)
    assert.equal(calls[0].job.options.success, "Text added.")
    assert.doesNotMatch(source, /wl-paste|options\.clipboard/)
})

test("the watched view and CLI response yield the same ordered tiles", () => {
    const stack = { id: "s-1", members: ["new", "old"] }
    const loose = { id: "loose" }
    const view = { version: 1, capacity: { items: 3 }, stacks: [stack],
        items: [{ id: "new", stack: "s-1" }, loose, { id: "old", stack: "s-1" }] }
    assert.deepEqual(shelf.snapshot(view), shelf.snapshot({ ...view, ok: true }))
    assert.deepEqual(shelf.tiles(shelf.snapshot(view)), [stack, loose])
    assert.deepEqual(shelf.tiles(shelf.snapshot(shelf.parseObject("invalid JSON"))), [])
    assert.deepEqual(shelf.tiles({ items: [{ id: "new", stack: "missing" }], stacks: [] }),
        [{ id: "new", stack: "missing" }])
})

test("drag-out sends snippets as text and files or stacks as URI lists", () => {
    const file = { kind: "image", uri: "file:///a%20b.png", path: "/a b.png" }
    assert.deepEqual(shelf.dragFormats(file), { "text/uri-list": "file:///a%20b.png\r\n", "text/plain": "/a b.png" })
    assert.deepEqual(shelf.dragFormats({ kind: "text", text: "日本語\n line" }), { "text/plain": "日本語\n line" })
    assert.deepEqual(shelf.dragFormats({ kind: "text", text: null, uri: "file:///secret.txt" }),
        { "text/uri-list": "file:///secret.txt\r\n" })
    assert.deepEqual(shelf.dragFormats({ members: ["a", "b"], uri_list: "file:///a\r\nfile:///b\r\n" }),
        { "text/uri-list": "file:///a\r\nfile:///b\r\n" })
})

test("drop prefers local files, then image bytes, then links or text", () => {
    const url = "https://example.com/image.png"
    const formats = ["text/uri-list", "text/plain", "image/png"]
    assert.equal(shelf.dropFormat(formats, [url, "file:///a.png"], true), "text/uri-list")
    assert.equal(shelf.dropFormat(formats, [url], true), "image/png")
    assert.equal(shelf.dropFormat(formats, [], true), "image/png")
    assert.equal(shelf.dropFormat(["image/bmp", "image/webp"], [url], true), "image/webp")
    assert.equal(shelf.dropFormat(["text/uri-list", "image/bmp"], [url], true), "image/bmp")
    assert.equal(shelf.supportsImageFormat("image/webp"), true)
    assert.equal(shelf.supportsImageFormat("image/bmp"), false)
    assert.equal(shelf.dropFormat(["text/plain"], [url], true), "text/uri-list")
    assert.equal(shelf.dropFormat(["text/uri-list"], [], false), "text/uri-list")
    assert.equal(shelf.dropFormat(["text/plain"], [], true), "text/plain")
    assert.equal(shelf.dropFormat(["application/octet-stream"], [], false), "")
})

test("image drops accept at most 16 MiB and explain rejected sizes", () => {
    const limit = 16 * 1024 * 1024
    assert.match(shelf.imageDropError(0), /empty/)
    assert.equal(shelf.imageDropError(1), "")
    assert.equal(shelf.imageDropError(limit), "")
    assert.match(shelf.imageDropError(limit + 1), /16 MB.*as a file/)
})

test("thumbnails prefer the preview and encode reserved characters in local paths", () => {
    const uri = "file:///full%20image.png"
    assert.equal(shelf.thumbnailUrl({ uri, thumb: "/shelf/preview #1%?.png" }),
        "file:///shelf/preview%20%231%25%3F.png")
    assert.equal(shelf.thumbnailUrl({ uri, thumb: "file:///preview%20image.png" }), "file:///preview%20image.png")
    assert.equal(shelf.thumbnailUrl({ uri }), uri)
})

test("image stdin transport preserves binary bytes and padding across chunks", () => {
    const bytes = Uint8Array.from({ length: 16384 }, (_, i) => i % 256)
    for (const size of [0, 1, 2, 3, 6144, 6145, bytes.length])
        assert.equal(shelf.base64Bytes(bytes.subarray(0, size)), Buffer.from(bytes.subarray(0, size)).toString("base64"))
})

test("confirmation names the sensitivity and actual operation", () => {
    assert.equal(shelf.confirmation(["sensitive"], "pin"), "This looks sensitive. Keep it on disk anyway?");
    assert.equal(shelf.confirmation([], "save"), "Save it anyway?");
});

test("only imminent, unpinned expiry and near capacity are displayed", () => {
    assert.equal(shelf.expiring({ expires: 4600 }, 1000), "")
    assert.equal(shelf.expiring({ expires: 4599 }, 1000), "Expires in 60 min")
    assert.equal(shelf.expiring({ expires: 999 }, 1000), "Expired")
    assert.equal(shelf.expiring({ pinned: true, expires: 1001 }, 1000), "")
    assert.equal(shelf.nearCapacity({ items: 9, max_items: 12 }), false)
    assert.equal(shelf.nearCapacity({ items: 10, max_items: 12 }), true)
})

test("handing out an item uses the kept path, even after a pin moved the file", () => {
    const old = { id: "shot", path: "/runtime/shot.png" }
    const fresh = { id: "shot", path: "/state/shot.png", handed: true }
    assert.equal(shelf.handedTile(old, { items: [fresh] }, ["shot"]), fresh)
    assert.equal(shelf.handedTile(old, { items: [{ ...fresh, handed: false }] }, ["shot"]), null)
    assert.equal(shelf.handedTile(old, { items: [] }, ["shot"]), null)
})

test("filterTiles matches across name, preview, device and tags, and formatBytes formats sizes", () => {
    const rows = [
        { id: "1", name: "Screenshot.png", kind: "image", origin: "screenshot", pinned: true },
        { id: "2", name: "notes.txt", kind: "text", preview: "deploy checklist", device: "Mac" },
    ]
    assert.equal(shelf.filterTiles(rows, "").length, 2)
    assert.deepEqual(shelf.filterTiles(rows, "DEPLOY").map(r => r.id), ["2"])
    assert.deepEqual(shelf.filterTiles(rows, "pinned").map(r => r.id), ["1"])
    assert.equal(shelf.formatBytes(512), "512 B")
    assert.equal(shelf.formatBytes(2048), "2.0 KB")
    assert.equal(shelf.formatBytes(3 * 1024 * 1024), "3.0 MB")
})

test("handing out a stack requires the same members in the view and acknowledgement", () => {
    const stack = { id: "stack", members: ["new", "old"] }
    assert.equal(shelf.handedTile(stack, { stacks: [stack] }, ["old", "new"]), stack)
    assert.equal(shelf.handedTile(stack, { stacks: [stack] }, ["new"]), null)
    assert.equal(shelf.handedTile(stack, { stacks: [{ ...stack, members: ["new", "other"] }] },
        ["new", "old"]), null)
})

test("ShelfChip keeps tooltips shared, drag pixmap cached-only, preview safe on remote, and list sync non-blocking", () => {
    const source = fs.readFileSync(path.join(__dirname, "../bar/ShelfChip.qml"), "utf8")
    const tooltipCount = (source.match(/\bBarToolTip\s*\{/g) || []).length
    assert.equal(tooltipCount, 2, "only chip tooltip and one shared card tooltip PopupWindow")
    assert.match(source, /Drag\.imageSource:\s*picture && root\.dragId === modelData\.id[\s\S]*?Shelf\.dragThumbnailUrl\(dragItem, root\.directory \+ "\/thumbs"\)/)
    assert.match(source, /sourceSize:\s*Qt\.size\(Shared\.DesktopStyle\.px\(720\), Shared\.DesktopStyle\.px\(480\)\)/)
    assert.match(source, /root\.target\.kind === "image"[\s\S]*?root\.target\.thumb !== ""/)
    const openedBlock = source.slice(source.indexOf("onOpenedChanged:"), source.indexOf("onOpenedChanged:") + 500)
    assert.match(openedBlock, /root\.refreshInBackground\(\)/)
    assert.doesNotMatch(openedBlock, /root\.run\(\["list"\]/)
    const loadFailedBlock = source.slice(source.indexOf("onLoadFailed:"), source.indexOf("onLoadFailed:") + 400)
    assert.match(loadFailedBlock, /root\.refreshInBackground\(\)/)
    assert.doesNotMatch(loadFailedBlock, /root\.run\(\["list"\]/)
    assert.equal(shelf.dragThumbnailUrl({ uri: "file:///phone/a.jpg", thumb: "/run/user/1000/phone/a.jpg" }, "/run/user/1000/oninix-desktop/shelf/thumbs"), "")
    assert.equal(shelf.dragThumbnailUrl({ uri: "file:///a.png", thumb: "/run/user/1000/oninix-desktop/shelf/thumbs/id1.jpg" }, "/run/user/1000/oninix-desktop/shelf/thumbs"), "file:///run/user/1000/oninix-desktop/shelf/thumbs/id1.jpg")
    assert.equal(shelf.dragThumbnailUrl({ uri: "file:///a.png", thumb: "" }, "/run/user/1000/oninix-desktop/shelf/thumbs"), "")
})

test("selected collections and inboxes do not disclose other members of the same stack", () => {
    const a = {id: "a", stack: "s", collection: "Travel", origin: "local", kind: "image", uri: "file:///a"}
    const b = {id: "b", stack: "s", origin: "phone", kind: "image", uri: "file:///b"}
    const c = {id: "c", kind: "file", mime: "application/pdf"}
    const view = {items: [a, b, c], stacks: [{id: "s", members: ["a", "b"]}]}
    assert.deepEqual(shelf.groupItems(view, "collection:Travel"), [a])
    assert.deepEqual(shelf.groupItems(view, "local"), [a])
    assert.deepEqual(shelf.groupItems(view, "phone"), [b])
    assert.deepEqual(shelf.members(view, ["b", "s", "c"]), [b, a, c])
    assert.deepEqual(shelf.members(view, ["s", "gone"]), [])
    assert.deepEqual(shelf.groups(view).map(g => g.id), ["", "phone", "collection:Travel"])
    assert.equal(shelf.canCompare([a, b]), true)
    assert.equal(shelf.canPrint([a, c, b]), true)
    assert.equal(shelf.canPrint([]), false)
    for (const flags of [{sensitive: true}, {remote: true}, {thumb: ""}])
        assert.equal(shelf.canCompare([a, {...b, ...flags}]), false)
    assert.equal(shelf.canPrint([a, {...c, remote: true}]), false)
})
