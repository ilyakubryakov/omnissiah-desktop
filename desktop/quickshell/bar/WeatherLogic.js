.pragma library

const weekdays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]

function weekday(date) {
    if (typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return ""
    const utc = new Date(date + "T00:00:00Z")
    return Number.isFinite(utc.getTime()) && utc.toISOString().slice(0, 10) === date
        ? weekdays[utc.getUTCDay()] : ""
}

function roundTemp(temp) {
    return Number.isFinite(temp) ? Math.round(temp) + "°" : ""
}

function nextDays(daily, today) {
    const days = []
    for (const day of Array.isArray(daily) ? daily : []) {
        if (!day || day.date <= today) continue
        const label = weekday(day.date)
        if (!label) continue
        days.push({
            weekday: label,
            code: day.code ?? -1,
            high: roundTemp(day.tempMax) || "--",
            low: roundTemp(day.tempMin) || "--",
            precipitation: Number.isFinite(day.precipProb) && day.precipProb >= 30 ? day.precipProb + "%" : ""
        })
        if (days.length === 3) break
    }
    return days
}
