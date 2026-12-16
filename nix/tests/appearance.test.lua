local here = (arg[0] or ""):match("^(.*)/[^/]*$") or "."
local share = here .. "/../../desktop"
local path = share .. "/hypr/appearance.lua"

local function render(options, preferences, battery, palette, live)
    local current, curves, anims = {}, {}, {}
    local files = {
        ["/state/theme/desktop.conf"] = preferences,
        ["/runtime/oninix-power/state.json"] = battery,
    }
    options.XDG_STATE_HOME = "/state"
    options.XDG_RUNTIME_DIR = "/runtime"
    options.ONINIX_SHARE = share
    local env = {
        ONINIX_PALETTE = palette,
        ONINIX_APPEARANCE_LIVE = live,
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
local breeze_off, breeze_off_curves, breeze_off_anims = render({}, { "effects=breeze", "motion=off" })
for _, pair in ipairs({
    { classic_curves, classic_anims },
    { effects_curves, effects_anims },
    { chosen_curves, chosen_anims },
    { smooth_curves, smooth_anims },
    { subtle_curves, subtle_anims },
    { breeze_off_curves, breeze_off_anims },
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

local palette = { accent = "bca58a", cyan = "98b2ad", yellow = "c5b185", light_background = "303030", shadow = "000000" }

for _, name in ipairs({ "classic", "omarchy", "haiku", "breeze" }) do
    local unplugged = render({ ONINIX_LAPTOP_POWER = "1" }, { "effects=" .. name }, '{ "on_battery" : true }', palette)
    assert(unplugged.decoration.blur.enabled == false, name)
    if name == "breeze" then assert(unplugged.group.groupbar.blur == false, "breeze groupbar blur off on battery") end
end

local env_haiku = render({ ONINIX_HYPR_EFFECTS = "haiku" }, nil, nil, palette)
assert(env_haiku.decoration.rounding == 0 and env_haiku.general.border_size == 1, "ONINIX_HYPR_EFFECTS selects haiku")
local env_breeze = render({ ONINIX_HYPR_EFFECTS = "breeze" }, nil, nil, palette)
assert(env_breeze.decoration.rounding == 6, "ONINIX_HYPR_EFFECTS selects breeze")
local env_unknown = render({ ONINIX_HYPR_EFFECTS = "bogus" }, nil, nil, palette)
assert(env_unknown.decoration.rounding == 0 and not env_unknown.animations.enabled, "unknown effects fall back to classic")

local haiku = render({}, { "effects=haiku", "window_corners=soft", "gap=6", "outer=8", "motion=off" }, nil, palette)
assert(haiku.general.gaps_in == 3 and haiku.general.gaps_out == 8)
assert(haiku.general.border_size == 1)
assert(haiku.general.col.active_border == "rgb(c5b185)")
assert(haiku.general.col.inactive_border == "rgb(303030)")
assert(haiku.decoration.rounding == 0 and haiku.decoration.rounding_power == 2.0)
assert(haiku.decoration.dim_inactive == false and haiku.decoration.dim_strength == 0.0)
assert(haiku.decoration.shadow.enabled == false and haiku.decoration.shadow.range == 0)
assert(haiku.decoration.blur.enabled == false)
assert(haiku.group.groupbar.gradient_rounding == 0 and haiku.group.groupbar.blur == false)
assert(haiku.animations.enabled == false)

for _, motion in ipairs({ "subtle", "smooth" }) do
    local no_yellow = { accent = "bca58a", cyan = "98b2ad", light_background = "303030", shadow = "000000" }
    local cfg, curves, anims = render({}, { "effects=haiku", "motion=" .. motion }, nil, no_yellow)
    assert(cfg.general.col.active_border == "rgb(bca58a)", "haiku falls back to accent without yellow")
    assert(cfg.animations.enabled == true and anims.global.enabled == true)
    assert(anims.windowsIn.bezier == "haikuSnappy" and anims.windowsIn.style == "popin 99%")
    assert(anims.windowsOut.speed < anims.windowsIn.speed)
    assert(anims.fade.enabled == true and anims.border.enabled == false and anims.workspaces.enabled == false)
    local last = 0
    for _, point in ipairs(curves.haikuSnappy.points) do
        assert(point[2] >= last and point[2] <= 1, "haikuSnappy must settle without overshoot")
        last = point[2]
    end
end

local haiku_live = render({}, { "effects=haiku", "gap=4", "outer=6" }, nil, palette, true)
assert(haiku_live.decoration.shadow == nil and haiku_live.decoration.rounding == 0)
assert(haiku_live.general.gaps_in == 2 and haiku_live.general.gaps_out == 6)

local breeze, _, breeze_anims = render({}, { "effects=breeze", "window_corners=flat", "gap=6", "outer=4", "motion=off" }, nil, palette)
assert(breeze.general.gaps_in == 3 and breeze.general.gaps_out == 4)
assert(breeze.general.border_size == 1)
assert(breeze.general.col.active_border == "rgb(bca58a)")
assert(breeze.general.col.inactive_border == "rgba(303030cc)")
assert(breeze.decoration.rounding == 6 and breeze.decoration.rounding_power == 2.0)
assert(breeze.decoration.dim_inactive == false and breeze.decoration.dim_strength == 0.0)
assert(breeze.decoration.shadow.enabled == true and breeze.decoration.shadow.range == 18)
assert(breeze.decoration.shadow.color == "rgba(0000005c)")
assert(breeze.decoration.blur.enabled == true and breeze.decoration.blur.size == 5 and breeze.decoration.blur.passes == 2)
assert(breeze.group.groupbar.gradient_rounding == 6 and breeze.group.groupbar.blur == true)
assert(breeze.animations.enabled == true)
assert(breeze_anims.border.enabled == true and breeze_anims.border.bezier == "breezeOut")
assert(breeze_anims.borderangle.enabled == false and breeze_anims.workspaces.enabled == false)

local breeze_live = render({}, { "effects=breeze", "gap=6", "outer=4" }, nil, palette, true)
assert(breeze_live.decoration.shadow == nil and breeze_live.decoration.rounding == 6 and breeze_live.animations.enabled == true)

print("appearance: ok")
