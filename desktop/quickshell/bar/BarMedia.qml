import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Services.Mpris
import "../shared" as Shared
import "CalendarLogic.js" as Logic
import "MusicVizLogic.js" as Viz

RowLayout {
    id: bar
    implicitHeight: PanelStyle.barHeight
    Layout.fillHeight: true
    property real availableWidth: 1920
    property var cal: null
    required property var barWindow
    signal openCalendar()
    readonly property var player: PanelBriefing.player
    readonly property bool playing: Viz.trackChipShown(player !== null,
        player !== null && player.playbackState === MprisPlaybackState.Playing, playerPopup.opened)
    onPlayerChanged: if (!player) playerPopup.dismiss()

    property double now: Date.now()
    Timer {
        interval: 30000
        running: Shared.PowerState.screenOn
        repeat: true
        property bool wasRunning: false
        Component.onCompleted: wasRunning = running
        onRunningChanged: {
            if (running && !wasRunning) bar.now = Date.now()
            wasRunning = running
        }
        onTriggered: bar.now = Date.now()
    }

    readonly property var meeting: {
        if (!cal || !cal.ready || cal.stale) return null
        const today = Logic.onDay(cal.events, new Date(now)).filter(event => !event.a)
        return Logic.upcoming(today, now, 1)[0] || null
    }
    readonly property int meetingIn: meeting ? Math.ceil((Date.parse(meeting.s) - now) / 60000) : 0

    spacing: 0

    BarCluster {
        id: musicCluster
        Seg {
            id: track
            visible: bar.playing
            maximumLabelWidth: Math.max(Shared.DesktopStyle.px(100), bar.availableWidth * 0.2)
            readonly property bool paused: bar.player && bar.player.playbackState === MprisPlaybackState.Paused
            glyph: paused ? "\u{F03E4}" : "\u{F075A}"
            tint: paused ? Colors.muted : Colors.foreground
            label: bar.player ? [bar.player.trackArtist, bar.player.trackTitle].filter(s => s).join(" - ") : ""
            onClicked: playerPopup.togglePinned()
            onMiddleClicked: if (bar.player && bar.player.canTogglePlaying) bar.player.togglePlaying()
            BarPopup {
                id: playerPopup
                anchorItem: track
                barWindow: bar.barWindow
                triggerHovered: track.hovered
                above: bar.barWindow.edge === "bottom"
                tone: ShellLayout.toneColor(ShellLayout.toneName("media"))
                MediaCard { Layout.fillWidth: true; player: bar.player; active: playerPopup.opened }
            }
        }

        SpectrumBars {
            visible: bar.playing
            tone: ShellLayout.buttonColor("media")
            Layout.leftMargin: Shared.DesktopStyle.space1; Layout.rightMargin: Shared.DesktopStyle.space1
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: playerPopup.togglePinned() }
        }

        Seg { visible: bar.playing && MusicViz.available; glyph: "\u{F147D}"; toolTip: "Music visualizer"; onClicked: MusicViz.toggle() }

    }

    BarCluster {
        Seg {
            id: meetingSegment
            readonly property string when: bar.meetingIn <= 0 ? "Now"
                : bar.meetingIn <= 60 ? "in " + bar.meetingIn + " min"
                : bar.meeting ? Qt.formatTime(new Date(Date.parse(bar.meeting.s)), "HH:mm") : ""
            visible: bar.meeting !== null
            maximumLabelWidth: Math.max(Shared.DesktopStyle.px(120), bar.availableWidth * 0.16)
            glyph: "\u{F00F0}"
            label: !bar.meeting ? "" : bar.meeting.t ? when + " · " + bar.meeting.t.replace(/\s+/g, " ") : when
            tint: bar.meetingIn <= 0 && bar.meetingIn > -5 ? Colors.statusUrgent
                : bar.meetingIn > 0 && bar.meetingIn <= 10 ? Colors.accent
                : bar.meetingIn <= 0 ? Colors.dim : Colors.foreground
            onClicked: meetingPopup.togglePinned()
            BarPopup {
                id: meetingPopup
                anchorItem: meetingSegment
                barWindow: bar.barWindow
                triggerHovered: meetingSegment.hovered
                above: bar.barWindow.edge === "bottom"
                tone: Colors.cyan
                AgendaCard { Layout.fillWidth: true; cal: bar.cal; onCalendarRequested: { meetingPopup.dismiss(); bar.openCalendar() } }
            }
        }
    }

    BarCluster {
        WeatherChips { barWindow: bar.barWindow; roomy: !musicCluster.populated && bar.meeting === null }
    }
}
