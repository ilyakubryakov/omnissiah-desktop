.pragma library

function number(value, decimals = 0) {
    return Number.isFinite(value) ? value.toFixed(decimals) : "-"
}

function percent(value) {
    return Number.isFinite(value) ? number(value) + "%" : "-"
}

function fraction(value, whole = 100) {
    return Number.isFinite(value) ? Math.max(0, Math.min(1, value / whole)) : 0
}

function duration(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) return "-"
    if (seconds === 0) return "0 min"
    if (seconds < 60) return "<1 min"
    const minutes = Math.floor(seconds / 60)
    const hours = Math.floor(minutes / 60)
    const remainder = minutes % 60
    return hours ? hours + " h " + remainder + " min" : minutes + " min"
}

function stateLabel(state, battery, now = Date.now() / 1000) {
    const limit = battery?.charge_limit
    if (state === "pending-charge" && battery?.on_battery === false && limit?.limited === true &&
        !limit.top_up && !limit.pending_reboot && Number.isFinite(limit.limit) &&
        battery.percent >= limit.limit - 1 && Number.isFinite(battery.rate_w) && Math.abs(battery.rate_w) <= 0.2 &&
        now >= battery.sampled_at && now - battery.sampled_at < 60) return "At charge limit"
    return ({
        charging: "Charging", discharging: "Discharging", full: "Fully charged", empty: "Empty",
        "pending-charge": "Not charging", "pending-discharge": "Waiting to discharge"
    })[state] || "Battery status unavailable"
}

function rateAndTime(battery) {
    const charging = battery.state === "charging"
    const remaining = charging ? battery.time_to_full_s : battery.time_to_empty_s
    const parts = []
    if (Number.isFinite(battery.rate_w)) parts.push(number(battery.rate_w, 1) + " W")
    if ((charging || battery.state === "discharging") && remaining > 0)
        parts.push(duration(remaining) + (charging ? " to full" : " left"))
    return parts.join(" · ")
}

function limitDescription(limit) {
    const restart = limit.pending_reboot ? "Restart to apply the charge limit." : ""
    const policy = limit.mode === "Custom" ? (limit.start != null && limit.value != null
        ? "Dell Custom · " + limit.start + "% to " + limit.value + "%" : "Dell Custom · thresholds unavailable")
        : limit.mode ? "Dell " + limit.mode + " · firmware managed" : ""
    const restore = limit.top_up?.original
    const once = restore ? "After top-up · " + restore.mode +
        (restore.mode === "Custom" ? " " + restore.start + "% to " + restore.end + "%" : "") : ""
    const off = limit.restore_mode ? "Turn off to restore " + limit.restore_mode : ""
    const threshold = restore ? "Charging may wait until the battery drops below 95%." : ""
    return [policy, once, threshold, off, restart, limit.reason].filter(Boolean).join("\n")
}

function profileReason(battery) {
    if (!battery?.present) return ""
    if (!battery.on_battery) return "External power"
    if (battery.manual_profile) return "Manual choice until plugged in"
    if (battery.call) return "Call mode"
    if (battery.low_battery) return "Low battery"
    return battery.policy_active ? "Battery policy" : "On battery"
}

function limitIs80(limit) {
    if (!limit.top_up) return limit.limit === 80
    if (limit.top_up.original) return limit.top_up.original.mode === "Custom" && limit.top_up.original.end === 80
    return limit.top_up.restore === 80 || limit.top_up.restore === "Maximize Battery Health Management"
}

function canTopUp(limit) {
    return !!limit.top_up || (limit.once === true && !limit.pending_reboot &&
        (limit.mode === "Adaptive" || limit.mode === "Long Life" || (limit.value !== 100 && limit.limit !== 100)))
}

function iconState(battery) {
    const valid = !!(battery && Number.isFinite(battery.percent))
    const pct = valid ? Math.max(0, Math.min(100, Math.round(battery.percent))) : 0
    const status = battery && typeof battery.status === "string" ? battery.status : ""
    const charging = status === "Charging"
    const discharging = status === "Discharging"
    const level = charging ? "charging"
        : valid && discharging && pct <= 15 ? "low"
        : valid && discharging && pct <= 25 ? "warn"
        : "normal"
    return {
        valid: valid,
        percent: pct,
        fraction: valid ? fraction(battery.percent) : 0,
        charging: charging,
        level: level,
        label: valid ? pct + "%" : "--",
    }
}
