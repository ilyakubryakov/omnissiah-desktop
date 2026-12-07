
local M = {}

M.sizes = {}
for _, entry in ipairs(require("prefs").lines("app-sizes")) do
    local width, height = entry[2]:match("^(%d+)x(%d+)$")
    width, height = tonumber(width), tonumber(height)
    if width and height and width >= 100 and height >= 80 and width <= 8192 and height <= 8192 then
        local class = "^" .. entry[1]:gsub("([^%w])", "%%%1") .. "$"
        M.sizes[#M.sizes + 1] = { class = class, w = width, h = height }
    end
end

local MARGIN = 10

function M.for_window(window)
    local class = window and window.class or ""
    for _, s in ipairs(M.sizes) do
        if class:find(s.class) then return s end
    end
end

local function workarea(window)
    local m = window.monitor
    if not m or not m.width then return nil end
    local width, height = m.width / (m.scale or 1), m.height / (m.scale or 1)
    if (m.transform or 0) % 2 == 1 then width, height = height, width end
    local r = m.reserved or {}
    return (m.x or 0) + (r.left or 0), (m.y or 0) + (r.top or 0),
        width - (r.left or 0) - (r.right or 0), height - (r.top or 0) - (r.bottom or 0)
end

local function skipped(window)
    return window.pinned or (window.fullscreen or 0) ~= 0
        or (window.group and window.group.members and #window.group.members > 1)
end

local function fit_floating(window, s)
    local x0, y0, width, height = workarea(window)
    if not x0 then return end
    local titlebars = require("titlebars")
    local bar = titlebars.has_bar(window) and titlebars.BAR_HEIGHT or 0
    local w = math.min(s.w, math.floor(width - 2 * MARGIN))
    local h = math.min(s.h, math.floor(height - bar - 2 * MARGIN))
    if w < 1 or h < 1 then return false end
    hl.dispatch(hl.dsp.window.resize({ window = window, relative = false, x = w, y = h }))
    hl.dispatch(hl.dsp.window.move({ window = window,
        x = math.floor(x0 + (width - w) / 2), y = math.floor(y0 + bar + (height - bar - h) / 2) }))
    return true
end

local function fit_tiled(address, target, sign, last, tries, flipped)
    local w = hl.get_window("address:" .. address)
    if not w or w.floating or skipped(w) or not w.size then return end
    if require("gamerestore").busy() or not w.workspace or tostring(w.workspace.name or ""):find("^special") then return end
    local gap = target - w.size.x
    if math.abs(gap) <= 2 or tries == 0 then return end
    if last then
        local still = math.abs(math.abs(gap) - math.abs(last)) <= 1
        if still and flipped then return end
        if still or math.abs(gap) > math.abs(last) then sign, flipped = -sign, true end
    end
    hl.dispatch(hl.dsp.window.resize({ window = w, relative = true, x = sign * gap, y = 0 }))
    hl.timer(function() fit_tiled(address, target, sign, gap, tries - 1, flipped) end, { type = "oneshot", timeout = 60 })
end

function M.apply(window, floating)
    local s = M.for_window(window)
    if not s or skipped(window) then return false end
    if floating then
        return fit_floating(window, s) == true
    elseif window.address then
        fit_tiled(window.address, s.w, 1, nil, 4, false)
    end
    return true
end

local serial = 0
local generation = {}
function M.later(window)
    if not M.for_window(window) or not window.address then return end
    local address = window.address
    local now = hl.get_window("address:" .. address)
    local floating = (now or window).floating
    serial = serial + 1
    local gen = serial
    generation[address] = gen
    hl.timer(function()
        if generation[address] ~= gen then return end
        generation[address] = nil
        local w = hl.get_window("address:" .. address)
        if require("gamerestore").busy() then return end
        if w and w.mapped and w.workspace and not tostring(w.workspace.name or ""):find("^special")
            and w.floating == floating then
            M.apply(w, w.floating)
        end
    end, { type = "oneshot", timeout = 150 })
end

hl.on("window.close", function(window)
    if window and window.address then generation[window.address] = nil end
end)
hl.on("window.open", M.later)
hl.on("window.move_to_workspace", M.later)

return M
