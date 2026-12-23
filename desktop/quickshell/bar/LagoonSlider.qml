pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Templates as T
import "../shared" as Shared

// The round end of an audio track is a separate mute button. A drag on
// the track only changes gain, including while the microphone is muted.
Rectangle {
    id: root
    required property string channel
    property bool vertical: false
    property bool preview: false
    readonly property bool brightness: channel === "brightness"
    readonly property bool microphone: channel === "microphone"
    readonly property var audio: brightness ? null : microphone ? Shared.AudioState.input : Shared.AudioState.output
    readonly property string title: brightness ? "Brightness" : microphone ? "Microphone" : "Volume"
    readonly property real thickness: vertical ? width : height
    readonly property real extent: vertical ? height : width
    readonly property real fill: thickness + (extent - thickness) * level.position
    readonly property color pigment: audio?.muted ? Colors.muted : Colors.accent
    readonly property color highlight: Colors.mix(pigment, Colors.foreground, 0.32)
    readonly property color ink: Colors.best([Colors.background, Colors.foreground], pigment)
    implicitWidth: Shared.DesktopStyle.px(vertical ? 46 : 216)
    implicitHeight: Shared.DesktopStyle.px(vertical ? 148 : 34)
    radius: thickness / 2
    antialiasing: true
    gradient: Gradient {
        orientation: root.vertical ? Gradient.Vertical : Gradient.Horizontal
        GradientStop { position: 0; color: Qt.alpha(Colors.foreground, 0.15) }
        GradientStop { position: 1; color: Qt.alpha(Colors.foreground, 0.08) }
    }
    border.width: Shared.DesktopStyle.stroke
    border.color: Qt.alpha(Colors.foreground, 0.09)
    enabled: brightness ? DesktopData.controls.laptop?.brightness != null : !!audio
    opacity: enabled || preview ? 1 : Shared.DesktopStyle.disabledOpacity
    Rectangle {
        objectName: "levelFill"
        width: root.vertical ? parent.width : root.fill
        height: root.vertical ? root.fill : parent.height
        anchors.bottom: parent.bottom
        radius: root.radius
        antialiasing: true
        gradient: Gradient {
            orientation: root.vertical ? Gradient.Vertical : Gradient.Horizontal
            GradientStop { position: 0; color: root.vertical ? root.highlight : root.pigment }
            GradientStop { position: 1; color: root.vertical ? root.pigment : root.highlight }
        }
    }
    T.Slider {
        id: level
        anchors.fill: parent
        anchors.leftMargin: !root.vertical && !root.brightness ? root.thickness : 0
        anchors.bottomMargin: root.vertical && !root.brightness ? root.thickness : 0
        leftPadding: !root.vertical && root.brightness ? root.thickness : 0
        bottomPadding: root.vertical && root.brightness ? root.thickness : 0
        orientation: root.vertical ? Qt.Vertical : Qt.Horizontal
        from: root.brightness ? 5 : 0
        to: 100
        stepSize: 1
        snapMode: T.Slider.SnapAlways
        focusPolicy: Qt.StrongFocus
        wheelEnabled: false
        Accessible.name: root.title
        onMoved: {
            if (root.brightness) DesktopData.setBrightness(Math.round(value))
            else if (root.audio) root.audio.volume = value / 100
        }
        Binding {
            target: level
            property: "value"
            when: !level.pressed
            value: root.brightness ? (DesktopData.brightnessTarget >= 0
                ? DesktopData.brightnessTarget : DesktopData.controls.laptop?.brightness ?? 50)
                : (root.audio?.volume ?? 0) * 100
            restoreMode: Binding.RestoreNone
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }
    UiButton {
        id: mute
        width: root.thickness
        height: width
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        radius: width / 2
        visible: !root.brightness
        subtle: true
        color: "transparent"
        Accessible.name: (root.audio?.muted ? "Unmute " : "Mute ") + root.title
        onClicked: if (root.audio) root.audio.muted = !root.audio.muted
    }
    UiIcon {
        anchors.centerIn: mute
        text: root.brightness ? "\u{F00DE}" : root.microphone
            ? root.audio?.muted ? "\u{F036D}" : "\u{F036C}"
            : root.audio?.muted ? "\u{F0581}" : "\u{F057E}"
        visible: !level.pressed
        color: root.ink
    }
    UiLabel {
        anchors.centerIn: mute
        visible: level.pressed
        text: Math.round(level.value) + "%"
        font.pixelSize: Shared.DesktopStyle.textMicro
        color: root.ink
    }
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: "transparent"
        border.width: Shared.DesktopStyle.focusWidth
        border.color: Colors.foreground
        visible: level.visualFocus
    }
}
