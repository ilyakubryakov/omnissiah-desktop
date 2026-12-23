import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

DESKTOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DESKTOP / "lib"))

import oninix_shell


class ShellPreferencesWidgetTest(unittest.TestCase):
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

    def read_prefs(self):
        return json.loads((self.tmp / "state/theme/control-center.json").read_text())

    def test_hub_pins_survive_legacy_layout_and_round_trip(self):
        for pins in ([], ["resources"]):
            plain = oninix_shell.normalize_preferences({"hubPins": pins})
            self.assertTrue(plain["hubFollowAi"])
            self.assertEqual(plain["hubPins"], pins)
            for follow in (None, False, True):
                data = {"hubPins": pins, "widgetLayouts": {"omarchy": {"modes": {"care": "hidden"}}}}
                if follow is not None:
                    data["hubFollowAi"] = follow
                saved = oninix_shell.normalize_preferences(data)
                self.assertEqual(saved["hubPins"], pins)
                self.assertEqual(saved["hubFollowAi"], follow is True)
                again = oninix_shell.normalize_preferences(saved)
                self.assertEqual(again["hubPins"], pins)
                self.assertEqual(again["hubFollowAi"], follow is True)

    def test_custom_widget_create_edit_and_delete(self):
        wid = oninix_shell.save_widget(oninix_shell.preferences(), {
            "id": "",
            "spec": {
                "name": "CPU Heat",
                "icon": "thermometer",
                "source": "temperature",
                "view": "trend",
                "target": "both",
                "threshold": 88,
            },
        })
        self.assertTrue(wid.startswith("w_"))
        prefs = self.read_prefs()
        self.assertEqual(prefs["widgetLibrary"][wid]["name"], "CPU Heat")
        self.assertEqual(prefs["widgetLibrary"][wid]["threshold"], 88)

        # Save desktop card geometry and lock for custom widget
        oninix_shell.dispatch(["desktop-card-layout", json.dumps({
            "id": wid,
            "geometry": {"x": 40, "y": 50, "width": 280, "height": 140},
        })])
        oninix_shell.dispatch(["desktop-card-layout", json.dumps({
            "id": wid,
            "locked": False,
        })])
        self.assertEqual(self.read_prefs()["desktopCardLayouts"][wid]["locked"], False)
        self.assertEqual(self.read_prefs()["desktopCardLayouts"][wid]["geometry"]["width"], 280)

        # Update custom widget
        oninix_shell.save_widget(oninix_shell.preferences(), {
            "id": wid,
            "spec": {
                "name": "Core Temp",
                "icon": "gear-bolt",
                "source": "temperature",
                "view": "meter",
                "target": "panel",
                "threshold": 92,
            },
        })
        self.assertEqual(self.read_prefs()["widgetLibrary"][wid]["name"], "Core Temp")

        # Delete custom widget removes all references including desktopCardLayouts
        oninix_shell.save_widget(oninix_shell.preferences(), {"id": wid, "spec": None})
        prefs = self.read_prefs()
        self.assertNotIn(wid, prefs["widgetLibrary"])
        self.assertNotIn(wid, prefs["desktopCardLayouts"])

    def test_builtin_override_reset_and_protected_rejection(self):
        oninix_shell.save_widget(oninix_shell.preferences(), {
            "id": "weather",
            "spec": {
                "name": "Local Sky", "icon": "cloud", "source": "native",
                "view": "value", "target": "panel", "threshold": None,
            },
        })
        self.assertEqual(self.read_prefs()["widgetLibrary"]["weather"]["name"], "Local Sky")

        oninix_shell.save_widget(oninix_shell.preferences(), {"id": "weather", "spec": None})
        self.assertNotIn("weather", self.read_prefs()["widgetLibrary"])

        for protected in ("recording", "microphone", "controls"):
            with self.assertRaises(ValueError):
                oninix_shell.save_widget(oninix_shell.preferences(), {
                    "id": protected,
                    "spec": {
                        "name": "Blocked", "icon": "star", "source": "native",
                        "view": "value", "target": "panel", "threshold": None,
                    },
                })

    def test_validation_rejects_private_or_hostile_specs(self):
        for bad in (
            {"name": "<script>", "icon": "cpu", "source": "cpu", "view": "value", "target": "panel", "threshold": 90},
            {"name": "Bad Source", "icon": "cpu", "source": "clusters", "view": "value", "target": "panel", "threshold": 1},
            {"name": "Bad Backups", "icon": "cpu", "source": "backups", "view": "value", "target": "panel", "threshold": 1},
            {"name": "Bad Icon", "icon": "file:///etc/passwd", "source": "cpu", "view": "value", "target": "panel", "threshold": 90},
            {"name": "Bad View", "icon": "cpu", "source": "cpu", "view": "qml", "target": "panel", "threshold": 90},
            {"name": "Out Of Range", "icon": "cpu", "source": "temperature", "view": "value", "target": "panel", "threshold": 999},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                oninix_shell.save_widget(oninix_shell.preferences(), {"id": "", "spec": bad})

    def test_widget_layout_per_style_and_named_groups(self):
        wid = oninix_shell.save_widget(oninix_shell.preferences(), {
            "id": "",
            "spec": {
                "name": "RAM", "icon": "memory", "source": "memory",
                "view": "value", "target": "panel", "threshold": 90,
            },
        })
        # widget_layout sanitizes invalid/protected entries
        sanitized = oninix_shell.widget_layout({
            "order": [wid, "weather", "network", "unknown"],
            "modes": {"weather": "compact", "controls": "hidden", wid: "expanded"},
            "pins": [wid, "controls"],
            "groups": {"weather": "g1", "network": "g1", "recording": "g1"},
            "names": {"g1": "Status"},
            "icons": {"g1": "cloud"},
        }, oninix_shell.preferences()["widgetLibrary"])
        self.assertEqual(sanitized["order"], [wid, "weather", "network"])
        self.assertEqual(sanitized["modes"], {"weather": "compact", wid: "expanded"})
        self.assertEqual(sanitized["groups"], {"weather": "g1", "network": "g1"})

        oninix_shell.dispatch(["widget-layout", json.dumps({"style": "omarchy", "spec": sanitized})])
        layout = self.read_prefs()["widgetLayouts"]["omarchy"]
        self.assertEqual(layout["order"], [wid, "weather", "network"])
        self.assertEqual(layout["modes"], {"weather": "compact", wid: "expanded"})
        self.assertEqual(layout["pins"], [wid, "controls"])
        self.assertEqual(layout["groups"], {"weather": "g1", "network": "g1"})
        self.assertEqual(layout["names"], {"g1": "Status"})
        self.assertEqual(layout["icons"], {"g1": "cloud"})

        # Reset clears the style layout
        oninix_shell.dispatch(["widget-layout", json.dumps({"style": "omarchy", "spec": None})])
        self.assertNotIn("omarchy", self.read_prefs().get("widgetLayouts", {}))


if __name__ == "__main__":
    unittest.main()
