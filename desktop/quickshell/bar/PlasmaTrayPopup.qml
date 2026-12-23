pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.SystemTray
import Quickshell.Services.Mpris
import "../shared" as Shared

BarPopup {
    id: root
    property var cal: null
    signal openPanel(string page)
    signal openTool(string tool)

    property string detailId: ""
    property string detailTitle: ""
    cardWidth: detailId === "weather" || detailId === "tools" ? Shared.DesktopStyle.cardWide : Shared.DesktopStyle.px(420)

    onVisibleChanged: {
        if (!visible) {
            detailId = ""
            detailTitle = ""
        }
    }
    onOpenedChanged: {
        PanelBriefing.watch("ai", root, opened)
        if (opened) {
            detailId = ""
            detailTitle = ""
            DesktopData.readSettings()
            if (Weather.stale || Weather.checkedAt === 0 || Weather.error !== "") Weather.refresh()
        }
    }

    Component.onDestruction: {
        PanelBriefing.watch("ai", root, false)
    }

    function openDetail(id, title) {
        detailId = id
        detailTitle = title
        if (id === "weather" && (Weather.stale || Weather.checkedAt === 0)) {
            Weather.refresh()
        }
    }

    readonly property var player: PanelBriefing.player
    readonly property string doctorLevel: DoctorData.level
    readonly property string doctorGlyph: ({
        ok: "\u{F1663}",
        warn: "\u{F04D9}",
        fail: "\u{F0BC6}",
        stale: "\u{F14C7}"
    })[doctorLevel] || "\u{F14C7}"
    readonly property string updatesLevel: Shared.UpdatesData.effectiveLevel
    readonly property bool hasUpdates: updatesLevel === "due" || updatesLevel === "available"

    function titleCase(s) {
        const str = String(s || "")
        return str ? str.charAt(0).toUpperCase() + str.slice(1) : ""
    }
    function iconTone(c) {
        if (Colors.contrast(c, Colors.surfaceRaised) >= 3.0) return c
        const steps = [Colors.mix(c, Colors.foreground, 0.45), Colors.mix(c, Colors.foreground, 0.75), Colors.foreground]
        for (let i = 0; i < steps.length; i++) if (Colors.contrast(steps[i], Colors.surfaceRaised) >= 3.0) return steps[i]
        return Colors.foreground
    }

    readonly property var tiles: [
        { id: "controls", title: "Controls", glyph: "\u{F062E}", note: titleCase(DesktopData.controls.mode || "normal"), tone: Colors.accent, kind: "detail" },
        { id: "network", title: "Network", glyph: "\u{F05A9}", note: DesktopData.network.connectivity === "full" ? "Connected" : "Network", tone: DesktopData.network.connectivity === "full" ? Colors.green : Colors.foreground, kind: "detail" },
        { id: "volume", title: "Audio", glyph: Shared.AudioState.output && !Shared.AudioState.output.muted ? "\u{F057E}" : "\u{F0581}", note: Shared.AudioState.output ? (Shared.AudioState.output.muted ? "Muted" : Math.round(Shared.AudioState.output.volume * 100) + "%") : "No output", tone: Shared.AudioState.output && !Shared.AudioState.output.muted ? Colors.accent : Colors.muted, kind: "detail" },
        { id: "microphone", title: "Microphone", glyph: Shared.AudioState.input && !Shared.AudioState.input.muted ? "\u{F036E}" : "\u{F036D}", note: Shared.AudioState.input ? (Shared.AudioState.input.muted ? "Muted" : Math.round(Shared.AudioState.input.volume * 100) + "%") : "No input", tone: Shared.AudioState.input && !Shared.AudioState.input.muted ? Colors.accent : Colors.muted, kind: "detail" },
        { id: "doctor", title: "Doctor", glyph: root.doctorGlyph, note: DoctorData.issues.length > 0 ? (DoctorData.issues.length + (DoctorData.issues.length === 1 ? " issue" : " issues")) : (doctorLevel === "ok" ? "Appeased" : titleCase(doctorLevel)), tone: doctorLevel === "fail" ? Colors.red : doctorLevel === "warn" ? Colors.yellow : doctorLevel === "ok" ? Colors.green : Colors.muted, kind: "detail" },
        { id: "updates", title: "Updates", glyph: "\u{F06B0}", note: Shared.UpdatesData.count > 0 ? Shared.UpdatesData.count + " waiting" : "Current", tone: updatesLevel === "due" ? Colors.statusAvailable : Colors.foreground, kind: "detail" },
        { id: "resources", title: "Resources", glyph: "\u{F0EE0}", note: (Sys.cpu >= 0 ? Sys.cpu + "%" : "--") + " · " + (Sys.mem >= 0 ? Sys.mem + "%" : "--"), tone: Sys.temp >= 85 ? Colors.statusUrgent : Colors.accent, kind: "detail" },
        { id: "ai", title: "AI Quotas", glyph: "\u{F0674}", note: "Subscriptions", tone: Colors.accent, kind: "detail" },
        { id: "media", title: "Media", glyph: "\u{F0387}", note: player ? (player.playbackState === MprisPlaybackState.Playing ? "Playing" : "Paused") : "Idle", tone: player ? Colors.accent : Colors.muted, kind: "detail" },
        { id: "weather", title: "Weather", glyph: Weather.glyph(Weather.code, Weather.isDay), note: Weather.now || "--", tone: Colors.accent, kind: "detail" },
        { id: "tools", title: "Tools", glyph: "\u{F1064}", note: "Actions", tone: Colors.foreground, kind: "detail" },
        { id: "shelf", title: "Shelf", glyph: "\u{F0C3F}", note: "Drop zone", tone: Colors.accent, kind: "action" },
        { id: "notebook", title: "Notebook", glyph: "\u{F03EB}", note: MeetingsData.active ? "Recording" : "Notes", tone: MeetingsData.active ? Colors.red : Colors.accent, kind: "action" },
        { id: "capture", title: StatusState.recording ? "Stop" : "Capture",
          glyph: StatusState.recording ? "\u{F0667}" : "\u{F0100}", note: StatusState.recording ? "Recording" : "Screen",
          tone: StatusState.recording ? Colors.red : Colors.foreground, kind: "action", token: StatusState.recordingToken },
        { id: "notifications", title: "Inbox", glyph: "\u{F009A}", note: DesktopData.unreadCount > 0 ? DesktopData.unreadCount + " unread" : "Clear", tone: DesktopData.unreadCount > 0 ? Colors.accent : Colors.muted, kind: "action" },
        { id: "power", title: "Session", glyph: "\u{F0425}", note: "Power", tone: Colors.yellow, kind: "detail" }
    ]

    function canPin(id) {
        return !["microphone", "controls"].includes(id)
            && (ShellLayout.plasmaAllTrayItems || []).indexOf(id) !== -1
    }
    function isPinnedInline(id) {
        return ShellLayout.plasmaWidgetVisible(id)
    }
    function togglePinInline(id) {
        ShellLayout.togglePlasmaTrayInline(id)
    }

    function triggerTile(tile) {
        if (tile.kind === "detail") {
            openDetail(tile.id, tile.title)
            return
        }
        root.dismiss()
        if (tile.id === "shelf") DesktopData.shelfToggleRequested()
        else if (tile.id === "notebook") root.openPanel("notebook")
        else if (tile.id === "capture") {
            if (tile.token) StatusState.stopRecording(tile.token)
            else StatusState.captureAfterClose("region")
        }
        else if (tile.id === "notifications") DesktopData.notificationsToggleRequested()
    }

    TrayMenu {
        id: sniMenu
        barWindow: root.barWindow
        anchorItem: root.barWindow && root.barWindow.contentItem ? root.barWindow.contentItem : root.contentItem
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space2

        UiButton {
            visible: root.detailId !== ""
            subtle: true; size: "small"; glyph: "\u{F0141}"; text: "Back"
            onClicked: { root.detailId = ""; root.detailTitle = "" }
        }
        UiLabel {
            Layout.fillWidth: true
            text: root.detailId !== "" ? root.detailTitle : "Status & Notifications"
            font.pixelSize: Shared.DesktopStyle.px(15)
            font.weight: Font.DemiBold
            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
        }
        UiButton {
            subtle: true; size: "small"; glyph: "\u{F0493}"
            Accessible.name: "Configure System Tray"
            onClicked: { root.dismiss(); root.openPanel("panels") }
        }
    }

    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Colors.outline }

    ColumnLayout {
        visible: root.detailId === ""
        Layout.fillWidth: true
        spacing: Shared.DesktopStyle.space3

        GridLayout {
            Layout.fillWidth: true
            columns: 4
            columnSpacing: Shared.DesktopStyle.space2
            rowSpacing: Shared.DesktopStyle.space2

            Repeater {
                model: root.tiles
                Rectangle {
                    id: tileCard
                    required property var modelData
                    readonly property bool pinnable: root.canPin(modelData.id)
                    readonly property bool pinnedInline: pinnable && root.isPinnedInline(modelData.id)
                    Layout.fillWidth: true
                    implicitHeight: Shared.DesktopStyle.px(74)
                    radius: Shared.DesktopStyle.radiusControl
                    color: tileHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                    border.width: 1
                    border.color: tileHit.containsMouse ? Colors.accent : Colors.outline
                    clip: true

                    ColumnLayout {
                        anchors { fill: parent; margins: Shared.DesktopStyle.space1 }
                        spacing: Shared.DesktopStyle.gapHair
                        UiIcon {
                            Layout.alignment: Qt.AlignHCenter
                            text: tileCard.modelData.glyph
                            size: Shared.DesktopStyle.px(20)
                            color: root.iconTone(tileCard.modelData.tone)
                        }
                        UiLabel {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: tileCard.modelData.title
                            font.pixelSize: Shared.DesktopStyle.px(11)
                            font.weight: Font.DemiBold
                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                        }
                        UiLabel {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: tileCard.modelData.note
                            font.pixelSize: Shared.DesktopStyle.px(10)
                            color: Colors.muted
                            wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight
                        }
                    }
                    MouseArea {
                        id: tileHit
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        cursorShape: Qt.PointingHandCursor
                        onClicked: mouse => {
                            if (mouse.button === Qt.RightButton) {
                                if (tileCard.pinnable) root.togglePinInline(tileCard.modelData.id)
                                return
                            }
                            root.triggerTile(tileCard.modelData)
                        }
                    }

                    Rectangle {
                        id: pinCorner
                        visible: tileCard.pinnable && tileCard.width >= Shared.DesktopStyle.px(64) && (tileCard.pinnedInline || tileHit.containsMouse || pinCornerHit.containsMouse)
                        z: 2
                        anchors { top: parent.top; right: parent.right; margins: Shared.DesktopStyle.px(3) }
                        width: Shared.DesktopStyle.px(18)
                        height: Shared.DesktopStyle.px(18)
                        radius: Shared.DesktopStyle.radiusSmall
                        color: pinCornerHit.containsMouse
                            ? Qt.alpha(Colors.accent, 0.24)
                            : (tileCard.pinnedInline ? Qt.alpha(Colors.accent, 0.14) : Colors.surface)
                        border.width: 1
                        border.color: tileCard.pinnedInline || pinCornerHit.containsMouse ? Colors.accent : Colors.outline

                        UiIcon {
                            anchors.centerIn: parent
                            text: tileCard.pinnedInline ? "\u{F0403}" : "\u{F0404}"
                            size: Shared.DesktopStyle.px(11)
                            color: tileCard.pinnedInline || pinCornerHit.containsMouse ? Colors.accent : Colors.muted
                        }
                        BarToolTip {
                            target: pinCorner
                            shown: pinCornerHit.containsMouse
                            text: tileCard.pinnedInline ? "Unpin from panel" : "Pin to panel"
                        }
                        MouseArea {
                            id: pinCornerHit
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.togglePinInline(tileCard.modelData.id)
                        }
                    }
                }
            }
        }

        ColumnLayout {
            visible: SystemTray.items.values.length > 0
            Layout.fillWidth: true
            spacing: Shared.DesktopStyle.space2

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Colors.outline }
            SectionLabel { text: "Background apps" }

            Flow {
                Layout.fillWidth: true
                spacing: Shared.DesktopStyle.space2
                Repeater {
                    model: SystemTray.items.values
                    Rectangle {
                        id: sniBtn
                        required property var modelData
                        readonly property string trayGlyph: {
                            const k = ((modelData.id || "") + " " + (modelData.title || "") + " "
                                + (modelData.tooltipTitle || "")).toLowerCase()
                            const ic = ("" + (modelData.icon || "")).toLowerCase()
                            if (k.includes("blueman")) {
                                if (ic.includes("disabled")) return "\u{F00B2}"
                                if (ic.includes("active")) return "\u{F00B1}"
                                return "\u{F00AF}"
                            }
                            if (k.includes("nextcloud")) {
                                if (ic.includes("state-sync")) return "\u{F12D6}"
                                if (ic.includes("state-ok")) return "\u{F12CC}"
                                if (ic.includes("state-offline")) return "\u{F0164}"
                                if (ic.includes("state-pause")) return "\u{F0163}"
                                if (ic.includes("state-error") || ic.includes("state-warning")) return "\u{F09E0}"
                                return "\u{F015F}"
                            }
                            if (k.includes("kde connect")) return "\u{F011C}"
                            const app = Hypr.icon(k)
                            return app === Hypr.genericGlyph ? "" : app
                        }
                        readonly property color iconColor: sniHit.containsMouse ? Colors.bright : Colors.foreground
                        width: Shared.DesktopStyle.px(36)
                        height: Shared.DesktopStyle.px(36)
                        radius: Shared.DesktopStyle.radiusControl
                        color: sniHit.containsMouse ? Colors.stateHover : Colors.surfaceRaised
                        border.width: 1
                        border.color: sniHit.containsMouse ? Colors.accent : Colors.outline

                        ApplicationIcon {
                            id: sniSymbol
                            visible: hasSymbol
                            anchors.centerIn: parent
                            appClass: sniBtn.modelData.id || ""
                            glyph: sniBtn.trayGlyph
                            glyphColor: sniBtn.iconColor
                            iconSize: Shared.DesktopStyle.px(18)
                        }
                        TintedIcon {
                            visible: !sniSymbol.hasSymbol
                            anchors.centerIn: parent
                            width: Shared.DesktopStyle.px(18); height: Shared.DesktopStyle.px(18)
                            source: {
                                const ic = "" + (sniBtn.modelData.icon || "")
                                if (ic === "") return ""
                                if (ic.indexOf("/") < 0 && ic.indexOf(":") < 0)
                                    return Quickshell.iconPath(ic, "application-x-executable")
                                return ic
                            }
                            sourceSize: Qt.size(Shared.DesktopStyle.px(36), Shared.DesktopStyle.px(36))
                            tinted: true
                            low: sniBtn.iconColor
                            high: sniBtn.iconColor
                        }
                        BarToolTip {
                            target: sniBtn
                            shown: sniHit.containsMouse && !sniMenu.open
                            text: sniBtn.modelData.tooltipTitle || sniBtn.modelData.title || ""
                        }
                        MouseArea {
                            id: sniHit
                            anchors.fill: parent
                            hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                            cursorShape: Qt.PointingHandCursor
                            onClicked: mouse => {
                                if (mouse.button === Qt.MiddleButton) {
                                    sniBtn.modelData.secondaryActivate()
                                } else if (mouse.button === Qt.RightButton && sniBtn.modelData.hasMenu) {
                                    sniMenu.show(sniBtn.modelData, sniBtn)
                                } else {
                                    sniBtn.modelData.activate()
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    ScrollView {
        id: detailScroll
        visible: root.detailId !== ""
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(detailHost.implicitHeight, Shared.DesktopStyle.px(520))
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            id: detailHost
            width: detailScroll.availableWidth
            spacing: Shared.DesktopStyle.space3

            Loader {
                active: root.detailId === "controls"
                visible: active
                Layout.fillWidth: true
                sourceComponent: ControlCenterCard {
                    opened: root.opened && root.detailId === "controls"
                    heightLimit: Shared.DesktopStyle.px(480)
                    onSettingsRequested: page => { root.dismiss(); if (page) DesktopData.controlTab = page; root.openPanel("controls") }
                }
            }

            Loader {
                active: root.detailId === "network"
                visible: active
                Layout.fillWidth: true
                sourceComponent: NetworkCard {
                    onDetailsRequested: { root.dismiss(); root.openPanel("network") }
                }
            }

            Loader {
                active: root.detailId === "volume"
                visible: active
                Layout.fillWidth: true
                sourceComponent: ColumnLayout {
                    spacing: Shared.DesktopStyle.space2
                    AudioChannel { Layout.fillWidth: true; title: "Output"; node: Shared.AudioState.sink }
                    UiButton { subtle: true; text: "Sound settings"; onClicked: { root.dismiss(); DesktopData.controlTab = "audio"; root.openPanel("controls") } }
                }
            }

            Loader {
                active: root.detailId === "microphone"
                visible: active
                Layout.fillWidth: true
                sourceComponent: ColumnLayout {
                    spacing: Shared.DesktopStyle.space2
                    AudioChannel { Layout.fillWidth: true; title: "Microphone"; node: Shared.AudioState.source; microphone: true }
                    UiButton { subtle: true; text: "Sound settings"; onClicked: { root.dismiss(); DesktopData.controlTab = "audio"; root.openPanel("controls") } }
                }
            }

            Loader {
                active: root.detailId === "updates"
                visible: active
                Layout.fillWidth: true
                sourceComponent: UpdatesCard { maxHeight: Shared.DesktopStyle.px(480) }
            }

            Loader {
                active: root.detailId === "resources"
                visible: active
                Layout.fillWidth: true
                sourceComponent: ResourceCard {}
            }

            Loader {
                active: root.detailId === "weather"
                visible: active
                Layout.fillWidth: true
                sourceComponent: WeatherCard {}
            }

            Loader {
                active: root.detailId === "media"
                visible: active
                Layout.fillWidth: true
                sourceComponent: MediaCard {
                    player: root.player
                    active: root.opened && root.detailId === "media"
                }
            }

            Loader {
                active: root.detailId === "tools"
                visible: active
                Layout.fillWidth: true
                sourceComponent: ToolsPanel {
                    opened: root.opened && root.detailId === "tools"
                    heightLimit: Shared.DesktopStyle.px(480)
                    onActionRequested: cmd => {
                        root.dismiss()
                        if (cmd) Quickshell.execDetached(cmd)
                    }
                }
            }

            Loader {
                active: root.detailId === "power"
                visible: active
                Layout.fillWidth: true
                sourceComponent: PowerMenu {
                    active: root.opened && root.detailId === "power"
                    onDone: root.dismiss()
                }
            }

            Loader {
                active: root.detailId === "doctor"
                visible: active
                Layout.fillWidth: true
                sourceComponent: ColumnLayout {
                    spacing: Shared.DesktopStyle.space2
                    CardHeader {
                        glyph: root.doctorGlyph; title: "OniNix Doctor"
                        note: DoctorData.known ? "Checked " + DoctorData.ago(DoctorData.clock - DoctorData.report.checked) : "Not checked yet"
                    }
                    Repeater {
                        model: DoctorData.rows
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                            Rectangle {
                                width: Shared.DesktopStyle.px(8); height: Shared.DesktopStyle.px(8); radius: width / 2
                                color: modelData.level === "fail" ? Colors.red : modelData.level === "warn" ? Colors.yellow : Colors.green
                            }
                            UiLabel { text: modelData.check; font.pixelSize: Shared.DesktopStyle.px(12); font.weight: Font.DemiBold; Layout.preferredWidth: Shared.DesktopStyle.px(84); wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight }
                            UiLabel { text: modelData.message; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: Shared.DesktopStyle.px(12); color: modelData.level === "ok" ? Colors.muted : Colors.foreground }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        UiButton { text: "Run check"; glyph: "\u{F0450}"; onClicked: Quickshell.execDetached(["oninix-doctor"]) }
                        Item { Layout.fillWidth: true }
                        UiButton { subtle: true; text: "System settings"; onClicked: { root.dismiss(); root.openPanel("system") } }
                    }
                }
            }

            Loader {
                active: root.detailId === "ai"
                visible: active
                Layout.fillWidth: true
                sourceComponent: ColumnLayout {
                    spacing: Shared.DesktopStyle.space2
                    CardHeader { glyph: "\u{F0674}"; title: "AI Usage & Quotas" }
                    Repeater {
                        model: PanelBriefing.chipProviders
                        RowLayout {
                            required property var modelData
                            readonly property var pdata: PanelBriefing.provider(modelData.id)
                            readonly property var limit: PanelBriefing.chipLimit(pdata, ShellPrefs.aiChip.window)
                            readonly property real used: (!PanelBriefing.chipStale(pdata, limit) && limit) ? limit.usedPercent : -1
                            Layout.fillWidth: true; spacing: Shared.DesktopStyle.space2
                            UiIcon { text: modelData.glyph; size: Shared.DesktopStyle.iconSmall; color: Colors.accent }
                            UiLabel { text: modelData.label; font.pixelSize: Shared.DesktopStyle.px(12); Layout.fillWidth: true; wrapMode: Text.NoWrap; maximumLineCount: 1; elide: Text.ElideRight }
                            QuotaBlocks { fill: parent.used >= 0 ? parent.used / 100 : -1 }
                            UiLabel { text: parent.used >= 0 ? Math.round(parent.used) + "%" : "--"; font.pixelSize: Shared.DesktopStyle.px(12); font.features: { "tnum": 1 }; Layout.preferredWidth: Shared.DesktopStyle.px(38); horizontalAlignment: Text.AlignRight; wrapMode: Text.NoWrap; maximumLineCount: 1 }
                        }
                    }
                    UiButton { subtle: true; text: "Agents settings"; onClicked: { root.dismiss(); root.openPanel("agents") } }
                }
            }

        }
    }
}
