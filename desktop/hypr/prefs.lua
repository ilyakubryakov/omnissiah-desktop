local M = {}
local state = os.getenv("XDG_STATE_HOME")
if not state or state == "" then state = os.getenv("HOME") .. "/.local/state" end
local dir = state .. "/oninix/"

function M.lines(name)
    local out = {}
    local file = io.open(dir .. name .. ".conf", "r")
    if not file then return out end
    for line in file:lines() do
        local key, value = line:match("^([%w%._ %-]+)=([%w%.,%-%+]+)$")
        if key then out[#out + 1] = { key, value } end
    end
    file:close()
    return out
end

function M.number(value, low, high, default)
    return math.max(low, math.min(high, tonumber(value) or default))
end

return M
