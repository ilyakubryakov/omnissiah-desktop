# theme:out=hyprland-colors.lua
# theme:comment=--
hl.config({
	general = {
		col = {
			active_border = "rgb({{accent:hex}})",
			inactive_border = "rgb({{light_background:hex}})",
		},
	},
	group = {
		col = {
			border_active = "rgb({{accent:hex}})",
			border_inactive = "rgb({{light_background:hex}})",
			border_locked_active = "rgb({{red:hex}})",
			border_locked_inactive = "rgb({{light_background:hex}})",
		},
		groupbar = {
			text_color = "rgb({{foreground:hex}})",
			text_color_inactive = "rgb({{muted:hex}})",
			text_color_locked_active = "rgb({{foreground:hex}})",
			text_color_locked_inactive = "rgb({{muted:hex}})",
			col = {
				active = "rgb({{selection:hex}})",
				inactive = "rgb({{dark_background:hex}})",
				locked_active = "rgb({{selection:hex}})",
				locked_inactive = "rgb({{dark_background:hex}})",
			},
		},
	},
	misc = {
		background_color = "rgb({{background:hex}})",
	},
})

ONINIX_TITLEBAR = {
	bar = "rgb({{light_background:hex}})",
	bar_inactive = "rgb({{dark_background:hex}})",
	text = "rgb({{foreground:hex}})",
	shadow = "rgba({{shadow:hex}}59)",
}
ONINIX_PALETTE = {
	accent = "{{accent:hex}}",
	cyan = "{{cyan:hex}}",
	blue = "{{blue:hex}}",
	yellow = "{{yellow:hex}}",
	light_background = "{{light_background:hex}}",
	dark_background = "{{dark_background:hex}}",
	background = "{{background:hex}}",
	foreground = "{{foreground:hex}}",
	bright = "{{bright_foreground:hex}}",
	selection = "{{selection:hex}}",
	shadow = "{{shadow:hex}}",
}
