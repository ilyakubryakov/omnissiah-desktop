pragma ComponentBehavior: Bound
import QtQuick
import "../shared" as Shared

// OniNix Relay emblem: monochrome tintable mark for panel launchers, or the
// two-tone Relay mark / icon badge for Control Station and PowerMenu.
Item {
    id: root
    property real size: Shared.DesktopStyle.iconSmall
    property color color: Colors.accent
    property bool monochrome: true
    property bool badge: false
    readonly property bool lightSurface: Colors.luminance(Colors.surface) > 0.35
    readonly property int rasterSize: Math.max(Shared.DesktopStyle.iconSmall, Math.ceil(size * Math.max(1, Screen.devicePixelRatio)))

    implicitWidth: size
    implicitHeight: size

    Loader {
        anchors.fill: parent
        sourceComponent: root.monochrome ? symbolicMark : colorMark
    }

    Component {
        id: symbolicMark
        TintedIcon {
            source: Qt.resolvedUrl(root.lightSurface ? "../assets/oninix-symbolic.svg" : "../assets/oninix-white.svg")
            sourceSize: Qt.size(root.rasterSize, root.rasterSize)
            tinted: true
            low: root.color
            high: root.color
            Accessible.ignored: true
        }
    }

    Component {
        id: colorMark
        Image {
            source: Qt.resolvedUrl(root.badge
                ? "../assets/oninix-icon.svg"
                : (root.lightSurface ? "../assets/oninix-on-light.svg" : "../assets/oninix-on-dark.svg"))
            sourceSize: Qt.size(root.rasterSize, root.rasterSize)
            fillMode: Image.PreserveAspectFit
            smooth: true
            mipmap: true
            Accessible.ignored: true
        }
    }
}
