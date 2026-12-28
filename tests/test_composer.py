"""Test the JS used by the workbench directly, with no supplier or user data."""
from pathlib import Path
import shutil
import subprocess
import unittest

STATIC = Path(__file__).resolve().parents[1] / "src" / "cobble" / "static"


@unittest.skipUnless(shutil.which("node"), "Node required for composer checks")
class ComposerTests(unittest.TestCase):
    def test_composer(self):
        js = (STATIC / "compose.js").read_text() + (STATIC / "table_files.js").read_text()
        checks = r"""
const assert=require("node:assert/strict");const {File}=require("node:buffer");
const {pastePlan,count,format,paint}=MeetingComposer;
const emoji='😀'.repeat(2499);
assert.equal(count(emoji),2499);
assert.deepEqual(pastePlan(emoji,0,0,'x'),{insert:'x'});
assert.deepEqual(pastePlan(emoji,0,0,'xy'),{attachment:'xy'});
assert.deepEqual(pastePlan(emoji,0,2,'xy'),{insert:'xy'});
const overflow='a\r\n'.repeat(3000);
assert.deepEqual(pastePlan('existing',0,0,overflow),{attachment:overflow});
assert.deepEqual(format('one',0,3,'**'),{text:'**one**',a:2,b:5});
assert.deepEqual(format('**one**',2,5,'**'),{text:'one',a:0,b:3});
assert.equal(format('one\ntwo',0,7,'1. ').text,'1. one\n2. two');
assert.equal(format('one',0,3,'*').text,'*one*');
assert.equal(format('one',0,3,'## ').text,'## one');
assert.equal(format('## one',0,6,'').text,'one');
const files=[];
assert.equal(TableFiles.add(files,[{name:'a',size:10*1024*1024}]),0);
assert.equal(TableFiles.add(files,[{name:'b',size:1}]),1);
assert.equal(files.length,1);
const doc={createElement:node,createDocumentFragment:node};
function node(tag){return {tag,ownerDocument:doc,children:[],append(...n){this.children.push(...n)},
 replaceChildren(...n){this.children=n}}}
function read(n){return typeof n==='string'?n:(n.textContent||'')+n.children.map(read).join('')}
const draft=node('div');
for(const text of ['# Agenda\n**Hello** *world*','- apples\n- pears\n','<img src=x>','[Joe](https://example.org)','😀','> quote','**half','~~~']){
 paint(draft,text,false);
 assert.equal(read(draft),text);
}
paint(draft,'**Bold**',false);
assert(draft.children[0].children.some(el=>el.className==='md-bold'));
paint(draft,'**Bold**',true);
assert.equal(read(draft),'**Bold**');
assert.equal(format('**one**',2,5,'*').text,'***one***');
assert.equal(format('***one***',3,6,'*').text,'**one**');
const staged=[];
const target={},cue={};target.classList={toggle(){}};
TableFiles.bindDrop(target,cue,files=>staged.push(...files));
target.ondrop({dataTransfer:{types:['Files'],files:[{name:'sample.md'}]},preventDefault(){}});
assert.equal(staged[0].name,'sample.md');
assert(cue.hidden);
// Mount the actual editor against a small selection and text-node stand-in.
const nodes={},uploaded=[];
let offsets=[0,0],sent=0;
const document=doc,window={getSelection:()=>({
 rangeCount:1,anchorNode:null,focusNode:null,
 getRangeAt:()=>({startOffset:offsets[0],endOffset:offsets[1]}),
 removeAllRanges(){},addRange(r){offsets=[r.a,r.b]}
})};
class MutationObserver {observe(){}}
const NodeFilter={SHOW_TEXT:4};
doc.getElementById=id=>nodes[id]??=Object.assign(node(id),{
 dataset:{},contains(){return true},addEventListener(){},focus(){},getBoundingClientRect(){return {}}
});
doc.createElement=tag=>Object.assign(node(tag),{setAttribute(){}});
doc.createRange=()=>({selectNodeContents(){},setStart(n,x){this.a=x},setEnd(n,x){this.b=x},
 toString(){return 'x'.repeat(this.b)},getBoundingClientRect(){return {}}});
doc.createTreeWalker=()=>({nextNode(){this.currentNode={length:1e5};return true}});
const field={value:'Hello'};
const editor=MeetingComposer.mount(field,{changed(){},send(){sent++},locked(){return false},
 stage(files){uploaded.push(...files);return true},report(){}});
const rich=nodes['rich-question'];
const key=opts=>rich.onkeydown({preventDefault(){},...opts});
offsets=[0,5];
key({key:'b',ctrlKey:true});assert.equal(field.value,'**Hello**');
key({key:'i',metaKey:true});assert.equal(field.value,'***Hello***');
key({key:'z',ctrlKey:true});assert.equal(field.value,'**Hello**');
key({key:'z',shiftKey:true,metaKey:true});assert.equal(field.value,'***Hello***');
offsets=[11,11];
const paste=text=>rich.onpaste({preventDefault(){},clipboardData:{getData:()=>text}});
paste('x'.repeat(1990));assert.equal(nodes.remaining.textContent,'499 remaining');
paste('y'.repeat(500));assert.equal(uploaded.length,1);
assert.equal(uploaded[0].size,500);assert(uploaded[0].name.endsWith('.txt'));
assert.equal(field.value.length,2001);
offsets=[11,2001];paste('hi');assert.equal(field.value,'***Hello***hi');
assert(nodes.remaining.hidden);
key({key:'Enter',shiftKey:true});assert(field.value.endsWith('\n'));
key({key:'Enter'});assert.equal(sent,1);
field.value='';editor.reset();key({key:'z',ctrlKey:true});assert.equal(field.value,'');
"""
        subprocess.run(["node", "-"], input=js + checks, text=True, check=True, timeout=10)
