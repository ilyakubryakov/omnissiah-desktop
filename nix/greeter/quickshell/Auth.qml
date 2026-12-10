pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    readonly property string defaultUser: Quickshell.env("ONINIX_GREETER_USER") ?? ""
    readonly property var users: {
        const parsed = root.list(Quickshell.env("ONINIX_GREETER_USERS"))
        return parsed.length > 0 ? parsed : (defaultUser !== "" ? [defaultUser] : [])
    }
    property int userIndex: 0
    readonly property string user: users.length > 0 ? users[userIndex % users.length] : defaultUser
    readonly property var session: root.list(Quickshell.env("ONINIX_GREETER_SESSION"))
    readonly property var ipcCommand: root.list(Quickshell.env("ONINIX_GREETER_IPC"))
    readonly property string systemctl: Quickshell.env("ONINIX_GREETER_SYSTEMCTL") ?? "systemctl"
    readonly property string runDir: Quickshell.env("ONINIX_GREETER_RUN") ?? ""
    readonly property bool available: connected && user !== "" && session.length > 0
    readonly property bool canSubmit: available && phase === "input" && !cancelling

    property bool connected: false
    property bool ready: false
    property int beatSequence: 0
    property bool confirmed: false
    property bool cancelling: false
    property string awaiting: ""
    property string phase: "input"
    property string message: ""
    property bool rejected: false
    property string layoutCode: ""
    property string pending: ""

    signal denied()

    function list(text) {
        try {
            const parsed = JSON.parse(text ?? "[]")
            return Array.isArray(parsed) ? parsed.map(String) : []
        } catch (e) {
            return []
        }
    }

    function request(data) {
        awaiting = data.type
        ipc.write(JSON.stringify(data) + "\n")
    }

    function nextUser() {
        if (users.length <= 1 || phase !== "input" || cancelling) return
        userIndex = (userIndex + 1) % users.length
        clearMessage()
    }

    function submit(secret) {
        if (!canSubmit || secret === "") return
        pending = secret
        clearMessage()
        phase = "busy"
        authDeadline.restart()
        request({type: "create_session", username: user})
    }

    function clearMessage() {
        if (cancelling) return
        message = ""
        rejected = false
    }

    function cancel(text) {
        if (phase !== "busy" || cancelling || confirmed) return
        cancelling = true
        pending = ""
        authDeadline.stop()
        launchDeadline.stop()
        message = text
        rejected = text !== ""
        phase = "input"
        if (rejected) denied()
        cleanupDeadline.restart()
        if (awaiting === "") request({type: "cancel_session"})
    }

    function receive(line) {
        const reply = JSON.parse(line)
        if (reply.connected) {
            connected = true
            return
        }
        const kind = awaiting
        awaiting = ""
        if (cancelling) {
            if (kind === "start_session" && reply.type === "success") {
                completeLaunch()
            } else if (kind === "cancel_session") {
                cleanupDeadline.stop()
                cancelling = false
            } else {
                request({type: "cancel_session"})
            }
            return
        }

        if (reply.type === "error") {
            cancel(reply.error_type === "auth_error" ? "Access denied" : "Sign-in failed, try again")
        } else if (reply.type === "auth_message" && kind !== "start_session") {
            const style = reply.auth_message_type
            if (style === "info" || style === "error") {
                request({type: "post_auth_message_response", response: null})
            } else if (style === "secret" && pending !== "") {
                const secret = pending
                pending = ""
                request({type: "post_auth_message_response", response: secret})
            } else {
                cancel("Unsupported sign-in prompt")
            }
        } else if (reply.type === "success" && kind === "start_session") {
            completeLaunch()
        } else if (reply.type === "success" && kind !== "") {
            pending = ""
            authDeadline.stop()
            launchDeadline.restart()
            request({type: "start_session", cmd: session, env: ["XDG_SESSION_TYPE=wayland"]})
        } else {
            cancel("Sign-in failed, try again")
        }
    }

    function completeLaunch() {
        confirmed = true
        launchDeadline.stop()
        cleanupDeadline.stop()
        if (runDir === "") Qt.quit()
        else launched.setText("1\n")
    }

    function serviceFailed() {
        pending = ""
        if (!confirmed) Qt.exit(1)
    }

    function power(action) {
        if (action !== "poweroff" && action !== "reboot") return
        Quickshell.execDetached([systemctl, "--no-ask-password", action])
    }

    function markStarted() {
        if (ready || confirmed || runDir === "") return
        writeHeartbeat()
        started.setText("1\n")
        ready = true
    }

    function writeHeartbeat() {
        heartbeat.setText(String(++beatSequence) + "\n")
    }

    function pulse() {
        if (!ready || confirmed || runDir === "") return
        writeHeartbeat()
    }

    Process {
        id: ipc
        command: root.ipcCommand
        running: command.length > 0
        stdinEnabled: true
        stdout: SplitParser { onRead: line => root.receive(line) }
        onExited: root.serviceFailed()
        onRunningChanged: if (!running && command.length > 0) root.serviceFailed()
    }

    Timer {
        id: authDeadline
        interval: 30000
        onTriggered: root.cancel("Sign-in timed out")
    }
    Timer {
        id: launchDeadline
        interval: 4000
        onTriggered: root.cancel("Session start timed out")
    }
    Timer {
        id: cleanupDeadline
        interval: 5000
        onTriggered: root.serviceFailed()
    }

    FileView {
        id: started
        path: root.runDir + "/started"
        blockWrites: true
        atomicWrites: false
        printErrors: false
        onSaveFailed: Qt.exit(74)
    }
    FileView {
        id: heartbeat
        path: root.runDir + "/heartbeat"
        blockWrites: true
        atomicWrites: false
        printErrors: false
        onSaveFailed: Qt.exit(74)
    }
    FileView {
        id: launched
        path: root.runDir + "/launched"
        blockWrites: true
        atomicWrites: false
        printErrors: false
        onSaved: Qt.quit()
        onSaveFailed: Qt.exit(74)
    }
}
