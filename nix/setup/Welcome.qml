pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as C
import Quickshell
import Quickshell.Io

ShellRoot {
    Frame {
        id: app
        title: "Welcome to OniNix"
        steps: ["Layout", "Shortcuts", "Settings"]
        heading: ["Choose a desktop", "A few keys to remember", "Make it yours"][step]
        property string choice: Quickshell.env("ONINIX_WELCOME_LAYOUT") || "keep"
        property var queue: []
        property bool startSettings: true
        previousLabel: step === 0 ? "Later" : "Back"
        nextLabel: step === 0 ? (choice === "keep" ? "Continue" : "Apply style") : step === 1 ? "Continue" : "Finish"
        onPrevious: { if (step === 0) Qt.quit(); else step-- }
        Component.onCompleted: { if (Quickshell.env("ONINIX_WELCOME_LAYOUT")) step = 1 }
        function run(commands) {
            error = ""
            busy = true
            queue = commands.slice(1)
            job.launched = false
            job.command = commands[0]
            job.running = true
            launchCheck.restart()
        }
        onNext: {
            if (step === 0) {
                const effects = {classic:"classic", omarchy:"omarchy", beos:"haiku", plasma:"breeze"}
                const actions = choice === "keep" ? [] : [["oninix-desktop", "appearance", "layout", choice], ["oninix-desktop", "appearance", "desktop", "effects", effects[choice]]]
                run(actions.concat([["oninix-welcome", "save", choice]]))
            } else if (step === 1) step++
            else {
                run([["oninix-welcome", "finish", startSettings ? "settings" : "close"]])
            }
        }
        Timer {
            id: launchCheck
            interval: 3000
            onTriggered: {
                if (!app.busy || job.launched) return
                job.running = false
                app.busy = false
                app.error = "Unable to start a desktop tool. Try again."
            }
        }
        Process {
            id: job
            property bool launched
            onStarted: { launched = true; launchCheck.stop() }
            onExited: (code, state) => {
                if (code !== 0 || state !== 0) {
                    app.busy = false
                    app.error = "Could not finish this step. Check your desktop settings and retry."
                } else if (app.queue.length) Qt.callLater(() => app.run(app.queue))
                else if (app.step === 2) {
                    Qt.quit()
                } else { app.busy = false; app.step++ }
            }
        }
        ColumnLayout {
            visible: app.step === 0
            Layout.fillWidth: true
            spacing: 10
            Copy { text: "Try a panel layout and matching window effects. Change either later in Control Station." }
            Repeater {
                model: [["keep","Keep my current desktop"], ["classic","Classic   /   Twin panels"], ["omarchy","Omarchy Dock   /   Top bar and compact dock"], ["beos","BeOS & Haiku   /   Vertical Deskbar and yellow tabs"], ["plasma","Plasma Breeze   /   Floating panel and Kickoff"]]
                C.RadioButton {
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 55
                    font.pixelSize: 16
                    text: modelData[1]
                    checked: app.choice === modelData[0]
                    onClicked: app.choice = modelData[0]
                    background: Rectangle { radius: 8; color: "#302829"; border.color: parent.checked || parent.visualFocus ? app.accent : "#534544" }
                }
            }
        }
        ColumnLayout {
            visible: app.step === 1
            Layout.fillWidth: true
            spacing: 16
            Copy { text: "Super is the Windows or Command key. These shortcuts work across layouts." }
            Repeater {
                model: [["Super + D","Browse applications"], ["Super + E","Open files in Folio"], ["Super + Y","Collect items on the Shelf"], ["Super + ,","Open Control Station"], ["Super + Shift + H","See all shortcuts"]]
                RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Copy { text: parent.modelData[0]; font.family: "monospace"; color: app.accent; Layout.preferredWidth: 220 }
                    Copy { text: parent.modelData[1]; Layout.preferredWidth: 380 }
                }
            }
        }
        ColumnLayout {
            visible: app.step === 2
            Layout.fillWidth: true
            spacing: 20
            Copy { text: "Choose a color palette, adjust displays, or connect an agent account in Control Station. Your desktop choices are stored in your own profile." }
            Copy { text: "For system changes, review /etc/nixos/settings.nix. The installer writes hardware and software choices there." }
            Copy { text: "To revisit these steps, search for Welcome to OniNix in the launcher." }
            C.CheckBox { checked: true; text: "Open Control Station when I finish"; onToggled: app.startSettings = checked }
        }
    }
}
