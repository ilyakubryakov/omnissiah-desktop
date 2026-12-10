pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import QtQuick.Window
import Quickshell
import Quickshell.Services.Mpris
import "../shared" as Shared
import "MusicVizLogic.js" as Viz

Item {
    id: view
    property bool seen: false
    property bool card: false
    property bool actionsEnabled: true
    property bool fullscreen: false
    signal fullscreenRequested()
    signal closeRequested()
    signal pinRequested()
    signal unpinRequested()

    readonly property var player: PanelBriefing.player
    readonly property bool playing: !!player && player.playbackState === MprisPlaybackState.Playing
    readonly property real duration: player && player.lengthSupported ? player.length : 0
    readonly property real position: player && player.positionSupported ? player.position : -1
    readonly property string tier: Viz.tier(width, height, Shared.DesktopStyle.px(15))
    readonly property bool compact: tier === "compact"
    readonly property bool full: tier === "full"
    readonly property bool pointerActive: pointer.hovered && pointerIdle.running
    readonly property bool controlsShown: !card || (actionsEnabled && pointer.hovered)

    readonly property int edge: compact ? Shared.DesktopStyle.px(12) : Math.round(Viz.clamp(height * 0.06, Shared.DesktopStyle.px(18), Shared.DesktopStyle.px(56)))
    readonly property int titleSize: full ? Math.round(Viz.clamp(height * 0.055, Shared.DesktopStyle.px(24), Shared.DesktopStyle.px(48))) : Shared.DesktopStyle.px(20)
    readonly property int captionSize: full ? Math.round(Viz.clamp(height * 0.024, Shared.DesktopStyle.px(13), Shared.DesktopStyle.px(20))) : Shared.DesktopStyle.px(12)
    readonly property int playSize: compact ? Shared.DesktopStyle.px(34)
        : full ? Math.round(Viz.clamp(height * 0.1, Shared.DesktopStyle.px(56), Shared.DesktopStyle.px(88))) : Shared.DesktopStyle.px(48)
    readonly property int sideSize: Math.round(playSize * 0.66)

    readonly property var grid: Viz.layout(wave.width, wave.height, MusicViz.bars, Shared.DesktopStyle.px(6), Shared.DesktopStyle.px(22))
    readonly property var target: Viz.resample(MusicViz.levels, grid.columns)
    property var levels: []
    readonly property color restColor: Qt.rgba(Colors.foreground.r, Colors.foreground.g, Colors.foreground.b, 0.4)

    onSeenChanged: if (!seen) levels = []
    function wake() { pointerIdle.restart() }
    function togglePlaying() { if (player && player.canTogglePlaying) player.togglePlaying() }
    function seekBy(seconds) {
        if (!player || !player.canSeek || !player.positionSupported) return
        player.position = Viz.clamp(player.position + seconds, 0, duration > 0 ? duration : player.position + seconds)
    }

    Timer {
        interval: 500; repeat: true
        running: view.seen && view.playing && view.player.positionSupported
        onTriggered: view.player.positionChanged()
    }
    FrameAnimation {
        running: Viz.animating(view.seen, view.playing, view.levels, view.target)
        onTriggered: view.levels = Viz.smooth(view.levels, view.target, Math.min(frameTime, 0.1), Viz.attack, Viz.release)
    }

    component RoundButton: Rectangle {
        id: button
        property string glyph: ""
        property string name: ""
        property bool primary: false
        property bool checked: false
        property int size: view.sideSize
        readonly property int glyphSize: Math.round(size * (primary ? 0.5 : 0.52))
        readonly property color ink: checked ? Colors.accent : Colors.foreground
        signal clicked()
        implicitWidth: size; implicitHeight: size; radius: size / 2
        color: primary ? Colors.accent : Qt.rgba(ink.r, ink.g, ink.b, press.pressed ? 0.26 : press.containsMouse || checked ? 0.16 : 0.07)
        border.width: activeFocus || (primary && press.containsMouse) ? Shared.DesktopStyle.focusWidth : 0
        border.color: Colors.bright
        opacity: enabled ? 1 : Shared.DesktopStyle.disabledOpacity
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: name
        Accessible.onPressAction: clicked()
        Keys.onReturnPressed: clicked()
        Behavior on color { ColorAnimation { duration: 120 } }
        Text {
            anchors.centerIn: parent
            text: button.glyph
            color: button.primary ? Colors.background : button.ink
            font.family: Colors.iconFont; font.pixelSize: button.glyphSize
        }
        MouseArea { id: press; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: button.clicked() }
    }
    component TimeLabel: Text {
        color: Colors.muted
        font.family: Colors.textFont; font.pixelSize: view.captionSize
        font.features: ({"tnum": 1})
    }

    Rectangle {
        visible: view.card
        anchors.fill: parent
        radius: Shared.DesktopStyle.radiusCard
        color: Colors.background
        border.width: Shared.DesktopStyle.stroke
        border.color: Colors.selection
    }
    Loader {
        anchors.fill: parent
        active: !view.card
        sourceComponent: Item {
            id: backdrop
            clip: true
            readonly property real shrink: Math.max(1, width / Shared.DesktopStyle.px(320))
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    GradientStop { position: 0; color: Colors.lightBackground }
                    GradientStop { position: 1; color: Colors.darkBackground }
                }
            }
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Qt.rgba(Colors.accent.r, Colors.accent.g, Colors.accent.b, 0.16) }
                    GradientStop { position: 1; color: "transparent" }
                }
            }
            Image {
                id: art
                width: blurred.width; height: blurred.height
                source: view.player ? view.player.trackArtUrl : ""
                sourceSize: Qt.size(Shared.DesktopStyle.px(256), Shared.DesktopStyle.px(256))
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                visible: false
            }
            MultiEffect {
                id: blurred
                source: art
                width: Math.ceil(backdrop.width * 1.2 / backdrop.shrink); height: Math.ceil(backdrop.height * 1.2 / backdrop.shrink)
                x: -backdrop.width * 0.1; y: -backdrop.height * 0.1
                scale: backdrop.shrink; transformOrigin: Item.TopLeft
                blurEnabled: true; blur: 1; blurMax: Shared.DesktopStyle.px(48)
                saturation: 0.15
                opacity: art.status === Image.Ready ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 400 } }
            }
            Rectangle {
                anchors.fill: parent
                color: Qt.rgba(Colors.background.r, Colors.background.g, Colors.background.b, art.status === Image.Ready ? 0.66 : 0.35)
                Behavior on color { ColorAnimation { duration: 400 } }
            }
        }
    }

    HoverHandler {
        id: pointer
        cursorShape: view.fullscreen && !pointerIdle.running ? Qt.BlankCursor : Qt.ArrowCursor
        onPointChanged: pointerIdle.restart()
    }
    Timer { id: pointerIdle; interval: 2500 }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: view.edge
        spacing: view.compact ? Shared.DesktopStyle.px(8) : Math.round(view.edge * 0.6)

        ColumnLayout {
            visible: !view.compact
            Layout.fillWidth: true
            Layout.leftMargin: view.sideSize; Layout.rightMargin: view.sideSize
            spacing: Shared.DesktopStyle.px(6)
            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: view.player ? view.player.trackTitle || "Unknown track" : "Nothing is playing"
                textFormat: Text.PlainText
                elide: Text.ElideRight; wrapMode: Text.WordWrap; maximumLineCount: view.full ? 2 : 1
                color: Colors.bright
                font.family: Colors.textFont; font.pixelSize: view.titleSize; font.weight: Font.DemiBold
            }
            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: view.player ? Viz.subtitle(view.player.trackArtist, view.player.trackAlbum) : ""
                visible: text !== ""
                textFormat: Text.PlainText
                elide: Text.ElideRight; maximumLineCount: 1
                color: Colors.muted
                font.family: Colors.textFont; font.pixelSize: view.captionSize
            }
        }

        Item {
            id: wave
            Layout.fillWidth: true; Layout.fillHeight: true
            Accessible.role: Accessible.Graphic
            Accessible.name: "Spectrum"
            TapHandler { enabled: !view.card; onDoubleTapped: view.fullscreenRequested() }
            Item {
                id: matrix
                anchors.centerIn: parent
                width: view.grid.width; height: view.grid.height
                opacity: view.playing ? 1 : 0.6
                Behavior on opacity { NumberAnimation { duration: 300 } }
                ShaderEffect {
                    id: dots
                    readonly property int reach: Shared.DesktopStyle.px(24)
                    x: -reach; y: -reach
                    width: matrix.width + 2 * reach; height: matrix.height + 2 * reach
                    readonly property var lit: Viz.litPacked(view.levels, view.grid.columns, view.grid.rows, 96)
                    property string _litKey: ""
                    property matrix4x4 l0: Qt.matrix4x4()
                    property matrix4x4 l1: Qt.matrix4x4()
                    property matrix4x4 l2: Qt.matrix4x4()
                    property matrix4x4 l3: Qt.matrix4x4()
                    property matrix4x4 l4: Qt.matrix4x4()
                    property matrix4x4 l5: Qt.matrix4x4()
                    function syncLit() {
                        const key = lit.join(",")
                        if (key === _litKey) return
                        _litKey = key
                        l0 = Qt.matrix4x4(...lit.slice(0, 16))
                        l1 = Qt.matrix4x4(...lit.slice(16, 32))
                        l2 = Qt.matrix4x4(...lit.slice(32, 48))
                        l3 = Qt.matrix4x4(...lit.slice(48, 64))
                        l4 = Qt.matrix4x4(...lit.slice(64, 80))
                        l5 = Qt.matrix4x4(...lit.slice(80, 96))
                    }
                    onLitChanged: syncLit()
                    Component.onCompleted: syncLit()
                    property vector4d cell: Qt.vector4d(view.grid.columns, view.grid.rows, view.grid.pitch, view.grid.dot)
                    property vector4d area: Qt.vector4d(width, height, reach, Screen.devicePixelRatio)
                    property color playedColor: Colors.accent
                    property color restColor: view.restColor
                    property color glowColor: Colors.accent
                    property real played: Viz.playhead(view.position, view.duration, view.grid.columns)
                    property real glow: 0.6
                    fragmentShader: Qt.resolvedUrl("shaders/music_viz.frag.qsb")
                }
            }
        }

        TimeLabel {
            visible: !view.compact && view.position >= 0
            Layout.alignment: Qt.AlignHCenter
            text: Viz.formatTime(view.position) + (view.duration > 0 ? " / " + Viz.formatTime(view.duration) : "")
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            Layout.fillWidth: view.compact
            spacing: view.compact ? Shared.DesktopStyle.px(8) : Math.round(view.sideSize * 0.45)
            enabled: view.controlsShown
            opacity: view.controlsShown ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 160 } }
            TimeLabel { visible: view.compact && view.position >= 0; text: Viz.formatTime(view.position) }
            Item { visible: view.compact; Layout.fillWidth: true }
            RoundButton {
                visible: !view.compact && !view.card && !!view.player && view.player.shuffleSupported
                glyph: checked ? "\u{F049D}" : "\u{F049E}"; name: "Shuffle"
                checked: !!view.player && view.player.shuffleSupported && view.player.shuffle
                enabled: !!view.player && view.player.canControl
                onClicked: view.player.shuffle = !view.player.shuffle
            }
            RoundButton {
                glyph: "\u{F04AE}"; name: "Previous track"
                enabled: !!view.player && view.player.canGoPrevious
                onClicked: view.player.previous()
            }
            RoundButton {
                primary: true; size: view.playSize
                glyph: view.playing ? "\u{F03E4}" : "\u{F040A}"; name: view.playing ? "Pause" : "Play"
                enabled: !!view.player && view.player.canTogglePlaying
                onClicked: view.togglePlaying()
            }
            RoundButton {
                glyph: "\u{F04AD}"; name: "Next track"
                enabled: !!view.player && view.player.canGoNext
                onClicked: view.player.next()
            }
            RoundButton {
                visible: !view.compact && !view.card
                glyph: view.fullscreen ? "\u{F0294}" : "\u{F0293}"; name: view.fullscreen ? "Leave fullscreen" : "Fullscreen"
                checked: view.fullscreen
                onClicked: view.fullscreenRequested()
            }
            RoundButton {
                visible: view.card
                glyph: "\u{F0404}"; name: "Unpin from desktop"
                onClicked: view.unpinRequested()
            }
            Item { visible: view.compact; Layout.fillWidth: true }
            TimeLabel { visible: view.compact && view.duration > 0; text: Viz.formatTime(view.duration) }
        }
    }

    Row {
        visible: !view.card
        anchors { top: parent.top; right: parent.right; margins: Shared.DesktopStyle.px(10) }
        spacing: Shared.DesktopStyle.px(8)
        readonly property bool shown: pin.activeFocus || close.activeFocus || view.pointerActive
        enabled: shown
        opacity: shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 160 } }
        RoundButton {
            id: pin
            visible: !view.fullscreen
            size: Shared.DesktopStyle.px(28)
            glyph: "\u{F0403}"; name: "Pin to desktop"
            onClicked: view.pinRequested()
        }
        RoundButton {
            id: close
            size: Shared.DesktopStyle.px(28)
            glyph: "\u{F0156}"; name: "Close"
            onClicked: view.closeRequested()
        }
    }
}
