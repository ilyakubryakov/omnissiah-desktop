import QtQuick

UiButton {
    id: root
    glyph: SystemSounds.on ? "\u{F009A}" : "\u{F009B}"
    text: !SystemSounds.known ? "System sounds" : SystemSounds.on ? "System sounds on" : "System sounds off"
    selected: SystemSounds.known && SystemSounds.on
    enabled: SystemSounds.known && !SystemSounds.busy
    Accessible.description: SystemSounds.error || "Event and notification beeps only; music and apps keep playing"
    onClicked: SystemSounds.toggle()
    Timer { interval: 5000; repeat: true; running: root.visible; onTriggered: SystemSounds.refresh() }
    Component.onCompleted: if (visible) SystemSounds.refresh()
    onVisibleChanged: if (visible) SystemSounds.refresh()
}
