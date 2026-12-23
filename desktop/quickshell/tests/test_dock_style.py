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

    def test_inherited_widget_baseline_preserves_tools_and_detects_conflicts(self):
        before = dict(widgets=["controls", "oninixtoday"], extras=True, placement="mirror",
                      screens="main", tint="wallpaper", opacity=88, radius=18, width=264,
                      island="pill", align="center", dockPosition="bottom", dockVisibility="always",
                      dockIconSize=40, dockMagnify="off")
        after = before | dict(widgets=["clock"], extras=False)
        appearance.appearance_action(["layout", "lagoon"])
        appearance.appearance_action(["lagoon", json.dumps(before)])
        def update(snapshot):
            appearance.appearance_action(["lagoon", "lagoon", "widgets,extras",
                                          json.dumps(after), json.dumps(snapshot)])
        with self.assertRaisesRegex(ValueError, "Desktop widgets changed"):
            update(before | dict(widgets=[]))
        update(before)
        self.assertEqual(self.shell_config()["lagoon"]["widgets"], ["clock"])
        self.assertFalse(self.shell_config()["lagoon"]["extras"])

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

    def test_dock_grouping_validates_and_persists_across_styles(self):
        for mode in ("grouped", "terminals", "window"):
            appearance.appearance_action(["layout", "omarchy"])
            appearance.appearance_action(["dock-grouping", mode])
            self.assertEqual(self.shell_config()["dockGrouping"], mode)
        appearance.appearance_action(["layout", "classic"])
        self.assertEqual(self.shell_config()["dockGrouping"], "window")
        for bad in (["dock-grouping"], ["dock-grouping", "split"], ["dock-grouping", "terminals", "extra"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                appearance.appearance_action(bad)
        self.assertEqual(self.shell_config()["dockGrouping"], "window")
        draft = dict(widgets=["clock"], cards={}, extras=True, placement="corners",
                     screens="main", tint="wallpaper", opacity=84, radius=22, width=264,
                     island="notch", align="center", dockPosition="bottom", dockVisibility="smart",
                     dockIconSize=40, dockMagnify="subtle", dockGrouping="terminals")
        appearance.appearance_action(["layout", "lagoon"])
        appearance.appearance_action(["lagoon", "lagoon", "dockGrouping", json.dumps(draft),
                                      json.dumps(draft | {"dockGrouping": "grouped"})])
        self.assertEqual(self.shell_config()["lagoon"]["dockGrouping"], "terminals")
        self.assertEqual(self.shell_config()["dockGrouping"], "window")
        with self.assertRaises(ValueError):
            appearance.appearance_action(["lagoon", json.dumps(draft | {"dockGrouping": "split"})])

    def test_lagoon_dock_and_per_style_desktop_widgets_stay_independent(self):
        appearance.appearance_action(["layout", "omarchy"])
        appearance.appearance_action(["dock-position", "left"])
        appearance.appearance_action(["dock-icon-size", "48"])
        appearance.appearance_action(["dock-radius", "16"])
        appearance.appearance_action(["layout", "lagoon"])
        draft = {
            "widgets": ["controls", "calendar", "oninixtoday"],
            "cards": {"weather": {"size": "small", "anchor": 2, "surface": "tinted", "opacity": 80, "radius": 18}},
            "extras": True,
            "placement": "mirror", "screens": "all", "tint": "accent", "opacity": 88, "radius": 24,
            "frame": "glass", "controlShape": "discs", "width": 280, "island": "pill", "align": "left",
            "face": "music", "start": "widgets", "dockPosition": "right", "dockVisibility": "always",
            "dockIconSize": 44, "dockMagnify": "smooth", "dockGrouping": "terminals", "dockRadius": 20,
        }
        appearance.appearance_action(["lagoon", json.dumps(draft)])
        cfg = self.shell_config()
        self.assertEqual(cfg["layout"], "lagoon")
        self.assertEqual(cfg["dockPosition"], "left", "Omarchy dock position untouched")
        self.assertEqual(cfg["dockIconSize"], 48, "Omarchy dock size untouched")
        self.assertEqual(cfg["lagoon"]["dockPosition"], "right")
        self.assertEqual(cfg["lagoon"]["dockRadius"], 20)
        self.assertEqual(cfg["lagoon"]["widgets"], ["controls", "calendar", "oninixtoday"])

        # Saving another style's desktopWidgets while on lagoon is rejected cleanly
        classic_widgets = dict(draft, widgets=["clock", "weather"])
        with self.assertRaises(ValueError):
            appearance.appearance_action(["lagoon", "classic", json.dumps(classic_widgets)])
        # Switching to classic lets classic store its own desktopWidgets without clobbering lagoon
        appearance.appearance_action(["layout", "classic"])
        appearance.appearance_action(["lagoon", "classic", json.dumps(classic_widgets)])
        cfg = self.shell_config()
        self.assertEqual(cfg["desktopWidgets"]["classic"]["widgets"], ["clock", "weather"])
        self.assertEqual(cfg["lagoon"]["widgets"], ["controls", "calendar", "oninixtoday"])

        # Reject private/unknown widget IDs
        with self.assertRaises(ValueError):
            appearance.appearance_action(["lagoon", json.dumps(draft | {"widgets": ["stationphotos"]})])
