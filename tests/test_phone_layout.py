"""Static checks for the phone prototype of the workbench (presentation only)."""
import re
import unittest
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "src/cobble/static/workbench.html").read_text()


class PhoneLayoutTests(unittest.TestCase):
    def test_phone_controls_exist(self):
        for control in ('id="phone-nav"', 'id="phone-people"', 'id="phone-scrim"'):
            self.assertIn(control, PAGE)
        self.assertIn('class="icon-button phone-only"', PAGE)

    def test_drawers_below_600px(self):
        block = PAGE[PAGE.index("@media(max-width:600px){"):]
        self.assertIn(".sidebar.collapsed{transform:translateX(-105%)", block)
        self.assertIn(".participants-rail.collapsed{transform:translateX(105%)", block)

    def test_phone_drawer_state_is_not_saved_as_desktop_preference(self):
        self.assertIn("if(!isPhone())safeStorageSet('cobble.sidebar.collapsed'", PAGE)
        self.assertIn("if(!isPhone())safeStorageSet('cobble.participants.collapsed'", PAGE)

    def test_phone_starts_with_drawers_closed(self):
        self.assertIn("collapse(isPhone()||", PAGE)
        self.assertIn("setParticipantsCollapsed(isPhone()||", PAGE)

    def test_closed_drawers_leave_the_focus_order(self):
        self.assertIn("$('sidebar').inert=isPhone()&&navClosed", PAGE)
        self.assertIn("$('participants-rail').inert=isPhone()&&railClosed", PAGE)
        self.assertIn("e.key==='Escape'&&isPhone()", PAGE)

    def test_no_new_network_surface(self):
        # The prototype changes presentation only: no new fetch targets.
        self.assertEqual(len(re.findall(r"phone[^\n]*fetch\(", PAGE)), 0)


if __name__ == "__main__":
    unittest.main()
