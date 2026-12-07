import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell.Widgets
import Quickshell.Services.Mpris
import "../shared" as Shared

ColumnLayout {
    id: root
    required property var player
    property bool active: false
    readonly property bool playing: player && player.playbackState === MprisPlaybackState.Playing
    readonly property real duration: player && player.lengthSupported ? player.length : 0
    spacing: Shared.DesktopStyle.space4
    function time(seconds) {
        const s = Math.max(0, Math.floor(seconds || 0))
        return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0")
    }
    Timer {
        interval: 1000; running: root.active && root.playing && root.player.positionSupported; repeat: true
        onTriggered: root.player.positionChanged()
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space4
        ClippingRectangle {
            Layout.preferredWidth: Shared.DesktopStyle.px(116); Layout.preferredHeight: Shared.DesktopStyle.px(116)
            radius: Shared.DesktopStyle.radiusCard
            color: Colors.lightBackground
            Image {
                id: art
                anchors.fill: parent
                source: root.player ? root.player.trackArtUrl : ""
                sourceSize: Qt.size(Shared.DesktopStyle.px(256), Shared.DesktopStyle.px(256))
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                opacity: status === Image.Ready ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: Shared.DesktopStyle.slow } }
            }
            Text {
                anchors.centerIn: parent
                visible: art.status !== Image.Ready
                text: "\u{F075A}"; font.family: Colors.iconFont; font.pixelSize: Shared.DesktopStyle.px(42); color: Colors.accent
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2
            UiLabel { text: root.playing ? "Now playing" : "Paused"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall; font.weight: Font.DemiBold }
            UiLabel {
                Layout.fillWidth: true
                text: root.player ? root.player.trackTitle || "Unknown track" : "No player"
                font.pixelSize: Shared.DesktopStyle.textTitle; font.weight: Font.DemiBold
                wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; textFormat: Text.PlainText
            }
            UiLabel { Layout.fillWidth: true; text: root.player ? root.player.trackArtist : ""; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(13); elide: Text.ElideRight; textFormat: Text.PlainText }
            UiLabel { Layout.fillWidth: true; text: root.player ? root.player.trackAlbum : ""; visible: text !== ""; color: Colors.dim; font.pixelSize: Shared.DesktopStyle.px(11); elide: Text.ElideRight; textFormat: Text.PlainText }
        }
    }
    ColumnLayout {
        Layout.fillWidth: true; spacing: 0
        visible: root.duration > 0
        UiSlider {
            id: seek
            Layout.fillWidth: true
            from: 0; to: Math.max(1, root.duration)
            property var dragPlayer: null
            property real dragPosition: -1
            property string dragTrack: ""
            readonly property bool following: !pressed && dragPlayer === null
            Binding {
                target: seek; property: "value"; when: seek.following
                value: root.player?.position ?? 0
                restoreMode: Binding.RestoreNone
            }
            enabled: !!root.player && root.player.canSeek && root.player.positionSupported
            Accessible.name: "Playback position"
            onMoved: {
                if (pressed) dragPosition = value
                else if (following && enabled) root.player.position = value
            }
            onPressedChanged: {
                if (pressed) {
                    dragPlayer = root.player
                    dragTrack = root.player?.metadata?.["mpris:trackid"]?.toString() || ""
                    dragPosition = -1
                    return
                }
                const track = root.player?.metadata?.["mpris:trackid"]?.toString() || ""
                if (dragPlayer && dragPlayer === root.player && dragTrack === track && enabled && dragPosition >= 0)
                    dragPlayer.position = dragPosition
                dragPlayer = null
            }
        }
        RowLayout {
            Layout.fillWidth: true
            UiLabel { text: root.time(seek.value); color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(11) }
            Item { Layout.fillWidth: true }
            UiLabel { text: root.time(root.duration); color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(11) }
        }
    }
    RowLayout {
        Layout.alignment: Qt.AlignHCenter
        spacing: Shared.DesktopStyle.cardSpacing
        UiButton { glyph: "\u{F04AE}"; Accessible.name: "Previous track"; enabled: root.player && root.player.canGoPrevious; onClicked: root.player.previous() }
        UiButton { glyph: root.playing ? "\u{F03E4}" : "\u{F040A}"; text: root.playing ? "Pause" : "Play"; selected: true; enabled: root.player && root.player.canTogglePlaying; onClicked: root.player.togglePlaying() }
        UiButton { glyph: "\u{F04AD}"; Accessible.name: "Next track"; enabled: root.player && root.player.canGoNext; onClicked: root.player.next() }
        UiButton { glyph: "\u{F147D}"; Accessible.name: "Music visualizer"; selected: MusicViz.open; onClicked: MusicViz.toggle() }
    }
    Keys.onSpacePressed: if (player && player.canTogglePlaying) player.togglePlaying()
}
