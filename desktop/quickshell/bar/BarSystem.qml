pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

// Machine Spirit owns the OniNix Doctor card.
GridLayout {
    id: root
    required property var barWindow
    readonly property bool vertical: !!(barWindow && barWindow.vertical)
    property bool compact: false
    property bool detailed: false
    function activate() { doctorSeg.activate() }
    flow: vertical ? GridLayout.TopToBottom : GridLayout.LeftToRight
    columns: vertical ? 1 : -1
    rows: vertical ? -1 : 1
    Layout.preferredHeight: vertical ? -1 : PanelStyle.barHeight
    columnSpacing: Shared.DesktopStyle.gapHair
    rowSpacing: Shared.DesktopStyle.gapHair
    Layout.fillHeight: !vertical
    Layout.fillWidth: vertical

    StatusChip {
        id: doctorSeg
        readonly property string level: DoctorData.level
        readonly property string doctorGlyph: ({ok: "\u{F1663}", warn: "\u{F04D9}", fail: "\u{F0BC6}"})[level] || "\u{F14C7}"
        readonly property color tone: level === "fail" ? Colors.red : level === "warn" ? Colors.yellow : level === "ok" ? Colors.green : Colors.muted
        glyph: doctorGlyph
        value: root.compact || root.vertical ? "" : level === "stale" || level === "unknown" ? "?"
            : DoctorData.issues.length > 0 ? String(DoctorData.issues.length)
            : root.detailed ? (widget?.definition?.name || "Machine Spirit") : ""
        maximumLabelWidth: Shared.DesktopStyle.px(160)
        valueColor: tone
        badge: level === "fail" || level === "warn" ? tone : "transparent"
        Accessible.name: "OniNix Doctor " + (!DoctorData.known ? "not checked yet" : DoctorData.issues.length ? DoctorData.issues.length + " issues" : level)
        onClicked: doctorPopup.togglePinned()
        BarPopup {
            id: doctorPopup
            anchorItem: doctorSeg; barWindow: root.barWindow; above: root.barWindow.edge === "bottom"; cardWidth: Shared.DesktopStyle.cardDefault
            triggerHovered: doctorSeg.hovered
            DoctorCard {
                Layout.fillWidth: true
                maxHeight: (root.barWindow.screen ? root.barWindow.screen.height : Shared.DesktopStyle.px(720)) * 0.48
                onRepairRequested: doctorPopup.dismiss()
            }
        }
    }
}
