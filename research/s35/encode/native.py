#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check a possible DCF header against untouched EOS thumbnails; no entropy synthesis."""
import hashlib,json,struct
from engine import Dcf,F,JP,BASE,HERE,R,sys
from flags import collect
root=HERE.parents[2]
sys.path.insert(0,str(root/'tools'))
from cr2_preview_probe import parse

def shot(n):
    folder='s31-tests' if n==3200 else 's34-tests'
    raw=(root/f'private/organization/{folder}/post{n}/IMG_{n}.CR2').read_bytes()
    return raw[slice(*parse(raw)[0][1])]

class Profile(Dcf):
    def __init__(self,example,fault=0):
        super().__init__()
        self.template=example
        self.fault=fault
        self.sources=[]
    def trace(self,u,pc,sz,d):
        if pc==BASE+0x1210c0:
            prop,p,n=(u.reg_read(R+i) for i in range(3))
            self.sources.append(prop)
            assert 0x30003<=prop<=0x30007
            buf=0x98000+0x400*(prop-0x30003)
            data=bytearray(512)
            if prop==0x30004:
                data[:128]=self.template[7:71]+self.template[72:136]
            if prop==0x30007:
                for off,start,length in ((0,160,28),(48,189,28),(96,218,178),(274,397,178)):
                    data[off:off+length]=self.template[start:start+length]
            # Only the two observed carrier properties should affect the header.
            if prop==self.fault:data[27]^=1
            u.mem_write(buf,bytes(data))
            self.write(p,buf)
            self.write(n,len(data))
            return self.ret()
        return super().trace(u,pc,sz,d)

def header(h):
    def part(marker,b):
        return bytes((255,marker))+struct.pack('>H',len(b)+2)+b
    assert list(h.table(16,6))==[216,219,192,196,218,217]
    width,height=struct.unpack('<HH',h.table(128,4))
    depth,n=h.table(132,2)
    assert (width,height,depth,n)==(160,120,8,3)
    components=b''.join(bytes(row) for row in zip(*(h.table(off,3) for off in (136,140,144))))
    start=h.table(148,4)
    scan=bytes((start[0],))+b''.join(bytes(row) for row in zip(h.table(152,3),h.table(156,3)))+start[1:]
    q=b''.join(bytes((k,))+h.table(512+64*k,64) for k in range(2))
    ht=b''.join(bytes((k,))+h.table(off,n) for k,off,n in
                ((0,1024,28),(1,1088,28),(16,1280,178),(17,1536,178)))
    return bytes((255,216))+part(219,q)+part(192,struct.pack('>BHHB',depth,height,width,n)+components)+part(196,ht)+part(218,scan)

def run():
    # Derive test tables from the embedded 160x120 ROM example, independent
    # of the seven captures used for comparison. This is not a database dump.
    start=0x86f5e0
    template=F.ROM[start:start+970]
    assert template[:2]==bytes((255,216)) and template[-2:]==bytes((255,217))
    h=Profile(template).run(blocks=(65536,))
    assert h.code==0 and h.sources==[0x30003,0x30004,0x30007,0x30005,0x30006]
    packed=header(h)
    assert len(packed)==589 and packed==template[:589]
    for n in [3200,*range(3215,3221)]:
        reference=shot(n)
        assert packed==reference[:589] and template[589:]!=reference[589:]
    offsets=h.scripts[0]
    assert offsets[0xc0f1151c]==(485<<16|179)
    assert offsets[0xc0f1155c]==(485<<16|159)
    assert offsets[0xc0f11558]==479
    assert offsets[0xc0f11590]==(119<<16|159)
    d=collect(h)
    assert d['28']['bytes']==174960 and d['22']['bytes']==65536
    deltas={}
    for prop in h.sources:
        actual=header(Profile(template,fault=prop).run(blocks=(65536,)))
        diffs=sum(a!=b for a,b in zip(actual,packed))
        assert diffs==int(prop in (0x30004,0x30007))
        deltas[hex(prop)]=diffs
    return dict(source='embedded JPEG example, modeled property server',bytes_matching=len(packed),
                frames=7,header_sha256=hashlib.sha256(packed).hexdigest(),
                fault_changed_bytes=deltas,
                dimensions=[[180,486],[160,486],[160,480],[160,120]],
                non_header_bytes_verified=False,actual_dma_addresses_verified=False)
if __name__=='__main__': print(json.dumps(run(),indent=2))
