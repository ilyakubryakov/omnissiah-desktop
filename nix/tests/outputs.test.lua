local here = (arg[0] or ""):match("^(.*)/[^/]*$") or "."
local path = here .. "/../../desktop/hypr/outputs.lua"

local function monitor(name)
    return { name = name, width = 1920, height = 1080, scale = 1, x = 0, y = 0 }
end

local function session(options)
    local events, keys, timers = {}, {}, {}
    local panel, desk = monitor("eDP-1"), monitor("DP-1")
    if options.pending then desk.width = 0 end
    local live = { panel, desk }
    local spaces = {
        {name = "2", monitor = panel}, {name = "8", monitor = desk},
        {name = "special", monitor = desk, special = true}, {name = "11", monitor = panel},
    }
    local rules, outputs, commands = {}, {}, {}
    local files = { ["/state/oninix/monitors.conf"] = options.saved }
    local vars = { XDG_STATE_HOME = "/state", HOME = "/demo", ONINIX_LAPTOP = options.desktop and "0" or "1" }
    local env = {
        os = {getenv = function(k) return vars[k] end},
        io = {
            open = function(name)
                local text = files[name]
                if text then return {lines = function() return text:gmatch("[^\n]+") end, close = function() end} end
            end,
            popen = function() end,
        },
        require = function(name)
            assert(name == "prefs")
            return {lines = function(file)
                assert(file == "displays-prefs")
                return {{"workspaces", options.layout or "main"}, {"clamshell", options.lid or "true"}}
            end}
        end,
        hl = {
            get_monitors = function() return live end,
            get_monitor = function(name)
                for _, m in ipairs(live) do if m.name == name then return m end end
            end,
            get_workspaces = function() return spaces end,
            workspace_rule = function(rule) rules[tonumber(rule.workspace)] = rule end,
            monitor = function(rule) outputs[rule.output] = rule end,
            config = function() end,
            bind = function(key, f) keys[key] = f end,
            on = function(name, f) events[name] = f end,
            timer = function(f, opts) if opts.type == "oneshot" then timers[#timers + 1] = f end end,
            exec_cmd = function(command) commands[#commands + 1] = command end,
            dsp = {workspace = {move = function(args) return args end}},
            dispatch = function(args) args.workspace.monitor = args.monitor end,
        },
    }
    local result = assert(loadfile(path, "t", setmetatable(env, {__index = _G})))()
    local function flush()
        local queue = timers
        timers = {}
        for _, fn in ipairs(queue) do fn() end
    end
    return {panel = panel, desk = desk, spaces = spaces, events = events, keys = keys, flush = flush,
            commands = commands, rules = rules, outputs = outputs, live = live, main = result.main_monitor}
end

local split = session({layout = "split", lid = "false", saved = "[DP-1]\ncm=edid\nhdr=true\nsdrsaturation=1.2\n[eDP-1]\ncm=srgb\nhdr=true"})
assert(split.main() == split.desk and split.rules[5].monitor == "DP-1" and split.rules[6].monitor == "eDP-1")
assert(split.rules[6].default and split.spaces[1].monitor == split.desk and split.spaces[2].monitor == split.panel)
assert(split.spaces[3].monitor == split.desk and split.spaces[4].monitor == split.panel)
assert(split.outputs["DP-1"].cm == "hdredid" and split.outputs["DP-1"].sdrsaturation == 1.2)
assert(split.outputs["eDP-1"].cm == "srgb")
split.keys["switch:on:Lid Switch"]()
assert(not split.outputs["eDP-1"].disabled and split.rules[6].monitor == "eDP-1")
split.events["hyprland.start"]()
split.events["monitor.added"]()
split.flush()
assert(#split.commands == 1 and split.commands[1] == "oninix-display auto-profile --reload")
split.events["config.reloaded"]()
split.flush()
assert(#split.commands == 1)

local single = session({})
assert(single.rules[10].monitor == "DP-1" and not single.rules[6].default)
single.keys["switch:on:Lid Switch"]()
assert(single.outputs["eDP-1"].disabled)
single.live[2] = nil
single.events["monitor.removed"]()
single.flush()
assert(not single.outputs["eDP-1"].disabled and single.rules[1].monitor == "eDP-1")
assert(#single.commands == 1)

local pending = session({pending = true, saved = "[eDP-1]\ndisabled=true"})
pending.events["hyprland.start"]()
pending.flush()
assert(not pending.outputs["eDP-1"].disabled and #pending.commands == 0)
pending.desk.width = 1920
pending.flush()
assert(pending.outputs["eDP-1"].disabled and #pending.commands == 1)

local desktop = session({desktop = true, layout = "split", saved = "[primary]\ndisplay=DP-1"})
desktop.events["monitor.added"]()
desktop.flush()
assert(#desktop.commands == 0 and desktop.rules[1].monitor == "DP-1" and desktop.rules[10].monitor == "eDP-1")
local mirror = session({layout = "split", saved = "[DP-1]\nmirror=eDP-1"})
mirror.keys["switch:on:Lid Switch"]()
assert(not mirror.outputs["eDP-1"].disabled and mirror.rules[10].monitor == "eDP-1")
print("outputs: ok")
