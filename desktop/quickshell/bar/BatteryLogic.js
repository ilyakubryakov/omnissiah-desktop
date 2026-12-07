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

function stateLabel(state) {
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
    return [restart, limit.reason].filter(Boolean).join("\n")
}

function limitIs80(limit) {
    if (!limit.top_up) return limit.limit === 80
    return limit.top_up.restore === 80 || limit.top_up.restore === "Maximize Battery Health Management"
}
