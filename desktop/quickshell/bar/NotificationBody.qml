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
    property bool obscured: false
    property bool instantFade: false
    property bool showActions: true
    property real minToastWidth: Shared.DesktopStyle.px(160)
    property real maxToastWidth: Shared.DesktopStyle.cardWide
    property real baseToastWidth: Shared.DesktopStyle.cardDefault
    property real drawnWidth: 0
    property real drawnHeight: 0
    property bool delivery: false
    property bool historyUnavailable: false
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
    readonly property string senderLine: root.showSender
        ? root.from.title + (root.stackCount > 1 ? " · " + root.stackCount : root.count > 1 ? " ×" + root.count : "")
            + (Logic.tierLabel(root.tier) ? " · " + Logic.tierLabel(root.tier) : "")
        : Logic.headline(root.notification) + (root.count > 1 ? " ×" + root.count : "")
    readonly property string headlineText: Logic.headline(root.notification)
    readonly property string detailText: Logic.detail(root.notification)
    readonly property var deeds: root.preview ? [] : Logic.cardDeeds(root.notification, root.live, root.compact, root.canDiagnose)
    readonly property bool hasDeedBar: !root.preview && root.showActions && root.deeds.length > 0
    readonly property bool showClose: !root.preview && root.canClear && (root.hovered || closeButton.activeFocus || root.activeFocus)
    readonly property bool dynamicWidth: root.popup && root.detailText === "" && !root.hasDeedBar && !root.editing
    readonly property bool rightSideReserved: !root.dynamicWidth || root.showClose || endSlot.timeText !== ""

    property real contentOpacity: root.obscured ? 0 : 1
    Behavior on contentOpacity {
        id: contentFade
        enabled: !root.instantFade && Shared.DesktopStyle.motion
        NumberAnimation {
            duration: contentFade.targetValue > 0 ? Shared.DesktopStyle.control : Shared.DesktopStyle.hover
            easing.type: Easing.OutCubic
        }
    }

    readonly property real naturalToastWidth: Math.ceil(
        2 * Shared.DesktopStyle.space3
        + (root.showSender ? Shared.DesktopStyle.iconMedium + Shared.DesktopStyle.space2 : 0)
        + Math.max(
            root.showSender ? senderProbe.implicitWidth + (root.rightSideReserved ? endSlot.slotWidth + Shared.DesktopStyle.space2 : 0) : 0,
            headlineProbe.implicitWidth
        )
        + Shared.DesktopStyle.space2
    )
    readonly property real targetWidth: root.dynamicWidth
        ? Math.min(root.maxToastWidth, Math.max(root.minToastWidth, root.naturalToastWidth))
        : Math.min(root.maxToastWidth, root.baseToastWidth)
    readonly property real bodySectionHeight: contents.implicitHeight + 2 * Shared.DesktopStyle.space3
    readonly property real targetHeight: root.bodySectionHeight + (root.hasDeedBar ? deedBar.wantedHeight + Shared.DesktopStyle.stroke : 0)

    Layout.fillWidth: !root.popup
    implicitWidth: root.popup ? root.targetWidth : Shared.DesktopStyle.cardDefault
    implicitHeight: root.targetHeight
    width: root.popup && root.drawnWidth > 0 ? root.drawnWidth : implicitWidth
    height: root.popup && root.drawnHeight > 0 ? root.drawnHeight : implicitHeight
    radius: Shared.DesktopStyle.radiusCard
    readonly property bool islandCard: delivery && ShellLayout.isLagoon
    color: islandCard ? Qt.alpha(Colors.foreground, 0.075) : Colors.surfaceRaised
    border.width: activeFocus ? Shared.DesktopStyle.focusWidth : Shared.DesktopStyle.stroke
    border.color: notification.urgency === "critical" && canDiagnose ? Colors.statusUrgent : activeFocus ? Colors.accent : islandCard ? "transparent" : Colors.outline
    opacity: tier === "quiet" && !hovered && !activeFocus ? 0.72 : 1

    Text {
        id: senderProbe
        visible: false
        textFormat: Text.PlainText
        text: root.senderLine
        font.family: Colors.textFont
        font.pixelSize: root.showSender ? Shared.DesktopStyle.textCaption : Shared.DesktopStyle.textLabel
        font.weight: root.showSender ? Font.Normal : Font.DemiBold
    }
    Text {
        id: headlineProbe
        visible: false
        textFormat: Text.PlainText
        text: root.headlineText
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textLabel
        font.weight: Font.DemiBold
    }

    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: mouse.pressed ? Colors.statePressed : root.hovered ? Colors.stateHover : "transparent"
        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad } }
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
        if (!canOpen) return
        if (popup) { run("left"); return }
        NotificationService.open(notification.id, false)
        if (live && Object.prototype.hasOwnProperty.call(actions, "default")) actionInvoked()
    }
    function run(button) {
        for (const step of Logic.popupActions(notification, button)) {
            if (step[0] === "open") NotificationService.open(step[1][0], true)
            else if (step[0] === "dismiss") NotificationService.dismiss(step[1], true)
            else DesktopData.act(step[0], step[1])
        }
        actionInvoked()
    }
    readonly property bool canClear: !historyUnavailable || ids.every(id => NotificationService.entryOf(id))
    function clear() {
        if (preview || !canClear) return
        if (popup) { run("right"); return }
        NotificationService.dismiss(ids, false)
    }
    function invokeDeed(deed) {
        if (!deed || preview) return
        if (deed.kind === "link") { Qt.openUrlExternally(deed.url); return }
        if (deed.kind === "code") {
            const entry = NotificationService.entryOf(root.notification.id)
            if (entry && NotificationService.owner && !DesktopData.busy)
                DesktopData.act("notification-copy-code", [NotificationService.owner + "/" + String(entry.wire)])
            return
        }
        if (deed.kind === "action") {
            NotificationService.invoke(root.notification.id, deed.key)
            actionInvoked()
            return
        }
        if (deed.kind === "diagnose" && !DesktopData.busy) {
            Quickshell.execDetached(["oninix-shell", "ipc", "call", "desktop", "control", "system"])
            actionInvoked()
        }
    }
    function press() { if (preview) centreRequested(); else if (expandable) expandRequested(); else activate() }
    Accessible.onPressAction: press()
    Keys.onReturnPressed: press()
    Keys.onSpacePressed: press()
    MouseArea {
        id: mouse
        anchors.fill: parent
        enabled: !root.obscured
        hoverEnabled: true
        cursorShape: root.canOpen || root.expandable || root.preview ? Qt.PointingHandCursor : Qt.ArrowCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: event => event.button === Qt.RightButton ? root.clear() : root.press()
    }

    Item {
        id: frameClip
        anchors.fill: parent
        clip: true

        ColumnLayout {
            id: contents
            x: Shared.DesktopStyle.space3
            y: Shared.DesktopStyle.space3
            width: Math.max(Shared.DesktopStyle.px(1), (root.popup ? root.targetWidth : root.width) - 2 * Shared.DesktopStyle.space3)
            spacing: Shared.DesktopStyle.space1
            opacity: root.contentOpacity

            RowLayout {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space2
                ApplicationIcon {
                    visible: root.showSender
                    appClass: root.notification.desktop_entry || root.app
                    glyph: Hypr.icon(appClass) || "\u{F009C}"
                    iconSize: Shared.DesktopStyle.iconSmall
                    glyphColor: root.tier === "quiet" ? Colors.muted : Colors.accent
                    Layout.preferredWidth: Shared.DesktopStyle.iconMedium
                    Layout.preferredHeight: Shared.DesktopStyle.iconMedium
                }
                UiLabel {
                    text: root.senderLine
                    color: root.showSender ? Colors.muted : Colors.foreground
                    font.pixelSize: root.showSender ? Shared.DesktopStyle.textCaption : Shared.DesktopStyle.textLabel
                    font.weight: root.showSender ? Font.Normal : Font.DemiBold
                    Layout.fillWidth: true
                    maximumLineCount: root.showSender ? 1 : root.from.relayed ? 12 : 2
                    elide: Text.ElideRight
                }
                UiButton {
                    visible: root.delivery && root.app !== "" && root.tier !== "critical"
                    opacity: root.hovered || root.editing || activeFocus || root.activeFocus ? 1 : 0
                    subtle: true; size: "small"; glyph: "\u{F01D8}"; selected: root.editing
                    Accessible.name: "Delivery of notifications from " + root.app
                    onClicked: root.editRequested(!root.editing)
                    Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.control; easing.type: Easing.OutCubic } }
                }
                Item {
                    id: endSlot
                    readonly property string timeText: Logic.timeLabel(root.notification.time || 0, root.now)
                    readonly property real slotWidth: Math.max(
                        timeText !== "" ? timeLabel.implicitWidth : 0,
                        !root.preview ? closeButton.implicitWidth : 0
                    )
                    readonly property real slotHeight: Math.max(
                        timeText !== "" ? timeLabel.implicitHeight : 0,
                        !root.preview ? closeButton.implicitHeight : 0
                    )
                    visible: root.rightSideReserved && (timeText !== "" || !root.preview)
                    Layout.preferredWidth: visible ? slotWidth : 0
                    Layout.preferredHeight: visible ? slotHeight : 0

                    UiLabel {
                        id: timeLabel
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        visible: endSlot.timeText !== ""
                        text: endSlot.timeText
                        color: Colors.muted
                        font.pixelSize: Shared.DesktopStyle.textCaption
                        font.features: ({ "tnum": 1 })
                        opacity: root.showClose ? 0 : 1
                        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.control; easing.type: Easing.OutCubic } }
                    }
                    UiButton {
                        id: closeButton
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        visible: !root.preview
                        enabled: root.canClear && !root.obscured
                        subtle: true; size: "small"; glyph: "\u{F0156}"
                        opacity: root.showClose ? 1 : 0
                        Accessible.name: root.ids.length > 1 ? "Clear " + root.ids.length + " notifications" : "Dismiss notification"
                        onClicked: root.clear()
                        Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.control; easing.type: Easing.OutCubic } }
                    }
                }
            }

            UiLabel {
                visible: root.showSender
                text: root.headlineText
                font.weight: Font.DemiBold
                font.pixelSize: Shared.DesktopStyle.textLabel
                Layout.fillWidth: true
                maximumLineCount: root.compact ? 2 : root.from.relayed ? 12 : 4
                elide: Text.ElideRight
            }

            UiLabel {
                text: root.detailText
                visible: text !== ""
                font.pixelSize: Shared.DesktopStyle.textSmall
                color: Colors.muted
                Layout.fillWidth: true
                maximumLineCount: root.compact ? 2 : 12
                elide: Text.ElideRight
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

        ListModel { id: deedModel }

        function syncDeeds() {
            const next = root.hasDeedBar ? root.deeds : []
            const keep = Object.create(null)
            for (let i = 0; i < next.length; i++) keep[next[i].id] = true
            for (let i = deedModel.count - 1; i >= 0; i--) {
                if (!keep[deedModel.get(i).deedId]) deedModel.remove(i)
            }
            for (let i = 0; i < next.length; i++) {
                const d = next[i]
                let found = -1
                for (let j = i; j < deedModel.count; j++) {
                    if (deedModel.get(j).deedId === d.id) { found = j; break }
                }
                const row = {
                    deedId: d.id || "",
                    kind: d.kind || "",
                    key: d.key || "",
                    label: d.label || "",
                    url: d.url || "",
                    code: d.code || "",
                    glyph: d.glyph || "",
                    accessible: d.accessible || ""
                }
                if (found < 0) {
                    deedModel.insert(i, row)
                } else {
                    if (found !== i) deedModel.move(found, i, 1)
                    const cur = deedModel.get(i)
                    if (cur.kind !== row.kind) deedModel.setProperty(i, "kind", row.kind)
                    if (cur.key !== row.key) deedModel.setProperty(i, "key", row.key)
                    if (cur.label !== row.label) deedModel.setProperty(i, "label", row.label)
                    if (cur.url !== row.url) deedModel.setProperty(i, "url", row.url)
                    if (cur.code !== row.code) deedModel.setProperty(i, "code", row.code)
                    if (cur.glyph !== row.glyph) deedModel.setProperty(i, "glyph", row.glyph)
                    if (cur.accessible !== row.accessible) deedModel.setProperty(i, "accessible", row.accessible)
                }
            }
        }

        Connections {
            target: root
            function onDeedsChanged() { frameClip.syncDeeds() }
            function onHasDeedBarChanged() { frameClip.syncDeeds() }
        }
        Component.onCompleted: syncDeeds()

        Item {
            id: deedBar
            readonly property int columns: Math.max(1, Math.min(3, root.deeds.length))
            readonly property int rowCount: Math.ceil(root.deeds.length / columns)
            readonly property real rule: Shared.DesktopStyle.stroke
            readonly property real segmentHeight: Shared.DesktopStyle.controlHeightSmall + Shared.DesktopStyle.space1
            readonly property real wantedHeight: root.hasDeedBar ? rowCount * (rule + segmentHeight) : 0

            visible: root.hasDeedBar
            opacity: root.contentOpacity
            anchors {
                left: parent.left
                right: parent.right
                bottom: parent.bottom
                leftMargin: Shared.DesktopStyle.stroke
                rightMargin: Shared.DesktopStyle.stroke
                bottomMargin: Shared.DesktopStyle.stroke
            }
            height: wantedHeight

            Repeater {
                id: deedRepeater
                model: deedModel
                Item {
                    id: segment
                    required property string deedId
                    required property string kind
                    required property string key
                    required property string label
                    required property string url
                    required property string code
                    required property string glyph
                    required property string accessible
                    required property int index
                    readonly property var deedObj: ({
                        id: deedId, kind: kind, key: key, label: label,
                        url: url, code: code, glyph: glyph, accessible: accessible
                    })
                    readonly property int totalDeeds: Math.max(1, deedModel.count)
                    readonly property int line: Math.floor(index / deedBar.columns)
                    readonly property int slot: index % deedBar.columns
                    readonly property int perLine: line < deedBar.rowCount - 1
                        ? deedBar.columns
                        : Math.max(1, totalDeeds - line * deedBar.columns)
                    readonly property real startX: Math.round(slot * deedBar.width / perLine)
                    readonly property bool isBusy: (kind === "code" || kind === "diagnose") && DesktopData.busy

                    x: startX
                    y: line * (deedBar.rule + deedBar.segmentHeight)
                    width: Math.round((slot + 1) * deedBar.width / perLine) - startX
                    height: deedBar.rule + deedBar.segmentHeight
                    enabled: !isBusy
                    opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: accessible
                    Accessible.onPressAction: root.invokeDeed(deedObj)
                    Keys.onReturnPressed: root.invokeDeed(deedObj)
                    Keys.onSpacePressed: root.invokeDeed(deedObj)

                    Rectangle {
                        anchors {
                            fill: parent
                            topMargin: deedBar.rule
                            leftMargin: segment.slot > 0 ? deedBar.rule : 0
                        }
                        color: segMouse.pressed ? Colors.statePressed
                            : (segMouse.containsMouse || segment.activeFocus) ? Colors.stateHover : "transparent"
                        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad } }
                    }
                    Rectangle {
                        width: parent.width
                        height: deedBar.rule
                        color: Colors.outline
                    }
                    Rectangle {
                        visible: segment.slot > 0
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
                        width: deedBar.rule
                        color: Colors.outline
                    }
                    RowLayout {
                        anchors.centerIn: parent
                        anchors.verticalCenterOffset: deedBar.rule / 2
                        width: Math.min(implicitWidth, Math.max(0, parent.width - 2 * Shared.DesktopStyle.space2))
                        spacing: Shared.DesktopStyle.space1
                        UiIcon {
                            visible: segment.glyph !== ""
                            text: segment.glyph
                            size: Shared.DesktopStyle.iconSmall
                            color: segMouse.containsMouse || segment.activeFocus ? Colors.foreground : Colors.muted
                        }
                        Text {
                            Layout.fillWidth: true
                            textFormat: Text.PlainText
                            horizontalAlignment: Text.AlignHCenter
                            text: segment.label
                            color: segMouse.containsMouse || segment.activeFocus ? Colors.foreground : Colors.muted
                            font.family: Colors.textFont
                            font.pixelSize: Shared.DesktopStyle.textSmall
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                            maximumLineCount: 1
                        }
                    }
                    MouseArea {
                        id: segMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.invokeDeed(segment.deedObj)
                    }
                }
            }
        }
    }
}
