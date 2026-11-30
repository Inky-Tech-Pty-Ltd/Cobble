"""Candidate 7 visual-management contract: presentation without authority changes."""
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "src" / "cobble" /
        "static" / "workbench.html")


class Candidate7VisualManagementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text(encoding="utf-8")

    def test_villages_and_cobble_markets_have_the_agreed_visual_order(self):
        nav = self.html.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        marks = ('id="villages-menu"', 'id="town-square-menu"',
                 'data-screen="intelligences"', 'data-screen="meetings"')
        positions = [nav.index(x) for x in marks]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('>Villages</span>', nav)
        self.assertIn('>Cobble Markets</span>', nav)
        self.assertLess(nav.index('id="market-offers"'),
                        nav.index('id="market-wishlist"'))
        for name in ("Town squares", "Towns", "Cities", "Countries",
                     "Places of worship", "Schools", "Universities",
                     "Sporting clubs", "Markets", "Supermarkets", "Bourses"):
            self.assertIn('data-village-kind="' + name + '"', nav)

    def test_existing_market_data_contract_is_not_migrated_or_erased(self):
        for required in ('id="town-outline"', 'id="town-save"',
                         "const townBranchNames=['Wishlist of rooms',"
                         "'Wishlist intelligence connectors','Offering']",
                         "api('town-square',{revision:townSnapshot.revision",
                         'id="market-offers-branches"',
                         'id="market-wishlist-branches"'):
            self.assertIn(required, self.html)
        self.assertIn("No rooms deployed.", self.html)

    def test_rail_is_separate_and_seats_stack_in_opposite_directions(self):
        self.assertLess(self.html.index('</main>'),
                        self.html.index('id="participants-rail"'))
        self.assertLess(self.html.index('id="joe-card"'),
                        self.html.index('id="human-seat-list"'))
        self.assertLess(self.html.index('id="human-seat-list"'),
                        self.html.index('id="supplier-list"'))
        self.assertEqual(self.html.count('id="supplier-list"'), 1)
        self.assertEqual(self.html.count('id="joe-card"'), 1)
        self.assertIn('.participants-rail .supplier-list{min-height:0;'
                      'max-height:none;overflow-y:auto;display:flex;flex:1;'
                      'flex-direction:column-reverse;', self.html)
        self.assertIn('.human-seats{display:flex;flex-direction:column;', self.html)
        self.assertIn('overflow-y:auto', self.html)
        self.assertIn("cobble.participants.collapsed", self.html)

    def test_filing_is_local_navigation_not_a_server_mutation(self):
        for required in ('row.draggable=true',
                         "e.dataTransfer.setData('application/x-cobble-meeting',room.id)",
                         "memoryDrop.ondrop=e=>",
                         "filedMeetingIds.add(id);saveMemoryFiling()",
                         "cobble.meetings.filed-in-memories",
                         "filedMeetingIds.delete(room.id)",
                         "if(filedMeetingIds.has(room.id))continue",
                         "function renderMemoryRooms()"):
            self.assertIn(required, self.html)
        filing = self.html.split('function fileMeetingInMemories(id){', 1)[1].split('\n}', 1)[0]
        self.assertNotIn("api(", filing)
        self.assertNotIn("fetch(", filing)

    def test_heavy_edit_state_follows_the_open_door_editor(self):
        for required in ("function syncDangerEditing()",
                         "currentScreen==='meeting-doors'",
                         "currentScreen==='membrane-doors'",
                         "currentScreen==='membrane-windows'",
                         "row.dataset.roomId===currentRoomId",
                         ".meeting-nav-row.editing-danger .meeting-door-edge",
                         ".membrane-boundary.nav-item.editing-danger",
                         "#orders-dialog[open]{border-left:"):
            self.assertIn(required, self.html)
        self.assertIn("createWeightEdge(", self.html)
        self.assertIn("onClick:()=>selectSupplierFloor(p.id)", self.html)
        self.assertIn("setVoice(humanId,!hvoice)", self.html)

    def test_no_new_network_routes_or_automatic_supplier_calls(self):
        self.assertIn("const preview=await api('live/preview'", self.html)
        self.assertIn("await api('live/send'", self.html)
        self.assertIn('local navigation only', self.html)
        self.assertNotIn("<script src=\"https://", self.html)

    def test_inline_script_parses(self):
        if not shutil.which("node"):
            self.skipTest("Node.js unavailable")
        script = self.html.split("<script>", 1)[1].split("</script>", 1)[0]
        run = subprocess.run(["node", "--check"], input=script,
                             text=True, capture_output=True, check=False)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
