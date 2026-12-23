pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../shared" as Shared

ColumnLayout {
    id: root
    required property string kind
    property bool preview: false
    signal openPanel(string page)
    readonly property var spec: ({
        date: ["Date", "\u{F00ED}", "calendar"],
        profile: ["Profile", "\u{F0004}", "session"],
        palette: ["Palette", "\u{F03D8}", "themes"],
        news: ["System news", "\u{F0395}", "system"],
        lyrics: ["Lyrics", "\u{F036C}", "audio"],
        screentime: ["Screen time", "\u{F0379}", "power"],
        uptime: ["Uptime", "\u{F0150}", "system"]
    })[kind] || ["", "", ""]
    readonly property var swatches: [Colors.accent, Colors.cyan, Colors.blue, Colors.magenta, Colors.red, Colors.yellow, Colors.green, Colors.foreground]
    readonly property var player: kind === "lyrics" ? PanelBriefing.player : null
    readonly property string lyrics: String(player?.metadata?.["xesam:asText"] || "").trim()
    readonly property var releases: kind === "news" ? (Shared.UpdatesData.available || []).concat(Shared.UpdatesData.packages || []) : []
    readonly property int minutes: kind === "screentime" && !preview ? LagoonUsage.minutes : 0
    readonly property var hours: kind === "screentime" && !preview ? LagoonUsage.hours : []
    property int uptime: -1
    property int swatch: 0
    readonly property var now: clock.enabled ? clock.date : new Date()
    spacing: Shared.DesktopStyle.space3
    SystemClock {
        id: clock
        precision: SystemClock.Minutes
        enabled: !root.preview && Shared.PowerState.screenOn && ["date", "uptime"].includes(root.kind)
        onDateChanged: if (root.kind === "uptime" && enabled) up?.reload()
    }
    FileView {
        id: up
        path: root.kind === "uptime" ? "/proc/uptime" : ""
        printErrors: false
        onLoaded: root.uptime = Math.floor(parseFloat(text()) / 60)
    }
    RowLayout {
        Layout.fillWidth: true
        UiIcon { text: root.spec[1]; color: Colors.accent }
        UiLabel { Layout.fillWidth: true; text: root.spec[0]; font.weight: Font.DemiBold }
        UiButton {
            glyph: "\u{F0142}"
            subtle: true
            Accessible.name: "Open " + root.spec[0]
            onClicked: root.openPanel(root.spec[2])
        }
    }
    Item { Layout.fillHeight: true }
    Rectangle {
        visible: root.kind === "profile"
        Layout.alignment: Qt.AlignHCenter
        implicitWidth: Shared.DesktopStyle.px(106)
        implicitHeight: implicitWidth
        radius: width / 2
        gradient: Gradient {
            GradientStop { position: 0; color: Colors.accent }
            GradientStop { position: 1; color: Colors.mix(Colors.accent, Colors.background, 0.6) }
        }
        UiLabel {
            anchors.centerIn: parent
            font.pixelSize: Shared.DesktopStyle.px(48)
            text: Quickshell.env("USER").slice(0, 1).toUpperCase()
            color: Colors.onAccent
        }
    }
    UiLabel {
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignHCenter
        font.pixelSize: root.kind === "lyrics" ? Shared.DesktopStyle.textHeadline : Shared.DesktopStyle.px(root.kind === "date" ? 114 : 38)
        font.weight: Font.DemiBold
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: Shared.DesktopStyle.textLabel
        elide: Text.ElideRight
        wrapMode: Text.NoWrap
        text: {
            switch (root.kind) {
            case "date": return Qt.formatDate(root.now, "dd")
            case "profile": return Quickshell.env("USER")
            case "palette": return String(root.swatches[root.swatch]).toUpperCase()
            case "lyrics": return root.player?.trackTitle || "No player"
            case "news": return root.releases.length ? root.releases.length + " changes" : "Updates"
            case "screentime": return Math.floor(root.minutes / 60) + "h " + root.minutes % 60 + "m"
            default: return root.uptime < 0 ? "…" : Math.floor(root.uptime / 1440) + "d " + Math.floor(root.uptime / 60) % 24 + "h " + root.uptime % 60 + "m"
            }
        }
        color: root.kind === "date" ? Colors.accent : Colors.foreground
    }
    Row {
        visible: root.kind === "palette" || root.kind === "screentime" || root.kind === "uptime"
        Layout.alignment: Qt.AlignHCenter
        spacing: Shared.DesktopStyle.px(3)
        Repeater {
            model: !parent.visible ? 0 : root.kind === "palette" ? 8 : 24
            Rectangle {
                required property int index
                readonly property bool paint: root.kind === "palette"
                width: Shared.DesktopStyle.px(paint ? 37 : 10)
                height: Shared.DesktopStyle.px(68)
                radius: width / 2
                color: paint ? root.swatches[index] : Qt.alpha(Colors.foreground, 0.08)
                border.color: Colors.foreground
                border.width: paint && index === root.swatch ? Shared.DesktopStyle.focusWidth : 0
                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width
                    radius: parent.radius
                    color: Colors.accent
                    height: parent.height * (root.kind === "uptime" ? Number(parent.index < Math.floor(root.uptime / 60) % 24)
                        : (root.hours[parent.index] || 0) / 60)
                }
                MouseArea {
                    enabled: parent.paint
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.swatch = parent.index
                }
            }
        }
    }
    UiLabel {
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignHCenter
        color: Colors.muted
        font.pixelSize: Shared.DesktopStyle.textLabel
        maximumLineCount: 6
        elide: Text.ElideRight
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: {
            switch (root.kind) {
            case "date": return Qt.formatDate(root.now, "dddd · MMMM yyyy")
            case "profile": return "OniNix · Hyprland · Lagoon"
            case "palette": return "Select a color to see its value"
            case "lyrics": return root.lyrics || "Waiting for lyrics from the player"
            case "news": return root.releases.length ? root.releases.slice(0, 5).map(r => r.name).join("\n") : Shared.UpdatesData.summary || "No pending releases"
            case "screentime": return "Display on today · this panel session"
            default: return "Since the last boot"
            }
        }
    }
    Item { Layout.fillHeight: true }
}
