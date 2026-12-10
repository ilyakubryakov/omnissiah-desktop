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
            result = subprocess.run(command + list(map(str, files)), text=True, capture_output=True, timeout=40)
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
                    elif issue["type"] != "error" and issue["id"] != "syntax":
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

if __name__ == "__main__":
    unittest.main()
