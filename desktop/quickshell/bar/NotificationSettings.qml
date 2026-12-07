pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared
import "NotificationLogic.js" as Logic

SettingsGroup {
    id: root
    readonly property var prefs: ShellPrefs.notificationPopups
    readonly property bool atBottom: Logic.popupAtBottom(prefs.placement)
    title: "Popups"
    footer: "Left click opens a notification, right click dismisses it. While a fullscreen window covers that display, only critical and important notifications appear."

    SettingsRow {
        title: "Popup position"
        subtitle: Logic.placementLabel(root.prefs.placement)
        Rectangle {
            id: picker
            implicitWidth: Shared.DesktopStyle.px(208); implicitHeight: Shared.DesktopStyle.px(118)
            radius: Shared.DesktopStyle.radiusSmall
            color: Colors.background
            border.width: 1; border.color: Colors.selection
            opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
            enabled: ShellPrefs.loaded
            Repeater {
                model: Logic.POPUP_PLACEMENTS
                Rectangle {
                    id: spot
                    required property string modelData
                    readonly property var edges: Logic.popupAnchors(modelData)
                    readonly property bool active: root.prefs.placement === modelData
                    function choose() { if (!active) ShellPrefs.setNotificationPopups({placement: modelData}) }
                    width: Shared.DesktopStyle.px(56); height: Shared.DesktopStyle.px(30)
                    x: edges.left ? Shared.DesktopStyle.px(10) : edges.right ? picker.width - width - Shared.DesktopStyle.px(10) : (picker.width - width) / 2
                    y: edges.top ? Shared.DesktopStyle.px(10) : picker.height - height - Shared.DesktopStyle.px(10)
                    radius: Shared.DesktopStyle.radiusBadge
                    color: active ? Colors.accent : mouse.containsMouse ? Colors.selection : Colors.lightBackground
                    border.width: activeFocus ? Shared.DesktopStyle.focusWidth : 1
                    border.color: active || activeFocus ? Colors.accent : Colors.selection
                    Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
                    activeFocusOnTab: true
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: Logic.placementLabel(modelData)
                    Accessible.checked: active
                    Accessible.onPressAction: choose()
                    Keys.onReturnPressed: choose()
                    Keys.onSpacePressed: choose()
                    Column {
                        anchors.centerIn: parent
                        spacing: Shared.DesktopStyle.space1
                        Repeater {
                            model: 2
                            Rectangle {
                                required property int index
                                width: Shared.DesktopStyle.px(index === 0 ? 34 : 22); height: Shared.DesktopStyle.px(3)
                                radius: height / 2
                                color: spot.active ? Colors.background : Colors.muted
                            }
                        }
                    }
                    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: spot.choose() }
                }
            }
        }
    }
    SettingsRow {
        title: "Display"
        subtitle: "Main follows the primary display; Focused follows the display you are working on."
        UiComboBox {
            id: screens
            Layout.preferredWidth: Shared.DesktopStyle.px(220)
            model: Logic.popupScreenChoices(Quickshell.screens.map(s => s.name), "", root.prefs.screen)
            textRole: "label"
            valueRole: "value"
            currentIndex: model.findIndex(choice => choice.value === root.prefs.screen)
            enabled: ShellPrefs.loaded
            Accessible.name: "Display for notification popups"
            onActivated: index => {
                const value = model[index].value
                if (value !== root.prefs.screen) ShellPrefs.setNotificationPopups({screen: value})
            }
        }
    }
    SettingsRow {
        title: "Newest notification"
        subtitle: root.atBottom ? "Nearest the edge puts the newest card at the bottom of the stack."
            : "At the top of the screen the newest card is first either way."
        Segmented {
            model: [{id: "edge", title: "Nearest the edge"}, {id: "top", title: "At the top"}]
            current: root.prefs.order
            enabled: ShellPrefs.loaded
            onChosen: id => { if (id !== current) ShellPrefs.setNotificationPopups({order: id}) }
        }
    }
}
