pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "ShelfLogic.js" as Shelf

ColumnLayout {
    id: root
    required property var pictures
    signal closed()
    readonly property bool ready: visible && Shelf.canCompare(pictures)
    property bool wipe: false
    spacing: Shared.DesktopStyle.space2
    onVisibleChanged: if (!visible) { wipe = false; divider.value = 50 }
    RowLayout {
        Layout.fillWidth: true
        UiButton { text: "Back"; onClicked: root.closed() }
        UiLabel { text: "Compare"; Layout.fillWidth: true; color: Colors.muted }
        UiButton { text: "Side by side"; selected: !root.wipe; onClicked: root.wipe = false }
        UiButton { text: "Wipe"; selected: root.wipe; onClicked: root.wipe = true }
    }
    Rectangle {
        id: stage
        color: Colors.darkBackground
        Layout.fillWidth: true
        Layout.preferredHeight: Shared.DesktopStyle.px(280)
        clip: true
        readonly property real split: width * divider.visualPosition
        Repeater {
            model: root.ready ? root.pictures : []
            Item {
                id: frame
                required property int index
                required property var modelData
                x: index ? root.wipe ? stage.split : stage.width / 2 : 0
                width: root.wipe ? (index ? stage.width - stage.split : stage.split) : stage.width / 2
                height: stage.height
                clip: true
                Image {
                    id: picture
                    x: root.wipe ? -frame.x : 0
                    width: root.wipe ? stage.width : frame.width
                    height: frame.height
                    source: frame.modelData.uri
                    asynchronous: true
                    cache: false
                    autoTransform: true
                    sourceSize: Qt.size(Shared.DesktopStyle.px(1024), Shared.DesktopStyle.px(768))
                    fillMode: Image.PreserveAspectFit
                }
                UiLabel {
                    anchors.centerIn: parent
                    visible: picture.status !== Image.Ready
                    text: picture.status === Image.Error ? "Preview unavailable" : "Loading…"
                }
            }
        }
        Rectangle {
            x: root.wipe ? stage.split : stage.width / 2
            width: Shared.DesktopStyle.stroke
            height: parent.height
            color: Colors.accent
        }
        UiLabel { anchors.centerIn: parent; visible: !root.ready; text: "Selection changed. Choose two pictures again." }
    }
    UiSlider {
        id: divider
        visible: root.wipe
        Layout.fillWidth: true
        from: 0
        to: 100
        stepSize: 1
        value: 50
        Accessible.name: "Comparison divider"
    }
    RowLayout {
        Layout.fillWidth: true
        Repeater {
            model: root.ready ? root.pictures : []
            UiLabel {
                required property var modelData
                Layout.preferredWidth: 0
                Layout.fillWidth: true
                text: modelData.name + " · " + Shelf.formatBytes(modelData.size)
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                maximumLineCount: 1
            }
        }
    }
}
