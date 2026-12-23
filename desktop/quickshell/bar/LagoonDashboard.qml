pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.Mpris
import "../shared" as Shared

Column {
    id: root
    signal openPanel(string page)
    readonly property var player: PanelBriefing.player
    readonly property bool playing: player?.playbackState === MprisPlaybackState.Playing
    readonly property bool narrow: width < Shared.DesktopStyle.px(330)
    readonly property real half: narrow ? width : (width - spacing) / 2
    readonly property real blockHeight: Shared.DesktopStyle.px(148)
    readonly property var capture: DesktopData.controls.capture
    spacing: Shared.DesktopStyle.space2

    SystemClock { id: clock; precision: SystemClock.Minutes }
    RowLayout {
        width: parent.width
        spacing: Shared.DesktopStyle.space1
        Column {
            Layout.fillWidth: true
            UiLabel {
                text: Qt.formatDateTime(clock.date, "dddd d")
                font.pixelSize: Shared.DesktopStyle.textTitle
                font.weight: Font.DemiBold
                width: parent.width
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
            }
            UiLabel {
                text: Qt.formatDateTime(clock.date, "MMMM yyyy")
                color: Colors.muted
                font.pixelSize: Shared.DesktopStyle.textCaption
            }
        }
        UiButton {
            glyph: "\u{F033E}"
            subtle: true
            Accessible.name: "Lock"
            onClicked: {
                Quickshell.execDetached(["loginctl", "lock-session"])
                PopupState.close()
            }
        }
        UiButton {
            glyph: "\u{F0493}"
            subtle: true
            Accessible.name: "Desktop settings"
            onClicked: root.openPanel("panels")
        }
        UiButton {
            id: power
            glyph: "\u{F0425}"
            subtle: true
            selected: actions.active
            Accessible.name: "Session actions"
            onClicked: actions.active = !actions.active
        }
    }
    Loader {
        id: actions
        width: parent.width
        active: false
        visible: active
        sourceComponent: PowerMenu {
            active: true
            onDone: PopupState.close()
        }
    }
    onVisibleChanged: if (!visible) actions.active = false

    component RoundGroup: Grid {
        required property var items
        width: root.half
        columns: 2
        rowSpacing: Shared.DesktopStyle.space1
        Repeater {
            model: parent.items
            LagoonTile {
                required property string modelData
                round: true
                actionId: modelData
                width: parent.width / 2
                onOpenPanel: page => root.openPanel(page)
            }
        }
    }

    Grid {
        width: parent.width
        columns: root.narrow ? 1 : 2
        spacing: root.spacing
        Rectangle {
            width: root.half
            height: root.blockHeight
            radius: Shared.DesktopStyle.radiusCard
            color: Colors.controlFill
            RoundGroup {
                anchors.centerIn: parent
                items: ["network", "bluetooth", "dnd", "game"]
            }
        }
        LagoonClip {
            width: root.half
            height: root.blockHeight
            radius: Shared.DesktopStyle.radiusCard
            color: Colors.stateOn
            Image {
                id: art
                anchors.fill: parent
                source: root.player?.trackArtUrl || ""
                sourceSize: Qt.size(Shared.DesktopStyle.px(320), Shared.DesktopStyle.px(320))
                asynchronous: true
                fillMode: Image.PreserveAspectCrop
            }
            UiIcon {
                visible: art.status !== Image.Ready
                anchors.horizontalCenter: parent.horizontalCenter
                y: Shared.DesktopStyle.space3
                text: "\u{F075A}"
                color: Colors.accent
                size: Shared.DesktopStyle.iconLarge
            }
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    GradientStop { position: 0.1; color: Qt.alpha(ShellLayout.lagoonSurface, 0) }
                    GradientStop { position: 0.42; color: Qt.alpha(ShellLayout.lagoonSurface, 0.90) }
                    GradientStop { position: 1; color: ShellLayout.lagoonSurface }
                }
            }
            Column {
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: Shared.DesktopStyle.space2
                spacing: Shared.DesktopStyle.space1
                UiLabel {
                    width: parent.width
                    text: root.player?.trackTitle || "Nothing playing"
                    font.pixelSize: Shared.DesktopStyle.textLabel
                    font.weight: Font.DemiBold
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
                UiLabel {
                    width: parent.width
                    text: root.player?.trackArtist || root.player?.identity || "Media controls"
                    font.pixelSize: Shared.DesktopStyle.textCaption
                    color: Colors.muted
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
                RowLayout {
                    width: parent.width
                    spacing: 0
                    UiButton {
                        Layout.fillWidth: true
                        subtle: true
                        glyph: "\u{F04AE}"
                        Accessible.name: "Previous track"
                        enabled: !!root.player?.canGoPrevious
                        onClicked: root.player.previous()
                    }
                    UiButton {
                        Layout.fillWidth: true
                        subtle: true
                        glyph: root.playing ? "\u{F03E4}" : "\u{F040A}"
                        Accessible.name: root.playing ? "Pause" : "Play"
                        enabled: !!root.player?.canTogglePlaying
                        onClicked: root.player.togglePlaying()
                    }
                    UiButton {
                        Layout.fillWidth: true
                        subtle: true
                        glyph: "\u{F04AD}"
                        Accessible.name: "Next track"
                        enabled: !!root.player?.canGoNext
                        onClicked: root.player.next()
                    }
                }
            }
        }
        RoundGroup { items: ["dark", "nightlight", "awake", "capture"] }
        Item {
            width: root.half
            height: root.blockHeight
            Row {
                anchors.centerIn: parent
                spacing: Shared.DesktopStyle.space2
                readonly property real trackWidth: Math.min(Shared.DesktopStyle.px(46), (parent.width - 2 * spacing) / 3)
                LagoonSlider {
                    visible: DesktopData.controls.laptop?.brightness != null
                    width: parent.trackWidth
                    vertical: true
                    channel: "brightness"
                }
                UiButton {
                    visible: DesktopData.controls.laptop?.brightness == null
                    width: parent.trackWidth
                    height: root.blockHeight
                    radius: width / 2
                    glyph: "\u{F0379}"
                    Accessible.name: "Display settings"
                    onClicked: root.openPanel("displays")
                }
                LagoonSlider { width: parent.trackWidth; vertical: true; channel: "output" }
                LagoonSlider { width: parent.trackWidth; vertical: true; channel: "microphone" }
            }
        }
    }

    component Pill: UiButton {
        id: pill
        required property string title
        required property string detail
        required property string symbol
        width: root.half
        height: Shared.DesktopStyle.px(64)
        radius: height / 2
        Accessible.name: title + ", " + detail
        RowLayout {
            anchors.fill: parent
            anchors.margins: Shared.DesktopStyle.space3
            spacing: Shared.DesktopStyle.space2
            UiIcon { text: pill.symbol; color: pill.ink }
            Column {
                Layout.fillWidth: true
                UiLabel {
                    width: parent.width
                    text: pill.title
                    font.pixelSize: Shared.DesktopStyle.textLabel
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
                UiLabel {
                    width: parent.width
                    text: pill.detail
                    color: Colors.muted
                    font.pixelSize: Shared.DesktopStyle.textCaption
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
            }
        }
    }
    Grid {
        width: parent.width
        columns: root.narrow ? 1 : 2
        spacing: root.spacing
        Pill {
            symbol: "\u{F02CB}"
            title: "Devices"
            detail: Shared.AudioState.sink?.description || "Sound settings"
            onClicked: root.openPanel("audio")
        }
        Pill {
            symbol: StatusState.recording ? "\u{F04DB}" : "\u{F04C5}"
            title: StatusState.recording ? "Stop recording" : "Record screen"
            selected: StatusState.recording
            enabled: StatusState.recording || !!root.capture
            detail: StatusState.recording ? "Recording" : root.capture?.mic === "yes"
                ? (root.capture.audio === "yes" ? "Mic + system audio" : "Microphone")
                : (root.capture?.audio === "yes" ? "System audio" : "Silent")
            onClicked: {
                if (StatusState.recording) StatusState.stopRecording()
                else StatusState.captureAfterClose("video")
                PopupState.close()
            }
        }
    }
    UiButton {
        width: parent.width
        height: Shared.DesktopStyle.px(48)
        Accessible.name: "Notifications, " + DesktopData.unreadCount + " unread"
        onClicked: root.openPanel("notifications")
        RowLayout {
            anchors.fill: parent
            anchors.margins: Shared.DesktopStyle.space3
            UiLabel {
                Layout.fillWidth: true
                text: "Notifications"
                font.weight: Font.DemiBold
                font.pixelSize: Shared.DesktopStyle.textLabel
            }
            UiLabel {
                text: DesktopData.unreadCount ? DesktopData.unreadCount + " unread" : "All caught up"
                color: DesktopData.unreadCount ? Colors.accent : Colors.muted
                font.pixelSize: Shared.DesktopStyle.textCaption
            }
        }
    }
}
