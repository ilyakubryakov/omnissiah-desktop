pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: root
    property var entry: null
    property bool mipmap: true
    property size sourceSize

    Loader {
        id: symbol
        z: 1
        anchors.fill: parent
        active: root.entry !== null && IconTint.launchpad && IconTint.mode === "mono"
        sourceComponent: ApplicationIcon {
            appId: root.entry ? root.entry.id : ""
            automaticOnly: true
            glyph: ""
            glyphColor: IconTint.flat
            iconSize: Math.round(Math.min(root.width, root.height))
        }
    }

    TintedIcon {
        anchors.fill: parent
        visible: !symbol.item || !symbol.item.drawn
        source: root.entry ? AppIcons.icon(root.entry) : ""
        sourceSize: root.sourceSize
        mipmap: root.mipmap
        asynchronous: true
        tinted: IconTint.launchpad
    }
}
