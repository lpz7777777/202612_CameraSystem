"""Render original 35 mm canisters in the 700D bitmap palette, offline only.
Python 3 + Pillow + NumPy. The camera only expands indexed scan lines.
"""
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'firmware/s3'
OUT=ROOT/'build/s3-art'
OUT.mkdir(parents=True,exist_ok=True)
stocks=json.loads((SOURCE/'stocks.json').read_text(encoding='utf8'))
colors="""121212 ebebeb 000000 000000 ad3e00 12addc 008200 05a20d
fa3700 0045db d3d3d3 1a2883 da1200 0009b0 d81b9d d5b600
ffffff e36849 00374c f37200 202020 003100 006500 964600
042731 09566d""".split()+['000000']*12
colors+=['%02x'%v*3 for v in [9,18]+list(np.rint(np.linspace(24,230,40)).astype(int))]
colors+="""e3d9dc ddc5c5 d9b0b2 d39b9b cd8786 c97371 c2615f c04e4d
b93d3c b62c2a b11d19 ae0e0b a40e0b 980d0b 890b09 780a09
660908 510606 3f0505 2f0203 1e0203 130003 060002 000000
dde0e6 cdd7e5 bccde2 a9c1e2 94b5de 7fa8dd 689cda 508ed8
3a80d4 2374d3 1067d0 005dd0 0056c0 0050af 00459b 003c86
003371 00295e 002047 001837 001025 000a18 000208 000000""".split()
assert len(colors)==128
palette=Image.new('P',(1,1))
palette.putpalette(b''.join(bytes.fromhex(c) for c in colors))
S=3
def rgb(h):
    return np.array(list(bytes.fromhex(h)),dtype=np.float32)

def label(s):
    base,accent,ink=['#'+s[k] for k in ('base','accent','ink')]
    im=Image.new('RGB',(254*S,174*S),base)
    d=ImageDraw.Draw(im)
    def box(x,y,w,h,c): d.rectangle((x*S,y*S,(x+w)*S,(y+h)*S),fill=c)
    def txt(x,y,t,font,size,color,maxw):
        f=ImageFont.truetype(os.path.join(os.getenv('WINDIR','C:/Windows'),'Fonts',font+'.ttf'), size*S)
        left,top,right,bottom=f.getbbox(t)
        a=Image.new('L',(right-left,bottom-top))
        ImageDraw.Draw(a).text((-left,-top),t,fill=255,font=f)
        if a.width>maxw*S: a=a.resize((maxw*S,a.height),Image.Resampling.LANCZOS)
        im.paste(color,(int(x*S-a.width/2),int(y*S-a.height/2)),a)
    # Exposed seam, frame identifiers and a machine-readable-style print margin.
    for x in (8,217):
        box(x,5,25,160,'#eeeaea')
        for i in range(15):
            if i%3!=0: box(x,6+i*10,12,9,'#111111')
            if i%4!=2: box(x+13,6+i*10,12,9,'#111111')
    x=120
    box(0,0,254,4,accent)
    box(39,8,162,30,accent)
    txt(x,23,s['brand'] if s['brand']!='Fuji' else 'FUJIFILM','arialbd',24,'#181414' if s['id'] in [3,4,5,10] else '#ffffff',113)
    model=s['model'].upper() if s['id'] not in [4,8] else s['model']
    txt(x,64,model,'arialbi' if s['id'] in (4,8,9) else 'arialbd',37,ink,126)
    box(51,85,138,2,accent)
    txt(x-2,109,s['iso'],'arialbd',44,ink,92)
    txt(58,119,'ISO','arialbd',9,ink,22)
    txt(183,119,'DX','arialbd',10,ink,19)
    box(0,132,254,29,'#141414')
    box(0,160,254,4,accent)
    category={5:'E-6',8:'E-6',10:'B & W'}.get(s['id'],'C-41')
    txt(x,146,category+'    135    36 EXP','arialbd',13,'#eeeeeb',134)
    return np.asarray(im)

def render(s):
    y,x=np.mgrid[0:S*260,0:S*240].astype('f')/S
    dst=np.ones((*x.shape,3),'f')*18.
    def paint(mask,c): dst[mask]=np.broadcast_to(c,dst.shape)[mask]
    def span(lo,hi,z): return (z>=lo)&(z<=hi)
    # A short curling strip with cutout sprocket holes behind the spool.
    v=y-67+0.10*(x-155)+4*np.sin((x-152)/22)
    mask=span(135,227,x)&span(0,141,v)
    holes=span(2,8,(x-170)%14)&(span(5,13,v)|span(128,136,v))
    k=np.clip((x-161)/51,0,1)
    shine=np.exp(-((x-202)/8)**2)
    paint(mask&~holes,(.34+.57*k+.32*shine)[:,:,None]*rgb('98512d'))
    paint(mask&span(18,122,v),(.45+.35*k+.42*shine)[:,:,None]*rgb('4d2a1a'))
    paint(mask&(span(0,1,v)|span(140,141,v)),rgb('cf7644'))
    paint(span(155,179,x)&span(47,217,y),rgb('050505'))
    paint(span(173,176,x)&span(47,217,y),rgb('333333'))
    cx=97
    def metal(r,h,t,b,scale=1):
        u=(x-cx)/r
        depth=np.sqrt(np.maximum(0,1-u**2))
        value=12+21*depth+33*np.exp(-((u+.44)/.31)**2)+64*np.exp(-((u+.62)/.065)**2)+35*np.exp(-((u-.87)/.1)**2)
        paint(span(-1,1,u)&span(t,b,y-h*depth),value[:,:,None]*scale)
    def cap(r,h,t,c): paint(((x-cx)/r)**2+((y-t)/h)**2<=1,rgb(c))
    metal(77,15,39,227,.6)
    for t in [223,36]:
        metal(78,16,t,t+9)
        metal(78,16,t+2,t+3,1.6)
        metal(78,16,t+7,t+9,.4)
        cap(78,16,t,'676767')
        cap(77,15,t,'111111')
        cap(71,13,t,'4b4b4b')
        cap(68,12,t,'222222')
        cap(44,9,t,'101010')
    metal(32,7,26,36,.67)
    cap(32,7,26,'626262')
    metal(23,5,11,30,.86)
    cap(23,5,11,'999999')
    cap(22,4,11,'393939')
    cap(14,3,11,'000000')
    # Project the printed paper from a cylinder, with a soft specular band.
    u=(x-cx)/74
    depth=np.sqrt(np.maximum(0,1-u**2))
    v=y-47-depth*16
    tx=((127+74*np.arcsin(np.clip(u,-1,1)))*S).astype(int)
    ty=np.clip(v*S,0,174*S-1).astype(int)
    tex=label(s)[ty,tx]
    l=.49+.47*depth-.17*u+.105*np.exp(-((u+.5)/.25)**2)
    glint=18*np.exp(-((u+.62)/.13)**2)+15*np.exp(-((u-.96)/.028)**2)
    paint(span(-1,1,u)&span(0,174,v),tex*l[:,:,None]+glint[:,:,None])
    full=Image.fromarray(np.clip(dst,0,255).astype('uint8')).resize((240,260),Image.Resampling.LANCZOS)
    # Index zero is transparent. The same RGB exists at index 39.
    a=np.asarray(full.quantize(palette=palette,dither=Image.Dither.NONE)).copy()
    a[a==0]=39
    assert a.max()<128
    preview=Image.fromarray(a)
    preview.putpalette(palette.getpalette())
    preview.save(OUT/f"{s['id']:02}.png")
    return a

def encode(a):
    # Each command stays inside one scanline. High bit means literal bytes.
    data=bytearray()
    for row in a:
        i=0
        row=row.tobytes()
        while i<len(row):
            j=i+1
            while j<len(row) and j-i<127 and row[j]==row[i]: j+=1
            if j-i>=3: data.extend((j-i,row[i]))
            else:
                while j<len(row) and j-i<127 and row[j:j+1]*3!=row[j:j+3]: j+=1
                data.append(128+j-i)
                data.extend(row[i:j])
            i=j
    return data

data=bytearray()
offsets=[0]
for s in stocks:
    data+=encode(render(s))
    offsets.append(len(data))
digest=2166136261
for c in data: digest=((digest^c)*16777619)&0xffffffff
(SOURCE/'rolls.dat').write_bytes(data)
(SOURCE/'src/rolls_meta.h').write_text('/* Generated by tools/s3_art.py */\n#define ROLL_HASH 0x%08xu\n#define ROLL_SIZE %d\nstatic const uint32_t roll_offsets[] = { %s };\n'%(digest,len(data),', '.join(map(str,offsets))))
print(len(data),'bytes')
