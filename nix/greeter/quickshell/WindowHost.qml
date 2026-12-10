import QtQuick
import Quickshell

FloatingWindow {
    title: "OniNix login"
    color: Theme.background
    implicitWidth: 1280
    implicitHeight: 720

    GreeterView {
        anchors.fill: parent
        primary: true
    }
}
