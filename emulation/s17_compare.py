"""Offline viewer for the actual QEMU UYVY buffers. Private computer only.
No JPEG recompression, SD access or network resources. The thumbnail
bytes come from APP1; the display is decoded in the browser.
"""
import argparse,base64,hashlib,json
from pathlib import Path
from PIL import Image

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument("folder",type=Path)
folder=parser.parse_args().folder
results=json.loads((folder/"quality.json").read_text())
records=json.loads((root/"private/organization/s17-photo-backup.json").read_text("utf-8-sig"))
def encoded(d):return base64.b64encode(d).decode("ascii")
def frame(k,title):
    rec=results[k]
    data=(folder/(k+".uyvy")).read_bytes()
    assert len(data)==720*480*2 and hashlib.sha256(data).hexdigest()==rec["guest_sha256"]
    src=next(r for r in records if r["Path"].endswith(rec["file"]))
    with Image.open(root/src["Backup"].replace("\\","/")) as im:
        exif=im.info["exif"]
        first=exif.index(b"\xff\xd8\xff")
        thumb=exif[first:exif.index(b"\xff\xd9",first)+2]
    x,y,x1,y1=rec["source_box"]
    return [title,rec["file"],[x,y,x1-x,y1-y],encoded(thumb),encoded(data)]
frames=[frame("scrub","3085 · 全图"),frame("selected","3089 · 全图"),frame("two","2×"),frame("four","4×"),frame("pixel","1:1"),frame("panned","1:1 平移")]
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Studio S17 · 回放对照</title>
<style>
*{box-sizing:border-box}body{margin:auto;background:#101112;color:#f7f4ec;font:15px/1.7 system-ui,"Microsoft YaHei";max-width:850px;padding:26px 18px}header,nav,footer{display:flex;flex-wrap:wrap;align-items:center;gap:6px}header,footer{justify-content:space-between}
b{color:#f7bf43;font:600 13px monospace;letter-spacing:.1em}small,footer,p{color:#aaaeb4}h1{font-weight:550;font-size:26px;margin:12px 0 14px}button{cursor:pointer;font:inherit;border:1px solid #464747;background:#1b1d1f;border-radius:6px;padding:5px 13px;color:#ddd}button:hover{border-color:#f7bf43}button[aria-pressed=true]{background:#f1bb49;color:#17130d;border-color:#f7bf43;font-weight:600}main{position:relative;margin:18px auto 0;max-width:720px}canvas{width:100%;height:auto;display:block}input{margin:15px 0;width:100%;accent-color:#f7bf43;cursor:ew-resize}#scene{position:relative;touch-action:none;cursor:col-resize}#before{position:absolute;inset:0}#rule{position:absolute;top:0;height:100%;width:2px;background:#ffd785;pointer-events:none}footer{font-size:13px}p{border-top:1px solid #333;padding-top:14px;font-size:13px}#line{color:#ddd;margin:8px 0}nav{justify-content:center}
</style>
<header><b>STUDIO / S17</b><small>EOS 700D · 720 × 480</small></header><h1>相册画质对照</h1>
<nav id="modes"></nav><main><div id="scene"><canvas width="720" height="480" id="after"></canvas><canvas width="720" height="480" id="before"></canvas><div id="rule"></div></div>
<input id="split" type="range" min="0" max="100" value="48" aria-label="左右对比位置">
<footer><span>← 内嵌小图放大</span><span>S17 主图解码 →</span></footer>
<div id="line"></div>
<p>拖动分隔线比较同一位置。左侧用照片内嵌缩略图演示放大后的细节损失。右侧为 700D 仿真机输出的原始 UYVY 显示帧，在浏览器中转为 RGB。1:1 档直接截取 720 × 480 原图像素。页面仅供本机对比，不代表实机屏幕色彩或佳能原生回放效果。</p></main>
<script>
const frames=FRAME_DATA,el=id=>document.getElementById(id),ctx=el('after').getContext('2d'),other=el('before').getContext('2d')
let index=0
function draw(n){
  index=n
  Array.from(el('modes').children).forEach((b,k)=>b.setAttribute('aria-pressed',String(n===k)))
  const [title,file,box,tiny,b64]=frames[n], [x,y,w,h]=box, raw=atob(b64),im=ctx.createImageData(720,480)
  for(let k=0;k<raw.length;k+=4){
    let u=raw.charCodeAt(k),v=raw.charCodeAt(k+2)
    if(u>=128)u-=256
    if(v>=128)v-=256
    for(let j=0;j<2;j++){
      let p=2*k+4*j,l=raw.charCodeAt(k+1+2*j)
      im.data[p]=l+1.5748*v
      im.data[p+1]=l-.1873*u-.4681*v
      im.data[p+2]=l+1.8556*u
      im.data[p+3]=255
    }
  }
  ctx.putImageData(im,0,0)
  const img=new Image()
  img.onload=()=>{if(n===index)other.drawImage(img,x*160/5184,7+y*106/3456,w*160/5184,h*106/3456,0,0,720,480)}
  img.src='data:image/jpeg;base64,'+tiny
  el('line').textContent=file+'　·　选区 '+w+' × '+h+'　·　左上角 ('+x+', '+y+')'
}
frames.forEach(([name],n)=>{const b=document.createElement('button');b.textContent=name;b.onclick=()=>draw(n);el('modes').append(b)})
function move(){const x=el('split').value;el('before').style.clipPath='inset(0 '+(100-x)+'% 0 0)';el('rule').style.left=x+'%'}
function drag(e){const r=el('scene').getBoundingClientRect();el('split').value=100*(e.clientX-r.left)/r.width;move()}
el('scene').onpointerdown=e=>{e.currentTarget.setPointerCapture(e.pointerId);drag(e)}
el('scene').onpointermove=e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))drag(e)}
el('split').oninput=move
move();draw(0)
</script></html>"""
out=root/"private/organization/s17-tests/compare.html"
out.write_text(html.replace("FRAME_DATA",json.dumps(frames,ensure_ascii=False)),encoding="utf-8")
print(out, out.stat().st_size)

