import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

DESKTOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DESKTOP / "lib"))

from oninix_desktop import widgets


class WidgetGenerationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        env = patch.dict(os.environ, {
            "HOME": tmp.name,
            "XDG_CONFIG_HOME": str(self.tmp / "config"),
            "XDG_STATE_HOME": str(self.tmp / "state"),
            "XDG_RUNTIME_DIR": str(self.tmp / "run"),
        })
        env.start()
        self.addCleanup(env.stop)

    def test_valid_local_draft_and_zero_writes(self):
        proposal = {
            "name": "CPU Heat",
            "icon": "thermometer",
            "source": "temperature",
            "view": "trend",
            "target": "both",
            "threshold": 90,
        }
        with patch.object(widgets, "local", return_value=json.dumps(proposal)):
            result = widgets.generate({
                "prompt": "Show CPU temp as a trend and alert at 90",
                "id": "",
                "provider": "local",
                "spec": {"name": "CPU", "icon": "cpu", "source": "cpu", "view": "value", "target": "panel", "threshold": None},
            })
        self.assertEqual(result["draft"], proposal)
        self.assertFalse((self.tmp / "state/theme/control-center.json").exists(), "generate never writes preferences")

    def test_builtin_draft_rejects_changing_locked_fields(self):
        good = {
            "name": "Sky", "icon": "cloud", "source": "native",
            "view": "value", "target": "panel", "threshold": None,
        }
        base = {
            "name": "Weather", "icon": "auto", "source": "native",
            "view": "value", "target": "panel", "threshold": None,
        }
        with patch.object(widgets, "local", return_value=json.dumps(good)):
            result = widgets.generate({"prompt": "Rename to Sky", "id": "weather", "provider": "local", "spec": base})
        self.assertEqual(result["draft"]["name"], "Sky")

        tampered = dict(good, source="temperature", target="desktop")
        with patch.object(widgets, "local", return_value=json.dumps(tampered)):
            with self.assertRaises(ValueError):
                widgets.generate({"prompt": "Tamper", "id": "weather", "provider": "local", "spec": base})

    def test_malformed_hostile_unchanged_and_duplicate_json_rejected(self):
        spec = {"name": "CPU", "icon": "cpu", "source": "cpu", "view": "value", "target": "panel", "threshold": None}
        for bad_reply in (
            "not json at all",
            "{}",
            json.dumps(spec),
            '{"name":"a","name":"b","icon":"cpu","source":"cpu","view":"value","target":"panel","threshold":null}',
            '{"name":"<qml>","icon":"cpu","source":"cpu","view":"value","target":"panel","threshold":null}',
            '{"name":"Bad","icon":"cpu","source":"clusters","view":"value","target":"panel","threshold":1}',
            '{"name":"Bad","icon":"cpu","source":"cpu","view":"exec","target":"panel","threshold":90}',
        ):
            with self.subTest(bad_reply=bad_reply), \
                 patch.object(widgets, "local", return_value=bad_reply):
                with self.assertRaises(ValueError):
                    widgets.generate({"prompt": "make widget", "id": "", "provider": "local", "spec": spec})

    def test_offline_local_never_falls_back_to_cloud(self):
        spec = {"name": "CPU", "icon": "cpu", "source": "cpu", "view": "value", "target": "panel", "threshold": None}
        with patch.object(widgets, "local", side_effect=OSError("connection refused")), \
             patch.object(widgets, "claude", side_effect=AssertionError("must never fall back to cloud")):
            with self.assertRaisesRegex(ValueError, "Model unavailable"):
                widgets.read_draft(io.BytesIO(json.dumps({
                    "prompt": "Show memory",
                    "id": "",
                    "provider": "local",
                    "spec": spec,
                }).encode()))

    def test_invalid_provider_and_empty_prompt_rejected(self):
        spec = {"name": "CPU", "icon": "cpu", "source": "cpu", "view": "value", "target": "panel", "threshold": None}
        for payload in (
            {"prompt": "   ", "id": "", "provider": "local", "spec": spec},
            {"prompt": "Show CPU", "id": "", "provider": "openai", "spec": spec},
            {"prompt": "Show CPU", "id": "controls", "provider": "local", "spec": spec},
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                widgets.read_draft(io.BytesIO(json.dumps(payload).encode()))


if __name__ == "__main__":
    unittest.main()
