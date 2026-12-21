import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

ColumnLayout {
    id: root
    required property string title
    required property var node
    property bool microphone: false
    property bool showTitle: true
    readonly property var audio: node ? node.audio : null
    readonly property string device: node ? node.nickname || node.description || node.name : "No device connected"
    spacing: 0
    RowLayout {
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space2
        UiButton {
            subtle: true; size: "small"
            glyph: root.microphone ? (root.audio?.muted ? "\u{F036D}" : "\u{F036C}") : (root.audio?.muted ? "\u{F0581}" : "\u{F057E}")
            selected: !!root.audio?.muted
            enabled: !!root.audio
            Accessible.name: (root.audio?.muted ? "Unmute " : "Mute ") + root.title
            onClicked: root.audio.muted = !root.audio.muted
        }
        UiSlider {
            id: level
            objectName: root.microphone ? "microphoneLevel" : "outputLevel"
            Layout.fillWidth: true
            from: 0; to: 1; stepSize: 0.01
            wheelEnabled: false
            enabled: !!root.audio
            tint: root.audio?.muted ? Colors.muted : Colors.accent
            Accessible.name: root.title + " volume"
            onMoved: if (root.audio) root.audio.volume = value
            Binding {
                target: level; property: "value"
                value: root.audio ? root.audio.volume : 0
                when: !level.pressed
                restoreMode: Binding.RestoreNone
            }
        }
        UiLabel {
            Layout.preferredWidth: Shared.DesktopStyle.px(40)
            horizontalAlignment: Text.AlignRight
            text: !root.audio ? "--" : root.audio.muted ? "Off" : Math.round(root.audio.volume * 100) + "%"
            font.pixelSize: Shared.DesktopStyle.textSmall; font.features: { "tnum": 1 }
            color: root.audio?.muted ? Colors.muted : Colors.foreground
        }
    }
    UiLabel {
        Layout.fillWidth: true
        Layout.leftMargin: Shared.DesktopStyle.controlHeightSmall + Shared.DesktopStyle.space2
        text: root.showTitle ? root.title + " · " + root.device : root.device
        font.pixelSize: Shared.DesktopStyle.textCaption; color: Colors.muted
        elide: Text.ElideRight; maximumLineCount: 1; wrapMode: Text.NoWrap
    }
}
