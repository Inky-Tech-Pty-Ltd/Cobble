/* File table shared by local views. The caller supplies access to the bytes.
   No room, transport, persistence or publication authority is assumed here. */
const TableFiles=(()=>{
 const maxBytes=10*1024*1024,maxFiles=8;
 function add(list,files){
  let bytes=list.reduce((sum,f)=>sum+f.size,0),skipped=0;
  for(const file of files){
   if(list.includes(file))continue;
   if(!file.name||list.length>=maxFiles||bytes+file.size>maxBytes){skipped++;continue}
   list.push(file);bytes+=file.size;
  }
  return skipped;
 }
 function encode(file){
  return new Promise((resolve,reject)=>{
   const reader=new FileReader();
   reader.onerror=reader.onabort=()=>reject(Error('Could not read '+file.name));
   reader.onload=()=>resolve({name:file.name,data:reader.result.split(',')[1]});
   reader.readAsDataURL(file);
  });
 }
 function decode(result){
  const bytes=Uint8Array.from(atob(result.data),c=>c.charCodeAt(0));
  return new File([bytes],result.name,{type:'application/octet-stream'});
 }
 const node=(tag,text)=>{const el=document.createElement(tag);if(text!=null)el.textContent=text;return el};
 const images={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',webp:'image/webp',avif:'image/avif',bmp:'image/bmp'};
 const ext=name=>name.split('.').pop().toLowerCase();
 function imageType(file){
  const type=ext(file.name);
  return Object.hasOwn(images,type)?images[type]:Object.values(images).includes(file.type)?file.type:null;
 }
 function save(file){
  const a=node('a');a.download=file.name;
  a.href=URL.createObjectURL(file.slice(0,file.size,'application/octet-stream'));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
 }
 function button(label,action){
  const b=node('button',label);b.type='button';b.onclick=action;return b;
 }
 function bindDrop(target,cue,stage){
  const files=e=>Array.from(e.dataTransfer?.types||[]).includes('Files');
  const show=on=>{target.classList.toggle('file-over',on);cue.hidden=!on};
  target.ondragenter=e=>{if(files(e)){e.preventDefault();show(true)}};
  target.ondragover=e=>{if(files(e))e.preventDefault()};
  target.ondragleave=e=>{if(!target.contains(e.relatedTarget))show(false)};
  target.ondrop=e=>{if(files(e)){e.preventDefault();show(false);stage(e.dataTransfer.files)}};
 }
 function preview(file){
  const dialog=node('dialog');dialog.className='file-preview';
  dialog.setAttribute('aria-label','Preview '+file.name);
  const bar=node('div'),title=node('strong',file.name);
  bar.append(title,button('Download',()=>save(file)),button('Shrink',()=>dialog.close()));
  const body=node('div','Opening…');dialog.append(bar,body);
  document.body.append(dialog);
  let url;
  dialog.onclose=()=>{dialog.remove();if(url)URL.revokeObjectURL(url)};
  dialog.showModal();
  const fallback=()=>{body.textContent='No inline preview for this format. Download to open it locally.'};
  const type=imageType(file);
  if(type){
   const img=node('img');img.alt=file.name;img.onerror=fallback;
   img.src=url=URL.createObjectURL(file.slice(0,file.size,type));body.replaceChildren(img);
  }else if(ext(file.name)==='pdf'&&navigator.pdfViewerEnabled){
   // The PDF viewer receives only a PDF-typed blob. No author HTML is mounted.
   const pdf=node('object');pdf.type='application/pdf';pdf.title=file.name;
   pdf.data=url=URL.createObjectURL(file.slice(0,file.size,'application/pdf'));
   pdf.textContent='PDF preview unavailable. Use Download.';body.replaceChildren(pdf);
  }else if(/^(txt|md|markdown|log|csv|tsv|json|xml|yaml|yml|html?|css|js|py|sh|ini|sql|rst|toml|svg)$/i.test(ext(file.name))||file.type.startsWith('text/')){
   const limit=256*1024;
   file.slice(0,limit).text().then(text=>{
    body.replaceChildren(node('pre',text));
    if(file.size>limit)body.prepend(node('small','Showing the first 256 KiB. Download for the full file.'));
   }).catch(fallback);
  }else fallback();
 }
 function card(meta,load,report){
  const wrapper=node('span');wrapper.className='table-file';
  const open=button('',()=>use(preview));open.className='file-open';open.title='Preview '+meta.name;
  const name=node('span',meta.name);name.className='file-name';
  open.append(name,node('small',Math.ceil(meta.size/1024)+' KB · operator only'));
  const download=button('↓',()=>use(save));download.title='Download '+meta.name;
  download.setAttribute('aria-label',download.title);
  wrapper.append(open,download);
  let loading=null;
  async function use(fn){
   try{
    const file=await (loading??=Promise.resolve().then(load));
    if(wrapper.isConnected)await fn(file);
   }catch(e){report(e.message||'File unavailable',true)}
   finally{loading=null}
  }
  if(imageType(meta)){
   const thumb=node('img');thumb.alt='';thumb.width=42;thumb.height=42;open.prepend(thumb);
   const display=()=>use(file=>{
    const url=URL.createObjectURL(file.slice(0,file.size,imageType(meta)));
    thumb.onload=()=>URL.revokeObjectURL(url);
    thumb.onerror=()=>{URL.revokeObjectURL(url);thumb.remove()};
    thumb.src=url;
   });
   if(typeof IntersectionObserver==='undefined')display();
   else{
    const observer=new IntersectionObserver(entries=>{
     if(entries.some(e=>e.isIntersecting)){observer.disconnect();display()}
     else if(!wrapper.isConnected)observer.disconnect();
    });
    observer.observe(thumb);
   }
  }
  return wrapper;
 }
 return {add,encode,decode,card,bindDrop};
})();
