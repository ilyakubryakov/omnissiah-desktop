local here = (arg[0] or ""):match("^(.*)/[^/]*$") or "."
local share = here .. "/../../desktop"
local path = share .. "/hypr/appearance.lua"

local function render(options, preferences, battery)
    local current, curves, anims = {}, {}, {}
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
            curve = function(name, value) curves[name] = value end,
            animation = function(value) anims[value.leaf] = value end,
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
    return current, curves, anims
end

local classic, classic_curves, classic_anims = render({ ONINIX_DESKTOP_STYLE = "omarchy" }, { "panel_corners=soft", "window_corners=flat" })
assert(classic.decoration.rounding == 0 and not classic.animations.enabled,
    "Panel style and corners do not change app window effects")
assert(classic.group.groupbar.gradient_rounding == 0 and classic.group.groupbar.blur == true)

local effects, effects_curves, effects_anims = render({ ONINIX_HYPR_EFFECTS = "omarchy", ONINIX_LAPTOP_POWER = "1" },
    nil, '{ "on_battery" : true }')
assert(effects.decoration.rounding_power == 3 and not effects.decoration.blur.enabled,
    "Omarchy animations do not re-enable blur on battery")
assert(effects.group.groupbar.gradient_rounding == 10 and effects.group.groupbar.blur == false)

local chosen, chosen_curves, chosen_anims = render({ ONINIX_HYPR_EFFECTS = "omarchy" }, { "effects=classic", "window_corners=soft" })
assert(chosen.decoration.rounding == 10 and chosen.decoration.rounding_power == 2,
    "Saved effects and window corners override defaults")
assert(chosen.group.groupbar.gradient_rounding == 8 and chosen.group.groupbar.blur == true)

local smooth, smooth_curves, smooth_anims = render({}, { "effects=classic", "motion=smooth" })
local subtle, subtle_curves, subtle_anims = render({}, { "effects=omarchy", "effects_anim=subtle" })
for _, pair in ipairs({
    { classic_curves, classic_anims },
    { effects_curves, effects_anims },
    { chosen_curves, chosen_anims },
    { smooth_curves, smooth_anims },
    { subtle_curves, subtle_anims },
}) do
    local curves, anims = pair[1], pair[2]
    assert(anims.workspaces.enabled == false)
    assert(anims.windowsOut.speed < anims.windowsIn.speed)
    assert(anims.fadeOut.speed < anims.fadeIn.speed)
    for _, curve in pairs(curves) do
        local last = 0
        for _, point in ipairs(curve.points) do
            assert(point[2] >= last and point[2] <= 1, "motion must settle without overshoot")
            last = point[2]
        end
    end
end

print("appearance: ok")
