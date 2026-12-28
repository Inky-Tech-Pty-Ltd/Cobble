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
        marks = ('id="town-square-menu"', 'id="all-contacts-menu"',
                 'data-screen="intelligences"', 'id="villages-menu"', 'data-screen="meetings"')
        positions = [nav.index(x) for x in marks]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('>Villages</span>', nav)
        self.assertIn('>Cobbled Markets</span>', nav)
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
                         "row.dataset.roomId===currentRoomId",
                         ".meeting-nav-row.editing-danger .meeting-door-edge",
                         ".membrane-boundary.nav-item.editing-danger",
                         "#orders-dialog[open]{border-left:"):
            self.assertIn(required, self.html)
        # Windows are reached through Furniture; they do not give the instance Door editing weight.
        editor = self.html.split("function syncDangerEditing(){", 1)[1].split("\nfunction storedMemoryMeetingIds", 1)[0]
        self.assertIn("const editingInstance=currentScreen==='membrane-doors';", editor)
        self.assertNotIn("membrane-windows", editor)
        self.assertIn("createWeightEdge(", self.html)
        self.assertIn("onClick:()=>selectSupplierFloor(p.id)", self.html)
        self.assertIn("setVoice(humanId,!hvoice)", self.html)

    def test_no_new_network_routes_or_automatic_supplier_calls(self):
        self.assertIn("const preview=await api('live/preview'", self.html)
        self.assertIn("await api('live/send'", self.html)
        local = self.html.split('// Preview furniture metadata:', 1)[1].split('let licenceReadSequence', 1)[0]
        self.assertIn('safeStorageSet(furnitureKey', local)
        for forbidden in ('api(', 'fetch(', 'innerHTML'):
            self.assertNotIn(forbidden, local)
        self.assertNotIn("<script src=\"https://", self.html)

    def test_root_navigation_uses_stateful_folder_glyphs(self):
        nav = self.html.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        import re

        expected = (
            'Cobbled Markets|Licences|All Contacts|Directory|Villages|Meetings|Senses|'
            'Filesystems|Databases|Email|Socials|Web|Streams|Eyes|Cameras|Ears|'
            'Microphones|Noses|Geiger Counters|Taste Buds|Thermometers|Accelerometers|'
            'My Cobble|Default Room|Windows|Tables|Calendars|Furniture|Licences|'
            'Setup|Help|My Contacts|My Meetings|Memories'
        ).split('|')
        folders = re.findall(
            r'<span class="folder-icon"[^>]*>(.*?)</span>'
            r'\s*<span class="nav-label">([^<]+)</span>',
            nav, re.DOTALL,
        )
        self.assertCountEqual([label for _, label in folders], expected)
        self.assertEqual(nav.count('class="bin-icon"'), 2)

        for glyph, label in folders:
            with self.subTest(folder=label):
                self.assertEqual(glyph.count('class="folder-closed"'), 1)
                self.assertEqual(glyph.count('class="folder-open"'), 1)
        self.assertIn('.primary-nav .town-tree[open]>summary .folder-open', self.html)
        self.assertNotIn('.primary-nav .nav-item.active .folder-open', self.html)
        self.assertNotIn('.primary-nav .nav-item.active .folder-closed', self.html)
        self.assertNotIn('.primary-nav .village-kind[aria-current="page"] .folder-open', self.html)
        self.assertIn('/* Folder artwork represents real expansion, never merely page selection. */', self.html)
        self.assertIn('#my-meetings-toggle[aria-expanded="true"] .folder-closed', self.html)
        self.assertIn('.primary-nav .town-branch[open]>summary .folder-open', self.html)
        self.assertLess(nav.index('data-screen="meetings"'),
                        nav.index('class="membrane-door-icon"'))
        self.assertLess(nav.index('class="membrane-door-icon"'),
                        nav.index('id="my-meetings-toggle"'))
        self.assertIn('#my-meetings-toggle[aria-expanded="true"] .folder-open', self.html)
        self.assertIn("const folderGlyph=()=>folderTemplate.cloneNode(true)", self.html)
        self.assertIn('class="membrane-door-icon"', nav)
        self.assertNotIn('id="membrane-toggle"', nav)
        self.assertIn('class="membrane-title">Doors</span>', nav)

    def test_consistent_typography_and_contextual_bubbles(self):
        self.assertIn('/* Candidate 7 visual refinement:', self.html)
        self.assertIn('.primary-nav .meeting-item.active strong,', self.html)
        self.assertIn('.primary-nav .membrane-boundary,', self.html)
        self.assertIn('.primary-nav .tree-heading {', self.html)
        self.assertIn('font-weight:500;', self.html)
        self.assertIn('.membrane-boundary.nav-item.editing-danger', self.html)
        self.assertIn('padding-left:8px', self.html)
        self.assertIn('padding-left:12px', self.html)
        self.assertIn('.primary-nav > .nav-item[data-screen="meetings"].active{',
                      self.html)
        self.assertIn('background:transparent;border-radius:0;', self.html)
        self.assertIn('.meeting-nav-row.editing-danger .meeting-door-edge',
                      self.html)

    def test_meeting_door_has_small_svg_and_accessible_button(self):
        self.assertIn('class="meeting-door-glyph"', self.html)
        self.assertIn('<circle cx="14.8" cy="12.3"', self.html)
        self.assertIn("doorButton.setAttribute('aria-label','Open Doors for '+room.title)",
                      self.html)
        self.assertNotIn("make('button','▢')", self.html)
        self.assertIn('.meeting-door-glyph{width:16px;height:17px;', self.html)
    def test_nested_folders_and_current_window_navigation(self):
        nav = self.html.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        self.assertIn('id="furniture-menu"', nav)
        self.assertIn('id="furniture-windows-menu"', nav)
        self.assertIn('id="furniture-current-windows"', nav)
        self.assertIn('id="furniture-window-templates"', nav)
        self.assertIn('data-screen="membrane-windows"', nav)
        self.assertIn("label.prepend(folderGlyph())", self.html)
        self.assertIn("label.append(folderGlyph(),make('span',node.label))", self.html)
        self.assertIn(".town-tree>summary::after,.town-branch>summary::after{content:none}", self.html)
        self.assertIn("['my-windows','membrane-windows']", self.html)
        self.assertIn("setScreen('membrane-windows',$('furniture-current-windows'))", self.html)
        self.assertIn("const editingInstance=currentScreen==='membrane-doors';", self.html)
        self.assertNotIn('id="membrane-submenu"', nav)

    def test_offers_flattens_legacy_offering_without_migrating_data(self):
        self.assertIn("if(branch==='Offering'){", self.html)
        self.assertIn("for(const node of nodes)append(parent,node,branch)", self.html)
        self.assertNotIn("append(parent,{label:branch,children:townNodes(townSnapshot.outlines[branch])}", self.html)
        self.assertIn("townSnapshot.outlines[branch]", self.html)
        self.assertIn("id=\"market-offers-branches\"", self.html)

    def test_current_meeting_has_quiet_independent_selection_indicator(self):
        self.assertIn("row.className='meeting-nav-row'+(room.id===currentRoomId&&['meetings','meeting-doors'].includes(currentScreen)?' current-meeting':'')", self.html)
        self.assertIn("marker.className='meeting-current-marker'", self.html)
        self.assertIn("marker.setAttribute('aria-hidden','true')", self.html)
        self.assertIn("row.append(doorButton,marker,item)", self.html)
        self.assertIn('.primary-nav .meeting-nav-row.current-meeting{background:#e4eef6}', self.html)
        self.assertIn('.meeting-nav-row.current-meeting .meeting-current-marker::before{background:#47677d}', self.html)
        self.assertIn("row.classList.toggle('editing-danger',currentScreen==='meeting-doors'&&row.dataset.roomId===currentRoomId)", self.html)
        self.assertIn("item.setAttribute('aria-current','page')", self.html)
        self.assertIn("function setCurrentMeetingName(title){", self.html)
        self.assertIn("renderMeetingList();", self.html)

    def test_named_rooms_and_actions(self):
        for label in ('Cobbled Markets', 'My Meetings', 'My Contacts', 'My Cobble',
                      'All Contacts', 'Default Room', 'Forget'):
            self.assertIn(f'<span class="nav-label">{label}</span>', self.html)
        self.assertIn('<span class="membrane-title">Doors</span>', self.html)
        for action in ('New folder', 'Restore default name', 'Edit noticeboard'):
            self.assertIn(f"'{action}'", self.html)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_local_folder_preferences_ids_and_keyboard(self):
        prefs = self.html[self.html.index("const furnitureKey="):
                          self.html.index("const furniture=readFurniture()")]
        keys = self.html[self.html.index("function expandFolder("):
                         self.html.index("$('sidebar').addEventListener('keydown',expandFolder)")]
        script = prefs + keys + r"""
const assert=require('node:assert/strict');
const long='x'.repeat(140);
const folder={id:'local-folder-a',parent:'my-meetings-toggle',name:long};
let raw=JSON.stringify({names:{a:long,b:{},c:42,d:' '},folders:[
 folder,{...folder,name:[]},{...folder,name:null},{...folder,name:'  '}]});
const safeStorageGet=()=>raw;
const saved=readFurniture();
assert.deepEqual(Object.keys(saved.names),['a']);
assert.equal(saved.names.a,long.slice(0,100));
assert.equal(saved.names.toString,undefined);
assert.deepEqual(saved.folders,[{...folder,name:long.slice(0,100)}]);
for(raw of ['null','{','42'])assert.deepEqual(readFurniture().folders,[]);
const crypto={getRandomValues:bytes=>bytes.fill(10)};
assert.equal(newFolderId(),'local-folder-'+'0a'.repeat(16));
crypto.randomUUID=()=>'uuid';
assert.equal(newFolderId(),'local-folder-uuid');
const place={matches:()=>true,parentElement:{}};
const event={target:{closest:()=>place},preventDefault(){this.handled=true}};
for(const key of ['ArrowRight','ArrowRight','ArrowLeft','ArrowLeft']){
 expandFolder({...event,key});
 assert.equal(place.parentElement.open,key==='ArrowRight');
}
expandFolder({...event,key:'ArrowRight',altKey:true});
assert.equal(place.parentElement.open,false);
let meetings;
const showMyMeetings=open=>meetings=open;
place.matches=()=>false;
place.id='my-meetings-toggle';
expandFolder({...event,key:'ArrowLeft'});
assert.equal(meetings,false);
const tree={};
const $=()=>tree;
place.id='memories-drop-target';
place.setAttribute=(key,value)=>assert.equal(value,'true');
expandFolder({...event,key:'ArrowRight'});
assert.equal(tree.hidden,false);
"""
        result = subprocess.run(["node", "-"], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_furniture_context_uses_native_buttons_and_restores_focus(self):
        menu = self.html[self.html.index("function furnitureMenu("):
                         self.html.index("$('sidebar').addEventListener('contextmenu'")]
        script = menu + r"""
const assert=require('node:assert/strict');
const innerWidth=800,innerHeight=600;
let popup,focused;
const document={getElementById:()=>popup,body:{append(el){popup=el}}};
const make=(tag,text)=>({
 tag,text,style:{},children:[],
 append(child){this.children.push(child)},
 querySelector(selector){return this.children.find(child=>child.tag===selector)},
 addEventListener(type,handler){this[type]=handler},
 focus(){focused=this},
 remove(){popup=null}
});
const folder=make('summary');
folder.getBoundingClientRect=()=>({left:72,bottom:180});
folder.closest=()=>folder;
const furnitureId=()=> 'example', furnitureContainer=()=>true;
function invoke(clientX,clientY){
 furnitureMenu({clientX,clientY,preventDefault(){},stopPropagation(){}},folder);
 return [popup.style.left,popup.style.top];
}
assert.deepEqual(invoke(0,0),['72px','180px']);
assert.equal(focused.tag,'button');
assert.equal(focused.text,'New folder');
assert.equal(popup.role,undefined);
popup.keydown({key:'Escape'});
assert.equal(popup,null);
assert.equal(focused,folder);
assert.deepEqual(invoke(225,300),['225px','300px']);
assert.deepEqual(invoke(799,599),['610px','440px']);
"""
        result = subprocess.run(["node", "-"], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_inline_script_parses(self):
        if not shutil.which("node"):
            self.skipTest("Node.js unavailable")
        script = self.html.split("<script>", 1)[1].split("</script>", 1)[0]
        run = subprocess.run(["node", "--check"], input=script,
                             text=True, capture_output=True, check=False)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
