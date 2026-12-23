pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import "../shared" as Shared

Item {
    id: root
    required property string kind
    property bool preview: false
    property string wallpaper: ""
    signal openPanel(string page)
    readonly property bool live: visible && !preview && Shared.PowerState.screenOn && !Shared.StationMode.gaming
    readonly property date now: live ? clock.date : new Date()
    readonly property bool twelve: ShellPrefs.clockFormat.includes("AP")
    readonly property string time: Qt.formatTime(now, twelve ? "h:mm AP" : "HH:mm")
    SystemClock {
        id: clock
        precision: SystemClock.Minutes
        enabled: root.live && !["photo", "vinyl"].includes(root.kind)
    }
    Loader {
        anchors.fill: parent
        enabled: !root.preview
        sourceComponent: ({clock: face, digital: digital, world: cities, day: sunlight, vinyl: player, photo: picture})[root.kind] || null
    }

    component CalendarLink: MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        Accessible.role: Accessible.Button
        Accessible.name: root.time + " · Open calendar"
        Accessible.onPressAction: root.openPanel("calendar")
        onClicked: root.openPanel("calendar")
    }

    Component {
        id: face
        Item {
            Rectangle {
                id: dial
                anchors.centerIn: parent
                width: Math.min(parent.width, parent.height) - Shared.DesktopStyle.space3
                height: width
                radius: width / 2
                border.width: Shared.DesktopStyle.stroke
                border.color: Qt.alpha(Colors.foreground, 0.3)
                gradient: Gradient {
                    GradientStop { position: 0; color: Qt.alpha(Colors.foreground, 0.36) }
                    GradientStop { position: 0.12; color: Qt.alpha(Colors.accent, 0.16) }
                    GradientStop { position: 0.55; color: Qt.alpha(Colors.foreground, 0.02) }
                    GradientStop { position: 0.86; color: Qt.alpha(Colors.accent, 0.32) }
                    GradientStop { position: 1; color: Qt.alpha(Colors.accent, 0.82) }
                }
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: Shared.DesktopStyle.space2
                    radius: width / 2
                    border.width: Shared.DesktopStyle.stroke
                    border.color: Qt.alpha(Colors.foreground, 0.14)
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.alpha(Colors.background, 0.14) }
                        GradientStop { position: 0.64; color: Qt.alpha(Colors.background, 0.82) }
                        GradientStop { position: 1; color: Qt.alpha(Colors.accent, 0.10) }
                    }
                }
                Repeater {
                    model: 60
                    Item {
                        id: tick
                        required property int index
                        anchors.fill: parent
                        rotation: index * 6
                        Rectangle {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: Shared.DesktopStyle.space4
                            width: tick.index % 5 ? Shared.DesktopStyle.stroke : Shared.DesktopStyle.space1
                            height: tick.index % 5 ? Shared.DesktopStyle.space1 : Shared.DesktopStyle.space3
                            radius: width / 2
                            color: tick.index % 5 ? Qt.alpha(Colors.foreground, 0.34) : Colors.foreground
                        }
                    }
                }
                UiLabel {
                    // Move the date to a free quadrant instead of covering it with a hand.
                    readonly property real angle: {
                        const clear = a => Math.max(Math.cos((a - shortHand.rotation) * Math.PI / 180),
                            Math.cos((a - longHand.rotation) * Math.PI / 180)) <= Math.SQRT1_2
                        return ([180, 0, 90, 270].find(clear) ?? 180) * Math.PI / 180
                    }
                    x: (parent.width - width) / 2 + Math.sin(angle) * parent.width * 0.25
                    y: (parent.height - height) / 2 - Math.cos(angle) * parent.height * 0.25
                    text: Qt.formatDate(root.now, "ddd d").toUpperCase()
                    color: Colors.accent
                    font.weight: Font.DemiBold
                    font.letterSpacing: Shared.DesktopStyle.gapHair
                    font.pixelSize: Shared.DesktopStyle.textLabel
                }
                component Hand: Item {
                    required property real reach
                    required property color ink
                    required property real thickness
                    anchors.fill: parent
                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: parent.thickness
                        height: parent.height * parent.reach
                        y: parent.height / 2 - height + Shared.DesktopStyle.space3
                        radius: width / 2
                        color: parent.ink
                    }
                }
                Hand {
                    id: shortHand
                    rotation: (root.now.getHours() % 12 + root.now.getMinutes() / 60) * 30
                    reach: 0.28; thickness: Shared.DesktopStyle.space3; ink: Colors.foreground
                }
                Hand {
                    id: longHand
                    rotation: root.now.getMinutes() * 6
                    reach: 0.405; thickness: Shared.DesktopStyle.px(7); ink: Colors.accent
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: Shared.DesktopStyle.iconSmall; height: width; radius: width / 2
                    color: Colors.background
                    border.width: Shared.DesktopStyle.space1
                    border.color: Colors.accent
                }
            }
            CalendarLink {}
        }
    }

    Component {
        id: digital
        Item {
            Column {
                anchors.centerIn: parent
                width: parent.width
                spacing: Shared.DesktopStyle.space2
                UiLabel {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: Qt.formatDate(root.now, "dddd").toUpperCase()
                    color: Colors.accent
                    font.letterSpacing: Shared.DesktopStyle.space1
                    font.weight: Font.DemiBold
                }
                UiLabel {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: root.time
                    wrapMode: Text.NoWrap
                    fontSizeMode: Text.HorizontalFit
                    font.pixelSize: Shared.DesktopStyle.px(104)
                    font.weight: Font.Light
                    font.features: { "tnum": 1 }
                }
                UiLabel {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: Qt.formatDate(root.now, "d MMMM yyyy")
                    font.pixelSize: Shared.DesktopStyle.textHeadline
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    topPadding: Shared.DesktopStyle.space6
                    spacing: Shared.DesktopStyle.space1
                    Repeater {
                        model: 24
                        Rectangle {
                            required property int index
                            width: Shared.DesktopStyle.px(7); height: Shared.DesktopStyle.space4
                            radius: width / 2
                            color: index === root.now.getHours() ? Colors.foreground
                                : index < root.now.getHours() ? Colors.accent : Qt.alpha(Colors.foreground, 0.16)
                        }
                    }
                }
            }
            CalendarLink {}
        }
    }

    Component {
        id: cities
        ColumnLayout {
            id: world
            spacing: Shared.DesktopStyle.space2
            property var saved: []
            property var times: ({})
            readonly property var rows: saved.length ? saved.slice(0, 3) : [
                {city: "London", zone: "Europe/London"},
                {city: "Tokyo", zone: "Asia/Tokyo"},
                {city: "New York", zone: "America/New_York"}
            ]
            function refresh() {
                if (!root.live) return
                if (reader.running) { reader.again = true; return }
                reader.command = ["oninix-world-clocks", "--"].concat(rows.map(r => r.zone))
                reader.running = true
            }
            onRowsChanged: Qt.callLater(refresh)
            Connections {
                target: root
                function onNowChanged() { Qt.callLater(world.refresh) }
                function onLiveChanged() { Qt.callLater(world.refresh) }
            }
            Component.onCompleted: Qt.callLater(refresh)
            FileView {
                path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/oninix/world-clocks.json"
                watchChanges: !root.preview
                printErrors: false
                onFileChanged: reload()
                onLoadFailed: world.saved = []
                onLoaded: {
                    try {
                        world.saved = JSON.parse(text()).filter(row => typeof row?.city === "string" &&
                            typeof row.zone === "string" && /^[A-Za-z0-9_+][A-Za-z0-9_+/-]{0,127}$/.test(row.zone))
                    } catch (_) { world.saved = [] }
                }
            }
            Process {
                id: reader
                property bool again: false
                onExited: code => {
                    if (code !== 0) world.times = ({})
                    if (again) { again = false; Qt.callLater(world.refresh) }
                }
                stdout: StdioCollector {
                    onStreamFinished: {
                        try { world.times = JSON.parse(text) || ({}) } catch (_) { world.times = ({}) }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                UiIcon { text: "\u{F01E7}"; color: Colors.accent }
                UiLabel { text: "World clocks"; font.weight: Font.DemiBold; Layout.fillWidth: true }
                UiButton {
                    text: "Edit cities"
                    subtle: true
                    onClicked: root.openPanel("calendar")
                }
            }
            Repeater {
                model: world.rows
                Rectangle {
                    id: city
                    required property var modelData
                    readonly property string time: world.times[modelData.zone] || "--:--"
                    readonly property real hour: Number(time.slice(0, 2))
                    readonly property bool day: hour >= 6 && hour < 18
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: Shared.DesktopStyle.px(82)
                    Layout.maximumHeight: Shared.DesktopStyle.px(88)
                    radius: Shared.DesktopStyle.radiusCard
                    color: Qt.alpha(Colors.foreground, 0.065)
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: Shared.DesktopStyle.space3
                        spacing: Shared.DesktopStyle.space3
                        UiIcon {
                            text: !isFinite(city.hour) ? "\u{F0150}" : city.day ? "\u{F0599}" : "\u{F0594}"
                            size: Shared.DesktopStyle.iconLarge
                            color: city.day ? Colors.yellow : Colors.accent
                        }
                        UiLabel {
                            Layout.fillWidth: true
                            text: city.modelData.city
                            elide: Text.ElideRight; maximumLineCount: 2
                            font.pixelSize: Shared.DesktopStyle.textTitle
                        }
                        UiLabel { text: city.time; font.features: { "tnum": 1 }; font.pixelSize: Shared.DesktopStyle.px(34) }
                    }
                }
            }
            Item { Layout.fillHeight: true; visible: world.rows.length < 3 }
        }
    }

    Component {
        id: sunlight
        Item {
            id: day
            // Sunrise and sunset are wall-clock times in the forecast city.
            readonly property string local: new Date(root.now.getTime() + (Weather.data.utcOffset || 0) * 1000).toISOString()
            readonly property var forecast: (Weather.data.daily || []).find(item => item.date === local.slice(0, 10))
            function minutes(stamp) {
                if (!stamp || !/^\d\d:\d\d$/.test(stamp.slice(11, 16))) return NaN
                return Number(stamp.slice(11, 13)) * 60 + Number(stamp.slice(14, 16))
            }
            readonly property real rise: minutes(forecast?.sunrise)
            readonly property real setAt: minutes(forecast?.sunset)
            readonly property bool valid: rise >= 0 && setAt > rise && setAt < 1440
            readonly property real fraction: valid ? (minutes(local) - rise) / (setAt - rise) : 0
            readonly property bool sunUp: valid && fraction >= 0 && fraction < 1
            readonly property color ink: sunUp ? Colors.yellow : Colors.accent
            readonly property int inset: Shared.DesktopStyle.space6

            RowLayout {
                anchors { left: parent.left; right: parent.right; top: parent.top }
                UiLabel { text: Weather.location || "Daylight"; font.weight: Font.DemiBold; Layout.fillWidth: true }
                UiIcon { text: Weather.glyph(Weather.code, Weather.isDay); visible: !!Weather.now; color: day.ink }
                UiLabel { text: Weather.now; font.pixelSize: Shared.DesktopStyle.textHeadline }
            }
            UiLabel {
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height * 0.13
                text: !day.valid ? "Sun times unavailable" : day.sunUp ? "Daylight" : "Night"
                color: day.ink
                font.pixelSize: Shared.DesktopStyle.textTitle
                font.weight: Font.DemiBold
            }
            UiLabel {
                anchors.centerIn: parent
                anchors.verticalCenterOffset: -Shared.DesktopStyle.px(62)
                text: day.valid ? day.local.slice(11, 16) : "--:--"
                font.pixelSize: Shared.DesktopStyle.px(62)
                font.features: { "tnum": 1 }
            }
            Canvas {
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width - day.inset
                y: parent.height * 0.46
                height: parent.height * 0.32
                readonly property color ink: day.ink
                readonly property real progress: day.fraction
                visible: day.valid
                onProgressChanged: requestPaint()
                onInkChanged: requestPaint()
                onPaint: {
                    const ctx = getContext("2d")
                    ctx.reset()
                    const edge = day.inset / 2, span = width - 2 * edge, bottom = height - edge
                    const color = ctx.createLinearGradient(0, 0, 0, height)
                    color.addColorStop(0, Qt.alpha(ink, 0.35))
                    color.addColorStop(1, Qt.alpha(ink, 0.02))
                    ctx.beginPath()
                    ctx.moveTo(edge, bottom)
                    ctx.quadraticCurveTo(width / 2, 2 * edge - bottom, width - edge, bottom)
                    ctx.fillStyle = color
                    ctx.fill()
                    ctx.lineWidth = Shared.DesktopStyle.gapHair
                    ctx.strokeStyle = Qt.alpha(ink, 0.5)
                    ctx.stroke()
                    ctx.lineTo(edge, bottom)
                    ctx.strokeStyle = Qt.alpha(ink, 0.25)
                    ctx.stroke()
                    if (!day.sunUp) return
                    const x = edge + progress * span
                    const y = bottom - 4 * progress * (1 - progress) * (bottom - edge)
                    ctx.beginPath()
                    ctx.arc(x, y, Shared.DesktopStyle.space2, 0, 2 * Math.PI)
                    ctx.fillStyle = ink
                    ctx.fill()
                }
            }
            RowLayout {
                visible: day.valid
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Shared.DesktopStyle.space2 }
                Column {
                    UiLabel { text: "Sunrise"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textLabel }
                    UiLabel { text: day.forecast?.sunrise?.slice(11, 16) || ""; font.pixelSize: Shared.DesktopStyle.textHeadline }
                }
                Item { Layout.fillWidth: true }
                UiLabel { text: Weather.stale ? "Out of date" : ""; color: Colors.yellow; font.pixelSize: Shared.DesktopStyle.textCaption }
                Item { Layout.fillWidth: true }
                Column {
                    UiLabel { text: "Sunset"; color: Colors.muted; font.pixelSize: Shared.DesktopStyle.textLabel }
                    UiLabel { text: day.forecast?.sunset?.slice(11, 16) || ""; font.pixelSize: Shared.DesktopStyle.textHeadline }
                }
            }
        }
    }

    Component {
        id: player
        ColumnLayout {
            id: vinyl
            readonly property var source: PanelBriefing.player
            readonly property bool playing: source?.playbackState === MprisPlaybackState.Playing
            spacing: Shared.DesktopStyle.space2
            HoverHandler { id: hover }
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Rectangle {
                    id: record
                    anchors.centerIn: parent
                    width: Math.min(parent.width, parent.height)
                    height: width
                    radius: width / 2
                    border.color: Qt.alpha(Colors.foreground, 0.27)
                    border.width: Shared.DesktopStyle.stroke
                    gradient: Gradient {
                        GradientStop { position: 0; color: Colors.darkBackground }
                        GradientStop { position: 0.37; color: Colors.mix(Colors.darkBackground, Colors.accent, 0.32) }
                        GradientStop { position: 0.56; color: Colors.darkBackground }
                        GradientStop { position: 0.9; color: Colors.mix(Colors.darkBackground, Colors.foreground, 0.12) }
                        GradientStop { position: 1; color: Colors.darkBackground }
                    }
                    Repeater {
                        model: 12
                        Rectangle {
                            required property int index
                            anchors.centerIn: parent
                            width: record.width * (0.53 + 0.036 * index)
                            height: width; radius: width / 2
                            color: "transparent"
                            border.color: Qt.alpha(Colors.foreground, index % 4 ? 0.1 : 0.24)
                            border.width: Shared.DesktopStyle.stroke
                        }
                    }
                    LagoonClip {
                        anchors.centerIn: parent
                        width: parent.width * 0.48; height: width; radius: width / 2
                        color: Colors.accent
                        Image {
                            id: art
                            anchors.fill: parent
                            source: vinyl.source?.trackArtUrl || ""
                            asynchronous: true
                            fillMode: Image.PreserveAspectCrop
                            sourceSize: Qt.size(Shared.DesktopStyle.px(224), Shared.DesktopStyle.px(224))
                        }
                        UiIcon {
                            anchors.centerIn: parent
                            text: "\u{F075A}"; color: Colors.onAccent
                            size: Shared.DesktopStyle.iconHero
                            visible: art.status !== Image.Ready
                        }
                        // Only animate during direct interaction on external power.
                        RotationAnimation on rotation {
                            from: 0; to: 360; duration: 7200; loops: Animation.Infinite
                            running: root.live && hover.hovered && vinyl.playing && art.status === Image.Ready
                                && Shared.DesktopStyle.motion && !Shared.PowerState.onBattery
                        }
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: Shared.DesktopStyle.space2; height: width; radius: width / 2
                        visible: art.status === Image.Ready
                        color: Colors.darkBackground
                    }
                }
            }
            UiLabel {
                Layout.fillWidth: true
                text: vinyl.source?.trackTitle || (vinyl.source ? "Unknown track" : "Nothing playing")
                horizontalAlignment: Text.AlignHCenter; maximumLineCount: 1; elide: Text.ElideRight
                font.weight: Font.DemiBold; font.pixelSize: Shared.DesktopStyle.textTitle
            }
            UiLabel {
                Layout.fillWidth: true
                text: vinyl.source?.trackArtist || ""
                horizontalAlignment: Text.AlignHCenter; maximumLineCount: 1; elide: Text.ElideRight
                font.pixelSize: Shared.DesktopStyle.textLabel; color: Colors.muted
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: Shared.DesktopStyle.space3
                component Transport: UiButton {
                    Layout.preferredHeight: Shared.DesktopStyle.touchTarget
                    Layout.preferredWidth: Shared.DesktopStyle.touchTarget
                    radius: height / 2
                }
                Transport {
                    glyph: "\u{F04AE}"; Accessible.name: "Previous track"
                    enabled: !!vinyl.source?.canGoPrevious
                    onClicked: vinyl.source?.previous()
                }
                Transport {
                    glyph: vinyl.playing ? "\u{F03E4}" : "\u{F040A}"
                    Accessible.name: vinyl.playing ? "Pause" : "Play"; primary: true
                    enabled: !!vinyl.source?.canTogglePlaying
                    onClicked: vinyl.source?.togglePlaying()
                }
                Transport {
                    glyph: "\u{F04AD}"; Accessible.name: "Next track"
                    enabled: !!vinyl.source?.canGoNext
                    onClicked: vinyl.source?.next()
                }
            }
        }
    }

    Component {
        id: picture
        LagoonClip {
            radius: Shared.DesktopStyle.radiusCard
            color: Colors.surfaceRaised
            Image {
                id: image
                anchors.fill: parent
                source: root.wallpaper
                asynchronous: true
                fillMode: Image.PreserveAspectCrop
                sourceSize: Qt.size(Shared.DesktopStyle.px(512), Shared.DesktopStyle.px(512))
            }
            UiIcon {
                visible: image.status !== Image.Ready
                anchors.centerIn: parent
                size: Shared.DesktopStyle.iconHero
                text: "\u{F02E9}"
            }
            UiButton {
                anchors { bottom: parent.bottom; right: parent.right; margins: Shared.DesktopStyle.space3 }
                text: image.status === Image.Ready ? "" : "Choose wallpaper"
                Accessible.name: "Change wallpaper"
                glyph: "\u{F02E9}"
                color: Qt.alpha(Colors.background, 0.92)
                onClicked: root.openPanel("wallpaper")
            }
        }
    }
}
