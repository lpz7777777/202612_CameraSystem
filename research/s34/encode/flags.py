#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline StartEDmac control-word comparison using relocated code, clean guest RAM."""
import json
from tile import *

class Dcf(DcfTrial):
    def __init__(self):
        super().__init__()
        self.regs=[]
        self.dma={}
        self.starts=[]
        self.uc.mem_map(0xc0f26000,4096,F.UC_PROT_READ|F.UC_PROT_WRITE)
    def trace(self,u,pc,sz,ctx):
        if pc==0x11798:
            self.actions.append('start'+str(u.reg_read(R)))
            self.starts.append((u.reg_read(R),u.reg_read(R+1)))
        if pc==0x11480:
            a,b,c=[u.reg_read(R+i) for i in range(3)]
            if not b and not c:self.resets.append(a)
            if a==22 and c and b:
                assert dma_count(self.pack_info(c))==self.sizes[0]
                self.seen.append(0)
        if 0x1177c<=pc<0x118e4 or 0x1134c<=pc<0x1152c or BASE+0x2c2aa0<=pc<BASE+0x2c2b0c:
            return
        if pc==BASE+0x2c29e8:
            self.regs.append((u.reg_read(R),u.reg_read(R+1)))
            return self.ret()
        return super().trace(u,pc,sz,ctx)

def collect(h):
    flags={}
    for ch,arg in h.starts:
        base=h.val(h.edmac+4*(ch>>4))+((ch&15)<<8)
        start=h.regs.index((base,1))
        a,b=h.regs[start-1]
        assert a==base+4
        key=base+12
        if key in h.dma:
            packet=h.dma[key]
        else:
            packet=tuple(h.scripts[0][key+j*4] for j in range(8))
        flags[str(ch)]={'start_argument':arg,'control_hex':hex(b),
                        'shape':[[p&65535,p>>16] for p in packet[:3]],
                        'stride_hex':[hex(p) for p in packet[3:]],'bytes':dma_count(packet)}
    return flags

if __name__=='__main__':
    h=Dcf().run(blocks=(65536,))
    assert h.code==0 and h.seen==[0]
    report=dict(dcf=collect(h),direct_print=collect(Tile().run(route=False)),candidate=collect(Tile().run()))
    print(report)
    Path(__file__).with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')

