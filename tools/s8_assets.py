"""Offline compiler of 700D indexed dashboard sprites and coverage masks.
Run on the development machine. This never opens a reference image or the SD.
"""
from pathlib import Path
import math
import json
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'firmware/s8'
WORK = ROOT/'build/s8-art'
WORK.mkdir(exist_ok=True, parents=True)


def ridge():
    # Native 2x2 LCD pixel art. Draw the sky and land as one continuous band.
    r = random.Random(741)
    sky = Image.new('P', (360, 60), 123)
    pen = ImageDraw.Draw(sky)
    for y in range(6,39):
        pen.line((0,y,359,y), fill=123-min(4,(y-4)//7))
    pen.ellipse((309,19,329,39),fill=19)
    pen.ellipse((310,19,328,37),fill=15)
    pen.line((311,25,327,25),fill=19)
    pen.line((309,28,329,28),fill=19)

    def hills(path, color, noise=1):
        xs,ys=zip(*path)
        line=np.interp(range(360),xs,ys)
        edge = [(x,int(round(y+r.uniform(-noise,noise)))) for x,y in enumerate(line)]
        pen.polygon(edge+[(359,60),(0,60)],fill=color)
        return edge

    bases=[(0,25),(12,22),(34,14),(53,22),(74,16),(83,17),(93,9),(104,12),(118,2),
           (133,8),(154,18),(162,20),(171,15),(184,19),(211,29),(230,23),(236,25),
           (245,19),(249,21),(258,20),(277,27),(288,26),(301,30),(323,30),(335,25),(359,22)]
    edge=hills(bases,113,.55)
    for k in (2,6,8,12,15,17,19):
        x,y=bases[k]
        w=29 if x==118 else 17
        pen.polygon([(x,y),(x+w,y+13),(x+7,y+9),(x+12,y+16),(x-3,y+9)],fill=115)
        for m in range(6):
            a=r.randint(0,w-2)
            gy=y+int(a*12/w)
            pen.line((x+a,gy+1,x+a+4,gy+6),fill=114)
        pen.polygon([(x,y),(x+5,y+5),(x+2,y+4),(x+3,y+7),(x-3,y+4),
                     (x-w,y+11),(x-8,y+5),(x-4,y+4)],fill=109)
        pen.polygon([(x,y),(x-1,y+5),(x-6,y+7),(x-4,y+4),(x-w+3,y+9)],fill=106)
        pen.polygon([(x,y),(x+5,y+4),(x+4,y+2),(x+12,y+7),(x+9,y+6),
                     (x+13,y+9),(x+4,y+5)],fill=107)
    for x,y in edge:
        if 8<x<285 and y<=24:
            pen.point((x, y),fill=108)
    hills([(0,32),(18,26),(35,30),(66,25),(85,20),(96,19),(109,24),(116,21),(135,30),
           (158,33),(184,29),(198,33),(218,31),(232,34),(258,28),(278,32),(303,29),
           (325,32),(351,28),(359,25)],116,.47)
    hills([(0,36),(27,30),(47,34),(70,30),(105,37),(118,36),(149,44),(170,39),(190,34),
           (209,33),(232,39),(262,36),(289,41),(333,32),(345,34),(359,29)],119,.48)
    hills([(0,46),(33,42),(60,44),(86,39),(128,49),(155,48),(178,52),(199,40),
           (228,38),(247,41),(288,46),(318,38),(339,43),(359,39)],121,.62)
    edge=hills([(0,45),(22,42),(66,49),(80,47),(116,53),(128,57),(147,49),(168,52),
                (190,55),(214,47),(231,48),(250,52),(266,46),(288,50),(302,43),(335,47),
                (348,42),(359,43)],123,1.2)
    for x,y in edge:
        size=int(r.random()**2*7*(0.8 if 95<x<230 else 1.55))
        if size<3: continue
        pen.line((x,y-size,x,y+3),fill=123)
        for h in (2,4,6,8):
            if size>h:
                width=1+h//5
                pen.polygon([(x,y-size+h-1),(x-width,y-size+h+2),(x+width,y-size+h+2)],fill=123)
    # Menu and still-photo palettes differ. Map the relative elevations
    # to the measured standby blues and blend at native LCD pixel size.
    elevations=np.asarray(sky).repeat(2,axis=0).repeat(2,axis=1)
    y,x=np.mgrid[:120,:720]
    grid=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]])[y%4,x%4]
    colors={106:(1,1,0),107:(1,5,3),108:(1,5,7),109:(5,1,4),
            113:(9,5,7),114:(9,5,4),115:(9,5,2),116:(9,11,2),
            119:(11,9,5),121:(11,2,5),123:(11,2,0),120:(11,9,3),
            122:(11,9,1),19:(19,19,0),15:(107,107,0)}
    out=np.empty_like(elevations)
    for z in np.unique(elevations):
        a,b,k=colors[z]
        mask=elevations==z
        out[mask]=np.where(grid[mask]<k,b,a)
    return out


def scanpack(img):
    # Runs and literals never straddle a row. No unaligned word loads.
    data=bytearray()
    for row in img:
        i=0
        row=row.tobytes()
        while i<len(row):
            j=i+1
            while j<len(row) and j-i<127 and row[j]==row[i]: j+=1
            if j-i>=3:
                data.extend((j-i,row[i]))
            else:
                while j<len(row) and j-i<127 and row[j:j+1]*3!=row[j:j+3]: j+=1
                data.append(128+j-i)
                data.extend(row[i:j])
            i=j
    return data


def masks(height, chars):
    fontfile=WORK/'DejaVuSans-Bold.ttf'
    if not fontfile.exists():
        fontfile=Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')
    face=ImageFont.truetype(str(fontfile),round(height/.75))
    y0=face.getbbox("0")[1]
    for char in chars:
        mask=face.getmask(char,mode='L')
        src=np.asarray(mask,dtype='uint8').reshape(mask.size[::-1])
        top=face.getbbox(char)[1]-y0
        # Keep the baseline of punctuation. Clamp descenders in the big digits.
        y=height if height>30 else height+6
        glyph=np.zeros((y,src.shape[1]),dtype='uint8')
        rows=min(y-top,len(src))
        glyph[max(0,top):top+rows]=src[max(0,-top):rows]
        xx=np.where(glyph.max(axis=0)>10)[0]
        glyph=glyph[:,xx[0]:xx[-1]+1]
        w=glyph.shape[1]
        if w%2: glyph=np.pad(glyph,((0,0),(0,1)))
        packed=(glyph[:,::2]&240)|(glyph[:,1::2]>>4)
        yield ord(char),w,packed.tobytes()


def main():
    from s8_iris import make_iris
    from s8_rolls import make_roll
    blob=bytearray()
    offsets=[0]
    for name,batch,shape in [
            ('A',map(make_iris,range(11)),(260,260)),
            ('C',map(make_roll,range(11)),(240,224)),
            ('E',[ridge()],(120,720))]:
        before=len(blob)
        for a in batch:
            assert a.shape==shape and a.dtype==np.uint8
            assert a.max()<128
            if name=='C': a=np.where(a==0,2,a).astype(np.uint8)
            assert a.min()>0
            blob.extend(scanpack(a))
            offsets.append(len(blob))
        print(name,len(blob)-before)
    meta=['/* Generated by tools/s8_assets.py. File indices, never card-provided pointers. */',
          'static const uint32_t panel_offsets[] = {'+', '.join(map(str,offsets))+'};']
    for name,h,chars in [('panel_large',84,'0123456789F./"-AUTOBLMPvC+HDNS'),
                         ('panel_small',24,'0123456789+-./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz')]:
        meta.append('static const struct panel_mask '+name+'[128] = {')
        for code,ww,chunk in masks(h,chars):
            meta.append('    [%d] = {%d, %d},'%(code,len(blob),ww))
            blob.extend(chunk)
        meta.append('};')
    checksum=2166136261
    for b in blob:
        checksum=((checksum^b)*16777619)&0xffffffff
    meta.extend(['#define PANEL_SIZE %du'%len(blob),'#define PANEL_FNV 0x%08xu'%checksum])
    stocks=json.loads((ROOT/'firmware/s3/stocks.json').read_text(encoding='utf8'))
    assert [s['id'] for s in stocks]==list(range(1,11))
    meta.append('static const char *const panel_names[] = {'+', '.join(json.dumps(s['name']) for s in stocks)+'};')
    (OUT/'src/panel_meta.h').write_text('\n'.join(meta)+'\n',encoding='ascii')
    (OUT/'dials.dat').write_bytes(blob)
    print('dials.dat',len(blob),hex(checksum))


if __name__=='__main__': main()
