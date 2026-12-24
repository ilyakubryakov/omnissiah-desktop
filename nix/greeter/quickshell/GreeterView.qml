import QtQuick
import Quickshell

FocusScope {
    id: view

    property bool primary: true
    property var layouts: []

    readonly property real shorter: Math.min(width, height)
    readonly property real unit: Theme.unit(height)
    readonly property int dotsPixels: Math.round(Theme.bootPoints(height) * 4 / 3)
    readonly property bool busy: Auth.phase !== "input"
    readonly property string showing: !primary ? "emblem" : !Auth.available ? "unavailable" : busy ? "busy" : "input"

    readonly property var loginWindow: view.Window.window
    readonly property bool windowLive: loginWindow !== null && loginWindow.visible && loginWindow.active && width > 0 && height > 0
    readonly property bool fieldReady: primary && visible && Auth.available && field.visible && field.enabled && field.activeFocus
    readonly property bool inputReady: field.visible && field.enabled && (field.activeFocus || userPicker.activeFocus || restart.activeFocus || off.activeFocus)
    readonly property bool uiUsable: primary && visible && Auth.available && windowLive && (busy ? view.activeFocus : inputReady)
    property bool heartbeatPending: false
    property bool probeFlip: false

    function focusField() {
        if (primary && Auth.available) {
            if (busy) view.forceActiveFocus()
            else field.forceActiveFocus()
        }
    }

    Component.onCompleted: focusField()
    onBusyChanged: {
        if (busy) fall.stop()
        Qt.callLater(focusField)
    }
    onPrimaryChanged: {
        if (!primary) fall.stop()
        heartbeatPending = false
        Qt.callLater(focusField)
    }
    onShowingChanged: if (showing === "input") Qt.callLater(focusField)
    Keys.onEscapePressed: event => {
        if (busy && !event.isAutoRepeat) Auth.cancel("")
    }

    Timer {
        id: heartbeatProbe
        interval: 2000
        repeat: true
        running: view.primary && Auth.ready && !Auth.confirmed
        onTriggered: {
            if (!view.uiUsable) {
                view.heartbeatPending = false
                return
            }
            view.heartbeatPending = true
            view.probeFlip = !view.probeFlip
            view.loginWindow.update()
        }
    }

    Connections {
        target: view.loginWindow
        enabled: view.primary
        function onActiveChanged() {
            if (view.loginWindow.active) {
                view.focusField()
                if (!Auth.ready) view.loginWindow.update()
            } else {
                view.heartbeatPending = false
            }
        }
        function onVisibleChanged() {
            if (view.loginWindow.visible) {
                if (!Auth.ready) view.loginWindow.update()
            } else {
                view.heartbeatPending = false
            }
        }
        function onFrameSwapped() {
            if (!Auth.ready) {
                if (view.windowLive && view.fieldReady)
                    Auth.markStarted()
                return
            }
            if (view.heartbeatPending) {
                view.heartbeatPending = false
                if (view.uiUsable) Auth.pulse()
            }
        }
    }

    Rectangle { anchors.fill: parent; color: Theme.background }
    Rectangle {
        width: 1
        height: 1
        color: Theme.background
        opacity: view.probeFlip ? 0.01 : 0.02
    }

    Image {
        id: emblem
        width: view.shorter * Theme.emblemSize
        height: width
        x: Math.round((view.width - width) / 2)
        y: Math.round(view.height / 2 - view.height * Theme.emblemRise - height / 2)
        source: Quickshell.env("ONINIX_GREETER_EMBLEM") ?? ""
        fillMode: Image.PreserveAspectFit
        sourceSize.width: Math.ceil(width)
        sourceSize.height: Math.ceil(height)
        smooth: true
        asynchronous: false
        visible: !fall.running
    }

    // One cached image, sliced into cells. The field stays live throughout.
    NumberAnimation {
        id: fall
        target: cascade
        property: "tick"
        from: 0
        to: 54
        duration: 1080
    }

    Item {
        id: cascade
        anchors.fill: emblem
        clip: true
        property real tick: 0
        property bool started: false
        readonly property bool ready: view.primary && view.visible && view.windowLive && width > 0 && height > 0
                                      && !view.busy && emblem.status === Image.Ready
        function startOnce() {
            if (started || !ready) return
            started = true
            fall.start()
        }
        Component.onCompleted: startOnce()
        onReadyChanged: Qt.callLater(startOnce)
        Repeater {
            model: fall.running ? 36 : 0
            delegate: Item {
                id: strip
                required property int index
                readonly property int delay: (index * 13 + index * index * 3) % 23
                readonly property real t: Math.max(0, Math.min(1, (cascade.tick - delay) / 32))
                x: Math.round(index * cascade.width / 36)
                width: Math.round((index + 1) * cascade.width / 36) - x
                height: cascade.height
                clip: true
                Image {
                    source: emblem.source
                    sourceSize: emblem.sourceSize
                    width: cascade.width
                    height: cascade.height
                    x: -strip.x
                    y: Math.round(height * (strip.t * strip.t - 1))
                }
            }
        }
    }

    // The guard owns the connection deadline and recovery. Keep the error
    // hidden while a configured login client waits for the initial reply.
    readonly property bool probing: !Auth.connected && Auth.ipcCommand.length > 0
                                    && Auth.user !== "" && Auth.session.length > 0

    SystemClock { id: clock; precision: SystemClock.Minutes }

    Column {
        visible: view.primary
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: emblem.top
        anchors.bottomMargin: Math.round(24 * view.unit)
        spacing: Math.round(4 * view.unit)

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Qt.formatTime(clock.date, "HH:mm")
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.points(Theme.clockSize, view.height)
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Qt.locale("en_GB").toString(clock.date, "dddd, d MMMM")
            color: Theme.soft
            font.family: Theme.fontFamily
            font.pixelSize: Theme.points(Theme.dateSize, view.height)
        }
    }

    Text {
        id: caption
        visible: view.primary && (view.showing !== "unavailable" || !view.probing)
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.round(view.height * Theme.captionY) - (userPicker.visible ? Math.round(30 * view.unit) : 0)
        text: view.showing === "unavailable" ? "LOGIN SERVICE UNAVAILABLE" : "ONINIX · SIGN IN"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: Theme.points(Theme.captionSize, view.height)
        font.letterSpacing: Math.round(2 * view.unit)
    }

    Text {
        id: dots
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.round(view.height * Theme.pulseY)
        text: "·  ·  ·"
        color: Theme.accent
        font.family: Theme.bootFont
        font.pixelSize: view.dotsPixels
        visible: opacity > 0
        opacity: view.showing === "busy" ? pulse.level : 0
        Behavior on opacity { enabled: view.showing !== "busy"; NumberAnimation { duration: 150 } }

        QtObject {
            id: pulse
            property real level: 1
        }
        SequentialAnimation {
            running: view.showing === "busy"
            loops: Animation.Infinite
            NumberAnimation { target: pulse; property: "level"; from: 1; to: 0.35; duration: 900; easing.type: Easing.InOutSine }
            NumberAnimation { target: pulse; property: "level"; from: 0.35; to: 1; duration: 900; easing.type: Easing.InOutSine }
        }
    }

    Item {
        id: userPicker
        visible: view.primary && view.showing === "input" && Auth.users.length > 1
        activeFocusOnTab: visible
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: fieldBox.top
        anchors.bottomMargin: Math.round(10 * view.unit)
        width: userLabel.implicitWidth + Math.round(20 * view.unit)
        height: userLabel.implicitHeight + Math.round(8 * view.unit)

        Keys.onSpacePressed: Auth.nextUser()
        Keys.onReturnPressed: Auth.nextUser()
        Keys.onEnterPressed: Auth.nextUser()

        Text {
            id: userLabel
            anchors.centerIn: parent
            text: Auth.user + " \u25BE"
            color: userMouse.containsMouse || userPicker.activeFocus ? Theme.text : Theme.soft
            font.family: Theme.fontFamily
            font.pixelSize: Theme.points(Theme.captionSize, view.height)
        }

        MouseArea {
            id: userMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: {
                Auth.nextUser()
                field.forceActiveFocus()
            }
        }
    }

    Rectangle {
        id: fieldBox
        property real shift: 0
        width: Math.round(Theme.fieldWidth * view.unit)
        height: Math.round(Theme.fieldHeight * view.unit)
        x: Math.round((view.width - width) / 2 + shift)
        y: Math.round(dots.y + dots.height / 2 - height / 2)
        radius: Math.round(Theme.fieldRadius * view.unit)
        color: Theme.field
        border.width: Math.max(1, Math.round(Theme.borderWidth * view.unit))
        border.color: Auth.rejected ? Theme.error : Theme.accent
        visible: opacity > 0
        opacity: view.showing === "input" ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Behavior on border.color { ColorAnimation { duration: 150 } }

        TextInput {
            id: field
            anchors.fill: parent
            anchors.leftMargin: Math.round(16 * view.unit)
            anchors.rightMargin: Math.round(16 * view.unit)
            enabled: view.showing === "input"
            echoMode: TextInput.Password
            horizontalAlignment: TextInput.AlignHCenter
            verticalAlignment: TextInput.AlignVCenter
            clip: true
            color: Theme.text
            selectionColor: Theme.accent
            selectedTextColor: Theme.background
            font.family: Theme.fontFamily
            font.pixelSize: Theme.points(Theme.labelSize, view.height)
            inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
            onTextEdited: {
                cascade.started = true
                fall.stop()
                Auth.clearMessage()
            }
            onAccepted: {
                if (!Auth.canSubmit) return
                const secret = text
                text = ""
                Auth.submit(secret)
            }
            Keys.onUpPressed: event => {
                if (Auth.users.length > 1) Auth.nextUser()
                else event.accepted = false
            }
            Keys.onDownPressed: event => {
                if (Auth.users.length > 1) Auth.nextUser()
                else event.accepted = false
            }
            Keys.onEscapePressed: {
                text = ""
                Auth.clearMessage()
            }
        }

        SequentialAnimation {
            id: shake
            NumberAnimation { target: fieldBox; property: "shift"; to: -8 * view.unit; duration: 50 }
            NumberAnimation { target: fieldBox; property: "shift"; to: 8 * view.unit; duration: 70 }
            NumberAnimation { target: fieldBox; property: "shift"; to: -4 * view.unit; duration: 50 }
            NumberAnimation { target: fieldBox; property: "shift"; to: 0; duration: 50 }
        }
    }

    Text {
        visible: view.showing === "unavailable" && !view.probing
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: fieldBox.verticalCenter
        text: "greetd unavailable. Use a console: Ctrl+Alt+F2"
        color: Theme.soft
        font.family: Theme.fontFamily
        font.pixelSize: Theme.points(Theme.labelSize, view.height)
    }

    Connections {
        target: Auth
        enabled: view.primary
        function onDenied() { shake.restart() }
    }

    Text {
        id: notice
        visible: view.primary && opacity > 0
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: fieldBox.bottom
        anchors.topMargin: Math.round(14 * view.unit)
        text: Auth.message
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: Theme.points(Theme.captionSize, view.height)
        opacity: Auth.message !== "" && view.showing === "input" ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
    }

    component PowerGlyph: Item {
        id: button
        property string glyph: ""
        property string label: ""
        property string action: ""
        property bool armed: false
        readonly property string hint: "Press again to " + label.toLowerCase()
        width: Math.round(40 * view.unit)
        height: width
        activeFocusOnTab: true
        function press() {
            if (!armed) { armed = true; disarm.restart(); return }
            armed = false
            Auth.power(action)
        }
        onActiveFocusChanged: if (!activeFocus) armed = false
        Keys.onReturnPressed: event => { if (!event.isAutoRepeat) press() }
        Keys.onEnterPressed: event => { if (!event.isAutoRepeat) press() }
        Keys.onSpacePressed: event => { if (!event.isAutoRepeat) press() }
        Keys.onEscapePressed: {
            armed = false
            if (view.busy) Auth.cancel("")
            else view.focusField()
        }
        Timer { id: disarm; interval: 4000; onTriggered: button.armed = false }
        Rectangle {
            anchors.fill: parent
            radius: Math.round(Theme.fieldRadius * view.unit)
            color: "transparent"
            border.width: button.activeFocus || button.armed ? Math.max(1, Math.round(Theme.borderWidth * view.unit)) : 0
            border.color: button.armed ? Theme.error : Theme.accent
        }
        Text {
            anchors.centerIn: parent
            text: button.glyph
            color: button.armed ? Theme.error : hover.hovered || button.activeFocus ? Theme.text : Theme.muted
            font.family: Theme.monoFamily
            font.pixelSize: Math.round(20 * view.unit)
            Behavior on color { ColorAnimation { duration: 150 } }
        }
        HoverHandler { id: hover }
        TapHandler { onTapped: button.press() }
    }

    Row {
        visible: view.primary
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: Math.round(32 * view.unit)
        spacing: Math.round(8 * view.unit)

        Text {
            anchors.verticalCenter: parent.verticalCenter
            rightPadding: Math.round(8 * view.unit)
            visible: text !== ""
            text: restart.armed ? restart.hint : off.armed ? off.hint : ""
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.points(Theme.captionSize, view.height)
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            rightPadding: Math.round(8 * view.unit)
            visible: view.layouts.length > 1 && Auth.layoutCode !== ""
            text: Auth.layoutCode.toUpperCase()
            color: Theme.muted
            font.family: Theme.monoFamily
            font.pixelSize: Theme.points(Theme.labelSize, view.height)
        }
        PowerGlyph { id: restart; glyph: "\u{F0709}"; label: "Restart"; action: "reboot" }
        PowerGlyph { id: off; glyph: "\u{F0425}"; label: "Power off"; action: "poweroff" }
    }
}
