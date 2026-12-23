from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
CARD = (ROOT / "bar" / "UpdatesCard.qml").read_text()
DATA = (ROOT / "shared" / "UpdatesData.qml").read_text()
CHIP = (ROOT / "bar" / "BarUpdates.qml").read_text()


class UpdatesCardTests(unittest.TestCase):
    def test_update_button_starts_the_update_itself(self):
        button = re.search(r"UiButton\s*\{(?:(?!UiButton\s*\{).)*?text:\s*root\.updates\.sessionOpen.*?\n    \}", CARD, re.S)
        self.assertIsNotNone(button)
        self.assertRegex(button[0], r"onClicked:\s*\{[^}]*root\.updates\.launch\(\)")
        self.assertIn('enabled: !root.busy', button[0])
        self.assertIn('readonly property bool busy: updates.checking || updates.sessionOpen', CARD)
        visible = re.search(r'visible:\s*(.*?)\s*selected:', button[0], re.S)[1]
        self.assertEqual(' '.join(visible.split()),
                         'root.level === "due" || root.level === "available" || root.level === "unverified"')

    def test_attention_during_a_check_cannot_offer_an_update(self):
        self.assertIn('readonly property string level: checking ? "checking"', DATA)
        self.assertIn('readonly property string level: updates.level', CARD)
        self.assertNotIn('effectiveLevel', CARD)
        self.assertIn('tint: updates.effectiveLevel === "due"', CHIP)
        self.assertIn('if (checking || sessionOpen || launchProcess.running) return', DATA)

    def test_status_chip_opens_the_card_without_starting_an_update(self):
        self.assertIn('readonly property var updates: Shared.UpdatesData', CHIP)
        self.assertIn('readonly property string level: updates.level', CHIP)
        self.assertIn('onClicked: updatesPopup.togglePinned()', CHIP)
        self.assertNotIn('.launch()', CHIP)
        self.assertRegex(CHIP, r'BarPopup\s*\{\s*id: updatesPopup[\s\S]*?UpdatesCard\s*\{')

    def test_launch_runs_the_maintenance_helper(self):
        self.assertRegex(DATA, r'launchProcess\.command\s*=\s*\[helper,\s*"launch"')
        self.assertRegex(DATA, r"function launch\(\)")

    def test_an_unverified_state_is_visible_and_actionable(self):
        self.assertIn('level === "unverified"', CARD)
        self.assertIn("Cannot tell if this is up to date", CARD)
        self.assertIn("Rebuild to be sure", CARD)
        self.assertRegex(CHIP, r'warning: [^\n]*level === "unverified"')
        self.assertIn('badge: warning ? Colors.statusWarning', CHIP)

    def test_an_older_source_is_shown_and_not_offered(self):
        self.assertIn('level === "older"', CARD)
        self.assertIn("The configured source is older", CARD)
        button = re.search(r'visible: root\.level === "due"[^\n]*', CARD)[0]
        self.assertNotIn("older", button)
        self.assertIn(r'level === "older" ? "\u2193"', CHIP)

    def test_an_uninspectable_source_offers_nothing(self):
        self.assertIn('level === "uninspectable"', CARD)
        button = re.search(r'visible: root\.level === "due"[^\n]*', CARD)[0]
        self.assertNotIn("uninspectable", button)
        self.assertIn('level === "uninspectable" ? "?"', CHIP)

    def test_notes_sit_inside_a_scrolling_area(self):
        match = re.search(r"Flickable\s*\{[^{}]*releaseNotes[^{}]*\{?.*?id:\s*notes", CARD, re.S)
        self.assertIsNotNone(match)


if __name__ == "__main__":
    unittest.main()
