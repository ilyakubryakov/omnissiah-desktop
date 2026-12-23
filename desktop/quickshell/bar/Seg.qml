import QtQuick
import "../shared" as Shared
import QtQuick.Layouts

Item {
    id: root

    property string glyph: ""
    property Component iconComponent: null
    property string toolTip: ""
    property string label: ""
    property bool hideLabel: false
    property real maximumLabelWidth: Shared.DesktopStyle.px(10000)
    property color tint: Colors.foreground
    property color labelColor: tint.a > 0 ? tint : Colors.foreground
    property bool preserveTint: false
    property bool tabular: false
    property color badge: "transparent"
    property bool framed: true
    property bool customContent: false
    property alias extras: extraSlot.data
    property bool wheelEnabled: false
    function inheritedGroup() {
        for (let item = parent; item; item = item.parent)
            if (item.panelAccentGroup !== undefined) return item.panelAccentGroup
        return "status"
    }
    readonly property string accentGroup: inheritedGroup()
    readonly property var widget: {
        for (let item = parent; item; item = item.parent)
            if (item.panelWidget) return item.panelWidget
        return null
    }
    readonly property bool overrideIcon: !!widget?.definition && widget.definition.icon !== "auto"
    readonly property bool critical: !!widget?.urgent
    readonly property string displayGlyph: overrideIcon ? widget.meta.glyph : glyph
    readonly property bool accentable: !preserveTint && (tint == Colors.foreground || tint == Colors.accent)
    readonly property color buttonTint: !ShellLayout.isDock && !ShellLayout.isBeos && !ShellLayout.isPlasma && accentable ? ShellLayout.buttonColor(accentGroup) : tint
    readonly property color glyphColor: tint.a > 0 ? buttonTint : (!ShellLayout.isDock && !ShellLayout.isBeos && !ShellLayout.isPlasma ? ShellLayout.buttonColor(accentGroup) : Colors.accent)
    readonly property bool hovered: mouse.containsMouse
    signal clicked()
    signal rightClicked()
    signal middleClicked()
    signal wheel(int steps)
    function activate() {
        PopupState.barPressed(root)
        clicked()
    }

    implicitWidth: row.implicitWidth + (framed ? 2 * Shared.DesktopStyle.space2 : 0)
    implicitHeight: PanelStyle.barHeight
    Layout.fillHeight: true

    Rectangle {
        visible: !root.customContent
        anchors.fill: parent
        anchors.topMargin: Shared.DesktopStyle.px(3); anchors.bottomMargin: Shared.DesktopStyle.px(3)
        radius: Shared.DesktopStyle.radiusPanel
        color: mouse.pressed ? Colors.statePressed : mouse.containsMouse ? Colors.stateHover : "transparent"
        Behavior on color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    }
    RowLayout {
        id: row
        visible: !root.customContent
        anchors.verticalCenter: parent.verticalCenter
        anchors.left: parent.left
        anchors.leftMargin: root.framed ? Shared.DesktopStyle.space2 : 0
        spacing: Shared.DesktopStyle.space1

        Loader {
            visible: !root.overrideIcon && root.iconComponent !== null
            sourceComponent: root.iconComponent
            Layout.alignment: Qt.AlignVCenter
        }
        WidgetIcon {
            visible: (root.overrideIcon || root.iconComponent === null) && root.displayGlyph !== ""
            symbol: root.displayGlyph
            color: root.critical ? Colors.statusUrgent : root.glyphColor
            Rectangle {
                visible: root.badge.a > 0
                width: Shared.DesktopStyle.px(7); height: width; radius: width / 2
                x: parent.width - Shared.DesktopStyle.px(5); y: 0
                color: root.badge
                border.width: Shared.DesktopStyle.px(1.5); border.color: Colors.background
            }
        }
        Text {
            visible: !root.hideLabel && root.label !== ""
            Layout.maximumWidth: root.maximumLabelWidth
            elide: Text.ElideRight
            textFormat: Text.PlainText
            maximumLineCount: 1
            wrapMode: Text.NoWrap
            text: root.label
            color: root.labelColor
            font.family: Colors.textFont
            font.pixelSize: Math.max(Shared.DesktopStyle.textLabel, Colors.fontSize)
            font.features: root.tabular ? ({ "tnum": 1 }) : ({})
        }
        RowLayout { id: extraSlot; visible: children.length > 0; spacing: Shared.DesktopStyle.space1 }
    }

    BarToolTip {
        target: root
        shown: mouse.containsMouse
        text: root.critical ? root.widget.alertLabel + (root.toolTip ? " · " + root.toolTip : "")
            : root.widget?.definition && !root.widget.token.startsWith("w_")
                ? root.widget.meta.title + (root.toolTip ? " · " + root.toolTip : "") : root.toolTip
    }
    Rectangle {
        visible: root.critical
        anchors.bottom: parent.bottom
        anchors.horizontalCenter: parent.horizontalCenter
        height: Shared.DesktopStyle.px(3)
        width: Math.min(root.width, Shared.DesktopStyle.iconSmall)
        radius: height / 2
        color: Colors.statusUrgent
    }
    Accessible.name: toolTip || label
    Accessible.description: critical ? widget.alertLabel : ""
    Accessible.role: Accessible.Button
    Accessible.onPressAction: clicked()

    MouseArea {
        id: mouse
        hoverEnabled: true
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
        cursorShape: Qt.PointingHandCursor
        onPressed: PopupState.barPressed(root)
        onClicked: m => m.button === Qt.RightButton ? root.rightClicked() : m.button === Qt.MiddleButton ? root.middleClicked() : root.clicked()
        property real turned: 0
        onWheel: event => {
            if (!root.wheelEnabled) { event.accepted = false; return }
            turned += event.angleDelta.y / 120
            const steps = turned > 0 ? Math.floor(turned) : Math.ceil(turned)
            if (steps !== 0) { turned -= steps; root.wheel(steps) }
        }
    }
}
