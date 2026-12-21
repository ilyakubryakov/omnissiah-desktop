local M = {}

M.english = {}
M.remembered = { kitty = true }
for _, entry in ipairs(require("prefs").lines("keyboard-apps")) do
    local class, policy = entry[1]:lower(), entry[2]
    M.english[class] = policy == "en"
    M.remembered[class] = policy == "remember"
end

function M.policy(class)
    class = (class or ""):lower()
    if M.english[class] then return "en" end
    if M.remembered[class] then
        return "remember"
    end
    return nil
end

function M.english_index(layouts)
    local i = 0
    for name in tostring(layouts or ""):gmatch("[^,]+") do
        if name:match("^%s*us%s*$") then return i end
        i = i + 1
    end
    return 0
end

local by_window, by_class = {}, {}
local last = nil
local requested = nil
local desired = nil
local request_id = 0

local function typing_keyboard(d)
    if d.type ~= "keyboard" or d.active_layout_index == nil then return false end
    local name = tostring(d.name or ""):lower()
    for _, excluded in ipairs({ "power-button", "sleep-button", "video-bus", "hotkeys",
        "consumer-control", "system-control", "virtual-keyboard", "headset", "wmi-" }) do
        if name:find(excluded, 1, true) then return false end
    end
    return true
end

local function main_keyboard()
    local first = nil
    for _, d in ipairs(hl.get_devices()) do
        if typing_keyboard(d) then
            if d.main then return d end
            first = first or d
        end
    end
    return first
end

local function current(keyboard)
    return desired or tonumber(keyboard.active_layout_index)
end

local run_switch

function M.switch_finished(id)
    if id ~= request_id or requested == nil then return end
    local completed, queued = requested, desired
    requested, desired = nil, nil
    if queued == completed then return end
    local keyboard = main_keyboard()
    if keyboard and queued ~= tonumber(keyboard.active_layout_index) then
        desired = queued
        run_switch(queued)
    end
end

run_switch = function(index)
    requested = index
    request_id = request_id + 1
    local id = request_id
    local main = main_keyboard()
    if not main then
        requested, desired = nil, nil
        return
    end
    local commands, mixed, main_selected = {}, false, false
    for _, d in ipairs(hl.get_devices()) do
        if typing_keyboard(d) then
            if d.layout ~= main.layout then mixed = true
            elseif type(d.name) == "string" and d.name ~= "all"
                and d.name:match("^[%w_.+:%-()]+$") then
                if d.name == main.name then main_selected = true end
                commands[#commands + 1] = ("switchxkblayout %s %d"):format(d.name, index)
            end
        end
    end
    if not mixed then commands = { ("switchxkblayout all %d"):format(index) } end
    if #commands == 0 or (mixed and not main_selected) then
        requested, desired = nil, nil
        if hl.notification then
            hl.notification.create({ text = "Keyboard layout unavailable for this device", timeout = 1800 })
        end
        return
    end
    commands[#commands + 1] = ('eval require("kblayout").switch_finished(%d)'):format(id)
    hl.exec_cmd("timeout 2s hyprctl --batch '" .. table.concat(commands, "; ") .. "'")
    hl.timer(function() M.switch_finished(id) end, { type = "oneshot", timeout = 2200 })
end

local function request(index)
    desired = index
    if requested == nil then run_switch(index) end
end

function M.cycle()
    local kb = main_keyboard()
    if not kb then return end
    local _, commas = tostring(kb.layout or ""):gsub(",", "")
    local w = hl.get_active_window()
    local index = ((current(kb) or 0) + 1) % (commas + 1)
    if w and M.policy(w.class) == "en" then
        local english_index = M.english_index(kb.layout)
        for _, d in ipairs(hl.get_devices()) do
            if typing_keyboard(d) and d.layout == kb.layout and current(d) ~= current(kb) then
                index = english_index
                break
            end
        end
    end
    request(index)
end

function M.target(class, address, english_index, memory)
    local policy = M.policy(class)
    if policy == "en" then return english_index end
    if policy == "remember" then
        local key = (class or ""):lower()
        return memory.by_window[address] or memory.by_class[key]
    end
    return nil
end

function M.focus(window)
    local keyboard = main_keyboard()
    if not keyboard then return end
    local now = current(keyboard)
    if last and now and M.policy(last.class) == "remember" then
        by_window[last.address] = now
        by_class[last.class] = now
    end
    last = nil
    if not window then return end
    local class = tostring(window.class or ""):lower()
    local address = tostring(window.address or "")
    last = { address = address, class = class }
    local want = M.target(class, address, M.english_index(keyboard.layout),
        { by_window = by_window, by_class = by_class })
    if want and want ~= now then request(want) end
end

local function is_window(value)
    local ok, address = pcall(function() return value.address end)
    return ok and address ~= nil
end

hl.on("window.active", function(window)
    if not is_window(window) then window = hl.get_active_window() end
    M.focus(window)
end)
hl.on("window.close", function(window)
    if not is_window(window) then return end
    local address = tostring(window.address)
    by_window[address] = nil
    if last and last.address == address then last = nil end
end)

function M._state() return { by_window = by_window, by_class = by_class, last = last } end
return M
