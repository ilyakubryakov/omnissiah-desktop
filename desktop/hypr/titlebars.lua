
local M = {}
local ROOTS = "/nix/var/nix/gcroots/oninix-titlebars/"
local state_dir = os.getenv("XDG_STATE_HOME")
if not state_dir or state_dir == "" then state_dir = os.getenv("HOME") .. "/.local/state" end
local STATE = state_dir .. "/oninix/"
local QUARANTINE = STATE .. "titlebars-quarantine"
local ENABLED = "/etc/oninix/titlebars-enabled"
local LOADED = STATE .. "titlebars-loaded"
M.WORKSPACE_TAG = "oninix-floating-workspace"
M.BAR_TAG = "oninix-titlebar"

M.self_framed = table.concat({
    "org\\.gnome\\..*", "org\\.quickshell", "(?i:steam|steamwebhelper|chatgpt|com\\.openai\\.chatgpt)",
}, "|")

local DEFAULT_BAR_HEIGHT = 30
M.BAR_HEIGHT = DEFAULT_BAR_HEIGHT

function M.has_bar(window)
    if not M.active or not window then return false end
    if window.modal or (window.fullscreen or 0) ~= 0 then return false end
    local title = window.title or ""
    if title:match("^Picture.in.[Pp]icture$") then return false end
    local helper = window.class and window.class:match("^Unity%-%d[%da-z.]*$")
    if helper and window.title and window.title:match("^Unity%-%d[%da-z.]*$") then return false end
    local class = window.class or ""
    local lower = class:lower()
    if class:match("^org%.gnome%.") or class == "org.quickshell" or lower == "steam"
        or lower == "steamwebhelper" or lower == "chatgpt" or lower == "com.openai.chatgpt" then return false end
    return true
end

local function exists(path)
    local file = io.open(path, "r")
    if not file then return false end
    file:close()
    return true
end

local function read(command)
    local pipe = io.popen(command)
    if not pipe then return "" end
    local out = pipe:read("*a") or ""
    pipe:close()
    return (out:gsub("%s+$", ""))
end

local function slurp(path)
    local file = io.open(path, "r")
    if not file then return nil end
    local out = file:read("*a")
    file:close()
    return out
end

local cached_pid, cached_exe
local function compositor()
    if not cached_pid then
        cached_pid = read("echo $PPID")
        cached_exe = read("readlink /proc/" .. cached_pid .. "/exe 2>/dev/null")
    end
    return cached_pid, cached_exe
end

local function boot_id()
    return (slurp("/proc/sys/kernel/random/boot_id") or ""):gsub("%s+$", "")
end

local function plugin_path()
    local _, exe = compositor()
    local key = exe:match("^/nix/store/([^/]+)/")
    if not key or not key:match("^[%w%.%-_+]+$") then return nil end
    local so = read("readlink -f '" .. ROOTS .. key .. "/lib/omarchy-hyprland-titlebars/titlebars.so' 2>/dev/null")
    local expected_key, expected_plugin = (slurp(ENABLED) or ""):match("^([^\n]+)\n([^\n]+)")
    if not expected_key or (key == expected_key and so ~= expected_plugin) then return nil end
    if so:match("^/nix/store/[%w%.%-_+]+/[%w%.%-_/+]+$") and exists(so) then return so end
    return nil
end

local function dispatch(lua)
    return "hyprctl eval '" .. lua .. "'"
end

local function quarantine(reason)
    os.execute("mkdir -p '" .. STATE .. "'")
    local file = io.open(QUARANTINE, "w")
    if file then file:write(os.date("!%Y-%m-%dT%H:%M:%SZ") .. " " .. reason .. "\n"); file:close() end
    hl.notification.create({ timeout = 20000, text = "Titlebars are off: " .. reason .. ". "
        .. "To turn them back on, delete " .. QUARANTINE .. " and run hyprctl reload." })
end

local function write_record(plugin, state)
    os.execute("mkdir -p '" .. STATE .. "'")
    local tmp = LOADED .. ".tmp"
    local file = io.open(tmp, "w")
    if not file then return false end
    local pid = compositor()
    local body = boot_id() .. "\n" .. pid .. "\n" .. plugin .. "\n" .. os.time() .. "\n" .. state .. "\n"
    file:write(body)
    file:close()
    os.rename(tmp, LOADED)
    return slurp(LOADED) == body
end

local GRACE = 120
local function check_last_session()
    local text = slurp(LOADED)
    if not text then return false end
    local boot, pid, since, state = text:match("^(%S+)\n(%d+)\n%S+\n(%d+)\n(%a+)")
    if pid == compositor() and boot == boot_id() then return false end
    if not boot or not boot:match("^%x[%x%-]*$") then os.remove(LOADED); return false end
    local scope = boot == boot_id() and "-b" or ("-b " .. boot:gsub("-", ""))
    if read("journalctl --no-pager -q " .. scope .. " -n 1 -o cat >/dev/null 2>&1 && echo ok") ~= "ok" then
        os.remove(LOADED)
        quarantine("the journal of the last session that loaded the titlebars plugin cannot be read")
        return false
    end
    local hit = read("journalctl --no-pager -q " .. scope .. " --since=@" .. since
        .. " -t systemd-coredump -g 'Process " .. pid .. " \\(' -o short-unix -n 1 --reverse 2>/dev/null")
    local at = tonumber(hit:match("^(%d+)"))
    if at then
        os.remove(LOADED)
        if state == "loaded" or at - tonumber(since) <= 30 then
            quarantine("Hyprland crashed in a session that loaded the titlebars plugin")
        end
        return false
    end
    local uptime = tonumber(read("ps -o etimes= -p " .. compositor()):match("%d+") or "") or GRACE
    if uptime < GRACE then return true end
    os.remove(LOADED)
    return false
end
local pending = check_last_session()
local function look_again(tries)
    hl.timer(function()
        pending = check_last_session()
        if not pending then M.setup()
        elseif tries > 1 then look_again(tries - 1) end
    end, { type = "oneshot", timeout = (tries == 10 and GRACE or 15) * 1000 })
end
if pending then look_again(10) end

hl.on("hyprland.shutdown", function()
    local text = slurp(LOADED)
    if text and text:match("^%S+\n(%d+)\n") == compositor() then os.remove(LOADED) end
end)

local ready, retrying, attempts = false, false, 0

local function retry_when_built()
    if retrying or attempts >= 120 then return end
    retrying, attempts = true, attempts + 1
    hl.timer(function()
        retrying = false
        M.setup()
    end, { type = "oneshot", timeout = 30000 })
end

function M.setup()
    if ready then return end
    if not exists(ENABLED) or exists(QUARANTINE) then
        if hl.plugin.hyprbars then hl.config({ plugin = { hyprbars = { enabled = false } } }) end
        return
    end
    if pending or check_last_session() then return end
    local plugin = plugin_path()
    if not plugin then retry_when_built(); return end
    if not write_record(plugin, hl.plugin.hyprbars and "loaded" or "attempt") then return end
    ready = true
    if not hl.plugin.hyprbars then
        hl.exec_cmd("hyprctl plugin load '" .. plugin .. "'")
        return
    end

    M.active = true
    local colors = ONINIX_TITLEBAR or {}
    local pal = ONINIX_PALETTE or {}
    local window = 'window = "address:%WINDOW%"'

    local env_effects = os.getenv("ONINIX_HYPR_EFFECTS")
    local effects = (env_effects == "omarchy" or env_effects == "haiku" or env_effects == "breeze") and env_effects or "classic"
    local desktop_conf = slurp(state_dir .. "/theme/desktop.conf") or ""
    for line in desktop_conf:gmatch("[^\r\n]+") do
        local eff = line:match("^effects=([%w_]+)%s*$")
        if eff then effects = eff end
    end
    local shell_json = slurp(state_dir .. "/theme/shell.json") or ""
    local tab_dbl = shell_json:match('"beosTabDoubleClick"%s*:%s*"([%w_]+)"') or "minimize"
    local tab_mid = shell_json:match('"beosTabMiddleClick"%s*:%s*"([%w_]+)"') or "lower"

    local is_haiku = effects == "haiku"
    local is_breeze = effects == "breeze"

    local function hex_luminance(hex)
        if type(hex) ~= "string" then return 0.5 end
        local h = hex:gsub("^#", "")
        if #h ~= 6 then return 0.5 end
        local function lin(v)
            v = v / 255
            return v <= 0.03928 and (v / 12.92) or ((v + 0.055) / 1.055) ^ 2.4
        end
        local r = lin(tonumber(h:sub(1, 2), 16) or 0)
        local g = lin(tonumber(h:sub(3, 4), 16) or 0)
        local b = lin(tonumber(h:sub(5, 6), 16) or 0)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    end
    local function hex_contrast(a, b)
        local la, lb = hex_luminance(a), hex_luminance(b)
        if la < lb then la, lb = lb, la end
        return (la + 0.05) / (lb + 0.05)
    end
    local function best_ink(bg, candidates)
        local pick, best_ratio = nil, 0
        for _, c in ipairs(candidates) do
            if type(c) == "string" and #c:gsub("^#", "") == 6 then
                local clean = c:gsub("^#", "")
                local ratio = hex_contrast(bg, clean)
                if ratio > best_ratio then
                    best_ratio = ratio
                    pick = clean
                end
            end
        end
        if pick and best_ratio >= 4.5 then return pick end
        for _, c in ipairs({ "000000", "ffffff" }) do
            local ratio = hex_contrast(bg, c)
            if ratio > best_ratio then
                best_ratio = ratio
                pick = c
            end
        end
        return pick or "ffffff"
    end
    local function pick_pin_active(bg, candidates, fallback)
        for _, c in ipairs(candidates) do
            if type(c) == "string" then
                local clean = c:gsub("^#", "")
                if #clean == 6 and hex_contrast(bg, clean) >= 4.5 then return clean end
            end
        end
        return fallback
    end

    local function supports_haiku_tabs()
        for _, p in ipairs(hl.get_loaded_plugins and hl.get_loaded_plugins() or {}) do
            if p.name == "hyprbars" and p.version and p.version ~= "1.0" then return true end
        end
        return false
    end

    local v11_tabs = supports_haiku_tabs()
    local ink_candidates = {}
    for _, key in ipairs({ "dark_background", "background", "foreground", "bright" }) do
        if pal[key] then ink_candidates[#ink_candidates + 1] = pal[key] end
    end

    local haiku_tab_hex = pal.yellow or pal.accent or "e0b84c"
    local haiku_ink_hex = best_ink(haiku_tab_hex, ink_candidates)
    local pin_candidates = {}
    for _, key in ipairs({ "accent", "blue", "cyan" }) do
        if pal[key] then pin_candidates[#pin_candidates + 1] = pal[key] end
    end
    local haiku_pin_active = pick_pin_active(haiku_tab_hex, pin_candidates, haiku_ink_hex)

    local bar_color = is_haiku and ("rgb(" .. haiku_tab_hex .. ")") or (colors.bar or "rgb(303030)")
    local bar_inactive = colors.bar_inactive or colors.bar or "rgb(303030)"
    local bar_inactive_hex = bar_inactive:match("rgb%((%x%x%x%x%x%x)%)") or pal.dark_background or pal.background or "303030"
    local haiku_inactive_ink_hex = best_ink(bar_inactive_hex, ink_candidates)
    if is_haiku and not v11_tabs and hex_contrast(bar_inactive_hex, haiku_ink_hex) < 4.5 then
        bar_inactive = bar_color
    end
    local text_color = is_haiku and ("rgb(" .. haiku_ink_hex .. ")") or (colors.text or "rgb(dededc)")

    local dbl_action = dispatch('hl.dispatch(hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle", ' .. window .. ' }))')
    if is_haiku and tab_dbl == "minimize" then
        dbl_action = dispatch('require("minimize").minimize("address:%WINDOW%")')
    end

    local mid_action = ""
    if is_haiku then
        if tab_mid == "lower" then
            mid_action = dispatch('hl.dispatch(hl.dsp.window.alter_zorder({ mode = "bottom", ' .. window .. ' }))')
        elseif tab_mid == "close" then
            mid_action = dispatch('hl.dispatch(hl.dsp.window.close({ ' .. window .. ' }))')
        end
    end

    M.BAR_HEIGHT = is_haiku and 26 or DEFAULT_BAR_HEIGHT

    local hyprbars_cfg = {
        enabled = true,
        workspace_tag = M.BAR_TAG,
        bar_height = M.BAR_HEIGHT,
        bar_color = bar_color,
        bar_color_inactive = bar_inactive,
        col = { text = text_color },
        bar_text_font = "JetBrainsMono Nerd Font",
        bar_text_size = is_haiku and 10 or 11,
        bar_text_align = is_breeze and "center" or "left",
        bar_buttons_alignment = "right",
        bar_part_of_window = not (is_haiku and v11_tabs),
        bar_precedence_over_border = not (is_haiku and v11_tabs),
        bar_padding = is_haiku and 6 or 10,
        bar_button_padding = is_haiku and 5 or 8,
        button_rounding = is_breeze and 10 or 0,
        icon_on_hover = false,
        on_double_click = dbl_action,
    }
    if v11_tabs then
        hyprbars_cfg.on_middle_click = mid_action
        hyprbars_cfg.bar_tab_mode = is_haiku
        hyprbars_cfg.bar_tab_min_width = 160
        hyprbars_cfg.bar_border_size = is_haiku and 1 or 0
        hyprbars_cfg.bar_border_color = is_haiku and ("rgb(" .. (pal.selection or "444444") .. ")") or "rgba(00000000)"
        if is_haiku then
            hyprbars_cfg.col.text_inactive = "rgb(" .. haiku_inactive_ink_hex .. ")"
            hyprbars_cfg.inactive_button_color = bar_inactive
        end
    end

    hl.config({
        plugin = {
            hyprbars = hyprbars_cfg,
        },
    })

    hl.window_rule({ name = "oninix-titlebar-floating", match = { float = true }, tag = "+" .. M.BAR_TAG })
    local rules = require("rules")
    hl.window_rule({ name = "oninix-titlebar-pip", match = { title = rules.pip_title or "^(Picture.in.[Pp]icture)$" }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-fullscreen", match = { fullscreen = true }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-modal", match = { modal = true }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-self-framed", match = { class = "^(" .. M.self_framed .. ")$" }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-unity-helper", match = rules.unity_helper, ["hyprbars:no_bar"] = true })
    local accent = ONINIX_PALETTE and ONINIX_PALETTE.accent
    if accent and not is_haiku then
        hl.window_rule({ name = "oninix-titlebar-pin-accent", match = { pin = true }, ["hyprbars:title_color"] = "rgb(" .. accent .. ")" })
    end

    local buttons
    if is_haiku then
        buttons = {
            { icon = "□", shape = "beos_close", align = "left", action = dispatch('hl.dispatch(hl.dsp.window.close({ ' .. window .. ' }))') },
            { icon = "◫", shape = "zoom", action = dispatch('hl.dispatch(hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle", ' .. window .. ' }))') },
            {
                icon = "󰐃", shape = "pin",
                active_color = "rgb(" .. haiku_pin_active .. ")",
                action = dispatch('require("windowmode").pin_window("address:%WINDOW%")'),
            },
            { icon = "◫", shape = "tile", action = dispatch('require("windowmode").tile_window("address:%WINDOW%")') },
        }
    else
        buttons = {
            { icon = "×", shape = "close", action = dispatch('hl.dispatch(hl.dsp.window.close({ ' .. window .. ' }))') },
            { icon = "◫", shape = "tile", action = dispatch('require("windowmode").tile_window("address:%WINDOW%")') },
            { icon = "□", shape = "maximize", action = dispatch('hl.dispatch(hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle", ' .. window .. ' }))') },
            { icon = "−", shape = "minimize", action = dispatch('require("minimize").minimize("address:%WINDOW%")') },
            {
                icon = "󰐃", shape = "pin", align = "left",
                active_color = accent and ("rgb(" .. accent .. ")") or nil,
                action = dispatch('require("windowmode").pin_window("address:%WINDOW%")'),
            },
        }
    end

    for _, button in ipairs(buttons) do
        local spec = {
            bg_color = bar_color,
            fg_color = text_color,
            size = is_haiku and 17 or 20,
            icon = button.icon,
            action = button.action,
        }
        if button.shape then spec.shape = button.shape end
        if button.align then spec.align = button.align end
        if button.active_color then spec.active_color = button.active_color end
        hl.plugin.hyprbars.add_button(spec)
    end
end

function M.loaded()
    for _, plugin in ipairs(hl.get_loaded_plugins and hl.get_loaded_plugins() or {}) do
        if plugin.name == "hyprbars" then return true end
    end
    return false
end

return M
