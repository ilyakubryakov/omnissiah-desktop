pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

RowLayout {
    id: root
    required property var barWindow
    property bool quiet: false
    property bool expanded: true
    layoutDirection: quiet ? Qt.RightToLeft : Qt.LeftToRight
    implicitHeight: PanelStyle.barHeight
    spacing: Shared.DesktopStyle.gapHair
    Layout.fillHeight: true


    StatusChip {
        id: doctorSeg
        readonly property string level: DoctorData.level
        readonly property string doctorGlyph: ({ok: "\u{F1663}", warn: "\u{F04D9}", fail: "\u{F0BC6}"})[level] || "\u{F14C7}"
        readonly property color tone: level === 'fail' ? Colors.red : level === 'warn' ? Colors.yellow : level === 'ok' ? Colors.green : Colors.muted
        glyph: doctorGlyph
        value: level === 'stale' || level === 'unknown' ? '?' : DoctorData.issues.length > 0 ? String(DoctorData.issues.length) : ''
        valueColor: tone
        badge: level === 'fail' || level === 'warn' ? tone : 'transparent'
        Accessible.name: 'OniNix Doctor ' + (!DoctorData.known ? 'not checked yet' : DoctorData.issues.length ? DoctorData.issues.length + ' issues' : level)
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

    StatusChip {
        id: updatesSeg
        readonly property var updates: Shared.UpdatesData
        readonly property string level: updates.level
        readonly property bool attention: level === 'due' || level === 'unverified' || level === 'error' || (updates.unreachable || []).length > 0
        visible: !root.quiet || root.expanded || attention
        glyph: '\u{F06B0}'
        value: level === 'stale' || level === 'unverified' ? '?' : level === 'older' ? '\u2193' : level === 'uninspectable' ? '?' : level === 'checking' ? '…' : ''
        valueColor: Colors.muted
        tint: level === 'due' ? Colors.statusUrgent : 'transparent'
        badge: level === 'error' || level === 'unverified' || (updates.unreachable || []).length ? Colors.statusWarning : 'transparent'
        Accessible.name: 'System updates ' + updates.summary
        onClicked: updatesPopup.togglePinned()
        BarPopup {
            id: updatesPopup
            anchorItem: updatesSeg; barWindow: root.barWindow; above: root.barWindow.edge === "bottom"; cardWidth: Shared.DesktopStyle.cardWide
            triggerHovered: updatesSeg.hovered
            UpdatesCard { Layout.fillWidth: true; maxHeight: (root.barWindow.screen ? root.barWindow.screen.height : Shared.DesktopStyle.px(1080)) * 0.6 }
        }
    }
}
