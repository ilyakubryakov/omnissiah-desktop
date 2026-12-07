local here = (arg[0] or ""):match("^(.*)/[^/]*$") or "."
local share = here .. "/../../desktop"
local path = share .. "/hypr/appearance.lua"

local function render(options, preferences, battery)
    local current = {}
    local files = {
        ["/state/theme/desktop.conf"] = preferences,
        ["/runtime/oninix-power/state.json"] = battery,
    }
    options.XDG_STATE_HOME = "/state"
    options.XDG_RUNTIME_DIR = "/runtime"
    options.ONINIX_SHARE = share
    local env = {
        hl = {
            config = function(value) current = value end,
            curve = function() end,
            animation = function() end,
        },
        os = { getenv = function(key) return options[key] end },
        io = { open = function(name)
            local file = files[name]
            if type(file) == "table" then
                return { lines = function()
                    local i = 0
                    return function() i = i + 1; return file[i] end
                end, close = function() end }
            elseif type(file) == "string" then
                return { read = function() return file end, close = function() end }
            end
        end },
    }
    assert(loadfile(path, "t", setmetatable(env, { __index = _G })))()
    return current
end

local classic = render({ ONINIX_DESKTOP_STYLE = "omarchy" }, { "panel_corners=soft", "window_corners=flat" })
assert(classic.decoration.rounding == 0 and not classic.animations.enabled,
    "Panel style and corners do not change app window effects")

local effects = render({ ONINIX_HYPR_EFFECTS = "omarchy", ONINIX_LAPTOP_POWER = "1" },
    nil, '{ "on_battery" : true }')
assert(effects.decoration.rounding_power == 3 and not effects.decoration.blur.enabled,
    "Omarchy animations do not re-enable blur on battery")

local chosen = render({ ONINIX_HYPR_EFFECTS = "omarchy" }, { "effects=classic", "window_corners=soft" })
assert(chosen.decoration.rounding == 10 and chosen.decoration.rounding_power == 2,
    "Saved effects and window corners override defaults")

print("appearance: ok")
