import QtQuick

Item {
    id: root
    property string source: ""
    property bool tinted: false
    property size sourceSize
    property bool asynchronous: false
    property bool mipmap: true
    property color low: IconTint.low
    property color high: IconTint.high
    readonly property bool ready: image.status === Image.Ready
    readonly property bool tintable: tinted && GraphicsInfo.api !== GraphicsInfo.Software

    Image {
        id: image
        anchors.fill: parent
        visible: !effect.active
        source: root.source
        sourceSize: root.sourceSize
        fillMode: Image.PreserveAspectFit
        asynchronous: root.asynchronous
        smooth: true
        mipmap: root.mipmap
    }
    Loader {
        id: effect
        anchors.centerIn: parent
        active: root.tintable && image.status === Image.Ready
        sourceComponent: ShaderEffect {
            width: image.paintedWidth
            height: image.paintedHeight
            property var source: image
            property color low: root.low
            property color high: root.high
            supportsAtlasTextures: true
            fragmentShader: Qt.resolvedUrl("shaders/icon_tint.frag.qsb")
        }
    }
}
