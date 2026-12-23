pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared
import "CommandLogic.js" as Logic

// An existing desktop action can request a single choice. Keep its payload
// out of global search, clipboard history and persistent settings.
ColumnLayout {
    id: root
    required property string ticket
    signal dismiss()
    property var question: null
    readonly property bool writeIn: question?.items === null
    readonly property var matches: Logic.choices(question?.items, field.text)
    property bool finished: false
    spacing: Shared.DesktopStyle.space2

    function finish(answer) {
        if (finished) return
        finished = true
        if (answer !== undefined && channel.connected) {
            channel.write(JSON.stringify(answer) + "\n")
            channel.flush()
        }
        // The Loader releases this component on dismissal. Do not destroy
        // a live socket, delegate or key handler in its own callback.
        Qt.callLater(() => root.dismiss())
    }
    function submit() {
        if (!question) return
        if (writeIn) finish(field.text)
        else if (options.currentIndex >= 0) finish(matches[options.currentIndex]?.index)
    }
    onMatchesChanged: options.currentIndex = matches.length ? 0 : -1
    Component.onCompleted: {
        channel.connected = true
        Qt.callLater(() => field.forceActiveFocus())
    }
    Socket {
        id: channel
        path: Quickshell.env("XDG_RUNTIME_DIR") + "/" + root.ticket + "/pick"
        onConnectionStateChanged: if (!connected) root.finish()
        onError: root.finish()
        parser: SplitParser {
            onRead: line => {
                if (root.question) return
                try {
                    const q = JSON.parse(line)
                    if (typeof q.title !== "string" || typeof q.message !== "string"
                            || (q.items !== null && (!Array.isArray(q.items)
                            || !q.items.every(item => typeof item === "string")))) throw Error()
                    root.question = q
                    Qt.callLater(() => field.forceActiveFocus())
                } catch (_) { root.finish() }
            }
        }
    }
    UiLabel {
        Layout.fillWidth: true
        text: root.question?.title || "Loading…"
        font.pixelSize: Shared.DesktopStyle.textTitle
        font.weight: Font.DemiBold
    }
    Flickable {
        id: messageView
        visible: !!root.question?.message
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(description.implicitHeight, root.height * (root.writeIn ? 0.55 : 0.32))
        contentWidth: width
        contentHeight: description.implicitHeight
        clip: true
        ScrollBar.vertical: ScrollBar {}
        UiLabel {
            id: description
            width: parent.width - Shared.DesktopStyle.space3
            text: root.question?.message || ""
            wrapMode: Text.Wrap
        }
    }
    TextField {
        id: field
        objectName: "command-input"
        Layout.fillWidth: true
        implicitHeight: Shared.DesktopStyle.controlHeight + Shared.DesktopStyle.space2
        placeholderText: root.writeIn ? "Type your answer" : "Filter choices"
        Accessible.name: placeholderText
        maximumLength: 4096
        inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhSensitiveData
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textTitle
        color: Colors.foreground
        placeholderTextColor: Colors.muted
        background: Rectangle {
            color: Colors.background
            radius: Shared.DesktopStyle.radiusControl
            border.color: field.activeFocus ? Colors.accent : Colors.outline
        }
        Keys.priority: Keys.BeforeItem
        Keys.onPressed: event => {
            if (inputMethodComposing) return
            if (event.key === Qt.Key_Escape) root.finish()
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                if (!event.isAutoRepeat) root.submit()
            } else if (event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown) {
                const direction = event.key === Qt.Key_PageUp ? -1 : 1
                messageView.contentY = Math.max(0, Math.min(messageView.contentHeight - messageView.height,
                    messageView.contentY + direction * messageView.height * 0.9))
            } else if (event.key === Qt.Key_Up || event.key === Qt.Key_Down)
                options.currentIndex = Logic.step(options.currentIndex, event.key === Qt.Key_Up ? -1 : 1, options.count)
            else return
            event.accepted = true
        }
    }
    ListView {
        id: options
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        model: root.matches
        ScrollBar.vertical: ScrollBar {}
        delegate: Rectangle {
            id: item
            required property var modelData
            width: options.width
            height: Math.max(Shared.DesktopStyle.controlHeight, label.implicitHeight + Shared.DesktopStyle.space3)
            radius: Shared.DesktopStyle.radiusControl
            color: ListView.isCurrentItem ? Colors.stateOn : pointer.containsMouse ? Colors.stateHover : "transparent"
            Accessible.role: Accessible.Button
            Accessible.name: label.text
            Accessible.onPressAction: root.finish(item.modelData.index)
            UiLabel {
                id: label
                anchors.centerIn: parent
                width: parent.width - Shared.DesktopStyle.space4
                text: item.modelData.text
                wrapMode: Text.Wrap
            }
            MouseArea {
                id: pointer
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.finish(item.modelData.index)
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        UiLabel {
            Layout.fillWidth: true
            color: Colors.muted
            text: root.writeIn ? "Enter · submit" : "↑↓ · select    Enter · choose"
        }
        UiButton { text: "Cancel"; subtle: true; onClicked: root.finish() }
        UiButton {
            text: root.writeIn ? "Submit" : "Choose"
            enabled: !!root.question && (root.writeIn || options.currentIndex >= 0)
            onClicked: root.submit()
        }
    }
}
