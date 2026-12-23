pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../shared" as Shared
import "BeosLogic.js" as Beos

ColumnLayout {
    id: root
    property string tab: "deskbar"
    spacing: Shared.DesktopStyle.space6
    readonly property int sliderWidth: Shared.DesktopStyle.px(300)

    function toggleReplicant(id) {
        const cur = (ShellLayout.beosReplicants || []).slice()
        const idx = cur.indexOf(id)
        if (idx >= 0) cur.splice(idx, 1)
        else cur.push(id)
        ShellLayout.change(["beos-replicants", cur.join(",")])
    }

    SettingsGroup {
        visible: root.tab === "deskbar"
        title: "Deskbar"
        footer: "BeOS / Haiku Deskbar keeps the OniNix menu, sunken status well, live replicants, running applications tree and Shelf in one docked sidebar."

        SettingsRow {
            title: "Deskbar mode"
            Segmented {
                model: [{ id: "expanded", title: "Expanded" }, { id: "mini", title: "Mini" }]
                current: ShellLayout.beosMode
                onChosen: id => ShellLayout.change(["beos-mode", id])
            }
        }
        SettingsRow {
            title: "Screen edge"
            Segmented {
                model: [
                    { id: "right", title: "Right" },
                    { id: "left", title: "Left" },
                    { id: "top", title: "Top" },
                    { id: "bottom", title: "Bottom" }
                ]
                current: ShellLayout.beosEdge
                onChosen: id => ShellLayout.change(["beos-edge", id])
            }
        }
        SettingsRow {
            title: "Vertical height"
            subtitle: "Auto grows with replicants and running apps; Full fills the screen edge"
            enabled: ShellLayout.beosMode === "expanded" && (ShellLayout.beosEdge === "left" || ShellLayout.beosEdge === "right")
            Segmented {
                model: [{ id: "auto", title: "Auto-fit" }, { id: "full", title: "Full edge" }]
                current: ShellLayout.beosHeight
                onChosen: id => ShellLayout.change(["beos-height", id])
            }
        }
        SettingsRow {
            title: "Deskbar width"
            enabled: ShellLayout.beosMode === "expanded" && (ShellLayout.beosEdge === "left" || ShellLayout.beosEdge === "right")
            SettingSlider {
                Layout.preferredWidth: root.sliderWidth
                from: 168; to: 280; stepSize: 4
                value: ShellLayout.beosWidth
                format: v => Math.round(v) + " px"
                onCommitted: v => ShellLayout.change(["beos-width", String(Math.round(v))])
            }
        }
        SettingsRow {
            title: "Visibility"
            Segmented {
                model: [{ id: "always", title: "Always visible" }, { id: "autohide", title: "Auto-hide" }]
                current: ShellLayout.beosVisibility
                onChosen: id => ShellLayout.change(["beos-visibility", id])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "surface"
        title: "Deskbar appearance"
        SettingsRow {
            title: "Surface style"
            subtitle: "Flat Haiku R1 or classic BeOS 1px bevels (follows active palette)"
            Segmented {
                model: [{ id: "flat", title: "Flat Haiku" }, { id: "bevel", title: "Beveled BeOS" }]
                current: ShellLayout.beosSurface
                onChosen: id => ShellLayout.change(["beos-surface", id])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "deskbar"
        title: "Running applications & window tabs"
        footer: "Expando mode expands an application's windows inline in the Deskbar. Window tab actions apply when Haiku effects are active."

        SettingsRow {
            title: "Window list mode"
            Segmented {
                model: [{ id: "expando", title: "Expando tree" }, { id: "submenu", title: "Submenu" }]
                current: ShellLayout.beosWindowList
                onChosen: id => ShellLayout.change(["beos-window-list", id])
            }
        }
        SettingsRow {
            title: "Auto-expand multi-window apps"
            enabled: ShellLayout.beosWindowList === "expando"
            UiSwitch {
                name: "Auto-expand multi-window apps"
                checked: ShellLayout.beosExpandNew
                onToggled: on => ShellLayout.change(["beos-expand-new", on ? "on" : "off"])
            }
        }
        SettingsRow {
            title: "Sort running applications"
            Segmented {
                model: [{ id: "launch", title: "Launch order" }, { id: "alpha", title: "Alphabetical" }]
                current: ShellLayout.beosSort
                onChosen: id => ShellLayout.change(["beos-sort", id])
            }
        }
        SettingsRow {
            title: "Window tab double-click"
            Segmented {
                model: [{ id: "minimize", title: "Minimize" }, { id: "maximize", title: "Maximize / Zoom" }]
                current: ShellLayout.beosTabDoubleClick
                onChosen: id => ShellLayout.change(["beos-tab-double-click", id])
            }
        }
        SettingsRow {
            title: "Window tab middle-click"
            Segmented {
                model: [{ id: "lower", title: "Send to back" }, { id: "close", title: "Close" }, { id: "none", title: "Nothing" }]
                current: ShellLayout.beosTabMiddleClick
                onChosen: id => ShellLayout.change(["beos-tab-middle-click", id])
            }
        }
    }

    SettingsGroup {
        visible: root.tab === "replicants"
        title: "Deskbar replicants"
        footer: "Desktop tools embedded directly inside the Deskbar. Hidden replicants stay reachable through the OniNix menu."

        Repeater {
            model: Beos.REPLICANT_CATALOG
            SettingsRow {
                id: repRow
                required property var modelData
                readonly property bool enabledRep: Beos.hasReplicant(ShellLayout.beosReplicants, modelData.id)
                title: modelData.title
                subtitle: modelData.subtitle
                UiSwitch {
                    name: repRow.modelData.title
                    checked: repRow.enabledRep
                    onToggled: _on => root.toggleReplicant(repRow.modelData.id)
                }
            }
        }
    }
}
