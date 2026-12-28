/* Markdown is the single draft. Render only text nodes and local formatting.
   Hidden syntax remains in textContent, preserving UTF-16 selection offsets. */
const MeetingComposer=(()=>{
 const limit=2500;
 const count=s=>Array.from(s).length;
 function splice(text,a,b,insert){return text.slice(0,a)+insert+text.slice(b)}
 function pastePlan(text,a,b,plain){
  const insert=plain.replace(/\r\n?/g,'\n');
  return count(splice(text,a,b,insert))>limit?{attachment:plain}:{insert};
 }
 const keys=[
  ['b','Bold','**'],['i','Italic','*'],['e','Code','\x60'],['shift+x','Strike','~~'],
  ['k','Link','link'],['shift+7','Numbered','1. '],['shift+8','Bullets','- '],
  ['shift+9','Quote','> '],['alt+1','Heading 1','# '],['alt+2','Heading 2','## '],
  ['alt+3','Heading 3','### '],['alt+0','Paragraph','']
 ];
 function format(text,a,b,mark){
  if(!mark||mark.endsWith(' ')){
   const start=a?text.lastIndexOf('\n',a-1)+1:0;
   const end=text.indexOf('\n',Math.max(a,b-1));
   const block=text.slice(start,end<0?text.length:end);
   const lines=block.split('\n');
   const remove=mark&&lines.every(l=>mark==='1. '?/^\d+\. /.test(l):l.startsWith(mark));
   const value=lines.map((l,i)=>(remove?'':mark==='1. '?(i+1)+'. ':mark)+l.replace(/^(?:#{1,6}|[-+*>]|\d+\.) /,'')).join('\n');
   const delta=value.length-block.length;
   return {text:splice(text,start,start+block.length,value),a:a===b?Math.max(start,a+delta):start,b:Math.max(start,b+delta)};
  }
  const n=mark.length,selected=text.slice(a,b);
  const boldOnly=mark==='*'&&text.slice(0,a).endsWith('**')&&text.slice(b).startsWith('**')&&
   !(text.slice(0,a).endsWith('***')&&text.slice(b).startsWith('***'));
  if(!boldOnly&&a>=n&&text.slice(a-n,a)===mark&&text.slice(b,b+n)===mark)
   return {text:splice(text,a-n,b+n,selected),a:a-n,b:b-n};
  if(selected.length>=2*n&&selected.startsWith(mark)&&selected.endsWith(mark)&&!(mark==='*'&&selected.startsWith('**')&&selected.endsWith('**')))
   return {text:splice(text,a,b,selected.slice(n,-n)),a,b:b-2*n};
  return {text:splice(text,a,b,mark+selected+mark),a:a+n,b:b+n};
 }
 function paint(el,source,raw){
  const doc=el.ownerDocument;
  const out=doc.createDocumentFragment();
  function span(parent,cls,text){
   const node=doc.createElement('span');node.className=cls;node.textContent=text;parent.append(node);return node;
  }
  function inline(parent,line,depth=0){
   if(depth>3){parent.append(line);return}
   const pattern=/(\*\*\*|___|\*\*|__|~~|\x60|\*|_)([^\n]+?)\1|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;
   let pos=0;
   for(const m of line.matchAll(pattern)){
    const [whole,mark,body,label,url]=m;
    parent.append(line.slice(pos,m.index));
    if(url){
     span(parent,'md-syntax','[');span(parent,'md-link',label);span(parent,'md-syntax',']('+url+')');
    }else{
     span(parent,'md-syntax',mark);
     const cls=mark==='~~'?'md-strike':mark==='\x60'?'md-code':mark.length===3?'md-bold md-italic':mark.length===2?'md-bold':'md-italic';
     const styled=span(parent,cls,'');
     if(cls==='md-code')styled.textContent=body;else inline(styled,body,depth+1);
     span(parent,'md-syntax',mark);
    }
    pos=m.index+whole.length;
   }
   parent.append(line.slice(pos));
  }
  let code=false;
  if(raw)out.append(source);
  else source.split('\n').forEach((line,i)=>{
   if(i)out.append('\n');
   if(/^ *\x60{3}/.test(line)){code=!code;span(out,'md-code',line);return}
   if(code){span(out,'md-code',line);return}
   const prefix=line.match(/^(#{1,6}|>|[-+*]|\d+\.) /);
   if(!prefix){inline(out,line);return}
   const key=prefix[1];
   if(/^\d/.test(key))out.append(prefix[0]);
   else span(out,'md-syntax',prefix[0]);
   const cls=key.startsWith('#')?'md-heading md-h'+key.length:key==='>'?'md-quote':/^\d/.test(key)?'':'md-bullet';
   inline(span(out,cls,''),line.slice(prefix[0].length));
  });
  el.replaceChildren(out);
  if(source.endsWith('\n'))el.append(doc.createElement('br'));
 }
 function mount(field,{changed,send,stage,report,locked,files=[],filesChanged=()=>{}}){
  const el=document.getElementById('rich-question'),tools=document.getElementById('format-tools');
  const remaining=document.getElementById('remaining'),mode=document.getElementById('md-mode');
  let raw=false,composing=false,source=field.value,last=[0,0],before;
  const past=[],future=[];
  let burst=null;
  function checkpoint(old){
   past.push(old);
   if(past.length>100)past.shift();
   future.length=0;
  }
  // Hold File references only for file edits. Never read bytes for undo.
  function editFiles(edit){
   if(locked())return;
   const old={...remember(),files:files.slice()};
   const result=edit();
   if(files.length!==old.files.length||files.some((f,i)=>f!==old.files[i])){
    burst=null;checkpoint(old);filesChanged();
    el.focus({preventScroll:true});restore(old.a,old.b);
   }
   return result;
  }
  function range(){
   const selection=window.getSelection();
   if(!selection?.rangeCount||!el.contains(selection.anchorNode)||!el.contains(selection.focusNode))return last;
   const r=selection.getRangeAt(0);
   const prefix=document.createRange();prefix.selectNodeContents(el);
   prefix.setEnd(r.startContainer,r.startOffset);const a=prefix.toString().length;
   prefix.setEnd(r.endContainer,r.endOffset);
   return last=[a,prefix.toString().length];
  }
  el.addEventListener('blur',()=>{burst=null;range()});
  function restore(a,b){
   const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
   const point=offset=>{
    walker.currentNode=el;
    while(walker.nextNode()){
     const n=walker.currentNode;
     if(offset<=n.length)return [n,offset];
     offset-=n.length;
    }
    return [el,el.childNodes.length];
   };
   const r=document.createRange();r.setStart(...point(a));r.setEnd(...point(b));
   const sel=window.getSelection();sel.removeAllRanges();sel.addRange(r);last=[a,b];
   if(b===source.length){el.scrollTop=el.scrollHeight;return}
   const box=r.getBoundingClientRect(),view=el.getBoundingClientRect();
   if(box.height&&box.bottom>view.bottom)el.scrollTop+=box.bottom-view.bottom+5;
   else if(box.height&&box.top<view.top)el.scrollTop+=box.top-view.top-5;
  }
  function draw(focus){
   field.value=source;
   paint(el,source,raw);
   const left=limit-count(source);
   remaining.hidden=left>=500;
   remaining.textContent=left+' remaining';
   el.dataset.placeholder=field.placeholder;
   if(focus){el.focus({preventScroll:true});restore(...last)}
   changed();
  }
  function remember(){const [a,b]=range();return {text:source,a,b}}
  function commit(next,old=remember(),typing=false){
   if(locked())return;
   if(count(next.text)>limit){
    report('2,500 characters maximum. Paste longer text to attach it as a file.',true);
    last=[old.a,old.b];draw(true);return;
   }
   if(next.text!==source){
    const now=performance.now();
    const adjacent=typing&&old.a===old.b&&burst?.end===old.a&&now-burst.time<900;
    if(!adjacent)checkpoint(old);
    burst=typing?{end:next.b,time:now}:null;
   }
   source=next.text;last=[next.a,next.b];draw(true);
  }
  function undo(back){
   const from=back?past:future,to=back?future:past;
   if(!from.length||locked())return;
   burst=null;
   const next=from.pop(),current=remember();
   if(next.files){
    current.files=files.slice();
    files.splice(0,files.length,...next.files);
    filesChanged();
   }
   to.push(current);source=next.text;last=[next.a,next.b];draw(true);
  }
  function apply(mark){
   if(locked())return;
   const [a,b]=range();
   if(mark==='link'){
    const url=prompt('Link URL (http or https)','https://');
    if(!url)return;
    if(!/^https?:\/\/[^\s)]+$/i.test(url)){report('Enter a valid HTTP or HTTPS link.',true);return}
    const value='['+(source.slice(a,b)||url)+']('+url+')';
    commit({text:splice(source,a,b,value),a:a+value.length,b:a+value.length});return;
   }
   commit(format(source,a,b,mark));
  }
  function insert(value,fromClipboard=false,typing=false){
   const [a,b]=range();
   const plan=pastePlan(source,a,b,value);
   if(fromClipboard&&plan.attachment!==undefined){
    const file=new File([value],'Pasted-'+Date.now()+'.txt',{type:'text/plain;charset=utf-8'});
    if(stage([file]))report('Whole paste attached as a local text file. Your draft is unchanged.');
    return;
   }
   const part=plan.insert??value;
   commit({text:splice(source,a,b,part),a:a+part.length,b:a+part.length},remember(),typing);
  }
  function transfer(data){
   if(!data||locked())return;
   if(data.files?.length){stage(data.files);return}
   const plain=data.getData('text/plain');if(plain)insert(plain,true);
  }
  el.onpaste=e=>{e.preventDefault();transfer(e.clipboardData)};
  el.oncopy=el.oncut=e=>{
   const [a,b]=range();if(a===b||!e.clipboardData)return;
   e.preventDefault();e.clipboardData.setData('text/plain',source.slice(a,b));
   if(e.type==='cut'&&!locked())insert('');
  };
  el.ondrop=e=>{e.preventDefault();if(!e.dataTransfer.files.length)transfer(e.dataTransfer)};
  el.ondragover=e=>e.preventDefault();
  el.oncompositionstart=()=>{before=remember();composing=true};
  function reconcile(){
   const [a,b]=range(),text=el.textContent;
   commit({text,a:Math.min(a,text.length),b:Math.min(b,text.length)},before||{text:source,a:last[0],b:last[1]});
   before=null;
  }
  el.oncompositionend=()=>{composing=false;reconcile()};
  el.oninput=e=>{if(!composing&&!e.isComposing)reconcile()};
  el.onbeforeinput=e=>{
   if(locked()){e.preventDefault();return}
   if(composing||e.isComposing)return;
   before=remember();
   if(!e.cancelable)return;
   const action=e.inputType;
   if(action==='deleteContentBackward'||action==='deleteContentForward'){
    e.preventDefault();
    let {a,b}=before;
    if(a===b){
     if(action==='deleteContentBackward')a-=(Array.from(source.slice(0,a)).pop()||'').length;
     else b+=(Array.from(source.slice(b))[0]||'').length;
    }
    commit({text:splice(source,a,b,''),a,b:a},before);
   }
   else if(action==='insertParagraph'||action==='insertLineBreak'){e.preventDefault();insert('\n')}
   else if(action==='insertText'&&e.data!=null){e.preventDefault();insert(e.data,false,true)}
   else if(action==='historyUndo'||action==='historyRedo'){e.preventDefault();undo(action==='historyUndo')}
   else if(action.startsWith('format')){
    e.preventDefault();
    const mark={formatBold:'**',formatItalic:'*',formatStrikeThrough:'~~'}[action];
    if(mark)apply(mark);
   }else if(action==='insertFromPaste'||action==='insertFromDrop')e.preventDefault();
  };
  function keydown(e){
   if(composing||e.isComposing||locked())return;
   if(e.key==='Enter'){
    e.preventDefault();if(e.shiftKey)insert('\n');else send();return;
   }
   if(!(e.ctrlKey||e.metaKey)||e.getModifierState?.('AltGraph'))return;
   const letter=e.code?.startsWith('Digit')?e.code.slice(5):e.key.toLowerCase();
   const key=(e.shiftKey?'shift+':'')+(e.altKey?'alt+':'')+letter;
   if(['z','shift+z','y'].includes(key)){e.preventDefault();undo(key==='z');return}
   const choice=keys.find(k=>k[0]===key);
   if(choice){e.preventDefault();apply(choice[2])}
  }
  el.onkeydown=keydown;
  for(const [key,label,mark] of keys){
   const b=document.createElement('button');b.type='button';b.textContent=label;
   const hint='Ctrl / ⌘ + '+key.toUpperCase();b.title=hint;b.setAttribute('aria-label',label+' · '+hint);
   const k=document.createElement('kbd');k.textContent=key.toUpperCase();b.append(k);
   b.onmousedown=e=>e.preventDefault();b.onclick=()=>apply(mark);tools.append(b);
  }
  mode.onmousedown=e=>e.preventDefault();
  mode.onclick=()=>{range();raw=!raw;mode.textContent=raw?'Rich text':'Markdown source';draw(true)};
  new MutationObserver(()=>{el.dataset.placeholder=field.placeholder}).observe(field,{attributes:true,attributeFilter:['placeholder']});
  draw(false);
  return {
   editFiles,
   sync(){
    if(source!==field.value){source=field.value;last=[source.length,source.length];burst=null;before=null;past.length=future.length=0;draw(false)}
   },
   reset(){burst=null;before=null;past.length=future.length=0;source=field.value;last=[source.length,source.length];draw(false)},
   focus(){el.focus({preventScroll:true})},
   busy(value){if(el.contentEditable!==String(!value))el.contentEditable=String(!value)}
  };
 }
 return {mount,count,format,pastePlan,paint};
})();
