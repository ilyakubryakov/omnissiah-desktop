import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland

Scope {
    id: host

    readonly property var layouts: (Quickshell.env("ONINIX_GREETER_LAYOUTS") ?? "").split(",").filter(code => code !== "")
    readonly property string hyprctl: Quickshell.env("ONINIX_GREETER_HYPRCTL") ?? "hyprctl"
    readonly property var primaryScreen: {
        let best = null
        for (const screen of Quickshell.screens)
            if (best === null || screen.width * screen.height > best.width * best.height) best = screen
        return best
    }

    Variants {
        model: Quickshell.screens

        PanelWindow {
            id: panel
            required property var modelData
            readonly property bool primary: modelData === host.primaryScreen
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.namespace: "oninix-greeter"
            WlrLayershell.keyboardFocus: primary ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
            color: Theme.background

            GreeterView {
                anchors.fill: parent
                primary: panel.primary
                layouts: host.layouts
            }
        }
    }

    Process {
        id: probe
        command: [host.hyprctl, "-j", "devices"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const keyboards = JSON.parse(text).keyboards ?? []
                    const board = keyboards.find(k => k.main) ?? keyboards[0]
                    Auth.layoutCode = host.layouts[board?.active_layout_index ?? 0] ?? ""
                } catch (e) {
                    Auth.layoutCode = ""
                }
            }
        }
    }

    Connections {
        target: Hyprland
        enabled: host.layouts.length > 1
        function onRawEvent(event) {
            if (event.name === "activelayout") probe.running = true
        }
    }

    Component.onCompleted: if (layouts.length > 1) probe.running = true
}
