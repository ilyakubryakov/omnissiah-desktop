local state = os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")
if state == "" then state = os.getenv("HOME") .. "/.local/state" end
local live = ONINIX_APPEARANCE_LIVE == true
ONINIX_APPEARANCE_LIVE = nil
local prefs = {
    window_corners = "",
    windows = "flat",
    gap = "0",
    outer = "0",
    motion = "off",
    density = "compact",
    effects = (function()
        local value = os.getenv("ONINIX_HYPR_EFFECTS")
        if value == "omarchy" or value == "haiku" or value == "breeze" then return value end
        return "classic"
    end)(),
    effects_anim = "spring",
    effects_border = "gradient",
    effects_blur = "glass",
    effects_dim = "subtle",
    effects_squircle = "on",
    blur_strength = "default",
    terminal_blur = "on",
}
local file = io.open(state .. "/theme/desktop.conf", "r")
if file then
    for line in file:lines() do
        local key, value = line:match("^([%w_]+)=([%w_]+)$")
        if key and prefs[key] ~= nil then prefs[key] = value end
    end
    file:close()
end
if not live and prefs.terminal_blur == "off" then
    hl.window_rule({ match = { class = "(?i)^kitty$" }, no_blur = true })
end

local function bounded(key)
    return math.max(0, math.min(24, tonumber(prefs[key]) or 0))
end

local function on_battery()
    if os.getenv("ONINIX_LAPTOP_POWER") ~= "1" then return false end
    local runtime = os.getenv("XDG_RUNTIME_DIR")
    if not runtime or runtime == "" then return false end
    local f = io.open(runtime .. "/oninix-power/state.json", "r")
    if not f then return false end
    local body = f:read("a") or ""
    f:close()
    return body:find('"on_battery"%s*:%s*true') ~= nil and body:find('"blur_off"%s*:%s*false') == nil
end

local corners = prefs.window_corners
if corners ~= "soft" and corners ~= "flat" then corners = prefs.windows end
local soft = corners == "soft"
local metrics = dofile((os.getenv("ONINIX_SHARE") or "/run/current-system/sw/share/oninix") .. "/hypr/ui-metrics-defaults.lua")
local metrics_file = io.open(state .. "/theme/ui-metrics.conf", "r")
if metrics_file then
    for line in metrics_file:lines() do
        local value = line:match("^radius_window=(%d+)$")
        if value then metrics.radius_window = math.max(0, math.min(24, tonumber(value))) end
    end
    metrics_file:close()
end

local smooth = prefs.motion == "smooth"
local effects = prefs.effects
local omarchy = effects == "omarchy"
local haiku = effects == "haiku"
local breeze = effects == "breeze"
local pal = ONINIX_PALETTE or {}
local accent = pal.accent or "c1893e"
local cyan = pal.cyan or accent
local light_bg = pal.light_background or "34261e"
local shadow_hex = pal.shadow or "000000"
local battery_save = on_battery()

local function apply_blur_strength(base_cfg)
    if not base_cfg.enabled then return base_cfg end
    if prefs.blur_strength == "soft" then
        return { enabled = true, size = 4, passes = 2, vibrancy = 0.08, noise = 0.01, contrast = 0.96, new_optimizations = true }
    elseif prefs.blur_strength == "glass" then
        return { enabled = true, size = 7, passes = 3, vibrancy = 0.18, noise = 0.015, contrast = 0.94, new_optimizations = true }
    elseif prefs.blur_strength == "strong" then
        return { enabled = true, size = 11, passes = 4, vibrancy = 0.22, noise = 0.018, contrast = 0.90, new_optimizations = true }
    end
    return base_cfg
end

if omarchy then
    local squircle = prefs.effects_squircle ~= "off"
    local rounding = squircle and math.max(10, metrics.radius_window) or (soft and metrics.radius_window or 0)
    local border_mode = prefs.effects_border
    local border_size = border_mode == "thin" and 1 or 2
    local active_border = border_mode == "gradient"
        and { colors = { "rgb(" .. accent .. ")", "rgb(" .. cyan .. ")" }, angle = 45 }
        or ("rgb(" .. accent .. ")")
    local inactive_border = "rgba(" .. light_bg .. "aa)"
    local blur_mode = prefs.effects_blur
    local blur_enabled = (not battery_save) and (blur_mode ~= "off")
    local blur_cfg = apply_blur_strength(blur_mode == "soft"
        and { enabled = blur_enabled, size = 5, passes = 2, vibrancy = 0.08, noise = 0.01, contrast = 0.96, new_optimizations = true }
        or { enabled = blur_enabled, size = 7, passes = 3, vibrancy = 0.18, noise = 0.015, contrast = 0.94, new_optimizations = true })
    local dim_on = prefs.effects_dim == "subtle"
    local anim_mode = prefs.effects_anim
    local anim_on = anim_mode ~= "off"

    hl.config({
        general = {
            gaps_in = bounded("gap") / 2,
            gaps_out = bounded("outer"),
            border_size = border_size,
            col = {
                active_border = active_border,
                inactive_border = inactive_border,
            },
        },
        decoration = {
            rounding = rounding,
            rounding_power = squircle and 3.0 or 2.0,
            dim_inactive = dim_on,
            dim_strength = dim_on and 0.06 or 0.0,
            shadow = not live and {
                enabled = true,
                range = 20,
                render_power = 3,
                color = "rgba(" .. shadow_hex .. "66)",
            } or nil,
            blur = blur_cfg,
        },
        group = {
            groupbar = {
                gradient_rounding = math.min(10, rounding),
                gradient_rounding_power = squircle and 3.0 or 2.0,
                blur = blur_enabled,
            },
        },
        animations = { enabled = anim_on },
    })

    hl.curve("omarchyOut", { type = "bezier", points = { { 0.23, 1.0 }, { 0.32, 1.0 } } })
    hl.curve("oninixFadeOut", { type = "bezier", points = { { 0.215, 0.61 }, { 0.355, 1.0 } } })
    local expressive = anim_mode == "spring"
    hl.animation({ leaf = "global", enabled = true, speed = expressive and 3.6 or 2.2, bezier = "omarchyOut" })
    hl.animation({ leaf = "windows", enabled = true, speed = expressive and 3.03 or 2.2, bezier = "omarchyOut" })
    hl.animation({ leaf = "windowsIn", enabled = true, speed = expressive and 3.28 or 2.2, bezier = "omarchyOut", style = expressive and "popin 87%" or "popin 95%" })
    hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.19, bezier = "omarchyOut", style = expressive and "popin 87%" or "popin 96%" })
    hl.animation({ leaf = "fade", enabled = true, speed = 2.42, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "fadeIn", enabled = true, speed = 1.38, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "fadeOut", enabled = true, speed = 1.17, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "border", enabled = true, speed = 4.0, bezier = "omarchyOut" })
    hl.animation({ leaf = "borderangle", enabled = false })
elseif haiku then
    local anim_on = prefs.motion == "subtle" or smooth
    hl.config({
        general = {
            gaps_in = bounded("gap") / 2,
            gaps_out = bounded("outer"),
            border_size = 1,
            col = {
                active_border = "rgb(" .. (pal.yellow or accent) .. ")",
                inactive_border = "rgb(" .. light_bg .. ")",
            },
        },
        decoration = {
            rounding = 0,
            rounding_power = 2.0,
            dim_inactive = false,
            dim_strength = 0.0,
            shadow = not live and { enabled = false, range = 0, render_power = 1, color = "rgba(" .. shadow_hex .. "00)" } or nil,
            blur = {
                enabled = false,
                size = 4,
                passes = 1,
                vibrancy = 0.0,
                noise = 0.0,
                contrast = 1.0,
                new_optimizations = true,
            },
        },
        group = {
            groupbar = {
                gradient_rounding = 0,
                gradient_rounding_power = 2.0,
                blur = false,
            },
        },
        animations = { enabled = anim_on },
    })
    hl.curve("haikuSnappy", { type = "bezier", points = { { 0.2, 1.0 }, { 0.3, 1.0 } } })
    hl.animation({ leaf = "global", enabled = anim_on, speed = 1.6, bezier = "haikuSnappy" })
    hl.animation({ leaf = "windows", enabled = anim_on, speed = 1.6, bezier = "haikuSnappy" })
    hl.animation({ leaf = "windowsIn", enabled = anim_on, speed = 1.6, bezier = "haikuSnappy", style = "popin 99%" })
    hl.animation({ leaf = "windowsOut", enabled = anim_on, speed = 1.2, bezier = "haikuSnappy", style = "popin 99%" })
    hl.animation({ leaf = "fade", enabled = anim_on, speed = 1.4, bezier = "haikuSnappy" })
    hl.animation({ leaf = "border", enabled = false })
    hl.animation({ leaf = "borderangle", enabled = false })
elseif breeze then
    local blur_enabled = not battery_save
    hl.config({
        general = {
            gaps_in = bounded("gap") / 2,
            gaps_out = bounded("outer"),
            border_size = 1,
            col = {
                active_border = "rgb(" .. accent .. ")",
                inactive_border = "rgba(" .. light_bg .. "cc)",
            },
        },
        decoration = {
            rounding = 6,
            rounding_power = 2.0,
            dim_inactive = false,
            dim_strength = 0.0,
            shadow = not live and {
                enabled = true,
                range = 18,
                render_power = 3,
                color = "rgba(" .. shadow_hex .. "5c)",
            } or nil,
            blur = apply_blur_strength({
                enabled = blur_enabled,
                size = 5,
                passes = 2,
                vibrancy = 0.12,
                noise = 0.01,
                contrast = 0.96,
                new_optimizations = true,
            }),
        },
        group = {
            groupbar = {
                gradient_rounding = 6,
                gradient_rounding_power = 2.0,
                blur = blur_enabled,
            },
        },
        animations = { enabled = true },
    })
    hl.curve("breezeOut", { type = "bezier", points = { { 0.16, 1.0 }, { 0.3, 1.0 } } })
    hl.curve("oninixFadeOut", { type = "bezier", points = { { 0.215, 0.61 }, { 0.355, 1.0 } } })
    hl.animation({ leaf = "global", enabled = true, speed = 2.4, bezier = "breezeOut" })
    hl.animation({ leaf = "windows", enabled = true, speed = 2.4, bezier = "breezeOut" })
    hl.animation({ leaf = "windowsIn", enabled = true, speed = 2.4, bezier = "breezeOut", style = "popin 94%" })
    hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.6, bezier = "breezeOut", style = "popin 95%" })
    hl.animation({ leaf = "fade", enabled = true, speed = 2.0, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "fadeIn", enabled = true, speed = 1.6, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "fadeOut", enabled = true, speed = 1.4, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "border", enabled = true, speed = 2.4, bezier = "breezeOut" })
    hl.animation({ leaf = "borderangle", enabled = false })
else
    hl.config({
        general = {
            gaps_in = bounded("gap") / 2,
            gaps_out = bounded("outer"),
            border_size = 1,
            col = {
                active_border = "rgb(" .. accent .. ")",
                inactive_border = "rgb(" .. light_bg .. ")",
            },
        },
        decoration = {
            rounding = soft and metrics.radius_window or 0,
            rounding_power = 2.0,
            dim_inactive = false,
            dim_strength = 0.0,
            shadow = not live and { enabled = soft, range = 16, render_power = 3, color = "rgba(" .. shadow_hex .. "59)" } or nil,
            blur = apply_blur_strength({
                enabled = not battery_save,
                size = 6,
                passes = 3,
                vibrancy = 0.1696,
                noise = 0.0117,
                contrast = 0.8916,
                new_optimizations = true,
            }),
        },
        group = {
            groupbar = {
                gradient_rounding = soft and math.min(8, metrics.radius_window) or 0,
                gradient_rounding_power = 2.0,
                blur = not battery_save,
            },
        },
        animations = { enabled = prefs.motion == "subtle" or smooth },
    })
    hl.curve("oninixEase", { type = "bezier", points = { { 0.23, 1 }, { 0.32, 1 } } })
    hl.curve("oninixFadeOut", { type = "bezier", points = { { 0.215, 0.61 }, { 0.355, 1.0 } } })
    hl.animation({ leaf = "global", enabled = true, speed = smooth and 2.8 or 1.5, bezier = "oninixEase" })
    hl.animation({ leaf = "windows", enabled = true, speed = smooth and 2.8 or 1.5, bezier = "oninixEase" })
    hl.animation({ leaf = "windowsIn", enabled = true, speed = smooth and 2.8 or 1.5, bezier = "oninixEase", style = "popin 98%" })
    hl.animation({ leaf = "windowsOut", enabled = true, speed = smooth and 1.8 or 1.1, bezier = "oninixEase", style = "popin 98%" })
    hl.animation({ leaf = "fade", enabled = true, speed = smooth and 2.2 or 1.2, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "fadeIn", enabled = true, speed = smooth and 2.2 or 1.2, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "fadeOut", enabled = true, speed = smooth and 1.5 or 1.0, bezier = "oninixFadeOut" })
    hl.animation({ leaf = "border", enabled = false })
    hl.animation({ leaf = "borderangle", enabled = false })
end
hl.animation({ leaf = "workspaces", enabled = false })
