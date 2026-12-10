local here = (arg and arg[0] or ""):match("^(.*)/[^/]*$") or "."
local calls, windows, notes, events, timers = {}, {}, {}, {}, {}
local busy = false

local function op(kind) return function(args) args.kind = kind; return args end end
local fake = {
    on = function(name, callback) events[name] = callback end,
    config = function() end,
    window_rule = function() end,
    timer = function(callback) timers[#timers + 1] = callback end,
    get_config = function(key) if key == "group.groupbar.height" then return 18 end end,
    get_windows = function() return windows end,
    get_window = function(selector)
        local address = (selector or ""):match("^address:(.*)$")
        for _, w in ipairs(windows) do if w.address == address then return w end end
    end,
    get_active_window = function() return windows[1] end,
    notification = { create = function(args) notes[#notes + 1] = args.text end },
    dsp = { window = { tag = op("tag"), float = op("float"), resize = op("resize"), move = op("move"),
                       center = op("center"), fullscreen = op("fullscreen") } },
    dispatch = function(args)
        calls[#calls + 1] = args
        local w = args.window
        if args.kind == "float" then w.floating = args.action == "enable"
        elseif args.kind == "fullscreen" and args.action == "unset" then w.fullscreen = 0
        elseif args.kind == "resize" then
            if w.floating and w.at and w.size then
                w.at = { x = w.at.x + math.floor((w.size.x - args.x) / 2), y = w.at.y + math.floor((w.size.y - args.y) / 2) }
            end
            w.size = { x = args.x, y = args.y }
        elseif args.kind == "move" and args.relative then w.at = { x = w.at.x + args.x, y = w.at.y + args.y }
        elseif args.kind == "move" and args.x then w.at = { x = args.x, y = args.y }
        elseif args.kind == "center" and w.size then
            w.at = { x = math.floor((4096 - w.size.x) / 2), y = math.floor(32 + (1664 - w.size.y) / 2) }
        elseif args.kind == "tag" then
            local name = args.tag:sub(2)
            local tags = {}
            for _, t in ipairs(w.tags or {}) do if t ~= name then tags[#tags + 1] = t end end
            if args.tag:sub(1, 1) == "+" then tags[#tags + 1] = name end
            w.tags = tags
        end
    end,
}

package.preload["titlebars"] = function()
    return { WORKSPACE_TAG = "oninix-floating-workspace", BAR_HEIGHT = 30, setup = function() return false end,
             has_bar = function(w) return w.class ~= "steam" end }
end
package.preload["rules"] = function() return { own_float = { class = { "x" }, title = { "y" } } } end
package.preload["prefs"] = function() return { lines = function() return {} end } end
package.preload["appsizes"] = function()
    return { later = function() end, apply = function(w)
        if w.class ~= "org.example.Tall" then return false end
        fake.dispatch(fake.dsp.window.resize({ window = w, relative = false, x = 614, y = 1634 }))
        fake.dispatch(fake.dsp.window.move({ window = w, x = 1741, y = 62 }))
        return true
    end }
end
local restored = {}
package.preload["gamerestore"] = function()
    return { busy = function() return busy end, take_tiled = function(address, desk)
        if not busy or restored[address] ~= tostring(desk) then return false end
        restored[address] = nil
        return true
    end }
end

local state = os.tmpname()
os.remove(state)
assert(os.execute("mkdir -p '" .. state .. "'"))
local fake_os = setmetatable({ getenv = function(key)
    if key == "XDG_STATE_HOME" then return state end
    return os.getenv(key)
end }, { __index = os })
local env = setmetatable({ hl = fake, os = fake_os }, { __index = _G })
local M = assert(loadfile(here .. "/../../desktop/hypr/windowmode.lua", "t", env))()

local monitor = { x = 0, y = 0, width = 5120, height = 2160, scale = 1.25, transform = 0,
                  reserved = { left = 0, top = 32, right = 0, bottom = 32 } }
local area = { x = 0, y = 32, w = 4096, h = 1664 }

local fit = M.in_place({ x = 0, y = 32, w = 2048, h = 1664 }, area, 30)
assert(fit and fit.x == 10 and fit.y == 72 and fit.w == 2028 and fit.h == 1614, "half the screen floats in place")
assert(M.in_place({ x = 0, y = 32, w = 4096, h = 1664 }, area, 30) == nil, "a lone window goes to the centre")
assert(M.in_place({ x = 0, y = 32, w = 3500, h = 1500 }, area, 30) == nil, "near-fullscreen goes to the centre")
assert(M.in_place({ x = 0, y = 32, w = 3500, h = 800 }, area, 30), "a wide but short tile keeps its spot")
assert(M.in_place({ x = 3000, y = 32, w = 2048, h = 1664 }, area, 30) == nil, "out of view goes to the centre")
assert(M.in_place({ x = 0, y = 32, w = 150, h = 1664 }, area, 30) == nil, "a sliver goes to the centre")
assert(M.in_place(nil, area, 30) == nil, "no spot, the centre")

local function win(address, class, at, size, extra)
    local w = { address = address, class = class, mapped = true, floating = false, fullscreen = 0, tags = {},
                workspace = { id = 2, name = "2" }, monitor = monitor, at = at, size = size }
    for k, v in pairs(extra or {}) do w[k] = v end
    return w
end
local function find(kind, w)
    for _, c in ipairs(calls) do if c.kind == kind and c.window == w then return c end end
end
local function manual_tags_of(w)
    local out = {}
    for _, t in ipairs(w.tags) do if t:find("^oninix%-manual%-tile%-") then out[#out + 1] = t end end
    return out
end
local function has_tag(w, name)
    for _, t in ipairs(w.tags) do if t == name then return true end end
    return false
end

local left = win("0xa", "kitty", { x = 0, y = 32 }, { x = 2048, y = 1664 })
local right = win("0xb", "steam", { x = 2048, y = 32 }, { x = 2048, y = 1664 })
windows = { left, right }
calls = {}
M.enabled = true
assert(M.float_window("address:0xa"), "Super+V floats a tiled window on a floating desk")
local move = find("move", left)
assert(move and move.x == 10 and move.y == 72, "kitty under its titlebar where it was tiled")
assert(not find("center", left), "an in-place window is not centred")
assert(has_tag(left, "oninix-mode-tiled"), "the mode claims what it floats")

calls = {}
assert(M.float_window("address:0xb"))
move = find("move", right)
assert(move and move.x == 2058 and move.y == 42, "a self-framed window gets no titlebar room")

local third = win("0xc", "foot", { x = 0, y = 32 }, { x = 2048, y = 1664 })
windows = { third }
calls, busy = {}, true
M.float_window("address:0xc")
assert(find("center", third) and not find("move", third), "during a game restore the window centres")
busy = false

local x = win("0xd", "org.example.Tall", { x = 0, y = 32 }, { x = 614, y = 1664 })
windows = { x }
calls = {}
M.float_window("address:0xd")
assert(not find("center", x) and x.at.y == 62, "appsizes places X itself")

local x2 = win("0xd2", "org.example.Tall", { x = 0, y = 32 }, { x = 614, y = 1664 })
x.floating = true
windows = { x, x2 }
calls = {}
M.float_window("address:0xd2")
assert(x2.at.x == 1741 + 32 and x2.at.y == 94 and x2.at.y + x2.size.y == 1696,
    "the cascade shrinks it to the work area, at the stepped corner")

local steamtab = win("0xd3", "steam", { x = 0, y = 32 }, { x = 2048, y = 1664 })
local kittytab = win("0xd4", "kitty", { x = 0, y = 32 }, { x = 2048, y = 1664 })
steamtab.group = { members = { steamtab, kittytab } }
kittytab.group = steamtab.group
windows = { steamtab, kittytab }
calls = {}
M.float_window("address:0xd3")
assert(steamtab.at.y == 32 + 10 + 30 + 18, "room for a bar when any tab wears one")

local prev_get_config = fake.get_config
fake.get_config = function(key)
    return ({
        ["group.groupbar.height"] = 24,
        ["group.groupbar.gaps_out"] = 4,
        ["group.groupbar.keep_upper_gap"] = true,
    })[key]
end
local pill1 = win("0xd5", "steam", { x = 0, y = 32 }, { x = 2048, y = 1664 })
local pill2 = win("0xd6", "steam", { x = 0, y = 32 }, { x = 2048, y = 1664 })
pill1.group = { members = { pill1, pill2 } }
pill2.group = pill1.group
windows = { pill1, pill2 }
calls = {}
M.float_window("address:0xd5")
fake.get_config = prev_get_config
assert(pill1.at.y == 32 + 10 + 24 + 8, "groupbar gaps_out is included in floating top room")

local tab1 = win("0xe", "kitty", { x = 0, y = 32 }, { x = 2048, y = 1664 })
local tab2 = win("0xf", "kitty", { x = 0, y = 32 }, { x = 2048, y = 1664 })
tab1.group = { members = { tab1, tab2 } }
tab2.group = tab1.group
windows = { tab1, tab2 }
calls = {}
M.float_window("address:0xe")
local floats = 0
for _, c in ipairs(calls) do if c.kind == "float" then floats = floats + 1 end end
assert(floats == 1, "a group floats once")
move = find("move", tab1)
assert(move and move.y == 32 + 10 + 30 + 18, "room for the titlebar and the group bar")

calls, notes = {}, {}
local floater = win("0x10", "kitty", { x = 10, y = 72 }, { x = 2028, y = 1614 }, { floating = true,
    tags = { "oninix-mode-tiled", "oninix-floating-workspace" } })
windows = { floater }
M.tile_window("address:0x10")
assert(not floater.floating, "the tile button tiles the window")
assert(not has_tag(floater, "oninix-mode-tiled") and not has_tag(floater, "oninix-floating-workspace"))

local focused = win("0x20", "kitty", { x = 0, y = 32 }, { x = 800, y = 600 }, { floating = true })
windows = { focused }
calls = {}
M.tile_window("address:0x99")
assert(#calls == 0 and focused.floating, "a gone window leaves the focused one alone")
assert(M.float_window("address:0x99") == false and #calls == 0)

local function run_timers()
    local queue = timers
    timers = {}
    for _, callback in ipairs(queue) do callback() end
end
local manual = win("0x21", "kitty", { x = 10, y = 72 }, { x = 800, y = 600 }, { floating = true, fullscreen = 1,
    tags = { "oninix-mode-tiled", "oninix-floating-workspace" } })
windows = { manual }
M.tile_window("address:0x21")
assert(not manual.floating and has_tag(manual, "oninix-manual-tile-2"), "the tile button marks the window")
events["window.fullscreen"](manual)
run_timers()
assert(not manual.floating, "the arrange queued by unmaximizing keeps it tiled")
manual.workspace = { id = -99, name = "special:oninix-restore", special = true }
events["window.move_to_workspace"](manual); run_timers()
manual.workspace = { id = 2, name = "2" }
events["window.move_to_workspace"](manual); run_timers()
assert(not manual.floating and has_tag(manual, "oninix-manual-tile-2"), "Game mode's restore keeps the manual tile")
manual.workspace = { id = 3, name = "3" }
events["window.move_to_workspace"](manual); run_timers()
assert(manual.floating and not has_tag(manual, "oninix-manual-tile-2"), "another desk floats it")
M.tile_window("address:0x21")
assert(not manual.floating and has_tag(manual, "oninix-manual-tile-3"))
assert(M.float_window("address:0x21") and manual.floating and not has_tag(manual, "oninix-manual-tile-3"),
    "Super+V floats it again and drops the mark")

local reborn = win("0x50", "org.example.Messaging", { x = 0, y = 32 }, { x = 2048, y = 1664 })
windows = { reborn }
busy, restored = true, { ["0x50"] = "2" }
events["window.move_to_workspace"](reborn); run_timers()
busy = false
assert(not reborn.floating and has_tag(reborn, "oninix-manual-tile-2"), "the restored slot carries the mark")
events["window.fullscreen"](reborn); run_timers()
assert(not reborn.floating, "later arranges keep it tiled")
local extra = win("0x51", "org.example.Messaging", { x = 0, y = 32 }, { x = 2048, y = 1664 })
windows = { extra }
busy = true
events["window.move_to_workspace"](extra); run_timers()
busy = false
assert(extra.floating, "no mark without a restored tiled slot")
local carried = win("0x52", "org.example.Messaging", { x = 0, y = 32 }, { x = 2048, y = 1664 })
windows = { carried }
busy, restored = true, { ["0x52"] = "5" }
events["window.move_to_workspace"](carried); run_timers()
busy = false
assert(carried.floating and not has_tag(carried, "oninix-manual-tile-2"), "the mark holds only on the slot's desk")

local scratch = win("0x22", "kitty", { x = 0, y = 32 }, { x = 800, y = 600 }, { floating = true,
    workspace = { id = -98, name = "special:scratch", special = true } })
windows = { scratch }
M.tile_window("address:0x22")
assert(not scratch.floating and #manual_tags_of(scratch) == 0, "a scratch window tiles without a mark")
assert(M.float_window("address:0x22") == false, "Super+V falls back to the plain toggle there")

local flag = io.open(state .. "/oninix/window-tile-hinted", "r")
assert(flag, "the hint leaves its flag"); flag:close()
os.execute("rm -rf '" .. state .. "'")
local applied, size_timers = {}, {}
local sizes_hl = {
    on = function() end,
    timer = function(callback) size_timers[#size_timers + 1] = callback end,
    get_window = fake.get_window,
    dispatch = function(args) applied[#applied + 1] = args end,
    dsp = fake.dsp,
}
package.loaded["gamerestore"] = { busy = function() return false end }
local sizes = assert(loadfile(here .. "/../../desktop/hypr/appsizes.lua", "t",
    setmetatable({ hl = sizes_hl }, { __index = _G })))()
assert(#sizes.sizes == 0, "OniNix ships no per-application size presets")
sizes.sizes = { { class = "^org%.example%.Tall$", w = 614, h = 1658 } }
local xwin = win("0x30", "org.example.Tall", { x = 0, y = 32 }, { x = 614, y = 1664 })
windows = { xwin }
sizes.later(xwin)
xwin.floating = true
for _, callback in ipairs(size_timers) do callback() end
assert(#applied == 0, "the tiled request does not centre a window floating again")
size_timers = {}
sizes.later(xwin); sizes.later(xwin)
for _, callback in ipairs(size_timers) do callback() end
local moves = 0
for _, a in ipairs(applied) do if a.kind == "move" then moves = moves + 1 end end
assert(moves == 1, "only the latest request applies")
local restoring = false
package.loaded["gamerestore"] = { busy = function() return restoring end }
local xt = win("0x31", "org.example.Tall", { x = 0, y = 32 }, { x = 900, y = 1664 })
windows = { xt }
applied, size_timers = {}, {}
sizes.later(xt)
local queue = size_timers; size_timers = {}
for _, callback in ipairs(queue) do callback() end
assert(#applied == 1 and #size_timers == 1, "the first step resizes and schedules a retry")
restoring = true
queue = size_timers; size_timers = {}
for _, callback in ipairs(queue) do callback() end
assert(#applied == 1, "no retry while Game mode restores")

package.loaded["prefs"] = { lines = function(name)
    if name == "app-sizes" then return {
        { "org.example.App", "720x560" },
        { "org.example.TooSmall", "1x1" },
    } end
    return {}
end }
local configured = assert(loadfile(here .. "/../../desktop/hypr/appsizes.lua", "t",
    setmetatable({ hl = sizes_hl }, { __index = _G })))()
assert(configured.for_window({ class = "org.example.App" }).w == 720)
assert(not configured.for_window({ class = "orgZexample.App" }))
assert(not configured.for_window({ class = "org.example.TooSmall" }))

local dir = here .. "/../../desktop/hypr/"
for _, enabled in ipairs({false, true}) do
    local plugin_path = "/nix/store/mock-titlebars/titlebars.so"
    local files = {
        ["/etc/oninix/titlebars-enabled"] = "enabled\n" .. plugin_path .. "\n",
        ["/proc/sys/kernel/random/boot_id"] = "1111-2222\n",
        [plugin_path] = "",
    }
    local function pipe(command)
        local value = ({
            ["echo $PPID"] = "42",
            ["readlink /proc/42/exe 2>/dev/null"] = "/nix/store/mock-hyprland/bin/Hyprland",
        })[command] or (command:match("^readlink %-f ") and plugin_path)
        assert(value, command)
        return {read = function() return value end, close = function() end}
    end
    local found, frameless, rules
    local test_env = setmetatable({
        require = function(name)
            if name == "rules" then return rules end
            return require(name)
        end,
        hl = {
            on = function() end,
            exec_cmd = function(command) assert(command:find("plugin load", 1, true)) end,
            config = function() end,
            layer_rule = function() end,
            window_rule = function(rule)
                if rule.match.title and rule.no_focus and rule.border_size == 0 then frameless = rule end
                if rule.name == "oninix-titlebar-unity-helper" then found = rule end
            end,
            plugin = {load = function(path) assert(path == plugin_path) end,
                hyprbars = enabled and {add_button = function() end} or nil},
        },
        io = {popen = pipe, open = function(path, mode)
            if mode ~= "w" and files[path] == nil then return nil end
            return {read = function() return files[path] end, close = function() end,
                write = function(_, value) files[path] = value end}
        end},
        os = setmetatable({ execute = function() end,
            rename = function(from, to) files[to], files[from] = files[from], nil end,
        }, { __index = fake_os }),
    }, { __index = _G })
    rules = assert(loadfile(dir .. "rules.lua", "t", test_env))()
    local bars = assert(loadfile(dir .. "titlebars.lua", "t", test_env))()
    bars.setup()
    if enabled then
        assert(found and found["hyprbars:no_bar"] and found.match == frameless.match)
        local title_pattern = found.match.title:gsub("Unity-", "Unity%%-")
        assert(("Unity-6000.3.29f1"):match(title_pattern))
        assert(not ("Unity Editor 6000.3.29f1"):match(title_pattern), "The main editor can still have a bar")
    else
        assert(not found, "Do not register custom rules without Hyprbars")
    end
end
print("windowmode: ok")
