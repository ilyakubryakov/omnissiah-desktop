

local floating = {
	"(?i)^(battle\\.net(\\.exe)?)$",
	"^(org\\.pulseaudio\\.pavucontrol|pavucontrol)$",
	"^(alsa-scarlett-gui|com\\.focusrite\\.alsa-scarlett-gui)$",
	"^(org\\.kde\\.polkit-kde-authentication-agent-1)$",
	"^(xdg-desktop-portal.*)$",
	"^(folio-chooser)$",
	"^(org\\.kde\\.kwalletmanager5?)$",
	"^(nm-connection-editor)$",
	"^(nmtui)$",
	"^(blueman-manager)$",
}
hl.window_rule({ match = { class = "^omacalc$" }, float = true, size = { 326, 546 } })
hl.window_rule({ match = { class = "^(org\\.quickshell)$", title = "^(Install OniNix|Welcome to OniNix)$" }, float = true, center = true })
for _, class in ipairs(floating) do
	hl.window_rule({ match = { class = class }, float = true })
end

hl.window_rule({ match = { class = "^(com\\.gabm\\.satty)$" }, float = true, center = true })

hl.window_rule({ match = { class = "(?i)^(battle\\.net(\\.exe)?)$", title = "^(Battle\\.net)$" }, size = { 1238, 963 }, center = true })

hl.window_rule({ match = { class = "(?i)^wow.*\\.exe$" }, render_unfocused = true })

hl.window_rule({ match = { class = "^(1Password|com\\.onepassword\\.OnePassword)$" }, float = true, center = true })

hl.window_rule({ match = { class = "^REAPER$", title = "^(REAPER( [^v].*)?|About REAPER.*|Actions|MIDI take.*|Render.*|Tuner|Control Surface Settings|Configure MIDI.*|New electronic session|AI Stems.*|New guitar session|Voice tools|FX:.*|Add FX.*|Customize.*|Toolbar.*|Project (Settings|Bay).*|Select toolbar icon|Set toolbar item.*|Import stems.*)$" }, float = true, center = true })

-- idle-lock-guard distinguishes real fullscreen from maximized windows.

for _, kv in ipairs(require("prefs").lines("workspaces")) do
    local ws = tonumber(kv[2])
    if ws and ws >= 1 and ws <= 10 then
        local class = (kv[1]:gsub("[%.%-%+%*%?%(%)%[%]%^%$|]", "\\%0"))
        hl.window_rule({ match = { class = "^(" .. class .. ")$" }, workspace = tostring(math.floor(ws)) })
    end
end

local pip_title = "^(Picture.in.[Pp]icture)$"
hl.window_rule({ match = { title = pip_title }, float = true, pin = true })

hl.layer_rule({ match = { namespace = "^(quickshell.*)$" }, no_anim = true })

hl.window_rule({ match = { class = "^(org\\.quickshell)$", title = "^(Wallpaper (for .*|gallery|collection)|Live wallpapers)$" }, float = true, center = true })
hl.window_rule({ match = { class = "^(org\\.quickshell)$", title = "^(Music visualizer)$" }, float = true, center = true, idle_inhibit = "none" })
hl.window_rule({ match = { class = "^(org\\.quickshell)$", title = "^(Control Station)$" }, float = true, center = true, no_anim = true, border_size = 0, no_blur = true, rounding = 22, rounding_power = 2 })

hl.layer_rule({ match = { namespace = "^oninix-(panel|omarchy-bar|dock|plasma-panel|beos-deskbar)$" }, blur = true, ignore_alpha = 0.05, no_anim = true })
hl.window_rule({ match = { class = "^(org\\.quickshell)$", title = "^(Launchpad)$" }, float = true, center = true, no_anim = true, no_blur = true })
hl.layer_rule({ match = { namespace = "^oninix-launchpad$" }, blur = true, xray = false, ignore_alpha = 0.5, no_anim = true })
hl.layer_rule({ match = { namespace = "^oninix-(card|calendar|notebook|notifications|desktop|desktop-menu|beos-menu|plasma-popup)$" }, no_anim = true })
hl.layer_rule({ match = { namespace = "^oninix-(audio-osd|dictation|switcher|tool|notification-popups|screenshot-preview|click-catcher|dock-reservation|beos-reservation|plasma-reservation|wallpaper|restart-cover|color-picker|agent-details)$" }, no_anim = true })
do
    local state = os.getenv("XDG_STATE_HOME")
    if not state or state == "" then state = os.getenv("HOME") .. "/.local/state" end
    local sf = io.open(state .. "/theme/shell.json", "r")
    local raw = ""
    if sf then
        raw = sf:read("a") or ""
        sf:close()
    end
    local style = raw:match('"layout"%s*:%s*"([%a]+)"') or os.getenv("ONINIX_DESKTOP_STYLE")
    local glass_off = raw:find('"dockGlassPopups"%s*:%s*false') ~= nil
    if (style == "omarchy" and not glass_off) or style == "plasma" then
        hl.layer_rule({ match = { namespace = "^oninix-(card|audio-osd|switcher|desktop-menu|plasma-popup)$" }, blur = true, ignore_alpha = 0.05 })
    end
end

hl.layer_rule({ match = { namespace = "^rofi$" }, no_anim = true })

hl.window_rule({ match = { class = "^REAPER$", title = "^(FX: Track [0-9]+.*)$" }, float = true, no_anim = true })

hl.window_rule({ match = { class = "^(unity-hub|unityhub)$" }, float = true, center = true })
hl.window_rule({ match = { class = "^(Unity-[0-9][0-9a-z.]*|Unity)$" }, float = true, center = true })
local unity_helper = { class = "^(Unity-[0-9][0-9a-z.]*)$", title = "^(Unity-[0-9][0-9a-z.]*)$" }
hl.window_rule({ match = unity_helper, no_focus = true, border_size = 0, no_shadow = true, no_blur = true, no_anim = true })

return {
	unity_helper = unity_helper,
	pip_title = pip_title,
	own_float = {
		class = {
			"(?i)battle\\.net(\\.exe)?", "org\\.pulseaudio\\.pavucontrol|pavucontrol",
			"alsa-scarlett-gui|com\\.focusrite\\.alsa-scarlett-gui", "org\\.kde\\.polkit-kde-authentication-agent-1",
			"xdg-desktop-portal.*", "folio-chooser", "omacalc", "org\\.kde\\.kwalletmanager5?", "nm-connection-editor", "nmtui", "blueman-manager",
			"1Password|com\\.onepassword\\.OnePassword", "org\\.quickshell",
			"unity-hub|unityhub", "Unity-[0-9][0-9a-z.]*|Unity",
		},
		title = {
			"Picture.in.[Pp]icture",
			"REAPER( [^v].*)?|About REAPER.*|Actions|MIDI take.*|Render.*|Tuner|Control Surface Settings|Configure MIDI.*|New electronic session|AI Stems.*|New guitar session|Voice tools|FX:.*|Add FX.*|Customize.*|Toolbar.*|Project (Settings|Bay).*|Select toolbar icon|Set toolbar item.*|Import stems.*",
		},
	},
}
