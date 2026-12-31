#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run camera-origin fragments and exhaustive 8-bit conversions in both ARM images."""
from exercise import read,root,OUT,Arm,GUARD,STACK,ROW,TMP,DST
from arm import LR,SP,PC,END,R0
from pathlib import Path
from hashlib import sha256
import json,struct,sys

ACC=0x120000
class Check:
    def __init__(self,work,direct):
        self.direct=direct
        self.arm=a=Arm(work/('direct.elf' if direct else 'reference.elf'))
        self.m=a.uc
        if not direct:a.call('s35_setup')
        self.light=a.syms['sf25_light']
    def invoke(self,name,*args):
        m=self.m
        for i,v in enumerate(args):
            if i<4:m.reg_write(R0+i,v)
            else:m.mem_write(STACK+4*(i-4),struct.pack('<I',v))
        m.reg_write(LR,END);m.reg_write(SP,STACK)
        m.emu_start(self.arm.syms[name],END,count=1000000)
        assert m.reg_read(PC)==END and m.reg_read(SP)==STACK
    def check(self,data,pack,offset):
        w=len(data)//(3 if pack else 2)
        assert 0<w<=5184 and w%8==0
        m=self.m
        src=ROW+offset
        dst=DST+offset if pack else DST
        m.mem_write(src,data)
        n=(2 if pack else 4)*w
        guards=[src-len(GUARD),src+len(data),dst-len(GUARD),dst+n]
        if not pack:
            m.mem_write(ACC,b'\x24\x03\x00\x00'*(w//8))
            guards.extend([ACC-len(GUARD),ACC+w//2])
        for k in guards:m.mem_write(k,GUARD)
        m.mem_write(dst,(b'\xb6' if self.direct else b'\x70')*n)
        if pack:
            self.invoke('s38_pack' if self.direct else 's35_pack',src,dst,w)
        elif self.direct:
            self.invoke('s38_store',src,dst,dst+n,ACC,self.light)
        else:
            self.invoke('s35_fast_unpack',src,TMP,w)
            self.invoke('sf21_store',TMP,dst,dst+n,ACC,self.light,self.light)
        assert all(m.mem_read(k,len(GUARD))==GUARD for k in guards)
        assert m.mem_read(src,len(data))==data
        return bytes(m.mem_read(dst,n)),b'' if pack else bytes(m.mem_read(ACC,w//2))
def python_rgby(p):
    def sat(x):return max(0,min(x,255))
    data=bytearray()
    for u,y0,v,y1 in struct.iter_unpack('<bBbB',p):
        for y in (y0,y1):
            r=sat(y+((91881*v+32768)>>16))
            g=sat(y+((-22553*u-46802*v+32768)>>16))
            b=sat(y+((116130*u+32768)>>16))
            data.extend((r,g,b,(218*r+732*g+74*b+512)>>10))
    return data
def run(work):
    assert __debug__
    base,candidate=[Check(work,flag) for flag in (False,True)]
    def both(p,pack,offset):
        a=base.check(p,pack,offset)
        b=candidate.check(p,pack,offset)
        if a!=b:raise AssertionError((len(p),pack,offset))
        return a
    result={}
    for n in (3237,3239,3241,3243):
        tokens={}
        rec=read(root/f'research/s37/color/replay-{n}.json')
        for key in ('r28','w18'):
            sample=read(root/'private/studio-link/samples'/rec['sample']/(key+'.json'))
            assert sample['file']==n
            blocks=[bytes.fromhex(x['uyvy']) for x in sample['blocks']]
            assert blocks and all(len(b)==256 for b in blocks)
            raw=b''.join(blocks)
            rgba,acc=both(raw,False,n%4)
            assert rgba==python_rgby(raw)
            altered=bytes(x if i%2 else x^128 for i,x in enumerate(raw))
            assert rgba!=python_rgby(altered)
            rgb=bytearray()
            for r,g,b,_ in struct.iter_unpack('BBBB',rgba):rgb.extend((r,g,b))
            out,_=both(bytes(rgb),True,n%4)
            tokens[key]=dict(blocks=len(blocks),pixels=len(raw)//2,uyvy=sha256(raw).hexdigest(),
                             proof=sha256(rgba+acc+out).hexdigest())
        result[str(n)]=tokens
    print('PASS real samples',sum(j['pixels'] for s in result.values() for j in s.values()),flush=True)
    # A full sweep on each side of each pair. Both round-to-even and
    # round-up phases get the same number of independently varied samples.
    y=bytes(range(256))*8
    reverse=y[::-1]
    ugroup=[b''.join(bytes([u])*256 for u in range(i,i+8)) for i in range(0,256,8)]
    checks=[sha256(),sha256()]
    for c in range(256):
        v=bytes([c])*len(y)
        for i,u in enumerate(ugroup):
            raw=bytearray(4*len(y))
            raw[0::4],raw[1::4],raw[2::4],raw[3::4]=u,y,v,reverse
            line,acc=both(bytes(raw),False,(c+i)%4)
            checks[0].update(line);checks[0].update(acc)
            rgb=bytearray(6*len(y))
            rgb[0::6],rgb[1::6],rgb[2::6]=u,y,v
            rgb[3::6],rgb[4::6],rgb[5::6]=u[::-1],v,reverse
            line,_=both(bytes(rgb),True,(c+i)%4)
            checks[1].update(line)
    result.update(combinations_per_position=256**3,positions=2,
                  rgby_and_accumulator=checks[0].hexdigest(),packed=checks[1].hexdigest())
    (OUT/'controls.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS exhaustive triples in both lanes and directions',flush=True)
if __name__=='__main__':run(Path(sys.argv[1]).resolve())
