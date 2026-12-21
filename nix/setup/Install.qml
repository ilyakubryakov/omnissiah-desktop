pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as C
import Quickshell
import Quickshell.Io

ShellRoot {
    Frame {
        id: app
        title: "Install OniNix"
        steps: ["Storage", "Account", "Software", "Review", "Install"]
        heading: ["Where should OniNix live?", "Create your account", "Choose your tools", "Check every change", complete ? "OniNix is installed" : failed ? "Installation stopped" : "Installing OniNix"][step]
        property var inventory: ({})
        property var selected: ({})
        property var plan: ({})
        property var answers: ({})
        property bool prepared: false
        property bool complete: false
        property bool failed: false
        readonly property var excluded: (prepared ? inventory.prepared_excluded : inventory.excluded) || []
        property string status: ""
        readonly property bool encrypted: !prepared && encryption.checked
        readonly property var targets: (prepared ? inventory.roots : inventory.whole) || []
        readonly property var esp: (inventory.efi || []).filter(item => item.disk === selected.disk)
        readonly property string target: selected.path || ""
        readonly property string action: prepared ? "Format " + target : "Erase " + target
        locked: step === 4 && !complete && !failed
        previousLabel: step === 0 ? "Rescan" : step === 4 ? "" : "Back"
        nextLabel: ["Continue", "Continue", "Review plan", "Install OniNix", locked ? "" : "Close"][step]
        destructive: step === 3
        ready: step === 0 ? !!target && (!prepared || (efi.currentIndex >= 0 && formatRoot.checked)) && (!inventory.uncertain || serial.length === 4) :
               step === 1 ? !!name.text.trim() && !!login.text && !!host.text && password.length >= 4 && password.text === repeatPass.text && (!encrypted || (key.length >= 4 && key.text === repeatKey.text)) :
               step === 3 ? !!plan.digest && consent.checked && typed.text === action : true
        function resetSelection() {
            selected = {}
            formatRoot.checked = false
            serial.clear()
            key.clear()
            repeatKey.clear()
            encryption.checked = false
        }
        function submit(task, data) {
            if (busy) return
            busy = true
            error = ""
            worker.launched = false
            worker.task = task
            worker.input = JSON.stringify(data)
            worker.result = null
            worker.exited = false
            worker.drained = false
            worker.stdinEnabled = true
            worker.command = ["/run/wrappers/bin/sudo", "-n", "--", Quickshell.env("ONINIX_INSTALLER"), "--gui", task]
            worker.running = true
            launchCheck.restart()
        }
        function scan() {
            resetSelection()
            inventory = {}
            submit("inventory", {})
        }
        onPrevious: {
            if (step === 0) return scan()
            plan = {}
            answers = {}
            consent.checked = false
            typed.clear()
            step--
        }
        onNext: {
            if (!ready || busy) return
            if (step === 4) { Qt.quit(); return }
            if (step < 2) { step++; return }
            if (step === 2) {
                let features = []
                for (let i=0; i<sets.count; i++) if (sets.itemAt(i).checked) features.push(inventory.features[i][0])
                const a = {mode: prepared ? "prepared" : "whole", encrypt: encrypted, fullname: name.text.trim(), user: login.text,
                           hostname: host.text, timezone: zone.editText, layout: layout.currentText, gpu: graphics.currentText,
                           laptop: laptop.checked, features: features, keep_static_ethernet: wired.checked}
                if (prepared) {
                    a.root_partition = target
                    a.esp_partition = esp[efi.currentIndex].path
                    a.confirm_format_root = formatRoot.checked
                } else a.device = target
                if (inventory.uncertain) a.confirm_serial_tail = serial.text
                answers = a
                submit("plan", {answers:a})
                return
            }
            step = 4
            status = "Checking the disk and network again"
            submit("apply", {answers:answers, digest:plan.digest, password:password.text, luks:encrypted ? key.text : ""})
            password.clear(); repeatPass.clear(); key.clear(); repeatKey.clear()
        }
        Component.onCompleted: scan()
        Timer {
            id: launchCheck
            interval: 3000
            onTriggered: {
                if (!app.busy || worker.launched || worker.exited) return
                worker.input = ""
                worker.stdinEnabled = false
                worker.running = false
                worker.result = {error: "Could not start the installer. Check the live image.", preflight: true}
                worker.exited = true
                worker.drained = true
                worker.finish()
            }
        }
        Process {
            id: worker
            property string task
            property string input
            property var result
            property bool exited
            property bool drained
            property bool launched
            property bool success
            stderr: SplitParser { onRead: line => {} }
            function finish() {
                if (!app.busy || !exited || !drained) return
                app.busy = false
                if (!success || !result || result.error || (task === "apply" && result.installed !== true)) {
                    const message = result?.error || "Installer unavailable. Close other installers and retry from the live ISO."
                    if (task === "apply" && result?.preflight) {
                        app.plan = {}
                        app.answers = {}
                        consent.checked = false
                        typed.clear()
                        app.step = 1
                        app.error = message + " Check your details and re-enter passwords."
                    } else if (task === "apply") { app.failed = true; app.status = message }
                    else app.error = message
                } else if (task === "inventory") {
                    app.inventory = result
                    graphics.currentIndex = result.gpus.indexOf(result.gpu)
                    laptop.checked = result.laptop
                    wired.checked = false
                    zone.currentIndex = result.zones.indexOf("UTC")
                } else if (task === "plan") {
                    app.plan = result
                    app.step = 3
                } else app.complete = result.installed === true
            }
            onStarted: { launched = true; launchCheck.stop(); write(input); input = ""; stdinEnabled = false }
            stdout: StdioCollector {
                waitForEnd: false
                property int offset: 0
                onDataChanged: {
                    if (text.length < offset) offset = 0
                    const end = text.lastIndexOf("\n") + 1
                    if (end > offset) text.slice(offset,end).split("\n").forEach(handle)
                    offset = end
                }
                function handle(line) {
                    if (line.startsWith("oninix: ")) {
                        try { worker.result = JSON.parse(line.slice(8)) } catch (_) {}
                    } else if (line.startsWith("progress: ")) app.status = line.slice(10)
                    else if (line.startsWith("result: error ")) worker.result = {error:line.slice(14)}
                }
                onStreamFinished: { offset = 0; worker.drained = true; worker.finish() }
            }
            onExited: (code, state) => { input = ""; success = code === 0 && state === 0; exited = true; finish() }
        }
        ColumnLayout {
            visible: app.step === 0
            Layout.fillWidth: true
            spacing: 12
            Copy { text: "Start with a backup and an internet connection. Keep the drive connected until installation finishes." }
            RowLayout {
                C.RadioButton { text: "Erase a whole disk"; checked: !app.prepared; onClicked: { app.prepared = false; app.resetSelection() } }
                C.RadioButton { text: "Use prepared partitions"; checked: app.prepared; onClicked: { app.prepared = true; app.resetSelection() } }
            }
            Copy { visible: app.prepared; text: "Select an empty Linux partition (32 GB or larger) and a FAT EFI partition on the same GPT disk. Close GParted before rescanning. The EFI partition stays formatted as it is." }
            Repeater {
                model: app.targets
                C.RadioButton {
                    id: drive
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: Math.max(56, contentItem.implicitHeight + 24)
                    checked: app.target === modelData.path
                    onClicked: { app.resetSelection(); app.selected = modelData }
                    background: Rectangle { radius: 10; color: "#302829"; border.color: drive.checked || drive.visualFocus ? app.accent : "#534544" }
                    indicator: Rectangle {
                        x: 16
                        y: (drive.height - height) / 2
                        width: 18
                        height: 18
                        radius: 9
                        border.color: app.accent
                        color: drive.checked ? app.accent : "transparent"
                    }
                    contentItem: Copy { leftPadding: 44; rightPadding: 12; verticalAlignment: Text.AlignVCenter; text: drive.modelData.label }
                }
            }
            Copy { visible: !app.busy && !app.targets.length; text: "No eligible target. Check the disk or prepare partitions with GParted and rescan." }
            Copy { visible: !!app.excluded.length; text: app.excluded.join("\n"); font.pixelSize: 13 }
            C.ComboBox { id: efi; visible: app.prepared; Layout.fillWidth: true; textRole: "label"; model: app.esp; displayText: count ? currentText : "No suitable EFI partition" }
            C.CheckBox { id: formatRoot; visible: app.prepared && !!app.target; text: "Format " + app.target + " as Btrfs" }
            C.CheckBox { id: encryption; visible: !app.prepared; text: "Encrypt the root partition with LUKS" }
            C.CheckBox { id: wired; visible: !!app.inventory.wired; text: "Keep active static Ethernet settings" }
            Copy { visible: !!app.inventory.uncertain; color: app.danger; text: "Boot disk unknown. The target will be overwritten even if the ISO is on it. Check the disk serial. " + (app.selected.serial || "") }
            C.TextField { id: serial; visible: !!app.inventory.uncertain; placeholderText: "Last four serial characters"; maximumLength: 4; Layout.fillWidth: true }
        }
        GridLayout {
            Layout.fillWidth: true
            visible: app.step === 1
            columns: 2
            rowSpacing: 12
            columnSpacing: 16
            component Field: C.TextField { Layout.fillWidth: true; Layout.preferredWidth: 300; implicitHeight: 42; font.pixelSize: 16 }
            component Secret: Field { echoMode: TextInput.Password; inputMethodHints: Qt.ImhHiddenText | Qt.ImhNoPredictiveText | Qt.ImhSensitiveData }
            Copy { text: "Full name" }
            Copy { text: "Login" }
            Field { id: name; placeholderText: "Alex Morgan" }
            Field { id: login; placeholderText: "alex" }
            Copy { text: "Computer name" }
            Copy { text: "Time zone" }
            Field { id: host; text: "oninix" }
            C.ComboBox { id: zone; editable: true; model: app.inventory.zones || []; Layout.fillWidth: true }
            Copy { text: "Keyboard layout" }
            Copy { text: "Graphics driver" }
            C.ComboBox { id: layout; model: app.inventory.layouts || []; Layout.fillWidth: true }
            C.ComboBox { id: graphics; model: app.inventory.gpus || []; Layout.fillWidth: true }
            Copy { text: "Password (4+ characters)" }
            Copy { text: "Confirm password"; color: repeatPass.length && password.text !== repeatPass.text ? app.danger : app.paper }
            Secret { id: password }
            Secret { id: repeatPass }
            Copy { visible: app.encrypted; text: "Disk passphrase (4+ characters)" }
            Copy { visible: app.encrypted; text: "Confirm passphrase"; color: repeatKey.length && key.text !== repeatKey.text ? app.danger : app.paper }
            Secret { id: key; visible: app.encrypted }
            Secret { id: repeatKey; visible: app.encrypted }
            C.CheckBox { id: laptop; text: "Enable laptop power controls"; Layout.columnSpan: 2 }
        }
        ColumnLayout {
            visible: app.step === 2
            Layout.fillWidth: true
            spacing: 12
            Copy { text: "The desktop is included. Each optional set adds downloads. You can change these choices later in settings.nix." }
            Repeater {
                id: sets
                model: app.inventory.features || []
                C.CheckBox {
                    required property var modelData
                    text: modelData[1]
                    checked: modelData[0] === "coding"
                    Layout.fillWidth: true
                    implicitHeight: 48
                    font.pixelSize: 16
                    background: Rectangle { radius: 8; color: "#302829"; border.color: parent.visualFocus || parent.checked ? app.accent : "#514343" }
                }
            }
            Copy { text: "AI includes system-wide instructions for coding agents. Connect your own accounts after sign-in."; font.pixelSize: 14 }
        }
        ColumnLayout {
            visible: app.step === 3
            Layout.fillWidth: true
            Copy { color: app.accent; font.bold: true; text: app.plan.description || "" }
            Copy { text: [app.answers.fullname, login.text + "@" + host.text, app.answers.timezone, app.answers.layout, app.answers.gpu, laptop.checked ? "laptop" : "desktop", wired.checked ? "static Ethernet" : "automatic network", (app.answers.features || []).join(", ") || "base only"].join("  ·  ") }
            Copy { text: (app.plan.lines || []).join("\n"); font.pixelSize: 15 }
            Copy { text: "Plan ID  " + (app.plan.digest || ""); font.family: "monospace"; font.pixelSize: 13 }
            C.CheckBox { id: consent; text: "I understand this permanently overwrites " + app.target }
            Copy { text: "Type “" + app.action + "” to unlock installation."; color: app.danger }
            C.TextField { id: typed; Layout.fillWidth: true; implicitHeight: 40; selectByMouse: true }
        }
        ColumnLayout {
            visible: app.step === 4
            Layout.fillWidth: true
            spacing: 18
            C.ProgressBar { visible: app.locked; indeterminate: app.locked; Layout.fillWidth: true }
            C.TextArea {
                visible: app.failed
                Layout.fillWidth: true
                color: app.danger
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                text: app.status
            }
            Copy { visible: !app.failed; color: app.paper; text: app.complete ? "Shut down, remove the installation medium and start the machine. Sign in with your new account." : app.status }
            Copy { visible: app.locked; text: "Leave this window open and keep the computer connected to power and the network." }
            Copy { visible: app.failed; text: "Check the drive before retrying. If only the boot loader failed, restart from the live image to release the mounts, unlock encrypted storage if needed, then run the repair command above. Do not format again." }
        }
    }
}
