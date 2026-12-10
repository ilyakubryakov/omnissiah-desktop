pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import "../shared" as Shared
import "ClipboardLogic.js" as Logic

ColumnLayout {
    id: root
    spacing: Shared.DesktopStyle.cardSpacing
    property string query: ""
    property int selected: 0
    property bool pointerArmed: true
    property real lastPointerX: -1
    property real lastPointerY: -1
    property Item hostFlickable: null

    readonly property var rows: DesktopData.clips.filter(c => c.text.toLowerCase().includes(query.toLowerCase()))
    readonly property var activeRow: rows.length > 0 && selected >= 0 && selected < rows.length ? rows[selected] : null
    readonly property bool activePinned: !!activeRow?.pinned
    readonly property bool activePicture: (activeRow?.image || "") !== ""
    readonly property string activeSwatch: activeRow && !activePicture ? Logic.colorOf(activeRow.text) : ""
    readonly property string activeStamp: activeRow && !activePicture ? Logic.timestampOf(activeRow.text) : ""
    readonly property int rowHeight: Shared.DesktopStyle.px(46)
    readonly property real paneBudget: Math.max(
        Shared.DesktopStyle.px(280),
        (hostFlickable && hostFlickable.height > 0 ? hostFlickable.height : Shared.DesktopStyle.px(560))
            - search.implicitHeight - root.spacing
    )

    function findHostFlickable() {
        for (let p = root.parent; p; p = p.parent) {
            if (p instanceof Flickable) { hostFlickable = p; return }
        }
        hostFlickable = null
    }
    Component.onCompleted: findHostFlickable()
    onParentChanged: findHostFlickable()

    onQueryChanged: {
        selected = 0
        if (list.count > 0) list.positionViewAtBeginning()
    }
    onRowsChanged: selected = rows.length > 0 ? Math.max(0, Math.min(selected, rows.length - 1)) : 0
    onSelectedChanged: previewFlick.contentY = 0

    function disarmPointer() {
        pointerArmed = false
        lastPointerX = -1
        lastPointerY = -1
    }

    function move(step) {
        if (rows.length === 0) return
        disarmPointer()
        selected = Math.max(0, Math.min(selected + step, rows.length - 1))
        list.positionViewAtIndex(selected, ListView.Contain)
    }

    function selectAbsolute(index) {
        if (rows.length === 0) return
        disarmPointer()
        selected = Math.max(0, Math.min(index, rows.length - 1))
        list.positionViewAtIndex(selected, ListView.Contain)
    }

    function selectFromPointer(index, item, mouse) {
        const mapped = item.mapToItem(list, mouse.x, mouse.y)
        if (!pointerArmed) {
            if (lastPointerX < 0) {
                lastPointerX = mapped.x
                lastPointerY = mapped.y
                return
            }
            if (Math.abs(mapped.x - lastPointerX) < Shared.DesktopStyle.px(2)
                    && Math.abs(mapped.y - lastPointerY) < Shared.DesktopStyle.px(2)) {
                return
            }
            pointerArmed = true
        }
        lastPointerX = mapped.x
        lastPointerY = mapped.y
        if (selected !== index) selected = index
    }

    function copySelected() {
        if (activeRow && !DesktopData.busy) DesktopData.act("copy", [activeRow.id])
    }

    TextField {
        id: search
        Layout.fillWidth: true
        placeholderText: "Search text and screenshots…"
        color: Colors.foreground
        placeholderTextColor: Colors.muted
        font.family: Colors.textFont
        font.pixelSize: Shared.DesktopStyle.textTitle
        leftPadding: Shared.DesktopStyle.controlPadding
        rightPadding: Shared.DesktopStyle.controlPadding
        topPadding: Shared.DesktopStyle.space2
        bottomPadding: Shared.DesktopStyle.space2
        background: Rectangle {
            radius: Shared.DesktopStyle.radiusControl
            color: Colors.surfaceRaised
            border.width: Shared.DesktopStyle.stroke
            border.color: search.activeFocus ? Colors.accent : Colors.outline
            Behavior on border.color { ColorAnimation { duration: Shared.DesktopStyle.hover; easing.type: Easing.InOutQuad } }
        }
        onTextChanged: root.query = text
        Keys.onUpPressed: root.move(-1)
        Keys.onDownPressed: root.move(1)
        Keys.onPressed: event => {
            if (event.key === Qt.Key_PageUp) { root.move(-6); event.accepted = true }
            else if (event.key === Qt.Key_PageDown) { root.move(6); event.accepted = true }
            else if (event.key === Qt.Key_Home && (event.modifiers & Qt.ControlModifier)) { root.selectAbsolute(0); event.accepted = true }
            else if (event.key === Qt.Key_End && (event.modifiers & Qt.ControlModifier)) { root.selectAbsolute(root.rows.length - 1); event.accepted = true }
        }
        onAccepted: root.copySelected()
        Component.onCompleted: Qt.callLater(() => search.forceActiveFocus())
    }

    Item {
        id: panes
        Layout.fillWidth: true
        Layout.preferredHeight: root.paneBudget
        implicitHeight: root.paneBudget

        Row {
            anchors.fill: parent
            visible: root.rows.length > 0
            spacing: 0

            Item {
                id: listPane
                width: Math.round(parent.width * 0.44)
                height: parent.height
                clip: true

                ListView {
                    id: list
                    anchors { left: parent.left; right: parent.right; top: parent.top; rightMargin: Shared.DesktopStyle.space3 }
                    height: Logic.foldedListHeight(root.rows.length, root.rowHeight, spacing, listPane.height, Logic.DEFAULT_PEEK_RATIO)
                    model: root.rows
                    clip: true
                    spacing: Shared.DesktopStyle.space1
                    boundsBehavior: Flickable.StopAtBounds

                    delegate: CursorSurface {
                        id: rowItem
                        required property var modelData
                        required property int index
                        readonly property bool pinned: !!modelData.pinned
                        readonly property bool picture: (modelData.image || "") !== ""
                        readonly property string swatch: picture ? "" : Logic.colorOf(modelData.text)

                        width: list.width
                        height: root.rowHeight
                        hasCursor: index === root.selected
                        bordered: pinned

                        RowLayout {
                            anchors {
                                fill: parent
                                leftMargin: Shared.DesktopStyle.space3
                                rightMargin: Shared.DesktopStyle.space2
                                topMargin: Shared.DesktopStyle.space1
                                bottomMargin: Shared.DesktopStyle.space1
                            }
                            spacing: Shared.DesktopStyle.space2

                            UiIcon {
                                visible: rowItem.pinned
                                text: "\u{F0403}"
                                size: Shared.DesktopStyle.iconSmall
                                color: rowItem.hasCursor ? Colors.onText : Colors.accent
                                Accessible.name: "Pinned"
                            }

                            Rectangle {
                                visible: rowItem.swatch !== ""
                                implicitWidth: Shared.DesktopStyle.iconSmall
                                implicitHeight: implicitWidth
                                radius: implicitWidth / 2
                                color: rowItem.swatch || "transparent"
                                border.width: Shared.DesktopStyle.stroke
                                border.color: Colors.outline
                            }

                            Image {
                                visible: rowItem.picture
                                Layout.preferredWidth: visible ? Shared.DesktopStyle.px(32) : 0
                                Layout.preferredHeight: visible ? Shared.DesktopStyle.px(32) : 0
                                source: rowItem.modelData.image
                                sourceSize.width: Shared.DesktopStyle.px(64)
                                sourceSize.height: Shared.DesktopStyle.px(64)
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true
                                cache: false
                            }

                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                text: Logic.previewLine(rowItem.modelData.text, rowItem.picture)
                                color: rowItem.hasCursor ? Colors.onText : Colors.foreground
                                font.family: rowItem.picture ? Colors.textFont : Colors.iconFont
                                font.pixelSize: Shared.DesktopStyle.textLabel
                                elide: Text.ElideRight
                                maximumLineCount: 1
                                wrapMode: Text.NoWrap
                            }

                            UiButton {
                                visible: rowItem.hasCursor && !rowItem.pinned
                                subtle: true
                                danger: true
                                size: "small"
                                glyph: "\u{F0156}"
                                enabled: !DesktopData.busy
                                Accessible.name: "Delete entry"
                                onClicked: DesktopData.act("delete", [rowItem.modelData.id])
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            z: -1
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onPositionChanged: mouse => root.selectFromPointer(rowItem.index, rowItem, mouse)
                            onClicked: root.selected = rowItem.index
                            onDoubleClicked: {
                                root.selected = rowItem.index
                                root.copySelected()
                            }
                        }
                    }
                }
            }

            Rectangle {
                width: Shared.DesktopStyle.stroke
                height: parent.height
                color: Colors.outline
            }

            Item {
                id: previewPane
                width: parent.width - listPane.width - Shared.DesktopStyle.stroke
                height: parent.height
                clip: true

                ColumnLayout {
                    anchors {
                        fill: parent
                        leftMargin: Shared.DesktopStyle.space3
                    }
                    spacing: Shared.DesktopStyle.space3

                    Flow {
                        visible: root.activePinned || root.activeSwatch !== "" || root.activeStamp !== ""
                        Layout.fillWidth: true
                        spacing: Shared.DesktopStyle.space2

                        RowLayout {
                            visible: root.activePinned
                            spacing: Shared.DesktopStyle.space1
                            UiIcon { text: "\u{F0403}"; size: Shared.DesktopStyle.iconSmall; color: Colors.accent }
                            UiLabel { text: "Pinned"; color: Colors.accent; font.pixelSize: Shared.DesktopStyle.textCaption; font.weight: Font.DemiBold }
                        }

                        RowLayout {
                            visible: root.activeSwatch !== ""
                            spacing: Shared.DesktopStyle.space1
                            Rectangle {
                                implicitWidth: Shared.DesktopStyle.iconSmall
                                implicitHeight: implicitWidth
                                radius: implicitWidth / 2
                                color: root.activeSwatch || "transparent"
                                border.width: Shared.DesktopStyle.stroke
                                border.color: Colors.outline
                            }
                            UiLabel { text: root.activeSwatch; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textCaption }
                        }

                        UiLabel {
                            visible: root.activeStamp !== ""
                            text: "Timestamp: " + root.activeStamp
                            color: Colors.muted
                            font.pixelSize: Shared.DesktopStyle.textCaption
                        }
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true

                        Flickable {
                            id: previewFlick
                            anchors.fill: parent
                            visible: root.activeRow !== null && !root.activePicture
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            contentWidth: width
                            contentHeight: previewText.implicitHeight
                            ScrollBar.vertical: ScrollBar { id: previewScroll; policy: ScrollBar.AsNeeded }

                            Text {
                                id: previewText
                                width: Math.max(Shared.DesktopStyle.px(1), previewFlick.width - previewScroll.width - Shared.DesktopStyle.space1)
                                textFormat: Text.PlainText
                                text: root.activeRow ? root.activeRow.text : ""
                                color: Colors.foreground
                                font.family: Colors.iconFont
                                font.pixelSize: Shared.DesktopStyle.textLabel
                                wrapMode: Text.WrapAnywhere
                            }
                        }

                        Image {
                            anchors.fill: parent
                            visible: root.activePicture
                            source: root.activeRow ? root.activeRow.image : ""
                            sourceSize.width: Math.max(Shared.DesktopStyle.px(320), Math.ceil(width * Screen.devicePixelRatio))
                            sourceSize.height: Math.max(Shared.DesktopStyle.px(240), Math.ceil(height * Screen.devicePixelRatio))
                            fillMode: Image.PreserveAspectFit
                            verticalAlignment: Image.AlignTop
                            asynchronous: true
                            cache: false
                        }
                    }
                    Rectangle {
                        visible: root.activeRow !== null
                        Layout.fillWidth: true
                        implicitHeight: Shared.DesktopStyle.stroke
                        color: Colors.outline
                    }

                    Flow {
                        visible: root.activeRow !== null
                        Layout.fillWidth: true
                        spacing: Shared.DesktopStyle.space2

                        UiButton {
                            primary: true
                            size: "small"
                            text: "Copy"
                            enabled: !DesktopData.busy
                            onClicked: root.copySelected()
                        }
                        UiButton {
                            visible: !root.activePicture
                            size: "small"
                            text: root.activePinned ? "Unpin" : "Pin"
                            glyph: "\u{F0403}"
                            enabled: !DesktopData.busy
                            onClicked: root.activePinned
                                ? DesktopData.act("delete", [root.activeRow.id])
                                : DesktopData.act("clip-pin", [root.activeRow.id])
                        }
                        UiButton {
                            visible: !root.activePicture && root.activeRow !== null && Logic.isJson(root.activeRow.text)
                            size: "small"
                            text: "Format JSON"
                            enabled: !DesktopData.busy
                            Accessible.name: "Copy formatted JSON"
                            onClicked: DesktopData.act("clip-format", [root.activeRow.id, "json"])
                        }
                        UiButton {
                            visible: !root.activePicture && root.activeRow !== null && Logic.isBase64(root.activeRow.text)
                            size: "small"
                            text: "Decode base64"
                            enabled: !DesktopData.busy
                            Accessible.name: "Copy decoded base64 text"
                            onClicked: DesktopData.act("clip-format", [root.activeRow.id, "base64"])
                        }
                        UiButton {
                            visible: root.activePicture
                            size: "small"
                            text: "Edit"
                            enabled: !DesktopData.busy
                            Accessible.name: "Edit in Swappy"
                            onClicked: Quickshell.execDetached([
                                "oninix-app", "swappy", "-f",
                                decodeURIComponent(root.activeRow.image.replace(/^file:\/\//, ""))
                            ])
                        }
                        UiButton {
                            visible: !root.activePinned
                            size: "small"
                            text: "Delete"
                            danger: true
                            enabled: !DesktopData.busy
                            onClicked: DesktopData.act("delete", [root.activeRow.id])
                        }
                    }
                }
            }
        }

        ColumnLayout {
            anchors.centerIn: parent
            visible: root.rows.length === 0
            spacing: Shared.DesktopStyle.space2
            UiIcon {
                Layout.alignment: Qt.AlignHCenter
                text: "\u{F014C}"
                size: Shared.DesktopStyle.iconHero
                color: Colors.muted
            }
            UiLabel {
                Layout.alignment: Qt.AlignHCenter
                text: root.query !== "" ? "No matching entries" : "Clipboard is empty"
                color: Colors.muted
            }
        }
    }
}
