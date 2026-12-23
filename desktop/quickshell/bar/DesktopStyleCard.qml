pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

Rectangle {
    id: root
    required property var modelData
    property bool compact: false
    readonly property string styleId: modelData.id || "classic"
    readonly property bool active: ShellLayout.layout === styleId
    signal chosen(string id)

    Layout.fillWidth: true
    Layout.preferredWidth: 1
    implicitHeight: Shared.DesktopStyle.px(compact ? 116 : 142)
    radius: Shared.DesktopStyle.radiusSmall
    color: Colors.background
    border.width: active ? Shared.DesktopStyle.px(2) : 1
    border.color: active || activeFocus || cardMouse.containsMouse ? Colors.accent : Colors.selection
    Behavior on border.color { ColorAnimation { duration: Shared.DesktopStyle.fast } }
    activeFocusOnTab: true
    enabled: !DesktopData.busy

    function select() { if (!ShellLayout.changingStyle && !active) root.chosen(styleId) }
    Accessible.role: Accessible.Button
    Accessible.name: (modelData.name || styleId) + " desktop style"
    Accessible.onPressAction: select()
    Keys.onReturnPressed: select()
    Keys.onSpacePressed: select()

    Rectangle {
        id: previewBox
        anchors { top: parent.top; left: parent.left; right: parent.right; margins: Shared.DesktopStyle.space3 }
        height: Shared.DesktopStyle.px(68)
        color: Colors.darkBackground
        radius: Shared.DesktopStyle.radiusBadge
        border.width: 1
        border.color: Colors.outline
        clip: true

        Item {
            visible: root.styleId === "classic"
            anchors.fill: parent
            Rectangle {
                anchors { top: parent.top; left: parent.left; right: parent.right }
                height: Shared.DesktopStyle.px(9)
                color: root.active ? Colors.accent : Colors.selection
            }
            Rectangle {
                anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
                height: Shared.DesktopStyle.px(9)
                color: root.active ? Colors.accent : Colors.selection
            }
            Rectangle {
                x: Shared.DesktopStyle.px(12); y: Shared.DesktopStyle.px(16)
                width: Math.round(parent.width * 0.44); height: Shared.DesktopStyle.px(36)
                color: Colors.surfaceRaised; border.width: 1; border.color: Colors.outline
            }
            Rectangle {
                x: Math.round(parent.width * 0.58); y: Shared.DesktopStyle.px(16)
                width: Math.round(parent.width * 0.34); height: Shared.DesktopStyle.px(36)
                color: Colors.surface; border.width: 1; border.color: Colors.outline
            }
        }

        Item {
            visible: root.styleId === "omarchy"
            anchors.fill: parent
            Rectangle {
                x: Shared.DesktopStyle.px(8); y: Shared.DesktopStyle.px(5)
                width: parent.width - Shared.DesktopStyle.px(16); height: Shared.DesktopStyle.px(9)
                radius: Shared.DesktopStyle.radiusBadge
                color: root.active ? Colors.accent : Colors.selection
            }
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height - height - Shared.DesktopStyle.px(5)
                width: Math.round(parent.width * 0.58); height: Shared.DesktopStyle.px(13)
                radius: Shared.DesktopStyle.radiusBadge
                color: root.active ? Colors.accent : Colors.selection
                Row {
                    anchors.centerIn: parent; spacing: Shared.DesktopStyle.space1
                    Repeater {
                        model: 6
                        Rectangle {
                            width: Shared.DesktopStyle.px(6); height: width
                            radius: Shared.DesktopStyle.radiusBadge
                            color: Colors.background; opacity: 0.85
                        }
                    }
                }
            }
        }

        Item {
            visible: root.styleId === "lagoon"
            anchors.fill: parent
            Repeater {
                model: 3
                Rectangle {
                    required property int index
                    width: Math.min(Shared.DesktopStyle.px(22), parent.width / 5)
                    height: width
                    x: index === 0 ? Shared.DesktopStyle.space2 : parent.width - width - Shared.DesktopStyle.space2
                    y: index === 2 ? parent.height - height - Shared.DesktopStyle.space1 : Shared.DesktopStyle.space1
                    radius: Shared.DesktopStyle.radiusBadge
                    color: Qt.alpha(Colors.background, 0.78)
                    border.width: 1
                    border.color: Qt.alpha(Colors.foreground, 0.22)
                    UiIcon {
                        anchors.centerIn: parent
                        text: ["\u{F062E}", "\u{F00ED}", "\u{F0595}"][parent.index]
                        color: root.active ? Colors.accent : Colors.selection
                        size: Shared.DesktopStyle.px(11)
                    }
                }
            }
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width * 0.22
                height: Shared.DesktopStyle.px(9)
                radius: height / 2
                topLeftRadius: 0; topRightRadius: 0
                color: root.active ? Colors.accent : Colors.selection
            }
            Rectangle {
                anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Shared.DesktopStyle.space1 }
                width: parent.width * 0.32
                height: Shared.DesktopStyle.px(10)
                radius: height / 2
                color: root.active ? Colors.accent : Colors.selection
            }
        }

        Item {
            visible: root.styleId === "beos"
            anchors.fill: parent

            Rectangle {
                id: haikuTab
                x: Shared.DesktopStyle.px(10); y: Shared.DesktopStyle.px(12)
                width: Math.round(parent.width * 0.34); height: Shared.DesktopStyle.px(9)
                color: Colors.yellow
                border.width: 1; border.color: Colors.outline
            }
            Rectangle {
                x: haikuTab.x; y: haikuTab.y + haikuTab.height - 1
                width: Math.round(parent.width * 0.56); height: Shared.DesktopStyle.px(38)
                color: Colors.surfaceRaised
                border.width: 1; border.color: root.active ? Colors.yellow : Colors.outline
            }

            Rectangle {
                anchors { top: parent.top; bottom: parent.bottom; right: parent.right }
                width: Math.round(parent.width * 0.25)
                color: Colors.surface
                border.width: 1; border.color: root.active ? Colors.accent : Colors.outline

                Column {
                    anchors { fill: parent; margins: Shared.DesktopStyle.px(3) }
                    spacing: Shared.DesktopStyle.px(3)
                    Rectangle { width: parent.width; height: Shared.DesktopStyle.px(8); color: root.active ? Colors.accent : Colors.selection }
                    Rectangle { width: parent.width; height: Shared.DesktopStyle.px(12); color: Colors.darkBackground; border.width: 1; border.color: Colors.outline }
                    Repeater {
                        model: 3
                        Rectangle { width: parent.width; height: Shared.DesktopStyle.px(6); color: Colors.surfaceRaised }
                    }
                }
            }
        }

        Item {
            visible: root.styleId === "plasma"
            anchors.fill: parent

            Rectangle {
                x: Shared.DesktopStyle.px(14); y: Shared.DesktopStyle.px(8)
                width: Math.round(parent.width * 0.62); height: Shared.DesktopStyle.px(36)
                radius: Shared.DesktopStyle.radiusSmall
                color: Colors.surfaceRaised
                border.width: 1; border.color: root.active ? Colors.accent : Colors.outline
                Rectangle {
                    anchors { top: parent.top; left: parent.left; right: parent.right }
                    height: Shared.DesktopStyle.px(8)
                    radius: Shared.DesktopStyle.radiusBadge
                    color: Colors.surface
                }
            }

            Rectangle {
                x: Shared.DesktopStyle.px(6)
                y: parent.height - height - Shared.DesktopStyle.px(5)
                width: parent.width - Shared.DesktopStyle.px(12)
                height: Shared.DesktopStyle.px(14)
                radius: Shared.DesktopStyle.radiusSmall
                color: Colors.surface
                border.width: 1; border.color: root.active ? Colors.accent : Colors.outline

                RowLayout {
                    anchors { fill: parent; leftMargin: Shared.DesktopStyle.px(4); rightMargin: Shared.DesktopStyle.px(4) }
                    spacing: Shared.DesktopStyle.px(3)
                    Rectangle { Layout.preferredWidth: Shared.DesktopStyle.px(8); Layout.preferredHeight: Shared.DesktopStyle.px(8); radius: width / 2; color: Colors.accent }
                    Rectangle {
                        Layout.preferredWidth: Shared.DesktopStyle.px(28); Layout.preferredHeight: Shared.DesktopStyle.px(9)
                        radius: Shared.DesktopStyle.gapHair; color: Colors.stateOn
                        Rectangle { anchors { top: parent.top; left: parent.left; right: parent.right } height: Shared.DesktopStyle.px(2); color: Colors.accent }
                    }
                    Rectangle { Layout.preferredWidth: Shared.DesktopStyle.px(22); Layout.preferredHeight: Shared.DesktopStyle.px(9); radius: Shared.DesktopStyle.gapHair; color: Colors.surfaceRaised }
                    Item { Layout.fillWidth: true }
                    Rectangle { Layout.preferredWidth: Shared.DesktopStyle.px(14); Layout.preferredHeight: Shared.DesktopStyle.px(6); radius: Shared.DesktopStyle.gapHair; color: Colors.muted; opacity: 0.7 }
                    Rectangle { Layout.preferredWidth: Shared.DesktopStyle.px(6); Layout.preferredHeight: Shared.DesktopStyle.px(6); radius: Shared.DesktopStyle.gapHair; color: "transparent"; border.width: 1; border.color: Colors.accent }
                }
            }
        }
    }

    Column {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Shared.DesktopStyle.space3 }
        spacing: Shared.DesktopStyle.space1
        RowLayout {
            width: parent.width
            UiLabel {
                text: root.compact ? (root.modelData.name || root.styleId).split(" ")[0] : (root.modelData.name || root.styleId)
                font.pixelSize: Shared.DesktopStyle.fontSize
                font.weight: root.active ? Font.DemiBold : Font.Normal
                wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                Layout.fillWidth: true
            }
            UiLabel {
                visible: root.active && !root.compact
                text: "Active"
                color: Colors.accent
                font.pixelSize: Shared.DesktopStyle.px(11)
            }
        }
        UiLabel {
            width: parent.width
            visible: !root.compact
            text: root.modelData.detail || ""
            color: Colors.muted
            font.pixelSize: Shared.DesktopStyle.px(11)
            elide: Text.ElideRight
            wrapMode: Text.NoWrap
        }
    }

    MouseArea {
        id: cardMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.select()
    }
}
