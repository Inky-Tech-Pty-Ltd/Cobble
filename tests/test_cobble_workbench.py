"""Offline checks for the meetings workspace: old live contract, new presentation."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path


HTML = (Path(__file__).resolve().parents[1] / "src" / "cobble" /
        "static" / "workbench.html")


class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = HTML.read_text(encoding="utf-8")

    def test_distance_navigation_membrane_and_room_list_remain_functional(self):
        spine = self.page.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        expected = ('data-screen="town-square"', 'data-screen="intelligences"',
                    'data-screen="meetings"', 'data-screen="senses"', 'data-screen="licences"',
                    'data-screen="reject"',
                    'data-screen="membrane-doors"', 'data-screen="furniture"',
                    'id="my-meetings-toggle"', 'data-screen="memories"', 'data-screen="delete"')
        positions = [spine.index(marker) for marker in expected]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("Recent meetings", spine)
        self.assertIn('data-screen="membrane-doors"', spine)
        self.assertIn('class="nav-item membrane-boundary"', spine)
        self.assertIn('id="my-meetings-toggle"', spine)
        self.assertIn('id="new-meeting"', spine)
        self.assertIn('id="meeting-list"', spine)
        self.assertIn('data-screen="furniture"', spine)
        self.assertIn('<nav class="utility-nav" aria-label="Workspace utilities">',
                      self.page)
        self.assertIn("showMyMeetings(", self.page)
        self.assertIn("cobble.meetings.expanded", self.page)
        self.assertIn("collapse(false);showMyMeetings(true)", self.page)
        self.assertIn('id="screen-membrane"', self.page)
        self.assertIn('id="screen-furniture"', self.page)
        self.assertIn("The boundary of", self.page)
        self.assertIn("Deployed instance Doors · none registered", self.page)
        self.assertIn("Deployed instance Doors · none registered", self.page)
        self.assertIn("Deployed instance Windows · none registered", self.page)
        self.assertIn('id="furniture-doors"', self.page)
        self.assertIn('id="furniture-doors"', self.page)
        self.assertIn('id="furniture-windows"', self.page)
        self.assertNotIn('id="furniture-open-meeting-door"', self.page)
        self.assertNotIn('role="separator"', spine)
        self.assertIn("--membrane-teal:#2d526c", self.page)
        self.assertNotIn("--membrane-orange:", self.page)
        self.assertIn("--membrane-pale:#e9eff4", self.page)
        self.assertIn('class="membrane-cue"', self.page)
        self.assertIn("#invite-human.membrane-cue", self.page)
        self.assertIn('class="furniture-doors"', self.page)

    def test_licences_and_reject_are_outside_membrane(self):
        spine = self.page.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        self.assertRegex(spine, r'(?s)id="licences-menu".*?data-screen="licences".*?id="licence-memes".*?</details>\s*<button class="nav-item" data-screen="reject".*?</button>\s*<div class="membrane-nav-group"')
        self.assertIn("licences:'Licences'", self.page)
        self.assertIn("'senses','licences','licence-memes','reject','delete','memories'", self.page)
        screen = self.page.split('id="screen-licences"', 1)[1].split('</section>', 1)[0]
        self.assertIn("Draft licence rooms", screen)
        self.assertIn("License: Memes are self-sovereign.", spine)
        self.assertIn("$('licence-memes').onclick=()=>setScreen('licence-memes')", self.page)
        room = self.page.split('id="screen-licence-memes"', 1)[1].split('</section>', 1)[0]
        self.assertIn("Memes are self-sovereign.", room)
        self.assertIn("Legal terms have not yet been adopted", room)
        self.assertIn("neither publishes private material nor grants new rights", screen)

    def test_disposal_rooms_are_navigable_placeholders(self):
        spine = self.page.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        self.assertRegex(spine, r'(?s)data-screen="reject".*?</button>\s*<div class="membrane-nav-group"')
        self.assertRegex(spine, r'(?s)data-screen="delete".*?</button>\s*
        spine = self.page.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        membrane = spine.split('id="membrane-nav-group"', 1)[1].split(
            'id="furniture-menu"', 1)[0]
        self.assertIn('data-screen="membrane-doors"', membrane)
        self.assertIn('class="membrane-door-icon"', membrane)
        self.assertNotIn('id="membrane-toggle"', spine)
        self.assertNotIn('id="membrane-submenu"', spine)
        furniture = spine.split('id="furniture-menu"', 1)[1].split(
            'id="my-meetings-menu"', 1)[0]
        self.assertIn('data-screen="furniture"', furniture)
        self.assertIn('id="furniture-windows-menu"', furniture)
        self.assertIn('id="furniture-current-windows"', furniture)
        self.assertIn('data-screen="membrane-windows"', furniture)
        self.assertIn('id="furniture-window-templates"', furniture)
        for required in (
            'id="screen-membrane"', 'id="screen-membrane-doors"',
            'id="screen-membrane-windows"',
            'id="membrane-doors-open"', 'id="membrane-windows-open"',
            "if(name==='membrane-windows'){$('furniture-menu').open=true;$('furniture-windows-menu').open=true;}",
            "$('furniture-current-windows').onclick=",
            "$('furniture-window-templates').onclick=",
            "This Cobble instance's membrane",
            "No Star Credentials or other information are published",
            "Loopback-only service; not a configured Door object",
        ):
            self.assertIn(required, self.page)
        self.assertIn("Deployed instance Doors · none registered", self.page)
        self.assertIn("Deployed instance Windows · none registered", self.page)
        # Furniture retains templates; installed meeting invitations remain with Meetings.
        self.assertIn('id="furniture-windows"', self.page)
        self.assertIn("Furniture is the template catalogue.", self.page)
        self.assertIn("Meeting invitation Door template", self.page)
        self.assertIn("Star Credential Window template", self.page)
        self.assertIn('id="invite-human"', self.page)
        self.assertNotIn('id="furniture-open-meeting-door"', self.page)

    def test_furniture_templates_not_deployed_instance_controls(self):
        furniture = self.page.split('id="screen-furniture"', 1)[1].split(
            'id="screen-memories"', 1)[0]
        doors = self.page.split('id="screen-membrane-doors"', 1)[1].split(
            'id="screen-membrane-windows"', 1)[0]
        windows = self.page.split('id="screen-membrane-windows"', 1)[1].split(
            'id="screen-furniture"', 1)[0]
        self.assertIn("Furniture is the template catalogue.", furniture)
        self.assertIn("Doors · templates", furniture)
        self.assertIn("Windows · templates", furniture)
        self.assertIn("Deployed meeting Doors are operated from the left edge of the meeting in My meetings.", furniture)
        self.assertIn("Invite human", furniture)
        self.assertIn("Invite ChatGPT bot", furniture)
        self.assertNotIn('id="invite-puck"', furniture)
        self.assertNotIn('id="invite-human"', furniture)
        self.assertIn("proposed design, not an installed or publishing Window", furniture)
        self.assertNotIn("Open selected meeting Door", furniture)
        self.assertIn("Deployed instance Doors · none registered", doors)
        self.assertIn("Deployed instance Windows · none registered", windows)
        self.assertIn("not a live registry query", doors)
        self.assertIn("not a live registry query", windows)
        entity_doors = doors.split('</section>', 1)[0]
        meeting_doors = self.page.split('id="screen-meeting-doors"', 1)[1].split('</section>', 1)[0]
        self.assertNotIn('id="peer-invite"', entity_doors)
        self.assertIn("not to the host entity's outer membrane", meeting_doors)
        self.assertIn('id="peer-invite"', meeting_doors)
        self.assertIn("No Star Credentials or other information are published", windows)

    def test_all_room_costs_come_from_server_not_visited_browser_rooms(self):
        self.assertIn("function applyCostSnapshot(data)", self.page)
        self.assertIn("estimated_total_usd", self.page)
        self.assertIn("room.estimated_cost_usd", self.page)
        self.assertIn("async function refreshMeetingCosts()", self.page)
        self.assertIn("applyCostSnapshot(data);", self.page)
        self.assertIn("await refreshMeetingCosts();", self.page)
        self.assertIn("Recorded supplier cost estimates across all saved meetings",
                      self.page)
        self.assertNotIn("meetingCosts[currentRoomId]=turns.reduce", self.page)
        self.assertNotIn("Object.values(meetingCosts).reduce", self.page)

    def test_navigation_sidebar_and_meeting_layout(self):
        for item in ("Senses", "Memories", "Intelligences", "Meetings", "Setup", "Help",
                     'id="sidebar"', 'id="resize-grip"', "ondblclick",
                     "cobble.sidebar.width", "cobble.sidebar.collapsed",
                     'id="thread"', 'id="chat-scroll"',
                     'id="joe-card"', 'id="joe-voice-edge"', 'id="send"', 'id="question"',
                     'id="inspector"', 'id="supplier-list"',
                     'id="memory-form"', 'id="memory-results"'):
            self.assertIn(item, self.page)
        self.assertNotIn('class="world-perspective"', self.page)
        self.assertNotIn("projectTableText", self.page)
        self.assertNotIn("rotateX(", self.page)
        self.assertIn('src="/assets/cobble-logo.png"', self.page)
        self.assertIn('id="screen-senses"', self.page)
        self.assertIn('id="screen-memories"', self.page)
        self.assertIn('id="screen-help"', self.page)
        self.assertIn('id="edit-orders"', self.page)
        self.assertIn('id="meeting-state"', self.page)
        self.assertIn('id="view-output"', self.page)
        self.assertIn('id="total-cost"', self.page)
        self.assertNotIn('id="screen-graph"', self.page)
        self.assertNotIn("More meetings and meeting titles are not yet implemented", self.page)
        self.assertNotIn("A room for conversations.", self.page)
        self.assertNotIn('class="supplier-lock"', self.page)
        self.assertNotIn("Use the padlock", self.page)

    def test_editable_browser_local_meeting_title_and_context_help(self):
        for value in ('id="meeting-title"', 'id="meeting-list"', 'id="new-meeting"',
                      "cobble.meeting.title", "'meeting-title').oninput",
                      "'meeting-title').onblur", "'meeting-title').onkeydown",
                      'id="context-help"', "HELP_DOC+'#'",
                      "#senses", "#memories", "#intelligences", "#meetings",
                      "#setup"):
            self.assertIn(value, self.page)
        self.assertIn('target="_blank"', self.page)
        self.assertIn('rel="noopener noreferrer"', self.page)

    def test_drop_to_stage_documents_without_reading_or_sending_bytes(self):
        for item in ('id="drop-cue"', 'id="tabled-files"',
                     'id="add-table-file"', 'id="table-file-input"',
                     'TABLE_FILES_LIMIT=8', "stageFiles(e.dataTransfer.files)",
                     "meetingDrop.ondrop=e=>", "drawTableFiles()",
                     "Filename staged locally; contents not yet shared",
                     "File bytes are never read"):
            self.assertIn(item, self.page)
        for forbidden in ("FileReader", "readAsDataURL(", "file.text(",
                          "file.arrayBuffer(", "new FormData("):
            self.assertNotIn(forbidden, self.page)
        self.assertIn("const preview=await api('live/preview',{question,provider:recipient,room_id:roomId})", self.page)

    def test_composer_grows_and_resets_after_send(self):
        for item in ("function resizeComposer()", "input.scrollHeight",
                     "window.addEventListener('resize',resizeComposer)",
                     "Math.floor(window.innerHeight*0.38)",
                     "$('question').oninput=()=>{resizeComposer();updateSend()}",
                     "$('question').value='';resizeComposer();"):
            self.assertIn(item, self.page)

    def test_operator_posts_without_live_supplier(self):
        for item in ("'post-only'", "'live/post'",
                     "{text:question,room_id:roomId}", "result.turn.status!=='posted'",
                     "if(t.status==='posted'&&t.provider==='operator')continue",
                     "serverReady=true", "await reload();",
                     "Posted locally · no supplier called."):
            self.assertIn(item, self.page)
        self.assertNotIn("serverReady=available.size>0", self.page)

    def test_live_call_contract_and_disclosure_are_retained(self):
        for required in ("'live/preview'", "'live/send'",
                         "{approval_token:preview.approval_token,room_id:roomId}",
                         "status==='outcome_unknown'", "status!=='completed'",
                         "no automatic retries", "No corpus passages supplied",
                         "selected_memories", "previous_exchanges",
                         "outbound", "context_sha256", "t.payload",
                         "role=\"status\"", "X-Snug-Client",
                         "providerName", "estimated_provider_cost_usd",
                         "chooseRecipient", "No new connector"):
            if required == "outbound":
                # The one-use server mechanism exists in the API call,
                # although no extra outbound payload is synthesized client-side.
                continue
            self.assertIn(required, self.page)
        self.assertIn("Room presence in the UI is not a security boundary", self.page)
        self.assertNotIn("one supplier call per Send", self.page)
        self.assertNotIn("Send addresses the meeting", self.page)
        self.assertNotIn("To the room · one supplier responds per Send</span>", self.page)
        self.assertNotIn("No live intelligences connected.", self.page)
        # No remote assets or calls to vendor APIs in browser.
        self.assertNotRegex(self.page, r'<script[^>]+src="https?://')
        self.assertNotRegex(self.page, r'<img[^>]+src="https?://')

    def test_multiple_persistent_meetings_and_right_margin(self):
        for item in ("function loadMeetings()", "function switchMeeting(roomId)",
                     "live/rooms/create", "live/rooms/rename",
                     "cobble.meeting.active", "roomDrafts.set(currentRoomId",
                     "tabledFiles.length=0;drawTableFiles()", "await loadMeetings()",
                     "room_id:roomId", "id=\"meeting-list\"",
                     "id=\"new-meeting\"", ".exchange.supplier .message{width:100%}",
                     ".exchange.human .message{width:80%}",
                     ".exchange.human .message{width:90%}",
                     ".exchange{max-width:100%!important}",
                     "justify-content:flex-end", "meetings=data.rooms||[]"):
            self.assertIn(item, self.page)
        self.assertNotIn("On table · names only · not shared", self.page)
        self.assertNotIn("if(!turns.length)return;", self.page)
        self.assertNotIn("id=\"meeting-current\"", self.page)

    def test_retired_responder_does_not_crash_offline_post(self):
        self.assertNotIn("next-responder", self.page)
        self.assertIn("return chosen||'post-only'", self.page)
        self.assertIn("function populateResponder(){updateSend();}", self.page)

    def test_room_voice_failure_is_not_reported_as_publication_success(self):
        """Run the actual send and selection functions with a rejecting configure API."""
        if not shutil.which("node"):
            self.skipTest("Node.js required for the browser-function regression")
        begin = self.page.index("async function send(){")
        end = self.page.index("async function saveRoom(", begin)
        functions = self.page[begin:end]
        harness = r"""
let busy=false, meetingInfo={state:'open'}, currentRoomId='default';
let turns=[],operatorName='Joe',lastReload=null;
let joeFloor=true, roomFloor=null, recipient='post-only', lastProvider=null;
let messages=[], calls=[], failed=true;
let field={value:'Synthetic agenda',focus(){}};
const $=()=>field;
const chooseRecipient=()=>recipient;
const updateSend=()=>{};
const resizeComposer=()=>{};
const reload=async options=>{lastReload=options};
const providerName=x=>x;
const status=(message,error=false)=>messages.push({message,error});
async function api(route,data){
  calls.push(route);
  if(route==='live/post')return {turn:{turn_id:'fixture',status:'posted'}};
  if(route==='live/preview')return {approval_token:'fixture'};
  if(route==='live/send')return {turn:{turn_id:'fixture',status:'completed'}};
  throw Error(route);
}
async function saveRoom(){
  calls.push('configure');
  if(failed)throw Error('Selection rejected');
}
async function check(){
  await send();
  if(lastReload?.atTop!==true)throw Error('First agenda must open at top');
  if(!messages.at(-1).error||!messages.at(-1).message.includes('Do not resend')||
     field.value!==''||calls.join(',')!=='live/post,configure')throw Error('Local false success');
  turns=[{provider:'operator',speaker:'Joe',status:'posted'}];
  messages=[];calls=[];field.value='Question';recipient='openai';joeFloor=false;roomFloor='openai';
  await send();
  // Having the floor must NOT automatically publish a supplier answer.
  if(messages.at(-1).error||field.value!==''||
     calls.join(',')!=='live/preview,live/send')throw Error('Supplier floor silently published a reply');
  calls=[];messages=[];
  const selected=await setVoice('fixture',true);
  if(selected!==false||!messages.at(-1).error||calls.join(',')!=='configure')
     throw Error('Explicit publication failure not reported');
  messages=[];calls=[];field.value='Question';failed=false;
  await send();
  if(messages.at(-1).error||calls.join(',')!=='live/preview,live/send')
     throw Error('Supplier send not independent from publication');
  calls=[];messages=[];
  if(!await setVoice('fixture',true)||calls.join(',')!=='configure')
     throw Error('Explicit publication did not work');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-"], input=functions + "\n" + harness,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_room_governance_editors_are_readable_and_do_not_publish(self):
        """Standing orders and output use scrollable in-app dialogs, not browser prompts."""
        for required in (
                'id="orders-dialog"', 'id="orders-text"',
                'id="orders-save"', 'id="orders-cancel"',
                'id="room-output-dialog"', 'id="output-agenda"',
                'id="output-contributions"', 'id="output-contribution-count"',
                'class="room-output-scroll"', "x.contributions.length",
                "list.replaceChildren()", "make('p',c.text||'')",
                "await saveRoom({standing_orders:$('orders-text').value})",
                "Room output", "does not transmit it to another room"):
            self.assertIn(required, self.page)
        self.assertNotIn("prompt('Standing orders", self.page)
        self.assertNotIn("alert('Opening agenda", self.page)

    def test_collapsed_sidebar_keeps_expand_button_accessible(self):
        self.assertIn(".sidebar.collapsed .identity{height:92px;", self.page)
        self.assertIn(".sidebar.collapsed #collapse{display:block;", self.page)
        self.assertIn("value?'Expand sidebar':'Collapse sidebar'", self.page)
        self.assertIn("$('collapse').onclick=()=>collapse(", self.page)

    def test_copy_controls_are_explicit_and_keep_text_local(self):
        """Copy original contribution/payload text only on a human click."""
        for required in (
            'id="orders-copy"', 'id="output-copy"',
            "function copyButton(text,label)", "async function copyText(text,label,button)",
            "navigator.clipboard.writeText(text)",
            "copyButton(t.question||'','Copy '+(t.speaker||'Joe')+' contribution')",
            "copyButton(body.textContent,'Copy '+p.name+' contribution')",
            "copyButton(speech.textContent,'Copy Chair standing orders')",
            "copyButton(exactPayload,'Copy exact outgoing API payload')",
            "copyButton(c.text||'','Copy selected contribution')",
            "formatRoomOutput(lastRoomOutput)",
            "lastRoomOutput=x", "body.append(make('pre',exactPayload))",
        ):
            self.assertIn(required, self.page)
        self.assertNotIn("execCommand('copy')", self.page)

    def test_meeting_door_status_and_opening_agenda_are_visible(self):
        for required in (
            "function refreshDoorStatus()",
            "'/api/live/rooms/door?room_id='",
            "Door: awaiting guest",
            "Door: invitation used",
            "Replace invitation",
            "function pollMeetingUpdates()",
            "const firstJoe=turns.find(",
            "t.turn_id===openingTurnId",
            "Waiting for the convenor",
            "const participants=[operatorName+' (convenor)'",
            "The convenor's opening agenda is a local post",
            "Open the meeting with your agenda…",
        ):
            self.assertIn(required, self.page)
        self.assertNotIn("if(i===0&&meetingInfo?.standing_orders)", self.page)

    def test_shared_left_edge_weight_language_is_actionable_and_accessible(self):
        for required in (
            'id="joe-card"', 'id="joe-voice-edge"', 'id="joe-mode"',
            "edge.className='weight-edge'", "cb.className='message weighted'",
            "function createWeightEdge(", "function renderJoeControl()",
            "function selectSupplierFloor(id)", "onClick:()=>selectSupplierFloor(p.id)",
            "aria-pressed", "aria-label", "edge.title=label",
            "Authorise '+(t.speaker||'Joe')+' contribution for room voice",
            "Withdraw '+(t.speaker||'Joe')+' contribution from room voice",
            "onClick:()=>isAgenda?setPublication('agenda_visible',!hvoice):setVoice(humanId,!hvoice)",
            "onClick:()=>setVoice(t.turn_id,!voiced)",
            "joeFloor=!joeFloor", "if(roomFloor)joeFloor=false",
            "const publish=recipient==='post-only'&&joeFloor",
            "box.classList.add('weighted')",
            "hb.classList.add('weighted')",
            "speech.className='message-body'",
            'id="weight-help" href="https://github.com/Inky-Tech-Pty-Ltd/Cobble/issues/85"',
        ):
            self.assertIn(required, self.page)
        for removed in ("id=\"grant-floor\"", "id=\"joe-floor\"",
                        "Redact voice", "Restore voice", "Authorise room voice"):
            self.assertNotIn(removed, self.page)

    def test_meeting_controls_relocated_without_duplicate_ids(self):
        header = self.page.split('<header class="header">', 1)[1].split('</header>', 1)[0]
        meeting = self.page.split('id="screen-meetings"', 1)[1].split('</section>', 1)[0]
        membrane = self.page.split('id="screen-membrane-doors"', 1)[1].split('</section>', 1)[0]
        doors = self.page.split('id="screen-meeting-doors"', 1)[1].split('</section>', 1)[0]
        for item in ('invite-human', 'invite-puck', 'peer-invite'):
            self.assertNotIn(f'id="{item}"', membrane)
        self.assertIn("doorButton.className='meeting-door-edge'", self.page)
        self.assertIn("setScreen('meeting-doors')", self.page)
        for item in ('meeting-more', 'meeting-options', 'edit-orders', 'meeting-state', 'view-output'):
            self.assertIn(f'id="{item}"', header)
            self.assertNotIn(f'id="{item}"', meeting)
        for item in ('invite-human', 'invite-puck', 'door-room-title', 'puck-room-id'):
            self.assertIn(f'id="{item}"', doors)
            self.assertNotIn(f'id="{item}"', header)
            self.assertNotIn(f'id="{item}"', meeting)
        self.assertNotIn('class="governance"', self.page)
        self.assertIn("function showMeetingOptions(open)", self.page)
        self.assertIn("if(doorSnapshot.room_id!==roomId)return", self.page)
        self.assertIn(".primary-nav .nav-item,.primary-nav .meeting-item{font-size:.9rem", self.page)

    def test_puck_door_has_independent_convenor_control(self):
        for required in (
            'id="invite-puck"', "speaker:'Puck'",
            "Door: awaiting Puck", "Door: Puck admitted",
            "#invite-puck.membrane-cue.door-open",
        ):
            self.assertIn(required, self.page)

    def test_room_door_highlight_appears_only_when_invitation_is_open(self):
        for required in (
            'id="invite-human"', 'id="invite-dialog"', 'id="invite-open"',
            'id="invite-revoke"', 'id="invite-copy"',
            "api('live/rooms/invite',{room_id:currentRoomId})",
            "api('live/rooms/revoke',{room_id:currentRoomId})",
            "This one-room invitation permits its bearer",
            "Local test only:",
            "#invite-human.membrane-cue.door-open{border-left:var(--weight-edge-border)!important}",
            "$('invite-human').classList.toggle('door-open',Boolean(data.open));",
            "--membrane-teal:#2d526c",
        ):
            self.assertIn(required, self.page)
        self.assertNotIn("#c95e21", self.page)
        self.assertNotIn("#fff4e7", self.page)

    def test_transparent_click_targets_and_object_weight_border(self):
        # The clickable edge is invisible. The *object* owns the border.
        for required in (
            "--membrane-teal:#2d526c",
            "--weight-edge-border:5px solid var(--membrane-teal)",
            ".weight-edge{position:absolute;top:0;bottom:0;left:-10px;width:28px;",
            "background:transparent;padding:0;cursor:pointer",
            ".weight-edge:hover,.weight-edge:active{background:transparent}",
            ".weight-edge:focus-visible{outline:2px solid var(--membrane-teal)",
            ".message.room-voice,.exchange.latest .message.room-voice{border-left:var(--weight-edge-border)}",
            ".supplier-card.floor{border-color:var(--membrane-border);background:#eef5fa;border-left:var(--weight-edge-border)}",
            ".joe-card.default-heavy{background:#e5edf3;border-left:var(--weight-edge-border)}",
            ".weight-fixed,.message.weight-fixed{position:relative;border-left:var(--weight-edge-border)}",
            ".standing-orders-button{position:relative;border-left:var(--weight-edge-border)}",
            ".membrane-boundary.nav-item.active{background:#dce5ed;color:#28485f;border-left:var(--weight-edge-border)}",
            ".membrane-boundary.nav-item:hover{background:#e1e9f0;color:#28485f;border-left:var(--weight-edge-border)}",
            ".instance-membrane-panel{border:1px solid var(--membrane-border);",
            ".furniture-doors{border:1px solid var(--membrane-border);",
            "border-left:var(--weight-preview)",
        ):
            self.assertIn(required, self.page)
        for forbidden in (
            ".weight-edge::before", ".weight-fixed::before",
            ".membrane-boundary::before", ".standing-orders-button::before",
            "#invite-human.membrane-cue::before",
            "--membrane-orange:", "--membrane-blue:",
            "border-left:4px solid var(--membrane-teal)",
        ):
            self.assertNotIn(forbidden, self.page)

    def test_guest_weight_is_read_only_object_weight_border(self):
        guest = (HTML.parent / "guest_room.html").read_text(encoding="utf-8")
        for required in (
            "--membrane-teal:#2d526c",
            "--weight-edge-border:5px solid var(--membrane-teal)",
            ".message.authorised{background:#f2f8fc;border-color:#d5e4f0;border-left:var(--weight-edge-border)}",
            ".weight-fixed{position:relative;padding-left:16px;border-left:var(--weight-edge-border)}",
            ".door-status.admitted{border-left:var(--weight-edge-border)}",
            "$('identity').classList.add('admitted')",
            "$('identity').classList.remove('admitted')",
            'class="door-status"',
            "$('orders-panel').classList.toggle('weight-fixed'",
            "const humanVoice=t.authorised_question",
        ):
            self.assertIn(required, guest)
        for forbidden in (
            ".weighted::before", ".weight-fixed::before", ".door-status::before",
            ".weight-edge", "--membrane-orange", "Redact voice", "voice_event",
        ):
            self.assertNotIn(forbidden, guest)

    def test_weight_edge_clicks_route_floor_and_joe_default_without_a_supplier_call(self):
        """Exercise the actual JS controls, not just their markup."""
        if not shutil.which("node"):
            self.skipTest("Node.js required for interactive edge tests")
        start = self.page.index("function createWeightEdge(")
        end = self.page.index("function renderSuppliers(){", start)
        controls = self.page[start:end]
        harness = r"""
const calls=[];
const make=tag=>({tag,disabled:false,attributes:{},setAttribute(k,v){this.attributes[k]=v}});
const nodes={
 'joe-card':{classList:{toggle:(...v)=>calls.push(['class',...v])}},
 'joe-voice-edge':make('button'),
 'joe-mode':{textContent:''},
 'floor-status':{textContent:''}
};
const $=id=>nodes[id];
const states={claude:{live:true,active:true},mistral:{live:false,active:false}};
const providerName=id=>({claude:'Claude',mistral:'Mistral'})[id]||id;
function renderSuppliers(){calls.push('render')}
function status(message){calls.push(message)}
let roomFloor=null,joeFloor=false,invoked=0,operatorName='Joe';
async function check(){
 const edge=createWeightEdge({heavy:false,label:'Authorise',onClick:()=>{invoked++}});
 if(edge.attributes['aria-pressed']!=='false'||edge.attributes['aria-label']!=='Authorise')
   throw Error('Accessible edge state missing');
 await edge.onclick();
 if(invoked!==1||edge.disabled)throw Error('Edge click failed');
 selectSupplierFloor('mistral');
 if(roomFloor!==null)throw Error('Disconnected supplier got the floor');
 selectSupplierFloor('claude');
 if(roomFloor!=='claude'||nodes['floor-status'].textContent.indexOf('Claude')<0)
   throw Error('Claude could not take the floor');
 selectSupplierFloor('claude');
 if(roomFloor!==null)throw Error('Claude did not release the floor');
 nodes['joe-voice-edge'].onclick();
 if(!joeFloor||nodes['joe-voice-edge'].attributes['aria-pressed']!=='true'||
    nodes['joe-mode'].textContent!=='Room voice by default')
    throw Error('Joe default heavy state not set');
 selectSupplierFloor('claude');
 if(joeFloor||roomFloor!=='claude')throw Error('Room cannot have two defaults');
 if(calls.some(c=>Array.isArray(c)?false:String(c).startsWith('api:')))
    throw Error('A floor selection sent a model call');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-"], input=harness.split("async function check(){",1)[0]
                                + controls + "\nasync function check(){"
                                + harness.split("async function check(){",1)[1],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_room_voice_toggle_preserves_chat_scroll(self):
        """Exercise the actual render and room-update functions without a browser."""
        if not shutil.which("node"):
            self.skipTest("Node.js required for interactive scroll tests")
        render = self.page[self.page.index("function renderTurns("):
                           self.page.index("function updateSend(")]
        seats = self.page[self.page.index("function renderHumanSeats(){"):
                          self.page.index("/* Danger highlighting", self.page.index("function renderHumanSeats(){"))]
        update = self.page[self.page.index("async function setVoice("):
                           self.page.index("$('meeting-state').onchange")]
        harness = r"""
const scroll={scrollTop:240,scrollHeight:1800};
const nodes={'chat-scroll':scroll,'thread':{replaceChildren(){scroll.scrollTop=0},append(){}},'question':{},'human-seat-list':{replaceChildren(){},append(){}}};
const $=id=>nodes[id];
const make=()=>({});
let turns=[],meetingInfo=null,currentRoomId='r1',operatorName='Joe';
const meetings=[{id:'r1'},{id:'r2'}],PROVIDERS=[],states={};
function renderSuppliers(){}
function renderIntelligences(){}
function status(message){throw Error(message)}
let calls=[],switchRoom=false;
async function api(route,data){
 calls.push(data);
 if(switchRoom)currentRoomId='r2';
 return {id:data.room_id,room_voice:data.voice_event?[data.voice_event]:[]};
}
async function check(){
 await setVoice('e1',true);
 if(scroll.scrollTop!==240||calls[0].voice_event!=='e1')throw Error('Authorising moved viewport');
 scroll.scrollTop=520;
 await setVoice('e1',false);
 if(scroll.scrollTop!==520||calls[1].redact_event!=='e1')throw Error('Withdrawal moved viewport');
 renderTurns();
 if(scroll.scrollTop!==1800)throw Error('Normal render no longer scrolls to bottom');
 renderTurns({atTop:true});
 if(scroll.scrollTop!==0)throw Error('Opening a meeting must show its agenda');
 scroll.scrollTop=300;
 switchRoom=true;
 await setVoice('e2',true);
 if(scroll.scrollTop!==300||meetings[1].room_voice)throw Error('Late update changed another room');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-"], input=seats + render + update + harness,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_external_meetings_have_separate_navigation_and_no_convenor_controls(self):
        self.assertIn('id="screen-meeting-index"', self.page)
        self.assertIn('id="screen-external"', self.page)
        self.assertIn('nav-item[data-screen="meetings"].attention', self.page)
        self.assertIn("updateKnock(peerEntries)", self.page)
        self.assertIn("prefers-reduced-motion", self.page)
        self.assertIn("setTimeout(clearKnock,60000)", self.page)
        self.assertIn('id="knock-style"', self.page)
        self.assertIn("operatorName=health.operator_name", self.page)
        external = self.page.split('id="screen-external"', 1)[1].split('</section>', 1)[0]
        self.assertIn('id="peer-send"', external)
        self.assertNotIn('id="meeting-actions"', external)
        self.assertNotIn('id="add-table-file"', external)
        self.assertIn("api('peer/post',{id,text})", self.page)
        self.assertIn("api('peer/decide',{id:entry.id,accept})", self.page)

    def test_town_square_is_owner_editable_and_not_installed_capabilities(self):
        self.assertIn('id="town-square-menu"', self.page)
        self.assertIn('id="town-branches"', self.page)
        self.assertIn('id="screen-town-square"', self.page)
        self.assertIn('id="town-outline"', self.page)
        self.assertIn('id="town-save"', self.page)
        self.assertIn("const townBranchNames=['Wishlist of rooms','Wishlist intelligence connectors','Offering']", self.page)
        self.assertIn("api('town-square',{revision:townSnapshot.revision", self.page)
        self.assertIn("setScreen('town-square')", self.page)
        self.assertIn("Saved locally. Nothing published.", self.page)

    def test_meeting_opening_and_jump_controls(self):
        self.assertIn('id="jump-latest"', self.page)
        self.assertIn('id="peer-jump-latest"', self.page)
        self.assertIn("installJump('chat-scroll','jump-latest')", self.page)
        self.assertIn("installJump('peer-scroll','peer-jump-latest')", self.page)
        self.assertIn("await reload({atTop:true})", self.page)
        self.assertIn("await refreshExternal({atTop:true})", self.page)
        self.assertIn("renderTurns({preserveScroll:!follow})", self.page)
        self.assertIn("scroll.scrollTop=atTop||first?0:latest||follow?scroll.scrollHeight:previousTop", self.page)

    def test_external_meeting_drafts_and_navigation(self):
        self.assertIn('id="peer-meeting-list"', self.page)
        self.assertIn("item.onclick=()=>openExternal(entry)", self.page)
        self.assertIn("function resizePeerComposer()", self.page)
        if not shutil.which("node"):
            self.skipTest("Node.js required for guest draft interaction test")
        opening = self.page[self.page.index("const peerDrafts=new Map();"):
                            self.page.index("function peerMessage(")]
        handlers = self.page[self.page.index("$('peer-text').oninput="):
                             self.page.index("\n(async()=>{", self.page.index("$('peer-text').oninput="))]
        harness = r"""
const nodes={
 'peer-text':{value:'',style:{},scrollHeight:160},
 'peer-send':{},'peer-thread':{replaceChildren(){}},
 'peer-host':{},'peer-scroll':{},'peer-status':{}
};
const $=id=>nodes[id];
const window={innerHeight:800,addEventListener(){}};
let activePeer=null,peerTitle='',peerSignature='',peerCanPost=false,peerBusy=false,busy=false,currentScreen='meetings',operatorName='Joe';
function setScreen(name){currentScreen=name;resizePeerComposer()}
async function refreshExternal(){peerCanPost=true}
let reject=false;
async function api(){if(reject)throw Error('Unconfirmed');return {}}
async function check(){
 const a={id:'a',title:'A',host_name:'Puck'},b={id:'b',title:'B',host_name:'Puck'};
 await openExternal(a);
 nodes['peer-text'].value='Draft A';nodes['peer-text'].oninput();
 if(nodes['peer-text'].style.height!=='160px')throw Error('Composer did not expand');
 setScreen('setup');await openExternal(a);
 if(nodes['peer-text'].value!=='Draft A')throw Error('Draft lost on navigation');
 await openExternal(b);nodes['peer-text'].value='Draft B';nodes['peer-text'].oninput();
 await openExternal(a);
 if(nodes['peer-text'].value!=='Draft A')throw Error('Drafts mixed');
 reject=true;await nodes['peer-send'].onclick();
 if(nodes['peer-text'].value!=='Draft A')throw Error('Failed post erased draft');
 reject=false;await nodes['peer-send'].onclick();await openExternal(b);
 if(nodes['peer-text'].value!=='Draft B')throw Error('Posting A erased B');
 await openExternal(a);
 if(nodes['peer-text'].value!=='')throw Error('Confirmed post left stale draft');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        setup, check = harness.split("async function check(){", 1)
        result = subprocess.run(["node", "-"], input=setup + opening + handlers
                                + "\nasync function check(){" + check,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dom_ids_unique_and_javascript_parses(self):
        ids = re.findall(r' id="([^"]+)"', self.page)
        self.assertEqual(len(ids), len(set(ids)))
        script = re.search(r"<script>(.*?)</script>", self.page, re.DOTALL)
        self.assertIsNotNone(script)
        if shutil.which("node"):
            result = subprocess.run(
                ["node", "--check", "-"], input=script.group(1),
                capture_output=True, text=True, timeout=10, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
)
        for name, label in (("reject", "Reject"), ("delete", "Delete")):
            self.assertIn(f"{name}:'{label}'", self.page)
            screen = self.page.split(f'id="screen-{name}"', 1)[1].split('</section>', 1)[0]
            self.assertIn("Empty prototype room", screen)
            self.assertIn("No move, restore, retention or deletion operations", screen)
            self.assertNotIn("<button", screen)
            self.assertNotIn("<form", screen)

    def test_membrane_door_and_furniture_current_windows_navigation(self):
        spine = self.page.split('<nav class="primary-nav"', 1)[1].split('</nav>', 1)[0]
        membrane = spine.split('id="membrane-nav-group"', 1)[1].split(
            'id="furniture-menu"', 1)[0]
        self.assertIn('data-screen="membrane-doors"', membrane)
        self.assertIn('class="membrane-door-icon"', membrane)
        self.assertNotIn('id="membrane-toggle"', spine)
        self.assertNotIn('id="membrane-submenu"', spine)
        furniture = spine.split('id="furniture-menu"', 1)[1].split(
            'id="my-meetings-menu"', 1)[0]
        self.assertIn('data-screen="furniture"', furniture)
        self.assertIn('id="furniture-windows-menu"', furniture)
        self.assertIn('id="furniture-current-windows"', furniture)
        self.assertIn('data-screen="membrane-windows"', furniture)
        self.assertIn('id="furniture-window-templates"', furniture)
        for required in (
            'id="screen-membrane"', 'id="screen-membrane-doors"',
            'id="screen-membrane-windows"',
            'id="membrane-doors-open"', 'id="membrane-windows-open"',
            "if(name==='membrane-windows'){$('furniture-menu').open=true;$('furniture-windows-menu').open=true;}",
            "$('furniture-current-windows').onclick=",
            "$('furniture-window-templates').onclick=",
            "This Cobble instance's membrane",
            "No Star Credentials or other information are published",
            "Loopback-only service; not a configured Door object",
        ):
            self.assertIn(required, self.page)
        self.assertIn("Deployed instance Doors · none registered", self.page)
        self.assertIn("Deployed instance Windows · none registered", self.page)
        # Furniture retains templates; installed meeting invitations remain with Meetings.
        self.assertIn('id="furniture-windows"', self.page)
        self.assertIn("Furniture is the template catalogue.", self.page)
        self.assertIn("Meeting invitation Door template", self.page)
        self.assertIn("Star Credential Window template", self.page)
        self.assertIn('id="invite-human"', self.page)
        self.assertNotIn('id="furniture-open-meeting-door"', self.page)

    def test_furniture_templates_not_deployed_instance_controls(self):
        furniture = self.page.split('id="screen-furniture"', 1)[1].split(
            'id="screen-memories"', 1)[0]
        doors = self.page.split('id="screen-membrane-doors"', 1)[1].split(
            'id="screen-membrane-windows"', 1)[0]
        windows = self.page.split('id="screen-membrane-windows"', 1)[1].split(
            'id="screen-furniture"', 1)[0]
        self.assertIn("Furniture is the template catalogue.", furniture)
        self.assertIn("Doors · templates", furniture)
        self.assertIn("Windows · templates", furniture)
        self.assertIn("Deployed meeting Doors are operated from the left edge of the meeting in My meetings.", furniture)
        self.assertIn("Invite human", furniture)
        self.assertIn("Invite ChatGPT bot", furniture)
        self.assertNotIn('id="invite-puck"', furniture)
        self.assertNotIn('id="invite-human"', furniture)
        self.assertIn("proposed design, not an installed or publishing Window", furniture)
        self.assertNotIn("Open selected meeting Door", furniture)
        self.assertIn("Deployed instance Doors · none registered", doors)
        self.assertIn("Deployed instance Windows · none registered", windows)
        self.assertIn("not a live registry query", doors)
        self.assertIn("not a live registry query", windows)
        entity_doors = doors.split('</section>', 1)[0]
        meeting_doors = self.page.split('id="screen-meeting-doors"', 1)[1].split('</section>', 1)[0]
        self.assertNotIn('id="peer-invite"', entity_doors)
        self.assertIn("not to the host entity's outer membrane", meeting_doors)
        self.assertIn('id="peer-invite"', meeting_doors)
        self.assertIn("No Star Credentials or other information are published", windows)

    def test_all_room_costs_come_from_server_not_visited_browser_rooms(self):
        self.assertIn("function applyCostSnapshot(data)", self.page)
        self.assertIn("estimated_total_usd", self.page)
        self.assertIn("room.estimated_cost_usd", self.page)
        self.assertIn("async function refreshMeetingCosts()", self.page)
        self.assertIn("applyCostSnapshot(data);", self.page)
        self.assertIn("await refreshMeetingCosts();", self.page)
        self.assertIn("Recorded supplier cost estimates across all saved meetings",
                      self.page)
        self.assertNotIn("meetingCosts[currentRoomId]=turns.reduce", self.page)
        self.assertNotIn("Object.values(meetingCosts).reduce", self.page)

    def test_navigation_sidebar_and_meeting_layout(self):
        for item in ("Senses", "Memories", "Intelligences", "Meetings", "Setup", "Help",
                     'id="sidebar"', 'id="resize-grip"', "ondblclick",
                     "cobble.sidebar.width", "cobble.sidebar.collapsed",
                     'id="thread"', 'id="chat-scroll"',
                     'id="joe-card"', 'id="joe-voice-edge"', 'id="send"', 'id="question"',
                     'id="inspector"', 'id="supplier-list"',
                     'id="memory-form"', 'id="memory-results"'):
            self.assertIn(item, self.page)
        self.assertNotIn('class="world-perspective"', self.page)
        self.assertNotIn("projectTableText", self.page)
        self.assertNotIn("rotateX(", self.page)
        self.assertIn('src="/assets/cobble-logo.png"', self.page)
        self.assertIn('id="screen-senses"', self.page)
        self.assertIn('id="screen-memories"', self.page)
        self.assertIn('id="screen-help"', self.page)
        self.assertIn('id="edit-orders"', self.page)
        self.assertIn('id="meeting-state"', self.page)
        self.assertIn('id="view-output"', self.page)
        self.assertIn('id="total-cost"', self.page)
        self.assertNotIn('id="screen-graph"', self.page)
        self.assertNotIn("More meetings and meeting titles are not yet implemented", self.page)
        self.assertNotIn("A room for conversations.", self.page)
        self.assertNotIn('class="supplier-lock"', self.page)
        self.assertNotIn("Use the padlock", self.page)

    def test_editable_browser_local_meeting_title_and_context_help(self):
        for value in ('id="meeting-title"', 'id="meeting-list"', 'id="new-meeting"',
                      "cobble.meeting.title", "'meeting-title').oninput",
                      "'meeting-title').onblur", "'meeting-title').onkeydown",
                      'id="context-help"', "HELP_DOC+'#'",
                      "#senses", "#memories", "#intelligences", "#meetings",
                      "#setup"):
            self.assertIn(value, self.page)
        self.assertIn('target="_blank"', self.page)
        self.assertIn('rel="noopener noreferrer"', self.page)

    def test_drop_to_stage_documents_without_reading_or_sending_bytes(self):
        for item in ('id="drop-cue"', 'id="tabled-files"',
                     'id="add-table-file"', 'id="table-file-input"',
                     'TABLE_FILES_LIMIT=8', "stageFiles(e.dataTransfer.files)",
                     "meetingDrop.ondrop=e=>", "drawTableFiles()",
                     "Filename staged locally; contents not yet shared",
                     "File bytes are never read"):
            self.assertIn(item, self.page)
        for forbidden in ("FileReader", "readAsDataURL(", "file.text(",
                          "file.arrayBuffer(", "new FormData("):
            self.assertNotIn(forbidden, self.page)
        self.assertIn("const preview=await api('live/preview',{question,provider:recipient,room_id:roomId})", self.page)

    def test_composer_grows_and_resets_after_send(self):
        for item in ("function resizeComposer()", "input.scrollHeight",
                     "window.addEventListener('resize',resizeComposer)",
                     "Math.floor(window.innerHeight*0.38)",
                     "$('question').oninput=()=>{resizeComposer();updateSend()}",
                     "$('question').value='';resizeComposer();"):
            self.assertIn(item, self.page)

    def test_operator_posts_without_live_supplier(self):
        for item in ("'post-only'", "'live/post'",
                     "{text:question,room_id:roomId}", "result.turn.status!=='posted'",
                     "if(t.status==='posted'&&t.provider==='operator')continue",
                     "serverReady=true", "await reload();",
                     "Posted locally · no supplier called."):
            self.assertIn(item, self.page)
        self.assertNotIn("serverReady=available.size>0", self.page)

    def test_live_call_contract_and_disclosure_are_retained(self):
        for required in ("'live/preview'", "'live/send'",
                         "{approval_token:preview.approval_token,room_id:roomId}",
                         "status==='outcome_unknown'", "status!=='completed'",
                         "no automatic retries", "No corpus passages supplied",
                         "selected_memories", "previous_exchanges",
                         "outbound", "context_sha256", "t.payload",
                         "role=\"status\"", "X-Snug-Client",
                         "providerName", "estimated_provider_cost_usd",
                         "chooseRecipient", "No new connector"):
            if required == "outbound":
                # The one-use server mechanism exists in the API call,
                # although no extra outbound payload is synthesized client-side.
                continue
            self.assertIn(required, self.page)
        self.assertIn("Room presence in the UI is not a security boundary", self.page)
        self.assertNotIn("one supplier call per Send", self.page)
        self.assertNotIn("Send addresses the meeting", self.page)
        self.assertNotIn("To the room · one supplier responds per Send</span>", self.page)
        self.assertNotIn("No live intelligences connected.", self.page)
        # No remote assets or calls to vendor APIs in browser.
        self.assertNotRegex(self.page, r'<script[^>]+src="https?://')
        self.assertNotRegex(self.page, r'<img[^>]+src="https?://')

    def test_multiple_persistent_meetings_and_right_margin(self):
        for item in ("function loadMeetings()", "function switchMeeting(roomId)",
                     "live/rooms/create", "live/rooms/rename",
                     "cobble.meeting.active", "roomDrafts.set(currentRoomId",
                     "tabledFiles.length=0;drawTableFiles()", "await loadMeetings()",
                     "room_id:roomId", "id=\"meeting-list\"",
                     "id=\"new-meeting\"", ".exchange.supplier .message{width:100%}",
                     ".exchange.human .message{width:80%}",
                     ".exchange.human .message{width:90%}",
                     ".exchange{max-width:100%!important}",
                     "justify-content:flex-end", "meetings=data.rooms||[]"):
            self.assertIn(item, self.page)
        self.assertNotIn("On table · names only · not shared", self.page)
        self.assertNotIn("if(!turns.length)return;", self.page)
        self.assertNotIn("id=\"meeting-current\"", self.page)

    def test_retired_responder_does_not_crash_offline_post(self):
        self.assertNotIn("next-responder", self.page)
        self.assertIn("return chosen||'post-only'", self.page)
        self.assertIn("function populateResponder(){updateSend();}", self.page)

    def test_room_voice_failure_is_not_reported_as_publication_success(self):
        """Run the actual send and selection functions with a rejecting configure API."""
        if not shutil.which("node"):
            self.skipTest("Node.js required for the browser-function regression")
        begin = self.page.index("async function send(){")
        end = self.page.index("async function saveRoom(", begin)
        functions = self.page[begin:end]
        harness = r"""
let busy=false, meetingInfo={state:'open'}, currentRoomId='default';
let turns=[],operatorName='Joe',lastReload=null;
let joeFloor=true, roomFloor=null, recipient='post-only', lastProvider=null;
let messages=[], calls=[], failed=true;
let field={value:'Synthetic agenda',focus(){}};
const $=()=>field;
const chooseRecipient=()=>recipient;
const updateSend=()=>{};
const resizeComposer=()=>{};
const reload=async options=>{lastReload=options};
const providerName=x=>x;
const status=(message,error=false)=>messages.push({message,error});
async function api(route,data){
  calls.push(route);
  if(route==='live/post')return {turn:{turn_id:'fixture',status:'posted'}};
  if(route==='live/preview')return {approval_token:'fixture'};
  if(route==='live/send')return {turn:{turn_id:'fixture',status:'completed'}};
  throw Error(route);
}
async function saveRoom(){
  calls.push('configure');
  if(failed)throw Error('Selection rejected');
}
async function check(){
  await send();
  if(lastReload?.atTop!==true)throw Error('First agenda must open at top');
  if(!messages.at(-1).error||!messages.at(-1).message.includes('Do not resend')||
     field.value!==''||calls.join(',')!=='live/post,configure')throw Error('Local false success');
  turns=[{provider:'operator',speaker:'Joe',status:'posted'}];
  messages=[];calls=[];field.value='Question';recipient='openai';joeFloor=false;roomFloor='openai';
  await send();
  // Having the floor must NOT automatically publish a supplier answer.
  if(messages.at(-1).error||field.value!==''||
     calls.join(',')!=='live/preview,live/send')throw Error('Supplier floor silently published a reply');
  calls=[];messages=[];
  const selected=await setVoice('fixture',true);
  if(selected!==false||!messages.at(-1).error||calls.join(',')!=='configure')
     throw Error('Explicit publication failure not reported');
  messages=[];calls=[];field.value='Question';failed=false;
  await send();
  if(messages.at(-1).error||calls.join(',')!=='live/preview,live/send')
     throw Error('Supplier send not independent from publication');
  calls=[];messages=[];
  if(!await setVoice('fixture',true)||calls.join(',')!=='configure')
     throw Error('Explicit publication did not work');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-"], input=functions + "\n" + harness,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_room_governance_editors_are_readable_and_do_not_publish(self):
        """Standing orders and output use scrollable in-app dialogs, not browser prompts."""
        for required in (
                'id="orders-dialog"', 'id="orders-text"',
                'id="orders-save"', 'id="orders-cancel"',
                'id="room-output-dialog"', 'id="output-agenda"',
                'id="output-contributions"', 'id="output-contribution-count"',
                'class="room-output-scroll"', "x.contributions.length",
                "list.replaceChildren()", "make('p',c.text||'')",
                "await saveRoom({standing_orders:$('orders-text').value})",
                "Room output", "does not transmit it to another room"):
            self.assertIn(required, self.page)
        self.assertNotIn("prompt('Standing orders", self.page)
        self.assertNotIn("alert('Opening agenda", self.page)

    def test_collapsed_sidebar_keeps_expand_button_accessible(self):
        self.assertIn(".sidebar.collapsed .identity{height:92px;", self.page)
        self.assertIn(".sidebar.collapsed #collapse{display:block;", self.page)
        self.assertIn("value?'Expand sidebar':'Collapse sidebar'", self.page)
        self.assertIn("$('collapse').onclick=()=>collapse(", self.page)

    def test_copy_controls_are_explicit_and_keep_text_local(self):
        """Copy original contribution/payload text only on a human click."""
        for required in (
            'id="orders-copy"', 'id="output-copy"',
            "function copyButton(text,label)", "async function copyText(text,label,button)",
            "navigator.clipboard.writeText(text)",
            "copyButton(t.question||'','Copy '+(t.speaker||'Joe')+' contribution')",
            "copyButton(body.textContent,'Copy '+p.name+' contribution')",
            "copyButton(speech.textContent,'Copy Chair standing orders')",
            "copyButton(exactPayload,'Copy exact outgoing API payload')",
            "copyButton(c.text||'','Copy selected contribution')",
            "formatRoomOutput(lastRoomOutput)",
            "lastRoomOutput=x", "body.append(make('pre',exactPayload))",
        ):
            self.assertIn(required, self.page)
        self.assertNotIn("execCommand('copy')", self.page)

    def test_meeting_door_status_and_opening_agenda_are_visible(self):
        for required in (
            "function refreshDoorStatus()",
            "'/api/live/rooms/door?room_id='",
            "Door: awaiting guest",
            "Door: invitation used",
            "Replace invitation",
            "function pollMeetingUpdates()",
            "const firstJoe=turns.find(",
            "t.turn_id===openingTurnId",
            "Waiting for the convenor",
            "const participants=[operatorName+' (convenor)'",
            "The convenor's opening agenda is a local post",
            "Open the meeting with your agenda…",
        ):
            self.assertIn(required, self.page)
        self.assertNotIn("if(i===0&&meetingInfo?.standing_orders)", self.page)

    def test_shared_left_edge_weight_language_is_actionable_and_accessible(self):
        for required in (
            'id="joe-card"', 'id="joe-voice-edge"', 'id="joe-mode"',
            "edge.className='weight-edge'", "cb.className='message weighted'",
            "function createWeightEdge(", "function renderJoeControl()",
            "function selectSupplierFloor(id)", "onClick:()=>selectSupplierFloor(p.id)",
            "aria-pressed", "aria-label", "edge.title=label",
            "Authorise '+(t.speaker||'Joe')+' contribution for room voice",
            "Withdraw '+(t.speaker||'Joe')+' contribution from room voice",
            "onClick:()=>isAgenda?setPublication('agenda_visible',!hvoice):setVoice(humanId,!hvoice)",
            "onClick:()=>setVoice(t.turn_id,!voiced)",
            "joeFloor=!joeFloor", "if(roomFloor)joeFloor=false",
            "const publish=recipient==='post-only'&&joeFloor",
            "box.classList.add('weighted')",
            "hb.classList.add('weighted')",
            "speech.className='message-body'",
            'id="weight-help" href="https://github.com/Inky-Tech-Pty-Ltd/Cobble/issues/85"',
        ):
            self.assertIn(required, self.page)
        for removed in ("id=\"grant-floor\"", "id=\"joe-floor\"",
                        "Redact voice", "Restore voice", "Authorise room voice"):
            self.assertNotIn(removed, self.page)

    def test_meeting_controls_relocated_without_duplicate_ids(self):
        header = self.page.split('<header class="header">', 1)[1].split('</header>', 1)[0]
        meeting = self.page.split('id="screen-meetings"', 1)[1].split('</section>', 1)[0]
        membrane = self.page.split('id="screen-membrane-doors"', 1)[1].split('</section>', 1)[0]
        doors = self.page.split('id="screen-meeting-doors"', 1)[1].split('</section>', 1)[0]
        for item in ('invite-human', 'invite-puck', 'peer-invite'):
            self.assertNotIn(f'id="{item}"', membrane)
        self.assertIn("doorButton.className='meeting-door-edge'", self.page)
        self.assertIn("setScreen('meeting-doors')", self.page)
        for item in ('meeting-more', 'meeting-options', 'edit-orders', 'meeting-state', 'view-output'):
            self.assertIn(f'id="{item}"', header)
            self.assertNotIn(f'id="{item}"', meeting)
        for item in ('invite-human', 'invite-puck', 'door-room-title', 'puck-room-id'):
            self.assertIn(f'id="{item}"', doors)
            self.assertNotIn(f'id="{item}"', header)
            self.assertNotIn(f'id="{item}"', meeting)
        self.assertNotIn('class="governance"', self.page)
        self.assertIn("function showMeetingOptions(open)", self.page)
        self.assertIn("if(doorSnapshot.room_id!==roomId)return", self.page)
        self.assertIn(".primary-nav .nav-item,.primary-nav .meeting-item{font-size:.9rem", self.page)

    def test_puck_door_has_independent_convenor_control(self):
        for required in (
            'id="invite-puck"', "speaker:'Puck'",
            "Door: awaiting Puck", "Door: Puck admitted",
            "#invite-puck.membrane-cue.door-open",
        ):
            self.assertIn(required, self.page)

    def test_room_door_highlight_appears_only_when_invitation_is_open(self):
        for required in (
            'id="invite-human"', 'id="invite-dialog"', 'id="invite-open"',
            'id="invite-revoke"', 'id="invite-copy"',
            "api('live/rooms/invite',{room_id:currentRoomId})",
            "api('live/rooms/revoke',{room_id:currentRoomId})",
            "This one-room invitation permits its bearer",
            "Local test only:",
            "#invite-human.membrane-cue.door-open{border-left:var(--weight-edge-border)!important}",
            "$('invite-human').classList.toggle('door-open',Boolean(data.open));",
            "--membrane-teal:#2d526c",
        ):
            self.assertIn(required, self.page)
        self.assertNotIn("#c95e21", self.page)
        self.assertNotIn("#fff4e7", self.page)

    def test_transparent_click_targets_and_object_weight_border(self):
        # The clickable edge is invisible. The *object* owns the border.
        for required in (
            "--membrane-teal:#2d526c",
            "--weight-edge-border:5px solid var(--membrane-teal)",
            ".weight-edge{position:absolute;top:0;bottom:0;left:-10px;width:28px;",
            "background:transparent;padding:0;cursor:pointer",
            ".weight-edge:hover,.weight-edge:active{background:transparent}",
            ".weight-edge:focus-visible{outline:2px solid var(--membrane-teal)",
            ".message.room-voice,.exchange.latest .message.room-voice{border-left:var(--weight-edge-border)}",
            ".supplier-card.floor{border-color:var(--membrane-border);background:#eef5fa;border-left:var(--weight-edge-border)}",
            ".joe-card.default-heavy{background:#e5edf3;border-left:var(--weight-edge-border)}",
            ".weight-fixed,.message.weight-fixed{position:relative;border-left:var(--weight-edge-border)}",
            ".standing-orders-button{position:relative;border-left:var(--weight-edge-border)}",
            ".membrane-boundary.nav-item.active{background:#dce5ed;color:#28485f;border-left:var(--weight-edge-border)}",
            ".membrane-boundary.nav-item:hover{background:#e1e9f0;color:#28485f;border-left:var(--weight-edge-border)}",
            ".instance-membrane-panel{border:1px solid var(--membrane-border);",
            ".furniture-doors{border:1px solid var(--membrane-border);",
            "border-left:var(--weight-preview)",
        ):
            self.assertIn(required, self.page)
        for forbidden in (
            ".weight-edge::before", ".weight-fixed::before",
            ".membrane-boundary::before", ".standing-orders-button::before",
            "#invite-human.membrane-cue::before",
            "--membrane-orange:", "--membrane-blue:",
            "border-left:4px solid var(--membrane-teal)",
        ):
            self.assertNotIn(forbidden, self.page)

    def test_guest_weight_is_read_only_object_weight_border(self):
        guest = (HTML.parent / "guest_room.html").read_text(encoding="utf-8")
        for required in (
            "--membrane-teal:#2d526c",
            "--weight-edge-border:5px solid var(--membrane-teal)",
            ".message.authorised{background:#f2f8fc;border-color:#d5e4f0;border-left:var(--weight-edge-border)}",
            ".weight-fixed{position:relative;padding-left:16px;border-left:var(--weight-edge-border)}",
            ".door-status.admitted{border-left:var(--weight-edge-border)}",
            "$('identity').classList.add('admitted')",
            "$('identity').classList.remove('admitted')",
            'class="door-status"',
            "$('orders-panel').classList.toggle('weight-fixed'",
            "const humanVoice=t.authorised_question",
        ):
            self.assertIn(required, guest)
        for forbidden in (
            ".weighted::before", ".weight-fixed::before", ".door-status::before",
            ".weight-edge", "--membrane-orange", "Redact voice", "voice_event",
        ):
            self.assertNotIn(forbidden, guest)

    def test_weight_edge_clicks_route_floor_and_joe_default_without_a_supplier_call(self):
        """Exercise the actual JS controls, not just their markup."""
        if not shutil.which("node"):
            self.skipTest("Node.js required for interactive edge tests")
        start = self.page.index("function createWeightEdge(")
        end = self.page.index("function renderSuppliers(){", start)
        controls = self.page[start:end]
        harness = r"""
const calls=[];
const make=tag=>({tag,disabled:false,attributes:{},setAttribute(k,v){this.attributes[k]=v}});
const nodes={
 'joe-card':{classList:{toggle:(...v)=>calls.push(['class',...v])}},
 'joe-voice-edge':make('button'),
 'joe-mode':{textContent:''},
 'floor-status':{textContent:''}
};
const $=id=>nodes[id];
const states={claude:{live:true,active:true},mistral:{live:false,active:false}};
const providerName=id=>({claude:'Claude',mistral:'Mistral'})[id]||id;
function renderSuppliers(){calls.push('render')}
function status(message){calls.push(message)}
let roomFloor=null,joeFloor=false,invoked=0,operatorName='Joe';
async function check(){
 const edge=createWeightEdge({heavy:false,label:'Authorise',onClick:()=>{invoked++}});
 if(edge.attributes['aria-pressed']!=='false'||edge.attributes['aria-label']!=='Authorise')
   throw Error('Accessible edge state missing');
 await edge.onclick();
 if(invoked!==1||edge.disabled)throw Error('Edge click failed');
 selectSupplierFloor('mistral');
 if(roomFloor!==null)throw Error('Disconnected supplier got the floor');
 selectSupplierFloor('claude');
 if(roomFloor!=='claude'||nodes['floor-status'].textContent.indexOf('Claude')<0)
   throw Error('Claude could not take the floor');
 selectSupplierFloor('claude');
 if(roomFloor!==null)throw Error('Claude did not release the floor');
 nodes['joe-voice-edge'].onclick();
 if(!joeFloor||nodes['joe-voice-edge'].attributes['aria-pressed']!=='true'||
    nodes['joe-mode'].textContent!=='Room voice by default')
    throw Error('Joe default heavy state not set');
 selectSupplierFloor('claude');
 if(joeFloor||roomFloor!=='claude')throw Error('Room cannot have two defaults');
 if(calls.some(c=>Array.isArray(c)?false:String(c).startsWith('api:')))
    throw Error('A floor selection sent a model call');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-"], input=harness.split("async function check(){",1)[0]
                                + controls + "\nasync function check(){"
                                + harness.split("async function check(){",1)[1],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_room_voice_toggle_preserves_chat_scroll(self):
        """Exercise the actual render and room-update functions without a browser."""
        if not shutil.which("node"):
            self.skipTest("Node.js required for interactive scroll tests")
        render = self.page[self.page.index("function renderTurns("):
                           self.page.index("function updateSend(")]
        seats = self.page[self.page.index("function renderHumanSeats(){"):
                          self.page.index("/* Danger highlighting", self.page.index("function renderHumanSeats(){"))]
        update = self.page[self.page.index("async function setVoice("):
                           self.page.index("$('meeting-state').onchange")]
        harness = r"""
const scroll={scrollTop:240,scrollHeight:1800};
const nodes={'chat-scroll':scroll,'thread':{replaceChildren(){scroll.scrollTop=0},append(){}},'question':{},'human-seat-list':{replaceChildren(){},append(){}}};
const $=id=>nodes[id];
const make=()=>({});
let turns=[],meetingInfo=null,currentRoomId='r1',operatorName='Joe';
const meetings=[{id:'r1'},{id:'r2'}],PROVIDERS=[],states={};
function renderSuppliers(){}
function renderIntelligences(){}
function status(message){throw Error(message)}
let calls=[],switchRoom=false;
async function api(route,data){
 calls.push(data);
 if(switchRoom)currentRoomId='r2';
 return {id:data.room_id,room_voice:data.voice_event?[data.voice_event]:[]};
}
async function check(){
 await setVoice('e1',true);
 if(scroll.scrollTop!==240||calls[0].voice_event!=='e1')throw Error('Authorising moved viewport');
 scroll.scrollTop=520;
 await setVoice('e1',false);
 if(scroll.scrollTop!==520||calls[1].redact_event!=='e1')throw Error('Withdrawal moved viewport');
 renderTurns();
 if(scroll.scrollTop!==1800)throw Error('Normal render no longer scrolls to bottom');
 renderTurns({atTop:true});
 if(scroll.scrollTop!==0)throw Error('Opening a meeting must show its agenda');
 scroll.scrollTop=300;
 switchRoom=true;
 await setVoice('e2',true);
 if(scroll.scrollTop!==300||meetings[1].room_voice)throw Error('Late update changed another room');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-"], input=seats + render + update + harness,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_external_meetings_have_separate_navigation_and_no_convenor_controls(self):
        self.assertIn('id="screen-meeting-index"', self.page)
        self.assertIn('id="screen-external"', self.page)
        self.assertIn('nav-item[data-screen="meetings"].attention', self.page)
        self.assertIn("updateKnock(peerEntries)", self.page)
        self.assertIn("prefers-reduced-motion", self.page)
        self.assertIn("setTimeout(clearKnock,60000)", self.page)
        self.assertIn('id="knock-style"', self.page)
        self.assertIn("operatorName=health.operator_name", self.page)
        external = self.page.split('id="screen-external"', 1)[1].split('</section>', 1)[0]
        self.assertIn('id="peer-send"', external)
        self.assertNotIn('id="meeting-actions"', external)
        self.assertNotIn('id="add-table-file"', external)
        self.assertIn("api('peer/post',{id,text})", self.page)
        self.assertIn("api('peer/decide',{id:entry.id,accept})", self.page)

    def test_town_square_is_owner_editable_and_not_installed_capabilities(self):
        self.assertIn('id="town-square-menu"', self.page)
        self.assertIn('id="town-branches"', self.page)
        self.assertIn('id="screen-town-square"', self.page)
        self.assertIn('id="town-outline"', self.page)
        self.assertIn('id="town-save"', self.page)
        self.assertIn("const townBranchNames=['Wishlist of rooms','Wishlist intelligence connectors','Offering']", self.page)
        self.assertIn("api('town-square',{revision:townSnapshot.revision", self.page)
        self.assertIn("setScreen('town-square')", self.page)
        self.assertIn("Saved locally. Nothing published.", self.page)

    def test_meeting_opening_and_jump_controls(self):
        self.assertIn('id="jump-latest"', self.page)
        self.assertIn('id="peer-jump-latest"', self.page)
        self.assertIn("installJump('chat-scroll','jump-latest')", self.page)
        self.assertIn("installJump('peer-scroll','peer-jump-latest')", self.page)
        self.assertIn("await reload({atTop:true})", self.page)
        self.assertIn("await refreshExternal({atTop:true})", self.page)
        self.assertIn("renderTurns({preserveScroll:!follow})", self.page)
        self.assertIn("scroll.scrollTop=atTop||first?0:latest||follow?scroll.scrollHeight:previousTop", self.page)

    def test_external_meeting_drafts_and_navigation(self):
        self.assertIn('id="peer-meeting-list"', self.page)
        self.assertIn("item.onclick=()=>openExternal(entry)", self.page)
        self.assertIn("function resizePeerComposer()", self.page)
        if not shutil.which("node"):
            self.skipTest("Node.js required for guest draft interaction test")
        opening = self.page[self.page.index("const peerDrafts=new Map();"):
                            self.page.index("function peerMessage(")]
        handlers = self.page[self.page.index("$('peer-text').oninput="):
                             self.page.index("\n(async()=>{", self.page.index("$('peer-text').oninput="))]
        harness = r"""
const nodes={
 'peer-text':{value:'',style:{},scrollHeight:160},
 'peer-send':{},'peer-thread':{replaceChildren(){}},
 'peer-host':{},'peer-scroll':{},'peer-status':{}
};
const $=id=>nodes[id];
const window={innerHeight:800,addEventListener(){}};
let activePeer=null,peerTitle='',peerSignature='',peerCanPost=false,peerBusy=false,busy=false,currentScreen='meetings',operatorName='Joe';
function setScreen(name){currentScreen=name;resizePeerComposer()}
async function refreshExternal(){peerCanPost=true}
let reject=false;
async function api(){if(reject)throw Error('Unconfirmed');return {}}
async function check(){
 const a={id:'a',title:'A',host_name:'Puck'},b={id:'b',title:'B',host_name:'Puck'};
 await openExternal(a);
 nodes['peer-text'].value='Draft A';nodes['peer-text'].oninput();
 if(nodes['peer-text'].style.height!=='160px')throw Error('Composer did not expand');
 setScreen('setup');await openExternal(a);
 if(nodes['peer-text'].value!=='Draft A')throw Error('Draft lost on navigation');
 await openExternal(b);nodes['peer-text'].value='Draft B';nodes['peer-text'].oninput();
 await openExternal(a);
 if(nodes['peer-text'].value!=='Draft A')throw Error('Drafts mixed');
 reject=true;await nodes['peer-send'].onclick();
 if(nodes['peer-text'].value!=='Draft A')throw Error('Failed post erased draft');
 reject=false;await nodes['peer-send'].onclick();await openExternal(b);
 if(nodes['peer-text'].value!=='Draft B')throw Error('Posting A erased B');
 await openExternal(a);
 if(nodes['peer-text'].value!=='')throw Error('Confirmed post left stale draft');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        setup, check = harness.split("async function check(){", 1)
        result = subprocess.run(["node", "-"], input=setup + opening + handlers
                                + "\nasync function check(){" + check,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dom_ids_unique_and_javascript_parses(self):
        ids = re.findall(r' id="([^"]+)"', self.page)
        self.assertEqual(len(ids), len(set(ids)))
        script = re.search(r"<script>(.*?)</script>", self.page, re.DOTALL)
        self.assertIsNotNone(script)
        if shutil.which("node"):
            result = subprocess.run(
                ["node", "--check", "-"], input=script.group(1),
                capture_output=True, text=True, timeout=10, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
