pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes
import "../shared" as Shared

Item {
    id: root
    property string appClass: ""
    property string appId: ""
    property bool automaticOnly: false
    property int iconSize: Shared.DesktopStyle.px(17)
    property color glyphColor: Colors.foreground
    property string glyph: appClass ? Hypr.icon(appClass) : "\u{F0130}"
    readonly property string pickedPath: automaticOnly ? "" : Hypr.iconVector(appClass)
    readonly property bool unpicked: automaticOnly ? appId !== "" : appClass !== "" && pickedPath === ""
        && (glyph === Hypr.genericGlyph || glyph === Hypr.webGlyph)
    readonly property var found: unpicked ? AppIcons.symbol(appClass, appId) : null
    readonly property string vectorPath: pickedPath || (found && found.path) || ""
    readonly property string maskSource: vectorPath === "" && found && found.mask ? found.mask : ""
    readonly property bool maskDrawn: maskLoader.item !== null && maskLoader.item.ready && maskLoader.item.tintable
    readonly property bool drawn: vectorPath !== "" || maskDrawn
    readonly property real foundScale: 0.88
    readonly property bool hasSymbol: drawn || glyph !== ""

    implicitWidth: drawn ? iconSize : glyphText.implicitWidth
    implicitHeight: drawn ? iconSize : glyphText.implicitHeight

    function ask() { if (unpicked) AppIcons.want(appClass, appId) }
    onAppIdChanged: ask()
    onUnpickedChanged: ask()
    onAppClassChanged: ask()
    Component.onCompleted: ask()

    TextMetrics { id: ink; font: glyphText.font; text: glyphText.text }
    Text {
        id: glyphText
        x: Math.round((root.width - ink.tightBoundingRect.width) / 2 - ink.tightBoundingRect.x)
        anchors.verticalCenter: parent.verticalCenter
        text: root.drawn ? "" : root.glyph
        font.family: Colors.iconFont
        font.pixelSize: root.iconSize
        color: root.glyphColor
    }

    Loader {
        anchors.centerIn: parent
        active: root.vectorPath !== ""
        sourceComponent: Shape {
            width: 24
            height: 24
            scale: root.iconSize / width * (root.pickedPath === "" ? root.foundScale : 1)
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeWidth: -1
                fillColor: root.glyphColor
                fillRule: ShapePath.WindingFill
                PathSvg { path: root.vectorPath }
            }
        }
    }

    Loader {
        id: maskLoader
        anchors.centerIn: parent
        active: root.maskSource !== ""
        sourceComponent: TintedIcon {
            opacity: root.maskDrawn ? 1 : 0
            width: Math.round(root.iconSize * root.foundScale)
            height: width
            source: root.maskSource
            tinted: true
            mipmap: false
            sourceSize: Qt.size(width * 2, height * 2)
            low: root.glyphColor
            high: root.glyphColor
        }
    }
}
