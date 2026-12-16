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

    def test_haiku_and_breeze_effects_control_ac_blur(self):
        if not {"beos", "plasma"}.issubset(getattr(appearance, "VALID_LAYOUTS", ())):
            self.skipTest("Requires the v0.4.2 effects helpers from p042-scripts")
        appearance.appearance_action(["desktop", "effects", "haiku"])
        self.assertEqual(oninix_power._desktop_blur_pref(), ["haiku", False])
        self.assertFalse(oninix_power._wanted_ac_blur(True, before=["classic", True]))
        appearance.appearance_action(["desktop", "effects", "breeze"])
        self.assertEqual(oninix_power._desktop_blur_pref(), ["breeze", True])
        self.assertTrue(oninix_power._wanted_ac_blur(False, before=["haiku", False]))
