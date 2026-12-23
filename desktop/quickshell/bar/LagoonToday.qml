pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared
import "CalendarLogic.js" as Calendar

// The wallpaper shows counts and times only. The existing Notebook,
// calendar and notification center own the content and editing actions.
Item {
    id: root
    required property string kind
    property var cal: null
    property bool preview: false
    signal openPanel(string page)
    readonly property var heading: ({
        tasks: ["Tasks", "\u{F0135}"], notes: ["Notes", "\u{F03EB}"],
        timers: ["Timers", "\u{F0150}"], focus: ["Focus", "\u{F0376}"],
        upnext: ["Up next", "\u{F00ED}"], countdown: ["Countdown", "\u{F051F}"],
        attention: ["Attention", "\u{F009A}"], deliveries: ["Deliveries", "\u{F00A2}"]
    })[kind] || ["", ""]
    readonly property bool calendar: kind === "upnext" || kind === "countdown"
    readonly property bool timePanel: kind === "timers" || kind === "focus"
    readonly property bool blocked: SessionLock.locked || Shared.StationMode.gaming
    readonly property bool live: visible && !preview && Shared.PowerState.screenOn && !blocked

    component Caption: UiLabel {
        Layout.fillWidth: true
        font.pixelSize: Shared.DesktopStyle.textLabel
        color: Colors.muted
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.NoWrap
        elide: Text.ElideRight
    }
    component NumberLabel: Caption {
        color: Colors.foreground
        font.pixelSize: Shared.DesktopStyle.px(48)
        font.features: { "tnum": 1 }
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: Shared.DesktopStyle.textTitle
    }
    component Action: UiButton {
        Layout.fillWidth: true
        Layout.preferredHeight: Shared.DesktopStyle.touchTarget
        radius: height / 2
    }
    component Stats: RowLayout {
        required property var entries
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space2
        Repeater {
            model: parent.entries
            Rectangle {
                id: stat
                required property var modelData
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                implicitHeight: Shared.DesktopStyle.px(68)
                radius: Shared.DesktopStyle.radiusCard
                color: Colors.controlFill
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: Shared.DesktopStyle.space2
                    spacing: 0
                    Caption {
                        text: String(stat.modelData[1])
                        color: Colors.accent
                        font.pixelSize: Shared.DesktopStyle.textTitle
                        font.weight: Font.DemiBold
                    }
                    Caption { text: stat.modelData[0]; font.pixelSize: Shared.DesktopStyle.textSmall }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Shared.DesktopStyle.space3
        enabled: !root.preview && !root.blocked
        RowLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2
            UiIcon { text: root.heading[1]; color: Colors.accent }
            UiLabel {
                text: root.heading[0]
                font.weight: Font.DemiBold
                font.pixelSize: Shared.DesktopStyle.textTitle
                Layout.fillWidth: true
            }
            UiLabel {
                visible: root.calendar
                text: !root.cal?.ready ? "Unavailable" : !root.cal.configured ? "Not connected"
                    : root.cal.stale || root.cal.broken?.length ? "Saved events" : ""
                color: Colors.statusWarning
                font.pixelSize: Shared.DesktopStyle.textSmall
            }
        }
        Loader {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            Layout.minimumHeight: 0
            sourceComponent: root.calendar ? agenda : root.timePanel ? timers : overview
        }
    }

    Component {
        id: agenda
        ColumnLayout {
            id: dates
            readonly property bool connected: !!root.cal?.ready && !!root.cal.configured
            readonly property bool counting: root.kind === "countdown"
            readonly property double now: clock.date.getTime()
            readonly property var events: connected ? Calendar.upcoming(counting
                ? root.cal.events.filter(e => !e.a) : root.cal.events, now, 3) : []
            readonly property var next: events[0]
            readonly property bool underway: !!next && Calendar.ongoing(next, now)
            readonly property int minutes: !next ? 0 : Math.max(0,
                Math.ceil(((underway ? Calendar.endTime(next) : Date.parse(next.s)) - now) / 60000))
            spacing: Shared.DesktopStyle.space2
            SystemClock { id: clock; precision: SystemClock.Minutes; enabled: root.live }

            RowLayout {
                visible: !dates.counting
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space1
                Repeater {
                    model: 7
                    Rectangle {
                        id: day
                        required property int index
                        readonly property date date: new Date(clock.date.getFullYear(), clock.date.getMonth(), clock.date.getDate() + index)
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        implicitHeight: Shared.DesktopStyle.px(64)
                        radius: Shared.DesktopStyle.radiusControl
                        color: index ? Colors.controlFill : Colors.accent
                        Column {
                            anchors.centerIn: parent
                            spacing: Shared.DesktopStyle.space1
                            UiLabel {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: Qt.formatDate(day.date, "ddd")
                                font.pixelSize: Shared.DesktopStyle.textCaption
                                color: day.index ? Colors.muted : Colors.onAccent
                            }
                            UiLabel {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: day.date.getDate()
                                font.weight: Font.DemiBold
                                color: day.index ? Colors.foreground : Colors.onAccent
                            }
                        }
                    }
                }
            }
            Item { Layout.fillHeight: true }
            Caption {
                visible: !dates.next
                text: !dates.connected ? "Connect a calendar to see events"
                    : dates.counting ? "No timed events ahead" : "No upcoming events"
            }
            Caption {
                visible: dates.counting && !!dates.next
                text: dates.underway ? "Current event ends in" : "Next event starts in"
                color: Colors.accent
            }
            NumberLabel {
                visible: dates.counting && !!dates.next
                text: dates.minutes >= 1440 ? Math.floor(dates.minutes / 1440) + "d " + Math.floor(dates.minutes / 60) % 24 + "h"
                    : dates.minutes >= 60 ? Math.floor(dates.minutes / 60) + "h " + dates.minutes % 60 + "m" : dates.minutes + " min"
            }
            Repeater {
                model: dates.counting ? dates.events.slice(0, 1) : dates.events
                Rectangle {
                    id: event
                    required property var modelData
                    readonly property bool active: Calendar.ongoing(modelData, dates.now)
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(42)
                    radius: Shared.DesktopStyle.radiusControl
                    color: event.active ? Qt.alpha(Colors.accent, 0.14) : Colors.controlFill
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Shared.DesktopStyle.space3
                        anchors.rightMargin: anchors.leftMargin
                        spacing: Shared.DesktopStyle.space2
                        UiLabel {
                            text: Qt.formatDateTime(new Date(event.modelData.s), "ddd d MMM")
                            color: Colors.accent
                            font.pixelSize: Shared.DesktopStyle.textSmall
                        }
                        Caption {
                            text: event.modelData.a ? "All day" : Qt.formatDateTime(new Date(event.modelData.s), "HH:mm")
                                + (Calendar.duration(event.modelData) ? " - " + Qt.formatDateTime(new Date(event.modelData.e), "HH:mm") : "")
                            color: Colors.foreground
                            horizontalAlignment: Text.AlignRight
                        }
                        UiLabel {
                            visible: !!text
                            text: event.active ? "Now" : event.modelData.a ? "" : Calendar.countdown(event.modelData, dates.now)
                            color: Colors.accent
                            font.pixelSize: Shared.DesktopStyle.textSmall
                        }
                    }
                }
            }
            Item { Layout.fillHeight: true }
            Action {
                text: dates.connected ? "Open calendar" : "Calendar accounts"
                glyph: "\u{F00ED}"
                onClicked: root.openPanel(dates.connected ? "calendar" : "calendars")
            }
        }
    }

    Component {
        id: timers
        ColumnLayout {
            id: time
            readonly property bool focusMode: root.kind === "focus"
            property int preset: focusMode ? 25 : 5
            readonly property var queue: focusMode ? [] : NotebookData.jobs.filter(job => job.kind === "timer"
                && (job.state === "running" || job.state === "paused")).sort((a, b) =>
                    Number(a.state === "paused") - Number(b.state === "paused") || a.due - b.due)
            readonly property var current: queue.find(job => job.state === "paused" || job.due * 1000 > now)
            readonly property bool paused: current?.state === "paused"
            readonly property bool active: focusMode ? LagoonUsage.focusUntil > 0 : !!current
            property double now: Date.now()
            onQueueChanged: now = Date.now()
            readonly property int remaining: !active ? preset * 60 : Math.max(0, Math.ceil(paused ? current.remaining
                : ((focusMode ? LagoonUsage.focusUntil : current.due * 1000) - now) / 1000))
            readonly property int duration: !active ? preset * 60 : focusMode ? 0 : current.duration
            spacing: Shared.DesktopStyle.space3
            Timer {
                interval: 1000
                running: root.live && time.active && !time.paused
                triggeredOnStart: true
                repeat: true
                onTriggered: time.now = Date.now()
            }
            function pad(n) { return String(n).padStart(2, "0") }
            Item { Layout.fillHeight: true }
            Caption {
                text: time.paused ? "Paused" : !time.active ? (time.focusMode ? "Focus interval" : "Quick timer")
                    : time.focusMode ? "Focusing" : "Time remaining"
                color: Colors.accent
            }
            NumberLabel {
                text: (time.remaining >= 3600 ? Math.floor(time.remaining / 3600) + ":" : "")
                    + time.pad(Math.floor(time.remaining / 60) % 60) + ":" + time.pad(time.remaining % 60)
                font.pixelSize: Shared.DesktopStyle.px(64)
            }
            Rectangle {
                visible: time.active && time.duration > 0
                Layout.fillWidth: true
                Layout.leftMargin: Shared.DesktopStyle.space6
                Layout.rightMargin: Layout.leftMargin
                implicitHeight: Shared.DesktopStyle.px(6)
                radius: height / 2
                color: Colors.controlFill
                Rectangle {
                    height: parent.height
                    width: parent.width * Math.min(1, time.remaining / Math.max(1, time.duration))
                    radius: height / 2
                    color: Colors.accent
                }
            }
            Item { Layout.fillHeight: true }
            Segmented {
                visible: !time.active
                Layout.fillWidth: true
                model: (time.focusMode ? [15, 25, 50] : [1, 5, 15, 30]).map(n => ({id: String(n), title: n + " min"}))
                current: String(time.preset)
                onChosen: id => time.preset = Number(id)
            }
            Caption {
                visible: time.active
                text: time.paused ? "Resume when ready" : "Ends at " + Qt.formatDateTime(
                    new Date(time.focusMode ? LagoonUsage.focusUntil : (time.current?.due ?? 0) * 1000), "HH:mm")
            }
            RowLayout {
                Layout.fillWidth: true
                Action {
                    primary: !time.active
                    text: !time.active ? "Start" : time.focusMode ? "Stop" : time.paused ? "Resume" : "Pause"
                    glyph: !time.active || time.paused ? "\u{F040A}" : time.focusMode ? "\u{F04DB}" : "\u{F03E4}"
                    enabled: time.focusMode || NotebookData.ready && NotebookData.initialized
                    onClicked: {
                        if (time.focusMode) LagoonUsage.focus(time.active ? 0 : time.preset)
                        else if (time.current) NotebookData.call({op: time.paused ? "resume" : "pause", id: time.current.id})
                        else NotebookData.call({op: "add", kind: "timer", label: "", seconds: time.preset * 60})
                    }
                }
                Action {
                    text: time.focusMode ? "Do not disturb" : "All timers"
                    selected: time.focusMode && !!DesktopData.controls.dnd
                    enabled: !time.focusMode || !DesktopData.busy
                    onClicked: time.focusMode ? DesktopData.act("dnd") : root.openPanel("timers")
                }
            }
        }
    }

    Component {
        id: overview
        ColumnLayout {
            id: info
            readonly property bool tasks: root.kind === "tasks"
            readonly property bool notes: root.kind === "notes"
            readonly property bool attention: root.kind === "attention"
            readonly property bool deliveries: root.kind === "deliveries"
            readonly property bool notebook: notes || tasks
            readonly property int total: tasks ? NotebookData.tasks.length : 0
            readonly property int done: tasks ? NotebookData.tasks.filter(t => t.done).length : 0
            readonly property var counts: deliveries ? deliveryCounts(DesktopData.notifications) : []
            readonly property bool ready: !notebook || NotebookData.ready && NotebookData.initialized
            spacing: Shared.DesktopStyle.space2

            function deliveryCounts(snapshot) {
                const counts = [0, 0, 0]
                const seen = new Set()
                for (const n of (snapshot?.current || []).concat(snapshot?.history || [])) {
                    if (!n) continue
                    const key = n.row ? "row-" + n.row : n.id ? n.id + "-" + (n.time || 0) : n
                    if (seen.has(key)) continue
                    seen.add(key)
                    const text = (n.app_name || "") + " " + (n.summary || "")
                    if (!/done|complete|finished|ready|succeeded/i.test(text)
                        || /failed|error|incomplete/i.test(text)) continue
                    if (/export/i.test(text)) counts[1]++
                    else if (/build/i.test(text)) counts[0]++
                    else if (/generat|render/i.test(text)) counts[2]++
                }
                return counts
            }

            Item { Layout.fillHeight: true }
            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                implicitHeight: Shared.DesktopStyle.px(114)
                implicitWidth: implicitHeight
                radius: width / 2
                color: Qt.alpha(Colors.accent, 0.07)
                border.width: Shared.DesktopStyle.stroke
                border.color: Qt.alpha(Colors.accent, 0.24)
                Canvas {
                    anchors.fill: parent
                    visible: info.tasks && info.total > 0
                    readonly property real fraction: info.total ? info.done / info.total : 0
                    readonly property color ink: Colors.accent
                    onFractionChanged: requestPaint()
                    onInkChanged: requestPaint()
                    onVisibleChanged: if (visible) requestPaint()
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.reset()
                        ctx.lineWidth = Shared.DesktopStyle.space1
                        ctx.lineCap = "round"
                        ctx.strokeStyle = ink
                        ctx.beginPath()
                        ctx.arc(width / 2, height / 2, (width - ctx.lineWidth) / 2,
                            -Math.PI / 2, -Math.PI / 2 + fraction * 2 * Math.PI)
                        ctx.stroke()
                    }
                }
                NumberLabel {
                    anchors.fill: parent
                    anchors.margins: Shared.DesktopStyle.space3
                    verticalAlignment: Text.AlignVCenter
                    text: !info.ready ? "--" : info.tasks ? String(info.total - info.done)
                        : info.notes ? String(NotebookData.notes.length) + (NotebookData.notes.length === 200 ? "+" : "")
                        : info.attention ? String(DesktopData.unreadCount)
                        : String(info.counts.reduce((sum, n) => sum + n, 0))
                }
            }
            Caption {
                text: !info.ready ? "Notebook unavailable"
                    : info.tasks ? (info.total ? info.done === info.total ? "All tasks complete" : "Open tasks in current note" : "No checklist in current note")
                    : info.notes ? NotebookData.query ? "Notes matching notebook search" : "Quick notes"
                    : info.attention ? "Unread notifications"
                    : DesktopData.notifications.historyUnavailable ? "History unavailable" : "Completion notices in local history"
            }
            Item { Layout.fillHeight: true }
            Stats {
                entries: info.tasks ? [["Completed", info.done], ["Total", info.total]]
                    : info.notes ? [["Notes", NotebookData.available ? "Available" : "Offline"],
                        ["Draft", NotebookData.conflict ? "Review" : NotebookData.saving ? "Saving" : NotebookData.dirty ? "Editing" : "Clear"]]
                    : info.attention ? [["System issues", !DoctorData.known ? "--" : DoctorData.stale ? "Stale" : DoctorData.issues.length],
                        ["Do not disturb", DesktopData.controls.dnd ? "On" : "Off"]]
                    : [["Builds", info.counts[0]], ["Exports", info.counts[1]], ["Renders", info.counts[2]]]
            }
            RowLayout {
                Layout.fillWidth: true
                Action {
                    text: info.notebook ? "Notebook" : "Notifications"
                    glyph: info.notebook ? "\u{F039A}" : "\u{F009A}"
                    onClicked: root.openPanel(info.notebook ? "notebook" : "notifications")
                }
                Action {
                    visible: info.notes || info.attention
                    text: info.notes ? "New note" : "System"
                    glyph: info.notes ? "\u{F0415}" : "\u{F1663}"
                    enabled: !info.notes || (info.ready && NotebookData.available && !NotebookData.loading
                        && !NotebookData.saving && !NotebookData.dirty && !NotebookData.conflict)
                    onClicked: {
                        if (info.notes) {
                            NotebookData.select("new")
                            root.openPanel("notebook")
                        } else root.openPanel("system")
                    }
                }
            }
        }
    }
}
