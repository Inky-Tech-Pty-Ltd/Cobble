"""Drive the composer input handlers with synthetic selections and files."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "requires Node")
class DraftHistory(unittest.TestCase):
    def test_interleaved_edits(self):
        root = Path(__file__).resolve().parents[1] / "src/cobble/static"
        code = "\n".join((root / asset).read_text() for asset in ("table_files.js", "compose.js"))
        harness = r"""
const assert=require('node:assert/strict');
const File=class {constructor(parts,name){this.name=name;this.size=parts[0].length}};
const node=()=>({append(){},addEventListener(){},setAttribute(){},replaceChildren(){},
 focus(){},dataset:{},ownerDocument:document});
const editor={},field={value:''};
const document={createElement:node,createDocumentFragment:node,
 getElementById:id=>id==='rich-question'?editor:node(),
 createTreeWalker:()=>({nextNode:()=>false}),
 createRange:()=>({setStart(){},setEnd(){},getBoundingClientRect:()=>({})})};
Object.assign(editor,node(),{childNodes:[],getBoundingClientRect:()=>({})});
const NodeFilter={SHOW_TEXT:4},MutationObserver=class {observe(){}};
const window={getSelection:()=>({rangeCount:0,removeAllRanges(){},addRange(){}})};
const files=[],stage=batch=>!composer.editFiles(()=>TableFiles.add(files,batch));
const composer=MeetingComposer.mount(field,{files,stage,locked:()=>false,changed(){},report(){}});
const type=text=>{for(const data of text)editor.onbeforeinput({
 inputType:'insertText',data,cancelable:true,preventDefault(){}})};
const key=(key,shiftKey=false)=>editor.onkeydown({key,ctrlKey:true,shiftKey,preventDefault(){}});
const check=(text,n)=>assert.deepEqual([field.value,files.length],[text,n]);
type('Hello');key('z');check('',0);key('y');check('Hello',0);
const batch=['a','b'].map(name=>new File(['abc'],name));
stage(batch);type(' Joe');key('z');check('Hello',2);
key('z');check('Hello',0);key('z',true);assert.deepEqual(files,batch);
composer.editFiles(()=>files.splice(0,1));check('Hello',1);
key('z');assert.deepEqual(files,batch);
editor.onpaste({preventDefault(){},clipboardData:{getData:()=>'x'.repeat(2600)}});
check('Hello',3);key('z');check('Hello',2);
type('!');key('y');check('Hello!',2);
field.value='';files.length=0;composer.reset();
stage(batch);files.length=0;composer.reset();key('z');check('',0);
"""
        subprocess.run(["node", "-e", code + harness], check=True)
