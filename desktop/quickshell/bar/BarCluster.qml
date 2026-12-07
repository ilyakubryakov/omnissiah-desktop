import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

RowLayout {
    id: cluster
    default property alias chips: row.data
    readonly property bool populated: {
        for (let i = 0; i < row.children.length; i++)
            if (row.children[i].visible && row.children[i].implicitWidth > 0) return true
        return false
    }
    readonly property bool first: {
        const siblings = parent ? parent.children : []
        for (let i = 0; i < siblings.length; i++) {
            if (siblings[i] === cluster) return true
            if (siblings[i].populated === true) return false
        }
        return true
    }
    property bool quiet: false
    property bool open: false
    readonly property bool expanded: !quiet || open
    readonly property bool cardInside: {
        const card = PopupState.current
        if (!quiet || !card || !card.opened) return false
        for (let item = card.anchorItem; item; item = item.parent)
            if (item === cluster) return true
        return false
    }
    readonly property bool wanted: quiet && (groupHover.hovered || cardInside)
    onWantedChanged: {
        if (wanted) { fold.stop(); unfold.restart() }
        else { unfold.stop(); fold.restart() }
    }
    onQuietChanged: if (!quiet) open = false
    HoverHandler { id: groupHover; enabled: cluster.quiet; blocking: false }
    Timer { id: unfold; interval: 140; onTriggered: cluster.open = cluster.wanted }
    Timer { id: fold; interval: 600; onTriggered: cluster.open = cluster.wanted }
    Layout.preferredWidth: implicitWidth
    Layout.fillHeight: true
    spacing: 0
    Item {
        visible: cluster.populated && !cluster.first
        implicitWidth: 2 * Shared.DesktopStyle.space2 + Shared.DesktopStyle.stroke
        implicitHeight: Shared.DesktopStyle.px(12)
        Layout.alignment: Qt.AlignVCenter
        Rectangle { anchors.centerIn: parent; width: Shared.DesktopStyle.stroke; height: parent.height; color: Colors.dim }
    }
    RowLayout {
        id: row
        Layout.preferredWidth: implicitWidth
        Layout.fillHeight: true
        spacing: Shared.DesktopStyle.gapHair
        layoutDirection: cluster.quiet ? Qt.RightToLeft : Qt.LeftToRight
    }
}
