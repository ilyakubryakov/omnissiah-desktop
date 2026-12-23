pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../shared" as Shared

RowLayout {
    id: root
    required property var barWindow
    readonly property bool vertical: !!(barWindow && barWindow.vertical)
    property real availableWidth: 1920
    property bool showAi: true
    property bool compact: false
    property bool detailed: false
    property bool quiet: false
    property bool expanded: true
    function activate() { aiLoader.item?.activate() }
    readonly property var pinnedProviders: selectedProviders(PanelBriefing.chipProviders, ShellPrefs.aiChip.pinned)
    function selectedProviders(providers, pins) { return providers.filter(p => pins.includes(p.id)) }
    implicitHeight: PanelStyle.barHeight
    spacing: Shared.DesktopStyle.gapHair
    Layout.fillHeight: !vertical

    function dotColor(level) { return level === 'ok' ? Colors.green : levelColor(level) }
    function levelColor(level) {
        return level === 'bad' ? Colors.red : level === 'warn' ? Colors.yellow : level === 'stale' ? Colors.muted : Colors.foreground
    }

    function quotaSample(data, window) {
        const limit = PanelBriefing.chipLimit(data, window)
        const stale = PanelBriefing.chipStale(data, limit)
        const used = !stale && limit ? limit.usedPercent : -1
        return { used: used, level: used < 0 ? 'stale' : used >= 95 ? 'bad' : used >= 80 ? 'warn' : 'ok' }
    }

    component Divider: Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Colors.selection }

    Loader {
        id: aiLoader
        active: root.showAi; visible: active
        Layout.fillHeight: !root.vertical
        sourceComponent: aiChip
    }
    Component {
        id: aiChip
    StatusChip {
        id: aiSeg
        onVisibleChanged: { PanelBriefing.watch("ai", aiSeg, visible); if (!visible) aiPopup.dismiss() }
        Component.onCompleted: PanelBriefing.watch("ai", aiSeg, visible)
        Component.onDestruction: PanelBriefing.watch("ai", aiSeg, false)
        glyph: meters.length ? "" : '\u{F06A9}'
        readonly property var readings: root.pinnedProviders.map(p => {
            const u = root.quotaSample(PanelBriefing.provider(p.id), ShellPrefs.aiChip.window)
            return { glyph: p.glyph, label: p.label, value: u.used >= 0 ? Math.round(u.used) + '%' : '--', fill: u.used / 100,
                color: u.level === 'ok' ? Colors.foreground : root.levelColor(u.level) }
        })
        meters: root.vertical || root.compact ? [] : readings
        badge: meters.length || !readings.length ? "transparent"
            : readings.some(m => m.fill >= 0.95) ? Colors.red
            : readings.some(m => m.fill >= 0.8) ? Colors.yellow : "transparent"
        Accessible.name: readings.length ? 'AI usage, ' + readings.map(m => m.label + ' ' + m.value).join(', ')
            : 'AI usage, no subscriptions pinned'
        onClicked: aiPopup.togglePinned()
        BarPopup {
            id: aiPopup
            anchorItem: aiSeg; barWindow: root.barWindow; above: root.barWindow.edge === "bottom"; cardWidth: Shared.DesktopStyle.cardDefault
            triggerHovered: root.visible && aiSeg.hovered
            CardHeader {
                glyph: '\u{F06A9}'; title: 'AI usage'
                note: root.pinnedProviders.length === 0 ? 'No subscriptions pinned'
                    : root.pinnedProviders.length + ' of ' + PanelBriefing.chipProviders.length + ' pinned'
            }
            RowLayout {
                Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                UiLabel { text: 'Panel quota window'; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(12); Layout.fillWidth: true }
                Segmented {
                    fill: false; size: "small"
                    model: [{ id: 'short', title: '5h' }, { id: 'long', title: '7d' }, { id: 'max', title: 'Fullest' }]
                    current: ShellPrefs.aiChip.window
                    onChosen: id => { if (id !== current) ShellPrefs.setAiChip({ window: id }) }
                }
            }
            Flickable {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(aiContents.implicitHeight, (root.barWindow.screen ? root.barWindow.screen.height : Shared.DesktopStyle.px(1080)) * 0.65)
                contentHeight: aiContents.implicitHeight; contentWidth: width
                clip: true; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { }
                ColumnLayout {
                    id: aiContents
                    width: parent.width; spacing: Shared.DesktopStyle.cardSpacing
            Repeater {
                model: PanelBriefing.providers
                ColumnLayout {
                    id: usageBlock
                    required property var modelData
                    required property int index
                    readonly property var usageData: PanelBriefing.provider(modelData.id)
                    readonly property var shownWindows: PanelBriefing.visibleWindows(usageData)
                    readonly property bool isSubscription: PanelBriefing.chipProviders.some(p => p.id === modelData.id)
                    readonly property bool hasTokens: !!(usageData.tokens && ((usageData.tokens.input || 0) + (usageData.tokens.output || 0) + (usageData.tokens.cacheRead || 0) > 0))
                    readonly property bool hasActivity: hasTokens || (usageData.messages || 0) > 0
                    readonly property bool shown: modelData.id !== 'opencode' || hasActivity || !!usageData.error
                    readonly property bool stale: PanelBriefing.usageStale(usageData)
                    readonly property bool pinned: ShellPrefs.aiChip.pinned.includes(modelData.id)
                    readonly property var panelWindow: pinned ? PanelBriefing.chipLimit(usageData, ShellPrefs.aiChip.window) : null
                    visible: shown
                    Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                    Divider { visible: usageBlock.index > 0 }
                    RowLayout {
                        Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                        UiIcon { text: usageBlock.modelData.glyph; size: Shared.DesktopStyle.iconSmall; color: Colors.foreground }
                        UiLabel { text: usageBlock.modelData.label; font.pixelSize: Shared.DesktopStyle.px(15); font.weight: Font.DemiBold; Layout.fillWidth: true }
                        UiButton {
                            size: "small"
                            text: "Open"
                            Accessible.name: "Open " + usageBlock.modelData.label
                            onClicked: DesktopData.act("agent-launch", [usageBlock.modelData.id])
                        }
                        UiButton {
                            visible: usageBlock.isSubscription
                            size: "small"
                            text: usageBlock.pinned ? 'Pinned' : 'Pin'
                            glyph: usageBlock.pinned ? '\u{F0403}' : '\u{F0931}'
                            selected: usageBlock.pinned
                            Accessible.role: Accessible.CheckBox
                            Accessible.checked: usageBlock.pinned
                            Accessible.name: 'Show ' + usageBlock.modelData.label + ' on the panel'
                            onClicked: ShellPrefs.setAiPin(usageBlock.modelData.id, !usageBlock.pinned)
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                        UiLabel {
                            Layout.fillWidth: true; wrapMode: Text.WordWrap
                            text: usageBlock.usageData.error || (usageBlock.stale ? 'Waiting for fresh limits' : 'Checked ' + PanelBriefing.stamp(usageBlock.usageData))
                            color: usageBlock.stale ? Colors.yellow : Colors.dim; font.pixelSize: Shared.DesktopStyle.px(11)
                        }
                        UiLabel {
                            visible: !!usageBlock.panelWindow
                            text: usageBlock.panelWindow ? 'Panel: ' + PanelBriefing.windowTitle(usageBlock.panelWindow) : ''
                            color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textSmall
                        }
                    }
                    UiLabel {
                        visible: !!usageBlock.usageData.note
                        text: usageBlock.usageData.note || ""
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(11)
                    }
                    UiLabel {
                        visible: usageBlock.hasTokens
                        text: {
                            const t = usageBlock.usageData.tokens || ({})
                            return "Tokens · input " + (t.input || 0).toLocaleString() + " · output " + (t.output || 0).toLocaleString() + " · cache " + (t.cacheRead || 0).toLocaleString()
                        }
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: Shared.DesktopStyle.px(11)
                    }
                    Repeater {
                        model: usageBlock.shownWindows.slice(0, 6)
                        ColumnLayout {
                            id: quotaRow
                            required property var modelData
                            Layout.fillWidth: true; spacing: Shared.DesktopStyle.space1
                            readonly property int usedRounded: Math.max(0, Math.min(100, Math.round(modelData.usedPercent)))
                            readonly property color meterColor: usageBlock.stale ? Colors.dim : modelData.usedPercent >= 95 ? Colors.red
                                : modelData.usedPercent >= 80 ? Colors.yellow : Colors.accent
                            RowLayout {
                                Layout.fillWidth: true
                                UiLabel {
                                    Layout.fillWidth: true; font.pixelSize: Shared.DesktopStyle.px(13)
                                    text: PanelBriefing.windowTitle(quotaRow.modelData)
                                }
                                UiLabel { text: quotaRow.usedRounded + '% used'; color: quotaRow.meterColor; font.pixelSize: Shared.DesktopStyle.px(13) }
                            }
                            Rectangle {
                                Layout.fillWidth: true; implicitHeight: Shared.DesktopStyle.px(5); radius: Shared.DesktopStyle.radiusBadge; color: Colors.selection
                                Rectangle {
                                    height: parent.height; radius: parent.radius
                                    width: parent.width * Math.max(0, Math.min(1, quotaRow.modelData.usedPercent / 100))
                                    color: quotaRow.meterColor
                                    Behavior on width { NumberAnimation { duration: Shared.DesktopStyle.normal } }
                                }
                            }
                            UiLabel {
                                Layout.fillWidth: true; font.pixelSize: Shared.DesktopStyle.px(11); color: Colors.muted
                                text: (100 - quotaRow.usedRounded) + '% remaining · '
                                    + PanelBriefing.resetText(quotaRow.modelData)
                            }
                        }
                    }
                    UiLabel {
                        visible: !usageBlock.shownWindows.length && !usageBlock.usageData.error && !usageBlock.usageData.note
                        text: 'No limits reported yet'; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.px(12)
                    }
                    UiLabel { visible: usageBlock.shownWindows.length > 6; text: 'Additional limits available in the client'; font.pixelSize: Shared.DesktopStyle.px(11); color: Colors.dim }
                }
            }
                }
            }
            UiLabel {
                Layout.fillWidth: true; font.pixelSize: Shared.DesktopStyle.px(10); color: Colors.dim
                text: 'Pin subscriptions to show their meters on the bar. Unused buckets stay hidden until used.'
                wrapMode: Text.Wrap
            }
        }
    }
    }
}
