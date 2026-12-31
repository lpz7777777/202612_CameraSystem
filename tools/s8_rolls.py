"""Offline artwork for the S8 C dashboard, in EOS 700D LCD indices.

Windows, Python + Pillow + NumPy. Labels are typeset on a flat stock, then
wrapped onto a lit cylinder. This does not use the concept image as input.
Index 0 is transparent. Index 2 is opaque black. Run for a contact sheet.
"""
from pathlib import Path
import json
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
STOCK = json.loads((ROOT / "firmware/s3/stocks.json").read_text(encoding="utf8"))
S = 3
FONT = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
# A still-photo status screen does not own the menu's custom color slots.
# Sampled in ShootOlcApp on 700D.115, before entry to the menu.
_COLORS = """808080 ebebeb 000000 000000 ad3e00 12addc 008200 009100
fa3700 0045db d3d3d3 1a2883 da1200 0009b0 d81b9d d5b600
ffffff e36849 00374c f37200 202020 121212 b77c44 cacaca
3489aa f823ee f823ee f823ee f823ee f823ee f823ee f823ee
f823ee f823ee f823ee 3489aa cacaca b77c44 090909 121212
1b1b1b 242424 292929 2e2e2e 323232 373737 3b3b3b 404040
454545 494949 525252 5c5c5c 656565 6e6e6e 757575 777777
7c7c7c 818181 858585 8a8a8a 8e8e8e 939393 989898 9c9c9c
a1a1a1 a5a5a5 aaaaaa afafaf b3b3b3 b8b8b8 bcbcbc c1c1c1
c6c6c6 cacaca cfcfcf d3d3d3 d8d8d8 dddddd e1e1e1 e6e6e6
dddddd b0b0b0 757575 3a3a3a dddddd b0b0b0 757575 3a3a3a
ebebeb adadad 5f5f5f 5b5b5b 434343 171717 5b5b5b 414141
161616 178f16 0f631e 063525 747683 666e7e 576478 b3b3b3
66411e d2831d 725030 d8a15b ebebeb b0b0b0 3d3d3d 525252
464646 292929 d5b600 fa3700 008200 464646 5c5c5c 373737
696969 516363 21585d 5c5c5c 373737 969696 969696 2ca8cc""".split()
PALETTE = b"".join(bytes.fromhex(h) for h in _COLORS)
_VALID = [1,2,4,5,6,8,9,10,11,12,13,14,15,17,18,19] + list(range(38,80)) + [104,105,107]
_INK = Image.new("P",(1,1))
_INK.putpalette(b"".join(bytes.fromhex(_COLORS[i]) for i in _VALID))

def _label(index):
    dark, cream = "101013", "faf8f0"
    # Paper, manufacturer, title, accent stripe, base of stripe.
    base,brand,title,stripe,tail = (
        ("ffca0a","df0900",dark,"de0004","ff8a04"),
        ("fff3e7","b2100a",dark,"88212f","ffa415"),
        ("d81915","ffcc14",cream,"ffcb19","ec6010"),
        ("124a93","ffcb13",cream,"ffbb11","df2313"),
        ("0d2551","ffbf12",cream,"317ccd","ffbe10"),
        ("f3efe2","087424","11522c","028422","d92022"),
        ("058e18",cream,cream,"e0dacf","c5234b"),
        ("fafafa","077e10","b51325","007820","c7253e"),
        ("111116",cream,cream,"eb1710","111116"),
        ("262628","fac208",cream,"ffc010","131313"),
        ("292a2b",cream,cream,"c1c3c5","777777"),
    )[index]
    label = Image.new("RGB",(176*S,178*S),"#"+base)
    draw = ImageDraw.Draw(label)
    def band(y,b,c):
        draw.rectangle((0,y*S,label.width,b*S),fill="#"+c)
    def line(x,y,w,h,msg,c,face="ariblk",slant=0):
        f = ImageFont.truetype(str(FONT/(face+".ttf")),150)
        l,t,r,b = f.getbbox(msg)
        m = Image.new("L",(r-l+12,b-t+12))
        ImageDraw.Draw(m).text((6-l,6-t),msg,fill=255,font=f)
        m = m.crop(m.getbbox()).resize(((w-slant)*S,h*S),Image.Resampling.LANCZOS)
        if slant:
            m=m.transform((w*S,h*S),Image.Transform.AFFINE,(1,slant/h,-slant*S,0,1,0),Image.Resampling.BICUBIC)
        label.paste("#"+c, (int((88+x-w/2)*S), y*S), m)
    # The leading edge of the lower ribbon curves away from the viewer.
    for off, color in [(0,stripe),(14,tail)]:
        pts=[(x*S,(127+off-0.24*(x-88)-0.000034*(x-88)**3)*S) for x in range(177)]
        draw.polygon(pts+[(176*S,178*S),(0,178*S)],fill="#"+color)
    band(151,178,"0b0a0a")
    line(0,157,66,14,"35mm",cream,slant=3)
    if index == 10:
        line(0,12,85,23,"E O S",brand,"arialbd")
        line(0,47,109,40,"700D",title,"impact")
        line(0,96,97,12,"ORIGINAL","dddddd","arialbd")
    elif index == 8:
        band(5,8,stripe)
        line(0,20,111,23,"CINESTILL",title,"impact")
        line(-14,51,80,41,"800",cream,"impact")
        line(44,51,31,41,"T",stripe,"impact")
        line(0,99,95,10,"TUNGSTEN",stripe,"arialbd")
    else:
        fuji=index in [5,6,7]
        line(0,11,113 if fuji else 106,21 if fuji else 27,"FUJIFILM" if fuji else "Kodak",brand)
        if index in (0,5,7):
            line(0,44,114,28,["GOLD","COLOR","Velvia"][(0,5,7).index(index)],title,slant=6)
            line(-10,78,95,31,STOCK[index]["iso"],title,slant=6)
        elif index == 6:
            band(41,69,tail)
            line(0,46,117,17,"SUPERIA",title)
            line(0,74,83,9,"X - T R A",cream,"arialbd")
            line(-6,87,85,24,"400",cream)
        else:
            if index != 3:
                line(0,43,99,7,"PROFESSIONAL",title,"arialbd")
            model = ("","PORTRA","EKTAR","UltraMax","EKTACHROME","","","","","TRI-X")[index]
            if index==9:
                band(53,76,stripe)
            line(0,55 if index!=3 else 46,116,18 if index!=3 else 26,model,
                 dark if index==9 else title,slant=4 if index==3 else 0)
            line(-5,80,93,30,"E100" if index==4 else STOCK[index]["iso"],title,"impact")
    return np.asarray(label)

def _render(index):
    y,x = np.mgrid[:240*S,:224*S].astype("f")/S
    a = np.zeros((*x.shape,3),dtype="f")
    def g(z): return np.exp(-z*z)
    def span(z,l,h): return (z>=l)&(z<h)
    def ink(mask,c):
        a[mask] = np.broadcast_to(c,a.shape)[mask]
    def gray(mask,c):
        ink(mask,np.asarray(c)[...,None])
    def ellipse(cx,cy,r,h,light):
        gray(((x-cx)/r)**2+((y-cy)/h)**2 <= 1,light)
    cx=87
    # A brushed black spindle, rolled rims and narrow studio reflections.
    def metal(u):
        return (13+64*g((u+.69)/.122)+35*g((u+.43)/.17)+
                17*g((u-.40)/.31)+90*g((u-.973)/.021)+64*g((u+.98)/.02)+
                42*g((u+.57)/.035)-10*g((u-.15)/.25))
    shade = g((x-104)/80)*g((y-223)/11)*39*(1-g((x-cx)/65)*g((y-227)/6))
    gray(shade>4,shade)
    # A curled film leader. The rounded sprocket holes remain transparent.
    t=np.clip((x-138)/67,0,1)
    top=50+16*t*t
    bot=155-24*np.sqrt(t)
    edge=np.minimum.reduce((x-139,205-x,y-top,bot-y))
    keep=edge>=0
    keep &= ((x<197) | ((y>top+6)&(y<bot-6)) |
             (((x-197)**2+(y-top-6)**2)<52) | (((x-197)**2+(y-bot+6)**2)<52))
    for i,xc in enumerate([158,177,194]):
        for yc in (top+13,bot-13):
            d=(abs(x-xc)/(4.2-i*.48))**5 + (abs(y-yc)/5.6)**5
            keep &= d>=1
            edge=np.minimum(edge,(d-1)*.65)
    glow=.12+.92*t+.33*g((t-.55)/.21)+.20*g((t-.97)/.05)
    film = [124,58,41] if index not in (4,7,9,10) else [96,99,106]
    ink(keep, glow[...,None]*film+np.clip(1-edge,0,1)[...,None]*74)
    def rim(start,end):
        u=(x-cx)/59
        wave=np.sqrt(np.maximum(0,1-u*u))*6
        v=y-wave
        light=metal(u)
        gray(span(u,-1,1)&span(v,start,end),
             light*(.3+.7*np.clip(end-v,0,1))+g((v-start-1)/.53)*80+g((v-end+1.2)/.45)*32)
    rim(211,224)
    ellipse(cx,211,59,6,107)
    ellipse(cx,211,57.5,5.5,12)
    # Cylindrical projection with a gentle perspective taper.
    u=(x-cx)/57.5
    z=np.sqrt(np.maximum(0,1-u*u))
    body=span(u,-1,1)
    v=(y-34-z*3-u*.2)*(178/179)
    tx=np.clip((88+51*np.arcsin(np.clip(u,-1,1))+6*u)*S,0,176*S-1).astype(int)
    ty=np.clip(v*S,0,178*S-1).astype(int)
    pix=_label(index)[ty,tx]
    k=.55+.46*z-.09*u+.17*g((u+.73)/.15)+.16*g((u-.82)/.07)-.12*g((u-.53)/.18)
    k*=1-.38*g((v-1.5)/3.4)
    gloss=(49*g((u+.71)/.10)+19*g((u+.54)/.14)+19*g((u-.80)/.062)
           +53*g((u-.979)/.019)+54*g((u+.967)/.016))
    ink(body&span(v,-2,178),pix*k[...,None]+gloss[...,None])
    rim(21,36)
    ellipse(cx,21,59,5.5,182)
    ellipse(cx,21,58,4.9,10)
    ellipse(cx,21,52,4.2,34)
    ellipse(cx,21,42,3.4,9)
    u=(x-cx)/26
    gray(span(u,-1,1)&span(y-2*np.sqrt(np.maximum(0,1-u*u)),5,22),metal(u)*1.75)
    ellipse(cx,5,26,2.6,168)
    ellipse(cx,5,24.5,2.1,33)
    ellipse(cx,5,18,1.6,6)
    return np.asarray(Image.fromarray(np.uint8(np.clip(a,0,255))).resize((224,240),Image.Resampling.LANCZOS))

def make_roll(index):
    """Return 240 rows x 224 columns of uint8 indices, stocks 0..9 or 10 for Original."""
    if not 0<=index<=10:
        raise ValueError("expected a film number in 0..10")
    rgb=_render(index)
    q=Image.fromarray(rgb).quantize(palette=_INK,dither=Image.Dither.NONE)
    out=np.asarray(_VALID,dtype=np.uint8)[np.asarray(q)]
    # There is no yellow ramp in Canon's LCD CLUT. Blend neighboring
    # stable swatches on a fixed lattice so the highlight follows the
    # canister even when the shooting dialog restores its own palette.
    y,x = np.mgrid[:240,:224]
    u=(x-87)/57.5
    def g(v): return np.exp(-v*v)
    def pattern(a,b,ratio):
        grid=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]])
        return np.where((grid[y%4,x%4]+.5)/16 < ratio,b,a)
    r,gc,b=rgb.astype("f").transpose(2,0,1)
    body=(abs(u)<1)&(y>38)&(y<189)
    gloss=.125*g((u+.74)/.10)+.08*g((u-.78)/.060)+.21*g((u+.974)/.018)
    shade=.53*g((u-.53)/.31)+.79*g((u-.96)/.13)+.32*g((u+.99)/.072)
    if index==0:
        gold=body&(gc>.60*r)&(r>120)&(b<gc*.52)
        illuminated=pattern(15,1,gloss+.017)
        warm=pattern(15,19,shade+np.clip((45-y)/8,0,1)*.62)
        out[gold]=np.where(gloss>.045,illuminated,warm)[gold]
    if index in (5,6,7):
        jade=body&(gc>80)&(r<gc*.53)&(b<gc*.53)
        green=pattern(6,1,gloss*.74)
        out[jade]=np.where(shade>.12,pattern(6,2,shade*.57),green)[jade]
    # Amber acetate, with alternate pale film for slide and B&W stocks.
    if index not in (4,7,9,10):
        acetate=(x>=145)&(x<=204)&(r>23)&(gc<.65*r)&(b<.52*r)
        t=(x-144)/60
        base=pattern(104,4,np.clip(.80*t+.21*g((t-.54)/.14),0,1))
        strip=pattern(4,19,.19*g((t-.89)/.07)+.16*g((t-.57)/.10))
        out[acetate]=np.where(t>.60,strip,base)[acetate]
    out[np.max(rgb,axis=2)<4] = 0
    return out

if __name__ == "__main__":
    dest=ROOT/"build/s8-art"
    dest.mkdir(parents=True,exist_ok=True)
    sheet=Image.new("RGB",(224*4,240*3),"black")
    for i in range(11):
        pix=make_roll(i)
        assert pix.shape==(240,224) and pix.dtype==np.uint8
        assert not np.isin(pix,[3,7,16,20,21,22,23,24,25]).any()
        pic=Image.fromarray(pix)
        pic.putpalette(PALETTE)
        pic.save(dest/f"roll-{i:02d}.png",transparency=0)
        sheet.paste(pic.convert("RGB"),(i%4*224,i//4*240))
    sheet.save(dest/"rolls.png")
