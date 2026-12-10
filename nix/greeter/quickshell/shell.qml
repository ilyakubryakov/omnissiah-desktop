import QtQuick
import Quickshell

ShellRoot {
    id: root

    readonly property bool layered: (Quickshell.env("ONINIX_GREETER_HOST") ?? "cage") === "hyprland"

    LazyLoader {
        active: true
        source: root.layered ? "LayerHost.qml" : "WindowHost.qml"
    }
}
