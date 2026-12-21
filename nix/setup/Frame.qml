pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as C
import Quickshell

Window {
    id: win
    visible: true
    width: Math.min(960, Screen.width - 32)
    height: Math.min(692, Screen.height - 98)
    minimumWidth: 540
    minimumHeight: 420
    color: "#171517"
    readonly property color accent: "#f6b967"
    readonly property color paper: "#f6eadb"
    readonly property color muted: "#c5b4aa"
    readonly property color danger: "#ff9178"
    property int step: 0
    property var steps: []
    property string heading: ""
    property string error: ""
    property string nextLabel: "Continue"
    property string previousLabel: "Back"
    property bool busy: false
    property bool locked: false
    property bool ready: true
    property bool destructive: false
    default property alias page: body.data
    signal next()
    signal previous()
    onClosing: event => { event.accepted = !locked; if (event.accepted) Qt.quit() }
    onStepChanged: { scroll.contentItem.contentY = 0; error = "" }
    palette.window: color
    palette.text: paper
    palette.windowText: paper
    palette.buttonText: paper
    palette.button: "#443737"
    palette.base: "#30292a"
    palette.highlight: "#975322"
    palette.highlightedText: "white"
    palette.placeholderText: "#ae9c91"

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 24
            spacing: 12
            Text { text: "OniNix"; font.pixelSize: 24; font.bold: true; color: win.paper }
            Item { Layout.fillWidth: true }
            Repeater {
                model: win.steps
                Row {
                    required property int index
                    required property string modelData
                    spacing: 7
                    Text { text: "0" + (parent.index + 1); color: parent.index <= win.step ? win.accent : win.muted; font.family: "monospace"; font.pixelSize: 14 }
                    Text { visible: win.width >= 780 || parent.index === win.step; text: parent.modelData; color: parent.index === win.step ? win.paper : win.muted; font.pixelSize: 14 }
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            height: 2
            color: "#433737"
            Rectangle { height: 2; width: parent.width * (win.step + 1) / Math.max(1, win.steps.length); color: win.accent; Behavior on width { NumberAnimation { duration: 200 } } }
        }
        C.ScrollView {
            id: scroll
            Layout.fillHeight: true
            Layout.fillWidth: true
            clip: true
            contentWidth: availableWidth
            contentHeight: body.implicitHeight + 48
            ColumnLayout {
                id: body
                enabled: !win.busy
                x: Math.max(22, (scroll.availableWidth - 760)/2)
                y: 22
                width: scroll.availableWidth - 2*x
                spacing: 14
                Text { text: win.heading; font.pixelSize: 30; font.bold: true; color: win.paper; Layout.fillWidth: true; wrapMode: Text.Wrap }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: "#473836" }
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 20
            spacing: 16
            C.Button {
                text: win.previousLabel
                visible: text !== ""
                enabled: !win.busy
                implicitHeight: 44
                implicitWidth: 108
                onClicked: win.previous()
            }
            Text {
                Layout.fillWidth: true
                color: win.error ? win.danger : win.muted
                text: win.error || (win.busy ? "Working…" : "")
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 4
                elide: Text.ElideRight
                font.pixelSize: 14
            }
            C.Button {
                id: go
                visible: text !== ""
                text: win.nextLabel
                implicitHeight: 44
                implicitWidth: Math.max(146, implicitContentWidth + 40)
                enabled: win.ready && !win.busy
                onClicked: win.next()
                background: Rectangle {
                    radius: 8
                    color: win.destructive ? win.danger : win.accent
                    opacity: !go.enabled ? 0.4 : go.down ? 0.7 : 1
                    border.color: go.visualFocus || go.hovered ? "white" : color
                    border.width: 2
                }
                contentItem: Text { text: go.text; font.bold: true; font.pixelSize: 16; color: "#211811"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
    }
}
