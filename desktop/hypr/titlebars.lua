
local M = {}
local ROOTS = "/nix/var/nix/gcroots/oninix-titlebars/"
local STATE = (os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")) .. "/oninix/"
local QUARANTINE = STATE .. "titlebars-quarantine"
local ENABLED = "/etc/oninix/titlebars-enabled"
local LOADED = STATE .. "titlebars-loaded"
M.WORKSPACE_TAG = "oninix-floating-workspace"
M.BAR_TAG = "oninix-titlebar"

M.self_framed = table.concat({
    "org\\.gnome\\..*", "org\\.quickshell", "(?i:steam|steamwebhelper|chatgpt|com\\.openai\\.chatgpt)",
}, "|")

M.BAR_HEIGHT = 30

function M.has_bar(window)
    if not M.active or not window then return false end
    if window.pinned or window.modal or (window.fullscreen or 0) ~= 0 then return false end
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
    local expected = ((slurp(ENABLED) or ""):match("^[^\n]*\n([^\n]+)") or "")
    if so == expected and exists(so) then return so end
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
    local window = 'window = "address:%WINDOW%"'
    hl.config({
        plugin = {
            hyprbars = {
                enabled = true,
                workspace_tag = M.BAR_TAG,
                bar_height = M.BAR_HEIGHT,
                bar_color = colors.bar or "rgb(303030)",
                bar_color_inactive = colors.bar_inactive or colors.bar or "rgb(303030)",
                col = { text = colors.text or "rgb(dededc)" },
                bar_text_font = "JetBrainsMono Nerd Font",
                bar_text_size = 11,
                bar_text_align = "left",
                bar_buttons_alignment = "right",
                bar_part_of_window = true,
                bar_precedence_over_border = true,
                bar_padding = 10,
                bar_button_padding = 8,
                button_rounding = 0,
                icon_on_hover = false,
                on_double_click = dispatch('hl.dispatch(hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle", ' .. window .. ' }))'),
            },
        },
    })

    hl.window_rule({ name = "oninix-titlebar-floating", match = { float = true }, tag = "+" .. M.BAR_TAG })
    hl.window_rule({ name = "oninix-titlebar-pinned", match = { pin = true }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-fullscreen", match = { fullscreen = true }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-modal", match = { modal = true }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-self-framed", match = { class = "^(" .. M.self_framed .. ")$" }, ["hyprbars:no_bar"] = true })
    hl.window_rule({ name = "oninix-titlebar-unity-helper", match = require("rules").unity_helper, ["hyprbars:no_bar"] = true })

    for _, button in ipairs({
        { icon = "×", shape = "close", action = dispatch('hl.dispatch(hl.dsp.window.close({ ' .. window .. ' }))') },
        { icon = "◫", shape = "tile", action = dispatch('require("windowmode").tile_window("address:%WINDOW%")') },
        { icon = "□", shape = "maximize", action = dispatch('hl.dispatch(hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle", ' .. window .. ' }))') },
        { icon = "−", shape = "minimize", action = dispatch('require("minimize").minimize("address:%WINDOW%")') },
    }) do
        hl.plugin.hyprbars.add_button({
            bg_color = colors.bar or "rgb(303030)",
            fg_color = colors.text or "rgb(dededc)",
            size = 20,
            icon = button.icon,
            shape = button.shape,
            action = button.action,
        })
    end
end

function M.loaded()
    for _, plugin in ipairs(hl.get_loaded_plugins and hl.get_loaded_plugins() or {}) do
        if plugin.name == "hyprbars" then return true end
    end
    return false
end

return M
