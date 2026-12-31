"""Render original 35 mm canisters in the 700D bitmap palette, offline only.
Python 3 + Pillow + NumPy. The camera only expands indexed scan lines.
"""
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'firmware/s4'
SOURCE.mkdir(parents=True,exist_ok=True)
(SOURCE/'src').mkdir(exist_ok=True)
OUT=ROOT/'build/s4-art'
OUT.mkdir(parents=True,exist_ok=True)
stocks=json.loads((ROOT/'firmware/s3/stocks.json').read_text(encoding='utf8'))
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

# Artwork coordinates in LCD pixels. Build once at 4× and supersample.
S=4
style=[ # body, brand block, brand type, main type, stripe
    ('353636','1d1d1d','efefef','ffffff','bebebe'),
    ('ffc214','b4120c','ffffff','151515','f67700'),
    ('efe2c9','eebe32','28161a','28161a','781327'),
    ('b41410','ffbb1e','351110','fffdf5','f77712'),
    ('114697','ffbb1e','1e1e32','ffffff','e7260e'),
    ('0d2248','f2c12f','221618','ffffff','4178d7'),
    ('edeedd','008238','ffffff','124c28','b61c16'),
    ('00922a','00621c','ffffff','ffffff','970a68'),
    ('f7f2e8','007f23','ffffff','9b1031','df1748'),
    ('161619','161619','ffffff','ffffff','d51410'),
    ('222223','ffbd19','1d1611','fdfbf3','fbbc14')
]
def rgb(h):return np.array(list(bytes.fromhex(h)),dtype='f')
def face(name,size):
    font=ImageFont.truetype(os.path.join(os.getenv('WINDIR','C:/Windows'),'Fonts',name+'.ttf'),round(size*S))
    if name=='bahnschrift':font.set_variation_by_axes([700,83])
    return font

def letters(im,x,y,t,height,color,w=500,name='bahnschrift',spacing=0,stroke=0):
    font=face(name,height*1.4)
    b=font.getbbox(t,stroke_width=stroke)
    mask=Image.new('L',(b[2]-b[0]+int(spacing*S*len(t))+6*S,b[3]-b[1]+6*S))
    d=ImageDraw.Draw(mask)
    if spacing:
        dx=stroke+2*S
        for c in t:
            d.text((dx,2*S-b[1]),c,font=font,fill=255,stroke_width=stroke)
            dx+=font.getlength(c)+spacing*S
    else:d.text((2*S-b[0],2*S-b[1]),t,font=font,fill=255,stroke_width=stroke)
    mask=mask.crop(mask.getbbox())
    if mask.width>int(w*S):mask=mask.resize((int(w*S),mask.height),Image.Resampling.LANCZOS)
    im.paste('#'+color,(round(x*S-mask.width/2),round(y*S-mask.height/2)),mask)

def paper(s):
    n=s['id']
    base,brand,head,ink,accent=style[n]
    im=Image.new('RGB',(180*S,152*S),'#'+base)
    d=ImageDraw.Draw(im)
    def rect(x,y,w,h,c):
        d.rectangle(tuple(round(a*S) for a in (x,y,x+w,y+h)),fill='#'+c)
    def band(y,h,c):rect(0,y,180,h,c)
    def txt(y,v,h,c,width=90,font='bahnschrift',sp=0,x=88):
        letters(im,x,y,v,h,c,width,font,sp)
    # Down one edge run the contacts and the 135 cassette registration strip.
    rect(156,0,19,152,'161616')
    for j in range(12):
        if j%3!=1:rect(158,4+12*j,7,10,'eeeeee')
        if j%4:rect(166,4+12*j,7,10,'eeeeee')
    if n==9:
        band(6,3,accent);band(12,1,accent)
        txt(34,'CINESTILL',19,ink,95,'impact',.5)
        txt(78,'800',38,ink,70,'impact',0,73)
        txt(78,'T',38,'f41612',25,'impact',0,125)
        txt(111,'TUNGSTEN 3200K',9,'ef3218',94)
        band(127,2,accent)
        txt(138,'C-41   •   135-36',8,ink,90)
        return np.asarray(im)
    if n==0:
        band(9,1,accent);band(139,1,accent)
        txt(30,'E O S',14,ink)
        txt(68,'700D',30,ink,96,'impact')
        txt(102,'ORIGINAL',11,accent,90,'bahnschrift',1.7)
        txt(123,'SAVED  STYLE',7,'b0b0b0',89)
        return np.asarray(im)
    if n==1:
        # The three diagonals are repeated on the list.
        for dx,c in [(0,'ee7800'),(-23,'be1612')]:
            d.polygon([(0,0),((63+dx)*S,0),((114+dx)*S,152*S),(0,152*S)],fill='#'+c)
        band(24,99,base)
    band(5,24,brand)
    txt(16,('FUJIFILM' if n in (6,7,8) else 'Kodak'),14,head,87,'arialbd',.5)
    if n in (2,3,5,10):txt(37,'PROFESSIONAL',6,ink,87,'bahnschrift',1.5)
    if n in (7,10):band(43,26,accent)
    if n==1:band(33,3,accent)
    if n in (6,8):band(31,2,accent)
    model=['','GOLD','PORTRA','EKTAR','UltraMax','EKTACHROME','C200','SUPERIA','Velvia','','TRI-X'][n]
    if n==6:
        txt(77,model,39,ink,108,'impact')
        txt(110,'COLOR NEGATIVE',8,ink,85)
    elif n==5:
        txt(56,model,13,ink,108,'bahnschrift',.4)
        txt(95,'E100',32,ink,102,'impact')
    else:
        txt(55,model,17 if n!=1 else 20,('ffffff' if n==7 else '151515' if n==10 else ink),
            104,'arialbi' if n in (4,8) else 'bahnschrift',1.2 if n in [1,2,3] else .4)
        if n==7:txt(74,'X - T R A',6,'ffffff',82)
        txt(97 if n==7 else 93,s['iso'],29 if n==7 else 34,ink,83,'impact',.2)
        txt(106,'DX',6,ink,16,x=143)
    band(120,2,accent)
    if n in (1,2,3,4,5):band(123,22,accent if n in (1,2,3) else '141414')
    txt(134,('E-6' if n in (5,8) else 'B&W' if n==10 else 'C-41')+'   135 - 36',9,
        'ffffff' if n in (2,4,5,7,10) else ink,90,'bahnschrift',.3)
    band(146,2,accent)
    return np.asarray(im)

def cassette(s):
    n=s['id']
    y,x=np.mgrid[:S*212,:S*180].astype('f')/S
    a=np.zeros((*x.shape,4),dtype='f')
    def paint(mask,c,alpha=255):
        a[mask,:3]=np.broadcast_to(c,a[:,:,:3].shape)[mask]
        a[mask,3]=np.broadcast_to(alpha,x.shape)[mask]
    def interval(z,lo,hi):return (z>=lo)&(z<hi)
    def bell(t):return np.exp(-t**2)
    cx=64.
    # Cast shadow on the curved sweep. A faint foot reflection is added below.
    shadow=bell((x-cx-3)/46)*bell((y-187)/5)*208
    paint(shadow>6,rgb('080808'),shadow)
    # The leader exits tangentially and steps up into a rounded tongue.
    v=y-43+.11*(x-110)+1.8*np.sin((x-118)/12)
    mask=interval(x,108,171)&interval(v,0,113)&((x<129)|(v>37))&((x<154)|(v>41))
    mask&=((x<166)|(v>45)) & ((x<166)|(v<109))
    holes=interval((x-112)%10,1,6)&(interval(v,102,109)|interval(v,5,12))
    k=0.38+.47*bell((x-147)/33)+.25*bell((x-129)/5)
    film=rgb('eb9272') if n not in (0,5,8,10) else rgb('938984')
    paint(mask&~holes,k[:,:,None]*film)
    paint(mask&interval(v,17,97),k[:,:,None]*film*.90)
    paint(mask&interval(v,111,113),film*.82)
    paint(interval(x,112,119)&interval(y,24,177),rgb('1b1717'))
    paint(interval(x,116,118)&interval(y,26,175),rgb('585858'))
    # Rolled lips of the chromed caps and the ridged rewind spool.
    def lip(r,h,t,b,k):
        u=(x-cx)/r
        z=np.sqrt(np.maximum(0,1-u*u))
        light=32+85*z+85*bell((u+.69)/.22)+92*bell((u+.52)/.04)+87*bell((u-.8)/.12)-97*bell((u-.34)/.22)
        paint(interval(u,-1,1)&interval(y-h*z,t,b),k*light[:,:,None])
    def disc(r,h,t,c):paint(((x-cx)/r)**2+((y-t)/h)**2<=1,rgb(c))
    lip(51,8,19,178,.22)
    for t in (173,15):
        lip(53,9,t,t+7,.88);lip(53,9,t+4,t+6,1.57)
        lip(53,9,t+6,t+7,.38)
        disc(53,9,t,'ffffff');disc(51,8,t,'a4a4a4')
        disc(47,7,t,'494949');disc(44,6,t,'6e6e6e')
        disc(30,5,t,'282828')
    lip(20,4,10,15,.32);disc(20,4,10,'121212')
    lip(14,3,3,14,.38);disc(14,3,3,'969696')
    disc(13,2.6,3,'292929');disc(9,1.8,3,'080808')
    u=(x-cx)/50
    z=np.sqrt(np.maximum(0,1-u*u))
    v=y-22-z*9
    tx=((90+50*np.arcsin(np.clip(u,-1,1)))*S).astype(int)
    ty=np.clip(v*S,0,152*S-1).astype(int)
    tex=paper(s)[ty,tx]
    l=.55+.42*z-.16*u+.13*bell((u+.57)/.29)
    gloss=61*bell((u+.67)/.105)+18*bell((u+.3)/.20)+52*bell((u-.957)/.028)
    gloss+=65*bell((u+.78)/.018)+42*bell((u-.89)/.021)
    paint(interval(u,-1,1)&interval(v,0,152),tex*l[:,:,None]+gloss[:,:,None])
    return Image.fromarray(np.clip(a,0,255).astype('uint8'))

def backdrop():
    y,x=np.mgrid[0:220,0:720].astype('f')
    def bell(t):return np.exp(-t*t)
    bg=18+(16+41*bell((x-360)/216))*bell((y-105)/90)
    bg+=15*bell((x-360)/146)*bell((y-74)/60)
    bg+=bell((x-360)/350)*(27*bell((y-184)/11)+11*bell((y-182)/28))
    bg-=10*bell((y-170)/4)
    bg=18+(bg-18)*np.minimum(1,np.minimum(y/27,(219-y)/24))
    # Each sample describes four adjacent LCD pixels. Grouping by native
    # screen words allows a 16-step ordered dither without a large bitmap.
    tone=np.clip(np.rint((bg[:,2::4]-18)*16/5.4),0,255).astype('uint8')
    threshold=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]])
    pic=np.repeat(tone,4,axis=1)
    shade=39+(pic>>4)+((pic&15)>np.tile(threshold,(55,180)))
    return tone,shade.astype('uint8'),threshold

def indices(im):
    a=np.asarray(im.convert('RGB').quantize(palette=palette,dither=Image.Dither.NONE)).copy()
    a[a==0]=39
    if im.mode=='RGBA':a[np.asarray(im.getchannel('A'))<42]=0
    return a

def scaled(im,w,h,gain):
    arr=np.asarray(im.resize((w,h),Image.Resampling.LANCZOS)).astype('f')
    a=arr[:,:,3:4]/255.
    ink=arr[:,:,:3]*gain
    arr[:,:,:3]=(ink*a+(1-a)*44.)
    arr[:,:,3][arr[:,:,3]>=42]=255
    arr[:,:,3][arr[:,:,3]<42]=0
    return indices(Image.fromarray(arr.astype('uint8')))

def caption(s):
    bg=Image.new('RGB',(448*S,60*S),'#121212')
    brand=s['brand'].upper()
    if brand=='FUJI':brand='FUJIFILM'
    letters(bg,224,9,brand,10,'ebc337',290,'bahnschrift',3.5,1)
    text=s['name'][len(s['brand'])+1:]
    letters(bg,224,40,text,29 if any(c in text for c in 'gyp') else 31,'f6f6f6',420,'bahnschrift',0,3)
    return indices(bg.resize((448,60),Image.Resampling.LANCZOS))

def save(a,name):
    pic=Image.fromarray(a)
    pic.putpalette(palette.getpalette())
    pic.save(OUT/(name+'.png'),transparency=0)

def build():
    data=bytearray()
    offsets=[0]
    def put(a,name):
        save(a,name)
        data.extend(encode(a))
        offsets.append(len(data))
    tone,shade,threshold=backdrop()
    save(shade,'sweep')
    data.extend(encode(tone))
    offsets.append(len(data))
    table=[]
    for row in threshold:
        table.append([int.from_bytes((row<i).astype('uint8').tobytes(),'little') for i in range(16)])
    (SOURCE/'src/sweep.h').write_text('/* Generated LCD dither words, little endian */\nstatic const uint32_t shelf_levels[4][16] = {\n'+
        ',\n'.join('    {'+', '.join('0x%08x'%v for v in r)+'}' for r in table)+'\n};\n')
    original=dict(id=0,name='EOS Original',brand='EOS')
    for s in [original]+stocks:
        can=cassette(s)
        for j,(w,h,gain) in enumerate([(180,212,1.0),(130,153,.81),(96,113,.62)]):
            a=scaled(can,w,h,gain)
            # Narrow faded reflection under the bottom rolled lip.
            if j==0:
                y,x=np.mgrid[:h,:w]
                shade=(y-192+5*((x-64)/49)**2)
                mask=(a==0)&(shade>=0)&(shade<11)&(np.abs(x-64)<49)
                a[mask]=np.uint8(41+7*(1-shade[mask]/11.)*(1-((x[mask]-64)/49)**2))
            put(a,f"{s['id']:02}"+['','-near','-far'][j])
        put(caption(s),f"{s['id']:02}-title")
    digest=2166136261
    for c in data:digest=((digest^c)*16777619)&0xffffffff
    (SOURCE/'shelf.dat').write_bytes(data)
    (SOURCE/'src/shelf_meta.h').write_text('/* Generated by tools/s4_art.py */\n#define ROLL_HASH 0x%08xu\n#define ROLL_SIZE %d\nstatic const uint32_t roll_offsets[] = { %s };\n'%(digest,len(data),', '.join(map(str,offsets))))
    print(len(data),'bytes in',len(offsets)-1,'images')

if __name__=='__main__':build()
