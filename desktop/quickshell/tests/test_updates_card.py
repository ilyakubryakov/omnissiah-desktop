from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
CARD = (ROOT / "bar" / "UpdatesCard.qml").read_text()
DATA = (ROOT / "shared" / "UpdatesData.qml").read_text()


class UpdatesCardTests(unittest.TestCase):
    def test_update_button_starts_the_update_itself(self):
        button = re.search(r"UiButton\s*\{(?:(?!UiButton\s*\{).)*?text:\s*root\.updates\.sessionOpen.*?\n    \}", CARD, re.S)
        self.assertIsNotNone(button)
        self.assertRegex(button[0], r"onClicked:\s*\{[^}]*root\.updates\.launch\(\)")

    def test_launch_runs_the_maintenance_helper(self):
        self.assertRegex(DATA, r'launchProcess\.command\s*=\s*\[helper,\s*"launch"')
        self.assertRegex(DATA, r"function launch\(\)")

    def test_an_unverified_state_is_visible_and_actionable(self):
        self.assertIn('level === "unverified"', CARD)
        self.assertIn("Cannot tell if this is up to date", CARD)
        self.assertIn("Rebuild to be sure", CARD)
        chip = (ROOT / "bar" / "BarSystem.qml").read_text()
        self.assertIn("level === 'unverified'", chip)

    def test_an_older_source_is_shown_and_not_offered(self):
        self.assertIn('level === "older"', CARD)
        self.assertIn("The configured source is older", CARD)
        button = re.search(r'visible: root\.level === "due"[^\n]*', CARD)[0]
        self.assertNotIn("older", button)
        self.assertIn("level === 'older'", (ROOT / "bar" / "BarSystem.qml").read_text())

    def test_an_uninspectable_source_offers_nothing(self):
        self.assertIn('level === "uninspectable"', CARD)
        button = re.search(r'visible: root\.level === "due"[^\n]*', CARD)[0]
        self.assertNotIn("uninspectable", button)
        self.assertIn("level === 'uninspectable'", (ROOT / "bar" / "BarSystem.qml").read_text())

    def test_notes_sit_inside_a_scrolling_area(self):
        match = re.search(r"Flickable\s*\{[^{}]*releaseNotes[^{}]*\{?.*?id:\s*notes", CARD, re.S)
        self.assertIsNotNone(match)


if __name__ == "__main__":
    unittest.main()
