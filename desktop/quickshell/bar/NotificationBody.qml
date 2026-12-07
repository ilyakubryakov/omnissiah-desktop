pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared
import "NotificationLogic.js" as Logic

Rectangle {
    id: root
    required property var notification
    property bool compact: false
    property bool live: false
    property bool popup: false
    readonly property string primary: popup ? Logic.popupClick(notification) : "open"
    property var ids: [String(notification.id)]
    property int count: 1
    property bool showSender: true
    property int stackCount: 0
    property bool expandable: false
    property bool delivery: false
    property bool editing: false
    property bool wholeApp: false
    signal editRequested(bool open)
    signal scopeRequested(bool wholeApp)
    property bool preview: false
    signal centreRequested()
    property real now: Date.now()
    readonly property string tier: notification.tier || "normal"
    readonly property string app: notification.app_name || ""
    readonly property var from: Logic.sender(notification)
    readonly property string ruleTier: Logic.ruleTier(DesktopData.notifications.rules, app, wholeApp ? "" : (notification.summary || ""))
    signal actionInvoked()
    signal expandRequested()
    readonly property string summary: notification.summary || "Notification"
    readonly property var actions: notification.actions || ({})
    readonly property bool canDiagnose: notification.app_name !== "OniNix Notebook"
        && (notification.urgency === "critical" || /error|failed|failure|exception|ошибк|сбой/i.test(summary))
    readonly property bool hovered: mouse.containsMouse || hoverProbe.hovered
    Layout.fillWidth: true
    implicitHeight: contents.implicitHeight + 2 * Shared.DesktopStyle.space3
    radius: Shared.DesktopStyle.radiusCard
    color: Colors.surfaceRaised
    border.width: activeFocus ? Shared.DesktopStyle.focusWidth : Shared.DesktopStyle.stroke
    border.color: notification.urgency === "critical" && canDiagnose ? Colors.statusUrgent : activeFocus ? Colors.accent : Colors.outline
    opacity: tier === "quiet" && !hovered && !activeFocus ? 0.72 : 1
    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: mouse.pressed ? Colors.statePressed : mouse.containsMouse ? Colors.stateHover : "transparent"
        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    }
    Rectangle {
        visible: root.tier === "important" || root.tier === "critical"
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: Shared.DesktopStyle.space1 }
        width: Shared.DesktopStyle.px(3); radius: Math.min(width / 2, Shared.DesktopStyle.radiusBadge)
        color: root.tier === "critical" ? Colors.statusUrgent : Colors.accent
    }
    HoverHandler { id: hoverProbe }
    readonly property bool canOpen: live && primary !== "none"
    activeFocusOnTab: canOpen || expandable || preview
    Accessible.role: canOpen || expandable ? Accessible.Button : Accessible.StaticText
    Accessible.name: from.title + ": " + Logic.headline(notification) + (stackCount > 1 ? ", " + stackCount + " notifications" : "")
    function activate() {
        if (preview) { centreRequested(); return }
        if (DesktopData.busy || !canOpen) return
        if (popup) { run("left"); return }
        DesktopData.act("notification-open", [String(notification.id)])
        if (live && Object.prototype.hasOwnProperty.call(actions, "default")) actionInvoked()
    }
    function run(button) {
        for (const step of Logic.popupActions(notification, button)) DesktopData.act(step[0], step[1])
        actionInvoked()
    }
    function clear() {
        if (preview) return
        if (popup) { run("right"); return }
        for (const part of Logic.chunks(ids, 200)) DesktopData.act("dismiss", part)
    }
    function press() { if (preview) centreRequested(); else if (expandable) expandRequested(); else activate() }
    Accessible.onPressAction: press()
    Keys.onReturnPressed: press()
    Keys.onSpacePressed: press()
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: root.canOpen || root.expandable || root.preview ? Qt.PointingHandCursor : Qt.ArrowCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: event => event.button === Qt.RightButton ? root.clear() : root.press()
    }
    ColumnLayout {
        id: contents
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Shared.DesktopStyle.space3 }
        spacing: Shared.DesktopStyle.space1
        RowLayout {
            Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
            ApplicationIcon {
                visible: root.showSender
                appClass: root.notification.desktop_entry || root.app
                glyph: Hypr.icon(appClass) || "\u{F009C}"
                iconSize: Shared.DesktopStyle.iconSmall
                glyphColor: root.tier === "quiet" ? Colors.muted : Colors.accent
                Layout.preferredWidth: Shared.DesktopStyle.iconMedium; Layout.preferredHeight: Shared.DesktopStyle.iconMedium
            }
            UiLabel {
                text: root.showSender
                    ? root.from.title + (root.stackCount > 1 ? " · " + root.stackCount : root.count > 1 ? " ×" + root.count : "")
                        + (Logic.tierLabel(root.tier) ? " · " + Logic.tierLabel(root.tier) : "")
                    : Logic.headline(root.notification) + (root.count > 1 ? " ×" + root.count : "")
                color: root.showSender ? Colors.muted : Colors.foreground
                font.pixelSize: root.showSender ? Shared.DesktopStyle.textCaption : Shared.DesktopStyle.textLabel
                font.weight: root.showSender ? Font.Normal : Font.DemiBold
                Layout.fillWidth: true; maximumLineCount: root.showSender ? 1 : root.from.relayed ? 12 : 2; elide: Text.ElideRight
            }
            UiLabel {
                readonly property string label: Logic.timeLabel(root.notification.time || 0, root.now)
                visible: label !== ""
                text: label; color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.textCaption; font.features: { "tnum": 1 }
            }
            UiButton {
                visible: root.delivery && root.app !== "" && root.tier !== "critical"
                opacity: root.hovered || root.editing || activeFocus || root.activeFocus ? 1 : 0
                subtle: true; size: "small"; glyph: "\u{F01D8}"; selected: root.editing
                Accessible.name: "Delivery of notifications from " + root.app
                onClicked: root.editRequested(!root.editing)
            }
            UiButton {
                visible: !root.preview
                subtle: true; size: "small"; glyph: "\u{F0156}"
                Accessible.name: root.ids.length > 1 ? "Clear " + root.ids.length + " notifications" : "Dismiss notification"
                enabled: !DesktopData.busy
                onClicked: root.clear()
            }
        }
        UiLabel {
            visible: root.showSender
            text: Logic.headline(root.notification)
            font.weight: Font.DemiBold; font.pixelSize: Shared.DesktopStyle.textLabel
            Layout.fillWidth: true; maximumLineCount: root.compact ? 2 : root.from.relayed ? 12 : 4; elide: Text.ElideRight
        }
        UiLabel {
            text: Logic.detail(root.notification)
            visible: text !== ""; font.pixelSize: Shared.DesktopStyle.textSmall; color: Colors.muted
            Layout.fillWidth: true; maximumLineCount: root.compact ? 2 : 12; elide: Text.ElideRight
        }
        Flow {
            Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space1; spacing: Shared.DesktopStyle.space2
            visible: !root.preview && (Logic.links(root.notification.body).length > 0
                || Logic.verificationCode(root.summary, root.notification.body) !== "")
            Repeater {
                model: Logic.links(root.notification.body)
                UiButton {
                    required property string modelData
                    size: "small"
                    text: "Open link"; Accessible.name: "Open " + modelData
                    onClicked: Qt.openUrlExternally(modelData)
                }
            }
            UiButton {
                visible: Logic.verificationCode(root.summary, root.notification.body) !== ""
                size: "small"
                text: "Copy code"; enabled: !DesktopData.busy
                onClicked: DesktopData.act("notification-copy-code", [String(root.notification.id)])
            }
        }
        Flow {
            visible: !root.preview && ((root.live && Object.keys(root.actions).length > 0) || (!root.compact && root.canDiagnose))
            Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space1; spacing: Shared.DesktopStyle.space2
            Repeater {
                model: root.live ? Object.keys(root.actions) : []
                UiButton {
                    required property string modelData
                    size: "small"
                    text: root.actions[modelData] || "Open"
                    enabled: !DesktopData.busy
                    onClicked: { DesktopData.act("invoke", [String(root.notification.id), modelData]); root.actionInvoked() }
                }
            }
            UiButton { visible: root.canDiagnose; size: "small"; text: "Diagnose"; glyph: "\u{F04D9}"; enabled: !DesktopData.busy; onClicked: { Quickshell.execDetached(["oninix-shell", "ipc", "call", "desktop", "control", "system"]); root.actionInvoked() } }
        }
        ColumnLayout {
            visible: root.editing && root.delivery
            Layout.fillWidth: true; Layout.topMargin: Shared.DesktopStyle.space2; spacing: Shared.DesktopStyle.space2
            SectionLabel { text: "Delivery" }
            Segmented {
                Layout.fillWidth: true; size: "small"
                model: [{id: "important", title: "Important"}, {id: "normal", title: "Normal"}, {id: "quiet", title: "Quiet"}, {id: "hidden", title: "Hidden"}]
                current: root.ruleTier
                enabled: !DesktopData.busy
                onChosen: id => {
                    DesktopData.act("notification-rule", [id, root.app, root.wholeApp ? "" : (root.notification.summary || "")])
                    root.editRequested(false)
                }
            }
            Segmented {
                Layout.fillWidth: true; size: "small"
                model: [{id: "title", title: "This title"}, {id: "app", title: "All from " + root.app}]
                current: root.wholeApp ? "app" : "title"
                onChosen: id => root.scopeRequested(id === "app")
            }
        }
    }
}
