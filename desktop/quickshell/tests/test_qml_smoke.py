import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SINGLETON = re.compile(r"^\s*pragma Singleton\s*$", re.MULTILINE)
LAYER_BINDING = re.compile(r"^\s*WlrLayershell\.[^\n]+\n", re.MULTILINE)

OFFSCREEN_PANEL = """import QtQuick
import Quickshell
FloatingWindow {
    property int exclusiveZone
    property int exclusionMode
    property bool focusable
    property PanelAnchors anchors: PanelAnchors {}
    property PanelMargins margins: PanelMargins {}
    component PanelAnchors: QtObject {
        property bool top
        property bool bottom
        property bool left
        property bool right
    }
    component PanelMargins: QtObject {
        property int top
        property int bottom
        property int left
        property int right
    }
}
"""

PANEL_FIXTURE = """import QtQuick
import Quickshell
import "bar"
ShellRoot {
    ColorPicker { id: picker }
    ScreenshotToast { id: screenshot; durationMs: 2000 }
    Variants {
        id: beos
        model: ShellLayout.isBeos ? Quickshell.screens : []
        BeosDeskbar {}
    }
    Variants {
        id: plasma
        model: ShellLayout.isPlasma ? Quickshell.screens : []
        PlasmaPanel {}
    }
    Timer {
        interval: 60
        running: true
        repeat: true
        property bool opened: false
        property bool clamped: false
        onTriggered: {
            if (!ShellLayout.loaded) return
            const panels = ShellLayout.isBeos ? beos.instances : plasma.instances
            if (!panels.length) return
            if (!opened) {
                const output = Quickshell.screens[0].name
                const shot = Quickshell.env("XDG_RUNTIME_DIR") + "/oninix-shot-preview/demo.png"
                screenshot.showShot(shot, "", output)
                picker.monitorsByName = { [output]: {
                    imgWidth: 32, imgHeight: 32, image: Qt.resolvedUrl("assets/mechanicus.png")
                } }
                picker.queryPixel(output, 40, 4)
                clamped = picker.px === 31 && picker.py === 4
                picker.sampledHex = "#abcdef"
                picker.active = true
                DesktopData.shelfToggleRequested()
                opened = true
                return
            }
            const panel = panels[0]
            console.log("STYLE_SMOKE", ShellLayout.layout, panel.edge, panel.popupOpen)
            console.log("CAPTURE_SMOKE", screenshot.visible, picker.active, clamped)
            Qt.quit()
        }
    }
}
"""

class QmlSmokeTest(unittest.TestCase):
    def missing_metadata(self):
        message = "Qt and Quickshell type metadata required"
        if os.environ.get("ONINIX_REQUIRE_QML_SMOKE") == "1":
            self.fail(message)
        self.skipTest(message)

    def test_qml_parses_and_resolves_imports(self):
        lint, shell = shutil.which("qmllint"), shutil.which("quickshell")
        if not (lint and shell):
            self.missing_metadata()
        imports = [Path(command).resolve().parents[1] / "lib/qt-6/qml" for command in (lint, shell)]
        if not (imports[0] / "QtQuick/qmldir").is_file() or not (imports[1] / "Quickshell/qmldir").is_file():
            self.missing_metadata()
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "quickshell"
            shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns("assets", "tests"))
            files = sorted(source.rglob("*.qml"))
            for directory in {p.parent for p in files}:
                if (directory / "qmldir").exists():
                    continue
                lines = []
                for path in (p for p in files if p.parent == directory and p.name not in {"shell.qml", "restart-cover.qml"}):
                    kind = "singleton " if SINGLETON.search(path.read_text()) else ""
                    lines.append(f"{kind}{path.stem} {path.name}\n")
                (directory / "qmldir").write_text("".join(lines))
            command = [lint, "--silent", "--json", "-", "--import", "error", "--read-only-property", "error"]
            command += [arg for path in imports for arg in ("-I", str(path))]
            # Linting the entire shell in one pass can exceed 40 s on shared CI runners.
            result = subprocess.run(command + list(map(str, files)), text=True, capture_output=True, timeout=180)
            report = json.loads(result.stdout)
            self.assertEqual(len(report["files"]), len(files))
            failures = []
            for file in report["files"]:
                path = Path(file["filename"])
                source_utf16 = path.read_text().encode("utf-16-le")
                for issue in file["warnings"]:
                    message = issue["message"]
                    if issue["id"] in {"unqualified", "unresolved-type"}:
                        start = issue.get("charOffset", 0) * 2
                        length = issue.get("length", 0) * 2
                        name = source_utf16[start:start + length].decode("utf-16-le", errors="replace")
                        if re.fullmatch(r"[A-Z][A-Za-z0-9_]*", name):
                            message = f"Unresolved QML singleton or type {name}: {message}"
                        else:
                            continue
                    elif issue["type"] not in {"critical", "error"} and issue["id"] != "syntax":
                        continue
                    failures.append(f"{path.relative_to(source)}:{issue.get('line', '?')}: {message}")
            self.assertEqual(failures, [])
            self.assertEqual(result.returncode, 0, result.stderr)
            scripts = sorted(source.rglob("*.js"))
            if scripts:
                result = subprocess.run([lint, "--silent", "--json", "-", *map(str, scripts)],
                                        text=True, capture_output=True, timeout=40)
                report = json.loads(result.stdout)
                failures = [
                    f"{Path(file['filename']).relative_to(source)}:{issue.get('line', '?')}: {issue['message']}"
                    for file in report["files"] for issue in file["warnings"] if issue["id"] == "syntax"
                ]
                self.assertEqual(failures, [])

    def test_single_panel_styles_open_shelf_from_variants(self):
        shell = shutil.which("quickshell")
        if not shell:
            self.missing_metadata()
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            source = home / "quickshell"
            shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns("tests"))
            panels = set()
            for path in source.rglob("*.qml"):
                data = path.read_text()
                if "PanelWindow {" in data:
                    path.write_text(LAYER_BINDING.sub("", data.replace("PanelWindow {", "OffscreenPanel {")))
                    panels.add(path.parent)
            for directory in panels:
                (directory / "OffscreenPanel.qml").write_text(OFFSCREEN_PANEL)
            fixture = source / "smoke.qml"
            fixture.write_text(PANEL_FIXTURE)
            runtime = home / "run"
            runtime.mkdir(mode=0o700)
            previews = runtime / "oninix-shot-preview"
            previews.mkdir()
            shutil.copyfile(source / "assets/mechanicus.png", previews / "demo.png")
            settings = home / "state/theme/shell.json"
            settings.parent.mkdir(parents=True)
            no_bus = f"unix:path={runtime / 'unused'}"
            env = dict(HOME=tmp, USER="demo", PATH=tmp, LANG="C.UTF-8", TZ="Europe/Berlin",
                       XDG_RUNTIME_DIR=str(runtime), XDG_CACHE_HOME=str(home / "cache"),
                       XDG_CONFIG_HOME=str(home / "config"), XDG_STATE_HOME=str(settings.parents[1]),
                       QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                       DBUS_SESSION_BUS_ADDRESS=no_bus, DBUS_SYSTEM_BUS_ADDRESS=no_bus,
                       PIPEWIRE_RUNTIME_DIR=str(runtime))
            for layout, edge, overrides in (
                ("beos", "right", {"beosReplicants": ["pulse"]}),
                ("plasma", "left", {"plasmaEdge": "left", "plasmaTrayInline": []}),
            ):
                with self.subTest(layout=layout):
                    settings.write_text(json.dumps({"layout": layout, **overrides}))
                    result = subprocess.run([shell, "--no-color", "-p", str(fixture)], env=env,
                                            text=True, capture_output=True, timeout=10)
                    output = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 0, output)
                    self.assertIn(f"STYLE_SMOKE {layout} {edge} true", output)
                    self.assertIn("CAPTURE_SMOKE true true true", output)
                    self.assertNotRegex(output, r"(?:TypeError|ReferenceError|Binding loop|Required property|Unable to assign)")

    def test_lagoon_and_widget_editors_instantiate_offscreen(self):
        shell = shutil.which("quickshell")
        if not shell:
            self.missing_metadata()
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            source = home / "quickshell"
            shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns("tests"))
            panels = set()
            for path in source.rglob("*.qml"):
                data = path.read_text()
                if "PanelWindow {" in data:
                    path.write_text(LAYER_BINDING.sub("", data.replace("PanelWindow {", "OffscreenPanel {")))
                    panels.add(path.parent)
            for directory in panels:
                (directory / "OffscreenPanel.qml").write_text(OFFSCREEN_PANEL)
            fixture = source / "smoke_lagoon.qml"
            fixture.write_text("""import QtQuick
import Quickshell
import "bar"
ShellRoot {
    CalData { id: agenda }
    WidgetGenerator { id: generator }
    Variants {
        id: islands
        model: ShellLayout.isLagoon ? Quickshell.screens : []
        LagoonIsland { cal: agenda }
    }
    Variants {
        id: desktopWidgets
        model: ShellLayout.isLagoon ? Quickshell.screens : []
        LagoonWidgets { cal: agenda; captureDesktop: false }
    }
    FloatingWindow {
        visible: true
        width: 960
        height: 760
        Column {
            width: parent.width
            WidgetEditor { width: parent.width }
            WidgetLibrary { width: parent.width }
            DesktopWidgetSettings { width: parent.width; cal: agenda }
            IslandSettings { width: parent.width }
        }
    }
    Timer {
        interval: 80
        running: true
        repeat: true
        property bool attempted: false
        onTriggered: {
            if (!ShellLayout.loaded || !islands.instances.length || !desktopWidgets.instances.length) return
            if (!attempted) {
                console.log("LAGOON_SMOKE", ShellLayout.layout, islands.instances.length, desktopWidgets.instances.length)
                attempted = true
                // The fixture PATH is empty. Failed starts must release both editors.
                generator.generate("sample", "", {})
                ShellLayout.change(["layout", "classic"])
                return
            }
            if (generator.busy || ShellLayout.busy || ShellLayout.changingStyle) return
            console.log("FAILED_START_RELEASED", !!generator.error, !!ShellLayout.error)
            Qt.quit()
        }
    }
}
""")
            runtime = home / "run"
            runtime.mkdir(mode=0o700)
            settings = home / "state/theme/shell.json"
            settings.parent.mkdir(parents=True)
            settings.write_text(json.dumps({"layout": "lagoon"}))
            no_bus = f"unix:path={runtime / 'unused'}"
            env = dict(HOME=tmp, USER="demo", PATH=tmp, LANG="C.UTF-8", TZ="Europe/Berlin",
                       XDG_RUNTIME_DIR=str(runtime), XDG_CACHE_HOME=str(home / "cache"),
                       XDG_CONFIG_HOME=str(home / "config"), XDG_STATE_HOME=str(settings.parents[1]),
                       QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                       DBUS_SESSION_BUS_ADDRESS=no_bus, DBUS_SYSTEM_BUS_ADDRESS=no_bus,
                       PIPEWIRE_RUNTIME_DIR=str(runtime))
            result = subprocess.run([shell, "--no-color", "-p", str(fixture)], env=env,
                                    text=True, capture_output=True, timeout=12)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.assertIn("LAGOON_SMOKE lagoon 1 1", output)
            self.assertIn("FAILED_START_RELEASED true true", output)
            self.assertNotRegex(output, r"(?:TypeError|ReferenceError|Binding loop|Required property|Unable to assign)")

if __name__ == "__main__":
    unittest.main()
