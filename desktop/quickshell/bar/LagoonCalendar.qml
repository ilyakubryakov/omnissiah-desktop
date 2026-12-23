pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared
import "CalendarLogic.js" as Calendar

// Keep event names off the wallpaper. The footer opens the existing calendar.
ColumnLayout {
    id: root
    required property var cal
    signal openPanel(string page)
    spacing: Shared.DesktopStyle.space1

    SystemClock { id: clock; precision: SystemClock.Minutes; enabled: Shared.PowerState.screenOn }
    readonly property date today: new Date(clock.date.getFullYear(), clock.date.getMonth(), clock.date.getDate())
    property var selection: null
    readonly property date selected: selection ?? today
    readonly property date first: new Date(selected.getFullYear(), selected.getMonth(), 1)
    readonly property bool sunday: ShellPrefs.clock.sunday
    readonly property int offset: sunday ? first.getDay() : (first.getDay() + 6) % 7
    readonly property int days: new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate()
    readonly property var events: cal?.ready && cal.configured ? cal.events : []
    readonly property int eventCount: Calendar.onDay(events, selected).length

    RowLayout {
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space1
        UiLabel {
            Layout.fillWidth: true
            text: Qt.formatDate(root.first, "MMMM yyyy")
            color: Colors.accent
            font.pixelSize: Shared.DesktopStyle.textHeadline
            font.weight: Font.DemiBold
            Accessible.role: Accessible.Button
            Accessible.name: text + ", return to today"
            Accessible.onPressAction: root.selection = null
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.selection = null }
        }
        UiButton {
            glyph: "\u{F0141}"
            Accessible.name: "Previous month"
            onClicked: root.selection = Calendar.shiftMonth(root.selected, -1)
        }
        UiButton {
            glyph: "\u{F0142}"
            Accessible.name: "Next month"
            onClicked: root.selection = Calendar.shiftMonth(root.selected, 1)
        }
    }

    GridLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        columns: 7
        columnSpacing: 0
        rowSpacing: 0
        Repeater {
            model: root.sunday ? ["S", "M", "T", "W", "T", "F", "S"] : ["M", "T", "W", "T", "F", "S", "S"]
            UiLabel {
                required property string modelData
                text: modelData
                color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.textCaption
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                horizontalAlignment: Text.AlignHCenter
            }
        }
        Repeater {
            model: Math.ceil((root.offset + root.days) / 7) * 7
            Item {
                id: day
                required property int index
                readonly property date date: new Date(root.first.getFullYear(), root.first.getMonth(), index + 1 - root.offset)
                readonly property bool selected: date.getTime() === root.selected.getTime()
                readonly property bool today: date.getTime() === root.today.getTime()
                readonly property int eventCount: Calendar.onDay(root.events, date).length
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: 1
                Layout.preferredHeight: 1
                Accessible.role: Accessible.Button
                Accessible.name: Qt.formatDate(date, "dddd d MMMM yyyy") + ", " + eventCount + " events"
                Accessible.onPressAction: root.selection = date

                Rectangle {
                    anchors.centerIn: parent
                    width: Math.min(Shared.DesktopStyle.px(32), day.width, day.height - Shared.DesktopStyle.space1)
                    height: width
                    radius: width / 2
                    border.color: Colors.accent
                    border.width: day.today && !day.selected ? Shared.DesktopStyle.stroke : 0
                    color: day.selected ? Colors.accent : hit.containsMouse ? Colors.stateHover : "transparent"
                    UiLabel {
                        anchors.centerIn: parent
                        text: day.date.getDate()
                        color: day.selected ? Colors.onAccent
                            : day.date.getMonth() === root.first.getMonth() ? Colors.foreground : Colors.muted
                    }
                    Rectangle {
                        visible: day.eventCount > 0
                        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                        width: Shared.DesktopStyle.px(3)
                        height: width
                        radius: width / 2
                        color: day.selected ? Colors.onAccent : Colors.accent
                    }
                }
                MouseArea {
                    id: hit
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.selection = day.date
                }
            }
        }
    }

    UiButton {
        Layout.fillWidth: true
        subtle: true
        alignLeft: true
        text: !root.cal?.ready ? "Calendar unavailable" : !root.cal.configured ? "Connect calendars"
            : (root.cal.stale || root.cal.broken.length ? "Cached · " : "")
                + Qt.formatDate(root.selected, "ddd, d MMM") + " · "
                + (root.eventCount === 0 ? "No events" : root.eventCount + (root.eventCount === 1 ? " event" : " events"))
        onClicked: root.openPanel(root.cal?.configured ? "calendar" : "calendars")
    }
}
