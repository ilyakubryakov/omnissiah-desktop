pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared

SettingsGroup {
    id: root
    title: "Island"
    footer: "Super+Ctrl+C opens the Island. Choose the controls to pin under Panel widgets."
    SettingsRow {
        title: "Clock and status"
        Segmented {
            model: [{id: "balanced", title: "Classic"}, {id: "music", title: "Music"}, {id: "day", title: "Today"}, {id: "quiet", title: "Quiet"}]
            current: ShellLayout.lagoon.face
            onChosen: id => ShellLayout.patchDesktop({face: id})
        }
    }
    SettingsRow {
        title: "Open to"
        Segmented {
            model: [{id: "controls", title: "Controls"}, {id: "overview", title: "Overview"}, {id: "widgets", title: "Widgets"}]
            current: ShellLayout.lagoon.start
            onChosen: id => ShellLayout.patchDesktop({start: id})
        }
    }
    SettingsRow {
        title: "Shape"
        Segmented {
            model: [{id: "notch", title: "Notch"}, {id: "pill", title: "Pill"}]
            current: ShellLayout.lagoon.island
            onChosen: id => ShellLayout.patchDesktop({island: id})
        }
    }
    SettingsRow {
        title: "Alignment"
        Segmented {
            model: [{id: "left", title: "Left"}, {id: "center", title: "Center"}, {id: "right", title: "Right"}]
            current: ShellLayout.lagoon.align
            onChosen: id => ShellLayout.patchDesktop({align: id})
        }
    }
    SettingsRow {
        title: "Island width"
        subtitle: "Pinned items can expand the Island"
        SettingSlider {
            Layout.preferredWidth: Shared.DesktopStyle.px(300)
            from: 220; to: 360; stepSize: 1
            value: ShellLayout.lagoon.width
            format: v => Math.round(v) + " px"
            onCommitted: v => ShellLayout.patchDesktop({width: Math.round(v)})
        }
    }
}
