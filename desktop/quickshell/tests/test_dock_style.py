import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

DESKTOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DESKTOP / "lib"))

import oninix_power
from oninix_desktop import appearance, common

class DockStyleTest(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.state = Path(state.name)
        env = patch.dict(os.environ, {
            "HOME": state.name,
            "XDG_CONFIG_HOME": str(self.state / "config"),
            "XDG_STATE_HOME": state.name,
            "XDG_RUNTIME_DIR": str(self.state / "run"),
            "HYPRLAND_INSTANCE_SIGNATURE": "",
        })
        env.start()
        self.addCleanup(env.stop)
        helper = patch.object(common, "run", return_value=b"ok")
        helper.start()
        self.addCleanup(helper.stop)

    def shell_config(self):
        return json.loads((self.state / "theme/shell.json").read_text())

    def test_style_changes_preserve_panel_preferences(self):
        if not {"beos", "plasma"}.issubset(getattr(appearance, "VALID_LAYOUTS", ())):
            self.skipTest("Requires the v0.4.2 appearance helper from p042-scripts")
        for action in (
            ["panel-width", "97"], ["layout", "omarchy"], ["dock-position", "left"],
            ["layout", "beos"], ["beos-edge", "top"], ["beos-replicants", "pulse,shelf"],
            ["layout", "plasma"], ["plasma-height", "52"], ["plasma-tray-inline", "network,shelf"],
            ["layout", "classic"],
        ):
            appearance.appearance_action(action)
        config = self.shell_config()
        self.assertEqual(config["layout"], "classic")
        self.assertEqual(config["panelWidth"], 97)
        self.assertEqual(config["dockPosition"], "left")
        self.assertEqual(config["beosEdge"], "top")
        self.assertEqual(config["beosReplicants"], ["pulse", "shelf"])
        self.assertEqual(config["plasmaHeight"], 52)
        self.assertEqual(config["plasmaTrayInline"], ["network", "shelf"])

    def test_env_effects_default_survives_unrelated_desktop_changes(self):
        with patch.dict(os.environ, {"ONINIX_HYPR_EFFECTS": "haiku"}):
            self.assertEqual(appearance.desktop_preferences()["effects"], "haiku")
            self.assertEqual(oninix_power._desktop_blur_pref(), ["haiku", False])
            appearance.appearance_action(["desktop", "gap", "4"])
            stored = (self.state / "theme/desktop.conf").read_text().splitlines()
            self.assertIn("gap=4", stored)
            self.assertFalse(any(line.startswith("effects=") for line in stored))
            self.assertEqual(appearance.desktop_preferences()["effects"], "haiku")
            appearance.appearance_action(["desktop", "effects", "classic"])
            appearance.appearance_action(["desktop", "gap", "6"])
            self.assertIn("effects=classic", (self.state / "theme/desktop.conf").read_text().splitlines())
            self.assertEqual(appearance.desktop_preferences()["effects"], "classic")
        with patch.dict(os.environ, {"ONINIX_HYPR_EFFECTS": "bogus"}):
            (self.state / "theme/desktop.conf").unlink()
            self.assertEqual(appearance.desktop_preferences()["effects"], "classic")

    def test_env_style_default_is_not_overwritten_by_unrelated_settings(self):
        for style in ("beos", "plasma"):
            with self.subTest(style=style), patch.dict(os.environ, {"ONINIX_DESKTOP_STYLE": style}):
                target = self.state / "theme/shell.json"
                target.unlink(missing_ok=True)
                appearance.appearance_action(["panel-height", "40"])
                self.assertNotIn("layout", self.shell_config())
                target.write_text(json.dumps({"layout": "bogus", "panelHeight": 40}))
                appearance.appearance_action(["panel-width", "90"])
                self.assertEqual(self.shell_config()["layout"], style)
                appearance.appearance_action(["layout", "classic"])
                appearance.appearance_action(["panel-height", "44"])
                self.assertEqual(self.shell_config()["layout"], "classic")

    def test_haiku_and_breeze_effects_control_ac_blur(self):
        if not {"beos", "plasma"}.issubset(getattr(appearance, "VALID_LAYOUTS", ())):
            self.skipTest("Requires the v0.4.2 effects helpers from p042-scripts")
        appearance.appearance_action(["desktop", "effects", "haiku"])
        self.assertEqual(oninix_power._desktop_blur_pref(), ["haiku", False])
        self.assertFalse(oninix_power._wanted_ac_blur(True, before=["classic", True]))
        appearance.appearance_action(["desktop", "effects", "breeze"])
        self.assertEqual(oninix_power._desktop_blur_pref(), ["breeze", True])
        self.assertTrue(oninix_power._wanted_ac_blur(False, before=["haiku", False]))
