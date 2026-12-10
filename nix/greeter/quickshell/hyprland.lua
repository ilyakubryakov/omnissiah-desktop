
local client = os.getenv("ONINIX_GREETER_CLIENT") or "quickshell"
local hyprctl = os.getenv("ONINIX_GREETER_HYPRCTL") or "hyprctl"

hl.config({
	input = {
		kb_layout = os.getenv("ONINIX_GREETER_LAYOUTS") or "us",
		kb_options = "grp:caps_toggle",
	},
	misc = {
		disable_hyprland_logo = true,
		disable_splash_rendering = true,
		force_default_wallpaper = 0,
	},
	animations = { enabled = false },
})

for _, option in ipairs({
	{ "ecosystem.no_update_news", { ecosystem = { no_update_news = true } } },
	{ "ecosystem.no_donation_nag", { ecosystem = { no_donation_nag = true } } },
	{ "misc.disable_watchdog_warning", { misc = { disable_watchdog_warning = true } } },
}) do
	if hl.get_config(option[1]) ~= nil then hl.config(option[2]) end
end

hl.on("hyprland.start", function()
	hl.exec_cmd(client .. "; " .. hyprctl .. " dispatch 'hl.dsp.exit()'")
end)
