
hl.env("XCURSOR_THEME", "Breeze_Light")
hl.env("XCURSOR_SIZE", "24")

if os.getenv("ONINIX_SOFTWARE_CURSOR") == "1" then
	hl.config({ cursor = { no_hardware_cursors = true } })
end

hl.config({
	general = {
		gaps_in = 0,
		gaps_out = 0,
		border_size = 1,
		layout = "dwindle",
		resize_on_border = true,
	},
	decoration = {
		rounding = 0,
		shadow = { enabled = false },
		blur = {
			enabled = true,
			size = 6,
			passes = 3,
			new_optimizations = true,
		},
	},
	animations = { enabled = false },
	input = {
		kb_options = "grp:caps_toggle",
		numlock_by_default = true,
		follow_mouse = 2,
		float_switch_override_focus = 0,
	},
	dwindle = {
		preserve_split = true,
	},
	group = {
		auto_group = true,
		groupbar = {
			font_family = "Inter",
			font_size = 12,
			font_weight_active = "semibold",
			font_weight_inactive = "normal",
			height = 24,
			gradients = true,
			gradient_rounding = 8,
			gradient_rounding_power = 2.0,
			gradient_round_only_edges = false,
			indicator_height = 0,
			gaps_in = 4,
			gaps_out = 4,
			keep_upper_gap = true,
			text_padding = 0,
			blur = true,
			render_titles = true,
		},
	},
	ecosystem = {
		no_update_news = true,
		no_donation_nag = true,
	},
	misc = {
		focus_on_activate = false,
		on_focus_under_fullscreen = 1,
		disable_hyprland_logo = true,
		disable_splash_rendering = true,
		force_default_wallpaper = 0,
		background_color = "rgb(121010)",
		allow_session_lock_restore = true,
		key_press_enables_dpms = true,
		mouse_move_enables_dpms = true,
	},
	xwayland = {
		force_zero_scaling = true,
	},
	render = {
		cm_auto_hdr = 0,
	},
})

local prefs = require("prefs")
local default_layouts = os.getenv("ONINIX_XKB_LAYOUT") or "us,ru"
local input = {
    layouts = default_layouts, repeat_rate = "25", repeat_delay = "600",
    mouse_speed = "0", mouse_natural = "no",
    touchpad_speed = "-0.15", touchpad_accel = "adaptive",
    scroll = "0.85", natural = "yes", tap = "yes",
    tap_drag = "yes", disable_while_typing = "yes", clickfinger = "yes",
    gesture_horizontal = "workspace", gesture_up = "expose", gesture_down = "launchpad",
    swipe_distance = "240", swipe_cancel = "0.25",
    swipe_invert = "yes", swipe_create_new = "yes",
}
for _, kv in ipairs(prefs.lines("input")) do
    if input[kv[1]] then input[kv[1]] = kv[2] end
end
hl.config({ input = {
    kb_layout = input.layouts:match("^[a-z]+[a-z,]*$") and input.layouts or default_layouts,
    repeat_rate = prefs.number(input.repeat_rate, 10, 80, 25),
    repeat_delay = prefs.number(input.repeat_delay, 150, 1000, 600),
    sensitivity = prefs.number(input.mouse_speed, -1, 1, 0),
    natural_scroll = input.mouse_natural == "yes",
    touchpad = {
        natural_scroll = input.natural == "yes",
        tap_to_click = input.tap == "yes",
        tap_and_drag = input.tap_drag == "yes",
        disable_while_typing = input.disable_while_typing == "yes",
        clickfinger_behavior = input.clickfinger == "yes",
        scroll_factor = prefs.number(input.scroll, 0.1, 2, 0.85),
    },
} })

local touchpad_speed = prefs.number(input.touchpad_speed, -1, 1, -0.15)
local touchpad_accel = (input.touchpad_accel == "flat") and "flat" or "adaptive"

local function is_touchpad_device(d)
    if not d or d.type ~= "pointer" then return false end
    local name = (d.name or ""):lower()
    return name:find("touchpad", 1, true) ~= nil or name:find("trackpad", 1, true) ~= nil
end

local function apply_touchpad_devices()
    if not hl.get_devices or not hl.device then return false end
    local found = false
    for _, d in ipairs(hl.get_devices()) do
        if is_touchpad_device(d) then
            found = true
            hl.device({ name = d.name, sensitivity = touchpad_speed, accel_profile = touchpad_accel })
        end
    end
    return found
end

local ipc = "oninix-shell ipc call "
local launcher_bin = "oninix-launcher"
local function normalize_gesture(dir, action, fallback)
    if dir == "horizontal" then
        return (action == "workspace" or action == "off") and action or fallback
    end
    return (action == "expose" or action == "launchpad" or action == "launcher" or action == "off") and action or fallback
end

local registered_gestures = {}
local gestures_initialized = false
local apply_touchpad_gestures

local function register_gesture(dir, action)
    if not hl.gesture then return end
    if dir ~= "horizontal" and dir ~= "up" and dir ~= "down" then return end
    if registered_gestures[dir] then
        hl.gesture({ fingers = 3, direction = dir, action = "unset" })
        registered_gestures[dir] = false
    end
    if dir == "horizontal" then
        if action == "workspace" then
            hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })
            registered_gestures[dir] = true
        end
        return
    end
    if action == "expose" then
        hl.gesture({ fingers = 3, direction = dir, action = function() hl.exec_cmd(ipc .. "expose gestureUp") end })
        registered_gestures[dir] = true
    elseif action == "launchpad" then
        hl.gesture({ fingers = 3, direction = dir, action = function() hl.exec_cmd(ipc .. "expose gestureDown") end })
        registered_gestures[dir] = true
    elseif action == "launcher" then
        hl.gesture({ fingers = 3, direction = dir, action = function() hl.exec_cmd(launcher_bin) end })
        registered_gestures[dir] = true
    end
end

apply_touchpad_gestures = function()
    if gestures_initialized then return end
    gestures_initialized = true
    hl.config({ gestures = {
        workspace_swipe_distance = math.floor(prefs.number(input.swipe_distance, 120, 500, 240) + 0.5),
        workspace_swipe_cancel_ratio = prefs.number(input.swipe_cancel, 0.1, 0.5, 0.25),
        workspace_swipe_min_speed_to_force = 20,
        workspace_swipe_direction_lock = true,
        workspace_swipe_invert = input.swipe_invert == "yes",
        workspace_swipe_create_new = input.swipe_create_new == "yes",
    } })
    register_gesture("horizontal", normalize_gesture("horizontal", input.gesture_horizontal, "workspace"))
    register_gesture("up", normalize_gesture("up", input.gesture_up, "expose"))
    register_gesture("down", normalize_gesture("down", input.gesture_down, "launchpad"))
end

_G.oninix_apply_gesture = function(dir, action)
    apply_touchpad_gestures()
    local fallback = dir == "horizontal" and "workspace" or (dir == "up" and "expose" or "launchpad")
    register_gesture(dir, normalize_gesture(dir, action, fallback))
end

local function apply_touchpad_all()
    local found = apply_touchpad_devices()
    if os.getenv("ONINIX_LAPTOP") == "1" or found then
        apply_touchpad_gestures()
    end
end

_G.oninix_apply_touchpad = function(speed, accel)
    if type(speed) == "number" and speed >= -1 and speed <= 1 then touchpad_speed = speed end
    if accel == "flat" or accel == "adaptive" then touchpad_accel = accel end
    apply_touchpad_all()
end

apply_touchpad_all()
if hl.on then
    hl.on("hyprland.start", apply_touchpad_all)
end
