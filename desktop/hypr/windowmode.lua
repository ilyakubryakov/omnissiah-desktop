
local titlebars = require("titlebars")
local rules = require("rules")
local own_float = rules.own_float

local M = { enabled = false, modes = {} }
local state_dir = (os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")) .. "/oninix/"
local path = state_dir .. "window-mode.conf"
local tag = "oninix-mode-tiled"
local ws_tag = titlebars.WORKSPACE_TAG
local opened_tag = "oninix-mode-opened"
local LAST_WORKSPACE = 2147483647
local busy = false

local function has_tag(window, name)
    for _, value in ipairs(window.tags or {}) do
        if value == name or value == name .. "*" then return true end
    end
    return false
end

local function group_members(window)
    return (window and window.group and window.group.members) or (window and { window }) or {}
end

local function group_pinned(window)
    if not window then return false end
    if window.pinned then return true end
    for _, m in ipairs(group_members(window)) do
        if m.pinned then return true end
    end
    return false
end

local function managed_id(ws)
    if not ws or ws.special then return nil end
    local id = tonumber(ws.id)
    if not id or id < 1 then return nil end
    return id
end

function M.floating_ws(ws)
    local id = managed_id(ws)
    if not id then return false end
    local mode = M.modes[tostring(id)]
    if mode then return mode == "floating" end
    return M.enabled
end

function M.anything_floats()
    if M.enabled then return true end
    for _, mode in pairs(M.modes) do
        if mode == "floating" then return true end
    end
    return false
end

local function floating_ranges()
    local ranges = {}
    if M.enabled then
        local tiled = {}
        for id, mode in pairs(M.modes) do
            local n = tonumber(id)
            if n and n >= 1 and mode ~= "floating" then tiled[#tiled + 1] = n end
        end
        table.sort(tiled)
        local from = 1
        for _, n in ipairs(tiled) do
            if n > from then ranges[#ranges + 1] = { from, n - 1 } end
            from = math.max(from, n + 1)
        end
        ranges[#ranges + 1] = { from, LAST_WORKSPACE }
    else
        for id, mode in pairs(M.modes) do
            local n = tonumber(id)
            if n and n >= 1 and mode == "floating" then ranges[#ranges + 1] = { n, n } end
        end
        table.sort(ranges, function(a, b) return a[1] < b[1] end)
    end
    return ranges
end

local function workarea(window)
    local m = window.monitor
    if not m or not m.width then return nil end
    local width, height = m.width / m.scale, m.height / m.scale
    if (m.transform or 0) % 2 == 1 then width, height = height, width end
    local reserved = m.reserved or {}
    return (m.x or 0) + (reserved.left or 0), (m.y or 0) + (reserved.top or 0),
        width - (reserved.left or 0) - (reserved.right or 0), height - (reserved.top or 0) - (reserved.bottom or 0)
end

local OPEN_WIDTH = "min(1600,monitor_w*0.6)"
local OPEN_HEIGHT = "min(1100,monitor_h*0.75)"

local INSET = 10
local LONE_SHARE = 0.8

function M.in_place(spot, area, top)
    if not spot or not area or not spot.w or spot.w <= 0 or spot.h <= 0 then return nil end
    local slack = 1
    local in_view = spot.x >= area.x - slack and spot.y >= area.y - slack
        and spot.x + spot.w <= area.x + area.w + slack and spot.y + spot.h <= area.y + area.h + slack
    if not in_view then return nil end
    if spot.w > area.w * LONE_SHARE and spot.h > area.h * LONE_SHARE then return nil end
    local w, h = spot.w - 2 * INSET, spot.h - 2 * INSET - top
    if w < 200 or h < 120 then return nil end
    return { x = math.floor(spot.x + INSET), y = math.floor(spot.y + INSET + top), w = math.floor(w), h = math.floor(h) }
end

local function top_room(window)
    local members = (window.group and window.group.members) or { window }
    local room = 0
    for _, m in ipairs(members) do
        if titlebars.has_bar(m) then room = titlebars.BAR_HEIGHT; break end
    end
    if window.group and #members > 0 then
        local function num_cfg(key)
            local v = hl.get_config(key)
            return tonumber(v) or 0
        end
        local bar_h = num_cfg("group.groupbar.height")
        local gaps_out = num_cfg("group.groupbar.gaps_out")
        local ind_h = num_cfg("group.groupbar.indicator_height")
        local ind_gap = num_cfg("group.groupbar.indicator_gap")
        local upper = hl.get_config("group.groupbar.keep_upper_gap")
        local gap_count = (upper == false or upper == 0) and 1 or 2
        room = room + bar_h + ind_h + ind_gap + gap_count * gaps_out
    end
    return room
end

local function place(window, spot)
    local x0, y0, width, height = workarea(window)
    if not x0 then return false end
    if require("appsizes").apply(window, true) then return true end
    local fit = not require("gamerestore").busy()
        and M.in_place(spot, { x = x0, y = y0, w = width, h = height }, top_room(window))
    if fit then
        hl.dispatch(hl.dsp.window.resize({ window = window, relative = false, x = fit.w, y = fit.h }))
        hl.dispatch(hl.dsp.window.move({ window = window, x = fit.x, y = fit.y }))
        return false
    end
    hl.dispatch(hl.dsp.window.resize({ window = window, relative = false,
        x = math.floor(math.min(1600, width * 0.6)), y = math.floor(math.min(1100, height * 0.75)) }))
    hl.dispatch(hl.dsp.window.center({ window = window }))
    return true
end

local function cascade(window)
    local at = window.at
    if not at then return end
    local stepped = false
    for _ = 1, 8 do
        local taken = false
        for _, other in ipairs(hl.get_windows()) do
            local same_group = false
            for _, m in ipairs((window.group and window.group.members) or {}) do
                if m.address == other.address then same_group = true end
            end
            if other.address ~= window.address and not same_group and other.floating and other.mapped
                and other.workspace and window.workspace and other.workspace.id == window.workspace.id
                and other.at and math.abs(other.at.x - at.x) < 8 and math.abs(other.at.y - at.y) < 8 then
                taken = true
                break
            end
        end
        if not taken then break end
        hl.dispatch(hl.dsp.window.move({ window = window, x = 32, y = 32, relative = true }))
        at = { x = at.x + 32, y = at.y + 32 }
        stepped = true
    end
    local x0, y0, width, height = workarea(window)
    local size = window.size
    if not stepped or not x0 or not size then return end
    local w = math.min(size.x, math.floor(x0 + width - at.x))
    local h = math.min(size.y, math.floor(y0 + height - at.y))
    if w < size.x or h < size.y then
        hl.dispatch(hl.dsp.window.resize({ window = window, relative = false, x = w, y = h }))
        hl.dispatch(hl.dsp.window.move({ window = window, x = math.floor(at.x), y = math.floor(at.y) }))
    end
end

local function float_all(windows)
    local claiming = {}
    local all, seen = {}, {}
    for _, w in ipairs(windows) do
        local members = (w.group and w.group.members) or { w }
        for _, m in ipairs(members) do
            if m.address and not seen[m.address] then seen[m.address] = true; all[#all + 1] = m end
        end
    end
    windows = all
    local spots = {}
    for _, w in ipairs(windows) do
        hl.dispatch(hl.dsp.window.tag({ window = w, tag = "+" .. ws_tag }))
        if not w.floating and (w.fullscreen or 0) == 0 then
            hl.dispatch(hl.dsp.window.tag({ window = w, tag = "+" .. tag }))
            claiming[#claiming + 1] = w
            if w.at and w.size and w.address then
                spots[w.address] = { x = w.at.x, y = w.at.y, w = w.size.x, h = w.size.y }
            end
        end
    end
    local placed = {}
    for _, w in ipairs(claiming) do
        local first = (w.group and w.group.members and w.group.members[1]) or w
        if not placed[first.address or w.address] then
            placed[first.address or w.address] = true
            hl.dispatch(hl.dsp.window.float({ window = w, action = "enable" }))
            if place(w, spots[w.address] or spots[first.address or ""]) then
                cascade((w.address and hl.get_window("address:" .. w.address)) or w)
            end
        end
    end
end

local function tile(window)
    hl.dispatch(hl.dsp.window.tag({ window = window, tag = "-" .. ws_tag }))
    if not has_tag(window, tag) or group_pinned(window) then return end
    hl.dispatch(hl.dsp.window.tag({ window = window, tag = "-" .. tag }))
    hl.dispatch(hl.dsp.window.float({ window = window, action = "disable" }))
    require("appsizes").later(window)
end

local manual_prefix = "oninix-manual-tile-"

local function manual_tags(window)
    local out = {}
    for _, value in ipairs(window.tags or {}) do
        if value:sub(1, #manual_prefix) == manual_prefix then out[#out + 1] = value end
    end
    return out
end

local function drop_manual(window)
    for _, value in ipairs(manual_tags(window)) do
        hl.dispatch(hl.dsp.window.tag({ window = window, tag = "-" .. value }))
    end
end

local function manually_tiled(window)
    local id = managed_id(window.workspace)
    if id and not window.floating and require("gamerestore").take_tiled(window.address, id) then
        drop_manual(window)
        hl.dispatch(hl.dsp.window.tag({ window = window, tag = "+" .. manual_prefix .. id }))
        return true
    end
    local keep = false
    for _, value in ipairs(manual_tags(window)) do
        if id and not window.floating and value == manual_prefix .. id then
            keep = true
        else
            hl.dispatch(hl.dsp.window.tag({ window = window, tag = "-" .. value }))
        end
    end
    return keep
end

local function arrange(windows)
    local floating = {}
    for _, w in ipairs(windows) do
        if w.mapped then
            if not managed_id(w.workspace) then
                if has_tag(w, ws_tag) then hl.dispatch(hl.dsp.window.tag({ window = w, tag = "-" .. ws_tag })) end
            elseif M.floating_ws(w.workspace) then
                if not manually_tiled(w) then floating[#floating + 1] = w end
            else
                drop_manual(w)
                tile(w)
            end
        end
    end
    float_all(floating)
end

local function arrange_later(window)
    local address = window and window.address
    if not address then return end
    hl.timer(function()
        local w = hl.get_window("address:" .. address)
        if w then arrange({ w }) end
    end, { type = "oneshot", timeout = 1 })
end

local open_rules = 0
local function not_floating_on_their_own(match)
    local alternatives = {}
    for _, pattern in ipairs(own_float.class) do alternatives[#alternatives + 1] = "(?:" .. pattern .. ")" end
    match.class = "negative:^(?:" .. table.concat(alternatives, "|") .. ")$"
    alternatives = {}
    for _, pattern in ipairs(own_float.title) do alternatives[#alternatives + 1] = "(?:" .. pattern .. ")" end
    match.title = "negative:^(?:" .. table.concat(alternatives, "|") .. ")$"
    return match
end

local suppress_rules = 0
local function sync_rules()
    local ranges = floating_ranges()
    for i, r in ipairs(ranges) do
        hl.window_rule({
            name = "oninix-floating-open-" .. i, enabled = true,
            match = not_floating_on_their_own({ workspace = string.format("r[%d-%d]", r[1], r[2]), modal = false }),
            float = true, size = OPEN_WIDTH .. " " .. OPEN_HEIGHT, center = true, tag = "+" .. opened_tag,
        })
    end
    for i = #ranges + 1, open_rules do hl.window_rule({ name = "oninix-floating-open-" .. i, enabled = false }) end
    open_rules = math.max(open_rules, #ranges)

    local tiled, from = {}, 1
    for _, r in ipairs(ranges) do
        if r[1] > from then tiled[#tiled + 1] = { from, r[1] - 1 } end
        from = r[2] + 1
    end
    if from <= LAST_WORKSPACE then tiled[#tiled + 1] = { from, LAST_WORKSPACE } end
    for i, r in ipairs(tiled) do
        hl.window_rule({ name = "oninix-tiling-maximize-" .. i, enabled = true,
            match = { workspace = string.format("r[%d-%d]", r[1], r[2]) }, suppress_event = "maximize" })
    end
    for i = #tiled + 1, suppress_rules do hl.window_rule({ name = "oninix-tiling-maximize-" .. i, enabled = false }) end
    suppress_rules = math.max(suppress_rules, #tiled)
end

local function desktop_effects()
    local dir = os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")
    if dir == "" then dir = os.getenv("HOME") .. "/.local/state" end
    local env_effects = os.getenv("ONINIX_HYPR_EFFECTS")
    local effects = (env_effects == "omarchy" or env_effects == "haiku" or env_effects == "breeze") and env_effects or "classic"
    local f = io.open(dir .. "/theme/desktop.conf", "r")
    if not f then return effects end
    for line in f:lines() do
        local eff = line:match("^effects=([%w_]+)%s*$")
        if eff then effects = eff end
    end
    f:close()
    return effects
end

local floating_ready = false
local function set_up_floating()
    if floating_ready then return titlebars.setup() end
    floating_ready = true
    if desktop_effects() ~= "haiku" and not hl.get_config("decoration.shadow.enabled") then
        local colors = ONINIX_TITLEBAR or {}
        hl.config({ decoration = { shadow = { enabled = true, range = 16, render_power = 3, color = colors.shadow or "rgba(00000059)" } } })
        hl.window_rule({ name = "oninix-no-shadow", match = { class = ".*" }, no_shadow = true })
        hl.window_rule({ name = "oninix-floating-shadow", match = { float = true }, no_shadow = false })
        hl.window_rule({ name = "oninix-floating-control-shadow", match = { class = "^(org\\.quickshell)$", title = "^(Control Station)$" }, no_shadow = true })
        if rules.unity_helper then
            hl.window_rule({ name = "oninix-unity-helper-no-shadow", match = rules.unity_helper, no_shadow = true })
        end
    end
    return titlebars.setup()
end

local function opened(window)
    if not window or not window.mapped then return end
    if not M.floating_ws(window.workspace) then
        if has_tag(window, opened_tag) and managed_id(window.workspace) then
            hl.dispatch(hl.dsp.window.tag({ window = window, tag = "+" .. tag }))
            tile(window)
        end
        return
    end
    hl.dispatch(hl.dsp.window.tag({ window = window, tag = "+" .. ws_tag }))
    local claimed = has_tag(window, opened_tag)
    local own_floating = not claimed and window.floating
    if claimed then
        hl.dispatch(hl.dsp.window.tag({ window = window, tag = "+" .. tag }))
    elseif not window.floating then
        float_all({ window })
    end
    for _, other in ipairs(own_floating and {} or hl.get_windows()) do
        if other.address ~= window.address and other.workspace and window.workspace
            and other.workspace.id == window.workspace.id and (other.fullscreen or 0) == 1 then
            hl.dispatch(hl.dsp.window.fullscreen({ window = other, mode = "maximized", action = "unset" }))
        end
    end
    cascade(window)
end

local function apply_all()
    hl.config({ group = { auto_group = not M.enabled } })
    sync_rules()
    set_up_floating()
    arrange(hl.get_windows())
end

local function save(enabled, modes)
    local f, err = io.open(path .. ".tmp", "w")
    if not f then error(err) end
    f:write("mode=" .. (enabled and "floating" or "tiling") .. "\n")
    local ids = {}
    for id in pairs(modes) do ids[#ids + 1] = tonumber(id) end
    table.sort(ids)
    for _, id in ipairs(ids) do f:write("ws." .. id .. "=" .. modes[tostring(id)] .. "\n") end
    f:close()
end

local function change(enabled, modes)
    if busy then return end
    busy = true
    local before_enabled, before_modes = M.enabled, M.modes
    local ok, err = pcall(function()
        save(enabled, modes)
        M.enabled, M.modes = enabled, modes
        apply_all()
        local saved, why = os.rename(path .. ".tmp", path)
        if not saved then error(why) end
    end)
    if not ok then
        os.remove(path .. ".tmp")
        M.enabled, M.modes = before_enabled, before_modes
        pcall(apply_all)
    end
    busy = false
    if not ok then error(err) end
end

local function copy(modes)
    local out = {}
    for k, v in pairs(modes) do out[k] = v end
    return out
end

function M.set(on) change(on, M.modes) end
function M.toggle() M.set(not M.enabled) end

function M.toggle_workspace(ws)
    ws = ws or hl.get_active_workspace()
    local id = managed_id(ws)
    if not id then return nil end
    local want = M.floating_ws(ws) and "tiling" or "floating"
    local modes = copy(M.modes)
    if (want == "floating") == M.enabled then modes[tostring(id)] = nil else modes[tostring(id)] = want end
    change(M.enabled, modes)
    return want
end

local HINTED = state_dir .. "window-tile-hinted"

local function hint_once()
    local seen = io.open(HINTED, "r")
    if seen then seen:close(); return end
    hl.notification.create({ text = "Window tiled. Super+V floats it again.", timeout = 6000 })
    os.execute("mkdir -p '" .. state_dir .. "'")
    local file = io.open(HINTED, "w")
    if file then file:close() end
end

local function target(selector)
    if not selector then return hl.get_active_window() end
    local window = hl.get_window(selector)
    local want = tostring(selector):match("^address:(.+)$")
    if not window or not want or tostring(window.address):lower() ~= want:lower() then return nil end
    return window
end

local function unpin_group(window)
    local had_pin = false
    for _, m in ipairs(group_members(window)) do
        if m.pinned then
            had_pin = true
            hl.dispatch(hl.dsp.window.pin({ window = m }))
        end
    end
    return had_pin
end

local function mark_manual_tile(window)
    if not window or not M.floating_ws(window.workspace) then return end
    local id = managed_id(window.workspace)
    if not id then return end
    local mark = manual_prefix .. id
    for _, w in ipairs(group_members(window)) do
        hl.dispatch(hl.dsp.window.tag({ window = w, tag = "-" .. tag }))
        hl.dispatch(hl.dsp.window.tag({ window = w, tag = "-" .. ws_tag }))
        hl.dispatch(hl.dsp.window.tag({ window = w, tag = "+" .. mark }))
    end
end

local function refresh(window)
    return (window and window.address and hl.get_window("address:" .. window.address)) or window
end

function M.tile_window(selector)
    local window = target(selector)
    if not window or not window.mapped or not window.floating then return end
    if unpin_group(window) then window = refresh(window) end
    if (window.fullscreen or 0) ~= 0 then
        hl.dispatch(hl.dsp.window.fullscreen({ window = window, mode = "maximized", action = "unset" }))
    end
    mark_manual_tile(window)
    hl.dispatch(hl.dsp.window.float({ window = window, action = "disable" }))
    require("appsizes").later(window)
    hint_once()
end

function M.toggle_float_window(selector)
    local window = target(selector)
    if window and M.floating_ws(window.workspace) then
        if window.floating then M.tile_window("address:" .. window.address)
        else M.float_window("address:" .. window.address) end
        return
    end
    if window and unpin_group(window) then window = refresh(window) end
    hl.dispatch(hl.dsp.window.float({ window = window, action = "toggle" }))
    if window then require("appsizes").later(window) end
end

function M.pin_window(selector)
    local window = target(selector)
    if not window or not window.mapped then return false end
    if window.pinned then
        hl.dispatch(hl.dsp.window.pin({ window = window }))
        local fresh = refresh(window)
        if fresh and fresh.pinned then return false end
        hl.notification.create({ text = "Unpinned", timeout = 1200 })
        return true
    end
    if not window.floating then
        hl.notification.create({ text = "Pin works on floating windows (Super+V first).", timeout = 2500 })
        return false
    end
    local mon = window.monitor
    local mon_special = mon and (mon.active_special_workspace or mon.special_workspace)
    local special_open = (mon_special ~= nil and (mon_special.id == nil or mon_special.id ~= 0))
        or (hl.get_active_special_workspace and hl.get_active_special_workspace() ~= nil)
    if (window.workspace and window.workspace.special) or special_open then
        hl.notification.create({ text = "Close the special workspace before pinning a window.", timeout = 2500 })
        return false
    end
    local fs = window.fullscreen or 0
    if fs == 1 then
        hl.notification.create({ text = "Unmaximize the window before pinning it.", timeout = 2500 })
        return false
    elseif fs >= 2 then
        return false
    end
    hl.dispatch(hl.dsp.window.pin({ window = window }))
    local fresh = refresh(window)
    if not fresh or not fresh.pinned then return false end
    for _, m in ipairs(group_members(fresh)) do
        if has_tag(m, tag) then
            hl.dispatch(hl.dsp.window.tag({ window = m, tag = "-" .. tag }))
        end
    end
    hl.notification.create({ text = "Pinned to all workspaces", timeout = 1200 })
    return true
end

function M.float_window(selector)
    local window = target(selector)
    if not window or not window.mapped or window.floating or not M.floating_ws(window.workspace) then return false end
    for _, w in ipairs((window.group and window.group.members) or { window }) do drop_manual(w) end
    arrange({ hl.get_window("address:" .. window.address) or window })
    return true
end

for _, kv in ipairs(require("prefs").lines("window-mode")) do
    if kv[1] == "mode" then
        M.enabled = kv[2] == "floating"
    else
        local id = kv[1]:match("^ws%.(%d+)$")
        if id and (kv[2] == "floating" or kv[2] == "tiling") then M.modes[id] = kv[2] end
    end
end

hl.on("window.open", function(w) opened(w) end)
hl.on("window.move_to_workspace", function(w) arrange_later(w) end)
hl.on("window.fullscreen", function(w) arrange_later(w) end)

local ok, err = pcall(apply_all)
if not ok then hl.notification.create({ text = "Window mode: " .. tostring(err), timeout = 8000 }) end
return M
