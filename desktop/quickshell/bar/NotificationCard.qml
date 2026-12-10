pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "NotificationLogic.js" as Logic
import "../shared" as Shared

ColumnLayout {
    id: root
    signal detailsRequested()
    spacing: Shared.DesktopStyle.space2
    property real now: Date.now()
    onVisibleChanged: if (visible) now = Date.now()
    readonly property var rows: Logic.preview(Logic.stacks(DesktopData.notifications.current || [], DesktopData.notifications.history || [], now), 3)
    CardHeader { glyph: "\u{F009A}"; title: "Notifications" }
    UiLabel {
        visible: root.rows.length === 0 || DesktopData.notifications.degraded === true
        text: DesktopData.notifications.historyUnavailable === true ? "History is unavailable" : "No notifications"
        Layout.fillWidth: true; font.pixelSize: Shared.DesktopStyle.textLabel; color: Colors.muted
    }
    Repeater {
        model: root.rows
        NotificationBody {
            required property var modelData
            notification: modelData.rows[0].notification
            ids: modelData.rows[0].ids
            count: modelData.rows[0].count
            stackCount: modelData.rows.length > 1 ? modelData.count : 0
            live: modelData.rows[0].live
            compact: true
            preview: true
            now: root.now
            onCentreRequested: root.detailsRequested()
        }
    }
    UiButton { Layout.fillWidth: true; subtle: true; text: "Open notifications"; onClicked: root.detailsRequested() }
}
