pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "NotificationLogic.js" as Logic

ColumnLayout {
    id: root
    signal pageRequested(string page, string target)
    spacing: Shared.DesktopStyle.space6
    readonly property var rules: DesktopData.notifications.rules || []
    readonly property var suggestions: DesktopData.notifications.suggestions || []
    function scope(entry) { return entry.app + " · " + (entry.summary || "all titles") }

    SettingsGroup {
        title: "Do not disturb"
        footer: "Only critical alerts appear while it is on. Notifications still arrive in the centre."
        SettingsRow {
            title: "Do not disturb"
            UiSwitch {
                name: "Do not disturb"
                checked: !!DesktopData.controls.dnd
                enabled: !DesktopData.busy
                onToggled: on => { if (on !== checked) DesktopData.act("dnd") }
            }
        }
    }

    SettingsGroup {
        title: "Delivery rules"
        footer: "Important stays on screen until answered, Quiet skips the popup and the unread dot, Hidden is discarded. Critical alerts and Do not disturb always win. To add a rule, open the notification centre and use the menu button of a card."
        SettingsRow {
            visible: root.rules.length === 0
            title: "No rules"
            subtitle: "Every notification is delivered normally."
        }
        Repeater {
            model: root.rules
            SettingsRow {
                id: rule
                required property var modelData
                title: root.scope(modelData)
                subtitle: Logic.tierLabel(modelData.tier)
                UiButton {
                    size: "small"; text: "Remove"
                    Accessible.name: "Remove the rule for " + rule.title
                    enabled: !DesktopData.busy
                    onClicked: DesktopData.act("notification-rule", ["normal", rule.modelData.app, rule.modelData.summary])
                }
            }
        }
    }

    SettingsGroup {
        title: "Often ignored"
        footer: "Counted over the last 7 days from the local delivery log."
        SettingsRow {
            visible: root.suggestions.length === 0
            title: "Nothing to suggest"
            subtitle: "No sender kept arriving unopened."
        }
        Repeater {
            model: root.suggestions
            SettingsRow {
                id: suggestion
                required property var modelData
                title: root.scope(modelData)
                subtitle: modelData.count + " delivered, never opened"
                UiButton {
                    size: "small"; text: "Make quiet"
                    Accessible.name: "Make " + suggestion.title + " quiet"
                    enabled: !DesktopData.busy
                    onClicked: DesktopData.act("notification-rule", ["quiet", suggestion.modelData.app, suggestion.modelData.summary])
                }
            }
        }
    }

    NotificationSettings {}

    SettingsGroup {
        title: "Sound"
        SettingsRow {
            title: "Notification sounds"
            subtitle: "System sounds are switched on the Sound page."
            UiButton { size: "small"; text: "Open Sound"; onClicked: root.pageRequested("audio", "System sounds") }
        }
    }
}
