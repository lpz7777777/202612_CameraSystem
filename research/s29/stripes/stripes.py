# SPDX-License-Identifier: GPL-2.0-or-later
"""Strict S27/S28 format envelope for the offline 700D stripe experiment.
This parser checks markers, not entropy integrity. Use with trusted, freshly
encoded bands, then verify a full reference encode AND a full pixel decode.
"""
from dataclasses import dataclass
from hashlib import sha256
import re
from struct import pack, unpack_from

W,H=5184,3456
SIZES=(8,16,32,64)
SOI,EOI=b'\xff\xd8',b'\xff\xd9'
SOS=bytes.fromhex('03010002110311003f00')
COMP=bytes.fromhex('03012100021101031101')
SPECIAL=re.compile(rb'\xff[^\x00]')

def need(ok,msg):
    if not ok: raise ValueError(msg)

def digest(b): return sha256(b).hexdigest()

def u16(b,i):
    need(i+2<=len(b),'short u16')
    return unpack_from('>H',b,i)[0]

def read_tables(out,body,huff):
    need(len(body)>0,'no table')
    pos=0
    while pos<len(body):
        ident=body[pos]
        need(ident in ((0,1,16,17) if huff else (0,1)) and ident not in out,'invalid table index')
        pos+=1
        n=64
        if huff:
            counts=body[pos:pos+16]
            need(len(counts)==16 and 1<=sum(counts)<=256,'bad Huffman count')
            n=16+sum(counts)
        need(pos+n<=len(body),'short table')
        out[ident]=body[pos:pos+n]
        need(huff or min(out[ident])>0,'zero quantizer')
        pos+=n

def table_bytes(tables):
    return b''.join(bytes([i])+tables[i] for i in sorted(tables))

@dataclass
class Frame:
    h:int
    q:bytes
    ht:bytes
    meta:bytes
    core:bytes
    entropy:bytes
    dri:int
    rst:int

    def info(self):
        return dict(width=W,height=self.h,sof='SOF0',bits=8,sampling='2x1,1x1,1x1',
                    dri_mcus=self.dri,rst_markers=self.rst,dqt_sha256=digest(self.q),
                    dht_sha256=digest(self.ht),app1_bytes=len(self.meta))

def parse(data):
    need(data.startswith(SOI) and data.endswith(EOI),'outer markers')
    q,ht={},{}
    core=meta=b''
    height=dri=0
    i=2
    while True:
        need(i+4<=len(data) and data[i]==255,'invalid prefix')
        marker=data[i+1]
        n=u16(data,i+2)
        need(n>=2 and i+2+n<=len(data)-2,'segment length')
        seg=data[i:i+2+n]
        body=seg[4:]
        i+=2+n
        if marker==0xe1:
            need(not core and body.startswith((b'Exif\0\0',b'http://ns.adobe.com/xap/1.0/\0')),'APP1 layout')
            meta+=seg
            continue
        if marker==0xdb:
            read_tables(q,body,False)
        elif marker==0xc4:
            read_tables(ht,body,True)
        elif marker==0xc0:
            need(not height and len(body)==15 and body[0]==8 and body[5:]==COMP,'SOF0 sampling')
            height=u16(body,1)
            need(height in (*SIZES,H) and u16(body,3)==W,'geometry')
        elif marker==0xdd:
            need(len(body)==2 and not dri and u16(body,0)>0,'DRI')
            dri=u16(body,0)
        elif marker==0xda:
            need(height and body==SOS and set(q)=={0,1} and set(ht)=={0,1,16,17},'scan parameters')
            core+=seg
            break
        else: raise ValueError('unknown marker or unsupported encoding')
        core+=seg
    end=len(data)-2
    entropy=data[i:end]
    count=0
    last=0
    for m in SPECIAL.finditer(entropy):
        need(dri and m.group()[1]==0xd0+count%8 and m.start()>last,'unexpected in-scan marker')
        count+=1
        last=m.end()
    need(last<len(entropy) and not entropy.endswith(b'\xff'),'empty or partial scan')
    expected=((W//16)*(height//8)-1)//dri if dri else 0
    need(count==expected,'restart count')
    return Frame(height,table_bytes(q),table_bytes(ht),meta,core,entropy,dri,count)

def interval(rows):
    need(rows in SIZES and H%rows==0,'unsupported strip height')
    return (W//16)*(rows//8)

def merge(template,rows,bands):
    """Yield a checked header and incremental chunks. Source is an iterator
    of (monotonically increasing band number, independent JPEG) tuples.
    """
    span=interval(rows)
    need(template.h==H and not template.dri and bool(template.meta),'expected full S28 template')
    i=len(template.core)-4-len(SOS)
    need(template.core[i:i+2]==b'\xff\xda','missing SOS')
    yield SOI+template.meta+template.core[:i]+b'\xff\xdd\x00\x04'+pack('>H',span)+template.core[i:]
    next_id=0
    for idx,data in bands:
        need(idx==next_id and idx<H//rows,'band order')
        band=parse(data)
        need(not band.meta and not band.dri and band.h==rows,'unexpected band parameters')
        need(band.q==template.q and band.ht==template.ht,'incompatible quantization/Huffman tables')
        if idx:
            yield bytes((255,0xd0+((idx-1)%8)))
        yield band.entropy
        next_id+=1
    need(next_id==H//rows,'missing band')
    yield EOI
