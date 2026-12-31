#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Execute original ARM EDMAC packing, routing, callback table writes and starts."""
from full import *
SLOTS=word(0xa6e240)
FALLBACK=word(0xa6e66c)
EDMAC_RAM=[(0x1134c,0x116d8),(0x1177c,0x118e4),(0x11984,0x11be0),(0x11c70,0x11c90)]
class Bus(Trial):
    def prepare(self):
        self.log=[]
        self.seen=[]
        self.reg={}
        self.args={}
        self.base={self.val(self.edmac+4)+(n&15)*256:n for n in (READ,WRITE)}
        for n in self.base.values():
            self.write(SLOTS+n*32+8,*([FALLBACK]*3))
        super().prepare()
    def trace(self,u,pc,sz,data):
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if any(lo<=pc<hi for lo,hi in EDMAC_RAM):
            if pc in REG:
                self.cbr[a,REG.index(pc)]=b
                self.args[a,REG.index(pc)]=c
            if pc in UNREG:
                k=(a,UNREG.index(pc))
                self.cbr.pop(k,None)
                self.args.pop(k,None)
            if pc in (0x11798,0x1152c,0x115f0):
                assert self.val(self.handle+4)==2 and self.busy34()==sorted(IDS)
                if pc!=0x11798:self.routes.append((a,b))
            return
        if pc==BASE+0x2c29e8:
            self.log.append((a,b))
            self.reg[a]=b
            if a in self.base and b==1:
                self.seen.append((self.base[a],self.reg[a+4],self.reg[a+8],dma_count(self.dma[a+12])))
            return self.ret()
        if pc==BASE+0x2c2a84 or (pc==BASE+0x2c2a08 and not JP<=a<JP+4096):
            return self.ret(self.reg.get(a,0))
        if pc==0x13344 and b!=100:return self.ret()
        return super().trace(u,pc,sz,data)
    def event(self):
        for (ch,i),fn in self.cbr.items():
            addr=SLOTS+ch*32+8+i*4
            assert self.val(addr)==fn
            assert self.val(addr+12)==self.args[ch,i]==(ch if ch==READ else 0)
        return super().event()
