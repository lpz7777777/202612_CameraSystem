'use strict';
const $=selector=>document.querySelector(selector);
const $$=selector=>[...document.querySelectorAll(selector)];
const engine=filmEngine();
const inputEl=$('#before'),output=$('#out'),frame=$('#frame');
// A local samples.js, if present, declares "stocks". Keep the recipe
// metadata independent of that optional, private image collection.
const hasSamples=typeof stocks!=='undefined' && Array.isArray(stocks) &&
 stocks.length===filmLabels.length && filmLabels.every(({id,name},i)=>
   stocks[i]?.id===id && stocks[i]?.name===name && stocks[i]?.src?.startsWith('data:image/jpeg;base64,'));
$('#sampleGuide').hidden=!hasSamples;
const settings=filmLabels.map((_,i)=>defaults(i));
let stock=0,current=settings[stock],histogram,local=null,compareRaw=false;
let sourceId=0,renderId=0,busy=false,pending=false,loading=false,needsImage=null,ready=false,workerHasSource=false;
let splitAt=45,xx=50,yy=50,gesture=null,display='split';
const original='../Studio-700D/Studio-700D-all/compare/00-original-3059.jpg';
function status(text){$('#status').textContent=text}
function saveEnabled(){
 $('#save').disabled=loading||busy||!ready;
 $('#cube').disabled=loading;
}
function processWorker(){
 const processor=filmEngine();
 let source;
 self.onmessage=e=>{
   try{
     if(e.data.clear){source=null;return}
     const {input,preset,config,id}=e.data;
     if (input) source=processor.prepare(input.bytes,input.width,input.height);
     const result=processor.render(source,preset,config);
     self.postMessage({id,result,width:source.w,height:source.h,hist:source.hist},[result.buffer]);
   } catch(error){self.postMessage({error:error.message})}
 };
}
const workerUrl=URL.createObjectURL(new Blob([filmEngine.toString(),'\n(',processWorker.toString(),')();'],{type:'application/javascript'}));
const worker=new Worker(workerUrl);
worker.onmessage=({data:m})=>{
 busy=false;
 if(m.error){ready=false;status('渲染失败。请重新选择照片或刷新页面。');saveEnabled();return}
 if(m.id===renderId && !loading){
   if(output.width!==m.width||output.height!==m.height){output.width=m.width;output.height=m.height}
   output.getContext('2d',{alpha:false}).putImageData(new ImageData(m.result,m.width,m.height),0,0);
   histogram=m.hist;drawGraph();
   status('');ready=true;
 }
 if(pending)send();
 saveEnabled();
};
worker.onerror=()=>{busy=false;ready=false;status('浏览器未能启动显影，请在新版 Chrome 或 Edge 中重新打开。');saveEnabled()};
function send(){
 if(busy || loading || (!workerHasSource&&!needsImage))return;
 const input=needsImage;needsImage=null;
 busy=true;pending=false;workerHasSource=true;saveEnabled();
 worker.postMessage({id:renderId,input,config:current,preset:recipes[stock]},input?[input.bytes.buffer]:[]);
}
function apply(){
 renderId++;pending=true;send();
}
function drawGraph(){
 const canvas=$('#graph'),ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
 ctx.fillStyle='#17181b';ctx.fillRect(0,0,w,h);
 if(histogram){
   const peak=Math.max(1,...histogram);
   ctx.fillStyle='#45484e';ctx.beginPath();ctx.moveTo(0,h);
   histogram.forEach((v,i)=>ctx.lineTo(i*w/127,h*(1-.86*Math.sqrt(v/peak))));
   ctx.lineTo(w,h);ctx.fill();
 }
 ctx.beginPath();ctx.strokeStyle='#ffffff1e';ctx.lineWidth=1;
 for(let i=1;i<4;i++){const t=i/4;ctx.moveTo(0,t*h);ctx.lineTo(w,t*h);ctx.moveTo(t*w,0);ctx.lineTo(t*w,h)}
 ctx.stroke();ctx.beginPath();ctx.strokeStyle='#858586';ctx.lineWidth=2;ctx.moveTo(0,h);ctx.lineTo(w,0);ctx.stroke();
 const curve=engine.tone(recipes[stock],current);
 const pos=x=>h-5-(h-10)*(x+(curve(x)-x)*current.strength/100);
 ctx.strokeStyle='#ffcc69';ctx.fillStyle='#ffcc69';ctx.lineWidth=3;ctx.beginPath();
 for(let i=0;i<=128;i++)ctx.lineTo(i*w/128,pos(i/128));
 ctx.stroke();
 for(let i=0;i<=8;i++){
   const x=Math.min(w-5,Math.max(5,w*i/8));
   ctx.fillStyle=i===curveIndex?'#fff':'#ffcc69';
   ctx.beginPath();ctx.arc(x,pos(i/8),i===curveIndex?8:5,0,2*Math.PI);ctx.fill();
 }
}
const graph=$('#graph');
let curveIndex=-1;
function editCurve(e){
 const i=curveIndex;if(i<0)return;
 const b=graph.getBoundingClientRect(),k=current.knots;
 const knot=Math.round(255*engine.tone(recipes[stock],current)(i/8));
 const mix=current.strength/100*current.curve/100;
 if(mix===0)return;
 const target=(1-(e.clientY-b.top)/b.height)*255;
 const previous=knot*current.strength/100+i/8*255*(1-current.strength/100);
 const value=Math.round(k[i]+(target-previous)/mix);
 k[i]=Math.min(k[i+1]??255,Math.max(k[i-1]??0,value));
 $('#readout').textContent=Math.round(i/8*255)+' → '+k[i];
 drawGraph();apply();
}
graph.onpointerdown=e=>{
 if(!current.tone||!current.strength||!current.curve)return;
 const b=graph.getBoundingClientRect();
 curveIndex=Math.min(8,Math.max(0,Math.round((e.clientX-b.left)/b.width*8)));
 graph.setPointerCapture(e.pointerId);editCurve(e);
};
graph.onpointermove=editCurve;
graph.onlostpointercapture=graph.onpointerup=graph.onpointercancel=()=>{
 curveIndex=-1;$('#readout').textContent='拖动控制点';drawGraph();
};
graph.ondblclick=()=>{
 current.knots=recipes[stock].curve.slice();drawGraph();apply();
};
function slider(group,id,title,min,max,inc=1,tint=null){
 const line=document.createElement('div');line.className='line';
 line.innerHTML='<span class="label">'+(tint?'<input id="'+tint+'" aria-label="'+title+'颜色" type="color">':'')+
    title+'</span><input type="range" id="'+id+'" aria-label="'+title+'" min="'+min+'" max="'+max+'" step="'+inc+'">'+
    '<button class="text" aria-label="重置'+title+'" title="恢复本卷默认值"></button>';
 $(group).append(line);
 const range=line.querySelector('input[type=range]'),reset=line.querySelector('button');
 function resetValue(){
   const d=defaults(stock);current[id]=d[id];
   if(tint)current[tint]=d[tint];
   sync();apply();
 }
 reset.onclick=resetValue;range.ondblclick=resetValue;
 range.oninput=()=>{current[id]=Number(range.value);sync();apply()};
 if(tint)$('#'+tint).oninput=e=>{current[tint]=e.target.value;apply()};
}
slider('#strength','strength','整体强度',0,100);
slider('#tone-block','curve','曲线强度',0,160);
slider('#tone-block','black','提亮阴影',-60,60);
slider('#tone-block','white','调节高光',-60,60);
slider('#color-block','shadows','阴影',0,100,1,'low');
slider('#color-block','highlights','高光',0,100,1,'high');
slider('#color-block','map','色彩映射',0,140);
slider('#color-block','saturation','饱和度',0,170);
slider('#texture-block','sharp','锐度',0,100);
slider('#texture-block','grain','颗粒',0,100);
slider('#texture-block','halo','高光光晕',0,100);
for(const id of ['tone','color','texture']){
 $('#'+id).onchange=e=>{current[id]=e.target.checked;sync();apply()};
}
function sync(){
 for(const id of ['tone','color','texture']){
   $('#'+id).checked=current[id];const el=$('#'+id+'-block');
   el.classList.toggle('off',!current[id]);
   el.querySelectorAll('button,input').forEach(k=>k.disabled=!current[id]);
 }
 for(const el of $$('.line input[type=range]')){
   const val=current[el.id],min=Number(el.min);
   el.value=val;
   el.style.setProperty('--pos',100*(val-min)/(el.max-min)+'%');
   const pct=['curve','strength','map','saturation'].includes(el.id);
   el.nextElementSibling.textContent=(min<0&&val>0?'+':'')+val+(pct?'%':'');
 }
 $('#high').value=current.high;$('#low').value=current.low;
 drawGraph();
}
function baseline(){
 inputEl.hidden=!!local;
 $('#localBefore').hidden=!local;
 if(!local){
   $('#localBefore').width=0;
   inputEl.src=compareRaw?original:stocks[stock].src;
 }
 $('#beforeLabel').textContent=local?'原照片':compareRaw?'参考显影':'基础配方';
 $('#source').textContent=local?(hasSamples?'返回红楼样片':'移除照片'):compareRaw?'对照基础配方':'对照参考显影';
}
function syncName(){
 const film=filmLabels[stock];
 $('#title').textContent=film.name;
 $('#stockId').innerHTML='<b>'+String(stock+1).padStart(2,'0')+' / 10</b> '+film.kindZh+(local?'　·　直接调色':'　·　'+film.styleZh+'　'+film.shift);
 $('#note').textContent=recipes[stock].note;
 $$('.roll').forEach((el,i)=>el.setAttribute('aria-current',String(i===stock)));
}
async function loadSource(){
 const id=++sourceId;loading=true;ready=false;workerHasSource=false;needsImage=null;renderId++;
 const empty=!hasSamples&&!local;
 frame.hidden=empty;
 $('#empty').hidden=!empty;
 $('#source').hidden=empty;
 $$('.views button').forEach(el=>el.disabled=empty);
 if(empty){
   loading=false;pending=false;histogram=null;
   worker.postMessage({clear:true});
   output.width=0;$('#localBefore').width=0;
   $('#photoName').textContent='可先选择胶片，或直接导出 LUT';
   $('#size').textContent='';
   status('');drawGraph();saveEnabled();return;
 }
 status('正在显影…');saveEnabled();$('#source').disabled=true;
 const image=new Image();image.decoding='async';
 try{
   image.src=local?local.url:stocks[stock].src;
   await image.decode();
   if(id!==sourceId)return;
   const ratio=Math.min(1,2400/Math.max(image.naturalWidth,image.naturalHeight));
   const w=Math.max(1,Math.round(image.naturalWidth*ratio)),h=Math.max(1,Math.round(image.naturalHeight*ratio));
   const ungraded=local?$('#localBefore'):document.createElement('canvas');
   ungraded.width=w;ungraded.height=h;
   const ctx=ungraded.getContext('2d',{alpha:false});
   ctx.imageSmoothingQuality='high';ctx.drawImage(image,0,0,w,h);
   const input=ctx.getImageData(0,0,w,h).data;
   needsImage={width:w,height:h,bytes:input};
   frame.style.setProperty('--ratio',w/h);
   frame.style.setProperty('--photo-width',Math.max(w,360)+'px');
   $('#photoName').textContent=local?local.name:'红楼 · IMG_3059';
   $('#size').textContent=w+' × '+h;
   baseline();loading=false;$('#source').disabled=false;apply();
 }catch(err){
   if(id!==sourceId)return;
   if(local){
     URL.revokeObjectURL(local.url);local=null;syncName();await loadSource();
     window.alert('无法解码这张照片。请选择 JPG、PNG 或 WebP 格式。');
   }else{loading=false;status('无法读取本地样片，请核对 samples.js。');saveEnabled()}
 }
}
function choose(i){
 stock=(i+filmLabels.length)%filmLabels.length;current=settings[stock];syncName();sync();
 if(local&&ready)apply();else loadSource();
}
filmLabels.forEach((film,i)=>{
 const b=document.createElement('button');b.className='roll';
 const m=['Gold','Portra','Ektar','UltraMax','E100','C200','Superia','Velvia','800T','Tri-X'][i];
 b.title=film.name;b.setAttribute('aria-label',film.name);
 b.innerHTML='<i class="band" style="--a:#'+film.base+';--b:#'+film.accent+';--c:#'+film.ink+'"></i><strong>'+m+'</strong><small>ISO '+film.iso+'</small>';
 b.onclick=()=>choose(i);$('#reel').append(b);
});
$('#reset').onclick=()=>{settings[stock]=current=defaults(stock);sync();apply()};
$('#empty').onclick=$('#open').onclick=()=>$('#file').click();
$('#file').onchange=e=>{
 const file=e.target.files[0];e.target.value='';if(!file)return;
 if(!['image/png','image/jpeg','image/webp'].includes(file.type)){window.alert('请选择 JPG、PNG 或 WebP 照片。');return}
 if(local)URL.revokeObjectURL(local.url);
 local={url:URL.createObjectURL(file),name:file.name};compareRaw=false;
 zoom(false);syncName();loadSource();
};
$('#source').onclick=()=>{
 if(local){
   URL.revokeObjectURL(local.url);local=null;compareRaw=false;zoom(false);syncName();loadSource();
 }else{compareRaw=!compareRaw;baseline();if(display==='after')view('split')}
};
inputEl.onerror=()=>{
 if(!compareRaw)return;
 compareRaw=false;baseline();window.alert('原始参考图位于 Studio-700D 的 compare 目录。当前继续使用内置基础显影。');
};
function position(v){
 splitAt=Math.min(100,Math.max(0,Math.round(v)));
 frame.style.setProperty('--cut',splitAt+'%');$('#split').setAttribute('aria-valuenow',splitAt);
}
function view(next){
 display=frame.dataset.view=next;
 $$('.group button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===next)));
}
$$('.group button').forEach(b=>b.onclick=()=>view(b.dataset.view));
function origin(x,y){
 xx=Math.max(0,Math.min(100,x));yy=Math.max(0,Math.min(100,y));
 frame.style.setProperty('--xx',xx+'%');frame.style.setProperty('--yy',yy+'%');
}
function zoom(flag,x=50,y=50){
 frame.classList.toggle('zoom',flag);$('#zoom').setAttribute('aria-pressed',String(flag));origin(x,y);
}
$('#zoom').onclick=()=>zoom(!frame.classList.contains('zoom'));
frame.ondblclick=e=>{
 const b=frame.getBoundingClientRect();
 zoom(!frame.classList.contains('zoom'),(e.clientX-b.left)/b.width*100,(e.clientY-b.top)/b.height*100);
};
frame.onpointerdown=e=>{
 if(e.button!==0)return;
 const pan=frame.classList.contains('zoom')&&!e.target.closest('#split');
 if(!pan&&display!=='split')return;
 const b=frame.getBoundingClientRect();
 gesture={id:e.pointerId,pan,left:b.left,x:e.clientX,y:e.clientY,xx,yy,w:b.width,h:b.height};
 frame.setPointerCapture(e.pointerId);
 if(!pan)position((e.clientX-b.left)/b.width*100);
};
frame.onpointermove=e=>{
 const g=gesture;if(!g||e.pointerId!==g.id)return;
 if(g.pan)origin(g.xx-(e.clientX-g.x)/g.w*100,g.yy-(e.clientY-g.y)/g.h*100);
 else position((e.clientX-g.left)/g.w*100);
};
frame.onpointerup=frame.onpointercancel=frame.onlostpointercapture=()=>{gesture=null};
window.onkeydown=e=>{
 if($('#guide').open||e.metaKey||e.ctrlKey||e.altKey||e.target.tagName==='INPUT')return;
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
   e.preventDefault();const step=e.key==='ArrowRight'?1:-1;
   if(e.target===$('#split'))position(splitAt+step*3);
   else choose(stock+step);
 }else if(e.key==='Escape')zoom(false);
};
$('#help').onclick=()=>$('#guide').showModal();
function download(data,name){
 const link=document.createElement('a');link.href=URL.createObjectURL(data);link.download=name;
 document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
const basename=()=>('700D-'+filmLabels[stock].name).replace(/[^A-Za-z0-9-]/g,'-');
$('#cube').onclick=()=>{
 download(new Blob([engine.cubeText(recipes[stock],current,filmLabels[stock].name)],{type:'text/plain;charset=utf-8'}),basename()+'.cube');
};
$('#save').onclick=()=>{
 if(!ready||busy||loading)return;
 const filename=basename()+'.jpg';
 output.toBlob(blob=>{if(blob)download(blob,filename);else status('导出失败，请重试')},'image/jpeg',.96);
};
choose(0);
