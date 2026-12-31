#!/usr/bin/env python3
"""Offline bounded 700D.115 ARM control-flow fixture, no device transport.

Execute only the JPEG request path, geometry and callbacks from the user's
hash-checked local ROM. Each external call goes to a synthetic peripheral or
a mock. The 'image' and 'output' addresses are symbolic, unmapped. This is
not a camera module. Never emit bytes from Canon code or private pictures.
"""
import sys, struct
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
from unicorn.arm_const import UC_ARM_REG_SP as SP, UC_ARM_REG_PC as PC, UC_ARM_REG_LR as LR, UC_ARM_REG_R0 as R
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'research/s29/native'))
from flow import checked_rom, BASE

if not __debug__: raise RuntimeError("Assertions must be enabled")
ROM=checked_rom()
def word(p): return struct.unpack_from('<I',ROM,p)[0]
src,start,end=struct.unpack_from('<3I',ROM,0xc00e8)
assert src==0xffa5e8b8 and start==0x1900 and end==0x4acdc
RAM=ROM[src-BASE:src-BASE+end-start]
JP=word(0x2c3300)
JP_RAM=word(0x2c32cc)
ENC=word(0x407054)
READ,WRITE=25,18
# Payload coordinates in isolated guest memory only
DP,MESSAGE,INIT,RET,DONE=0x90000,0x91000,0x92000,0xa0000,0xa0004
IMAGE,OUTPUT=0x41000000,0x45000000
PENDING=0xeeeeeeee
# Restrict execution to JPEG paths plus relocated integer division/geometry.
ALLOWED=[(BASE+x,BASE+y) for x,y in [
 (0x5a1438,0x5a1540),(0x239124,0x239180),(0x239368,0x239378),
 (0x23a840,0x23ac14),(0x406a54,0x4072b4),(0x5795f0,0x5795fc),
 (0x579724,0x57975c),(0x2c34cc,0x2c3510),(0x2c31b8,0x2c32c4),
 (0x2c3858,0x2c38b0),(0x2c2c90,0x2c2d00),(0x2c36c4,0x2c3720),
 (0x2c3008,0x2c3134),(0x2c2e64,0x2c2eb8),(0x2c2a08,0x2c2a3c)
]]+[(0x11d60,0x1204c),(0x1c4f0,0x1c7c8),(0x118e4,0x11984)]
# Services outside the scope of this fixture. Their calls are observed.
SKIP={0x395c,0x62d8,0x63c4,0x13380,0x13384,0x13368,0x133a4,
 *[BASE+p for p in (0x24039c,0x240538,0x2402d8,0x2408b8,
    0x480a84,0x4072b4,0x480e20,0x480e90,0x480c44,
    0x5f2838,0x5f2764,0x5f2704,0x5f26cc,0x5f2808,0x5f268c,
    0x5f069c,0x5f2310,0x5f0844,0x5f0be0,0x5f10e4,0x5f23d0,
    0x480e5c,0x480a58)]}
REG=[0x11984,0x11a6c,0x11b00]
UNREG=[0x119c0,0x11aa8,0x11b3c]

def dma_count(words):
    # Compare the payload length (not the address span) with ML edmac_get_total_size.
    n,b,a=words[:3]
    nx,ny=n&65535,n>>16
    xa,ya=a&65535,(a>>16)+1
    xb,yb=b&65535,(b>>16)+1
    return (nx*xa+xb)*(ny*ya+yb)

class Host:
    def __init__(self):
        self.uc=u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.mem_map(BASE,len(ROM),UC_PROT_READ|UC_PROT_EXEC)
        u.mem_write(BASE,ROM)
        u.mem_map(0,0x100000)
        u.mem_map(JP,4096,UC_PROT_READ|UC_PROT_WRITE) # plain RAM, never a real peripheral
        u.hook_add(UC_HOOK_CODE,self.trace)
        self.edmac=word(0xa6e23c)
    def read(self,p,n=1):return struct.unpack('<%dI'%n,self.uc.mem_read(p,4*n))
    def val(self,p):return self.read(p)[0]
    def write(self,p,*w):self.uc.mem_write(p,struct.pack('<%dI'%len(w),*w))
    def ret(self,n=0):
        self.uc.reg_write(R,n)
        self.uc.reg_write(PC,self.uc.reg_read(LR))
    def enter(self,pc,*args,irq=False):
        u=self.uc
        for i,n in enumerate(args):u.reg_write(R+i,n)
        u.reg_write(SP,0xe0000 if irq else 0xf0000)
        u.reg_write(LR,RET)
        while True:
            self.stop=''
            u.emu_start(pc,RET,count=20000)
            pc=u.reg_read(PC)
            if pc==RET or self.stop in ('assert','queued'):return
            assert self.stop=='wait', (hex(pc),self.stop)
            assert not irq and len(self.attempts)<=50
            context=u.context_save()
            code=self.event()
            u.context_restore(context)
            self.ret(code)
            pc=u.reg_read(PC)
    def trial(self,w=5184,h=8,cap=385024,q=2,kind=0,case='normal',pitch=None,x=0,y=0):
        self.uc.mem_write(start,RAM)
        self.uc.mem_write(end,bytes(0xa1000-end))
        self.uc.mem_write(JP,bytes(4096))
        self.actions=[]
        self.dma={}
        self.address={}
        self.event_mask=0
        self.code=None
        self.cbr={}
        self.attempts=[]
        self.notices=[]
        self.packets=[]
        self.routes=[]
        self.case=case
        self.cap=cap
        self.deadlines=[]
        self.callbacks=[]
        self.assertion=None
        self.signals=[]
        self.irq=None
        self.jp_reset=0
        # Synthetic Direct Print context, no printer or queue connected.
        self.write(word(0x5a1604),DP)
        self.write(DP+8,pitch or w)
        self.write(DP+20,w,h)
        self.write(word(0x5a1650),OUTPUT)
        self.enter(BASE+0x5a1438,DP,IMAGE)
        assert self.stop=='queued'
        self.length_ptr=self.payload[15]
        assert self.payload==(1,IMAGE,pitch or w,0,0,w,h,1,1,8,8,OUTPUT,cap,0,2,word(0x5a15b0))
        self.write(self.length_ptr,PENDING)
        table=word(0x3c5d98)
        self.write(INIT,table-900,25,table,22,14,READ,WRITE,0,5,0)
        self.enter(BASE+0x406a54,INIT)
        assert self.read(ENC+56,2)==(READ,WRITE)
        self.write(MESSAGE,0,7,1,DONE,0x1234,*self.payload)
        self.write(MESSAGE+20+12,x,y)
        self.write(MESSAGE+20+52,kind,q)
        self.enter(BASE+0x23a840,MESSAGE)
        self.result=self.val(self.length_ptr)
        return self
    def signal(self,name):
        if name.startswith('JP'):
            good=name=='JP'
            fn=self.val(JP_RAM+(96 if good else 84))
            assert fn==BASE+(0x406c7c if good else 0x406cec)
            assert self.irq==BASE+0x2c3008
            assert self.val(JP_RAM+48)==BASE+0x2c2e64
            # Hardware substitute. Length is a counter with four flag bits.
            self.write(JP+0x44,0x400 if good else 0x200)
            self.write(JP+0x20,0 if good else 3,0xa0000000|self.n)
            self.enter(self.irq,irq=True)
        elif name=='cancel':
            self.enter(BASE+0x40723c,irq=True)
        else:
            fn=self.cbr[(READ if name[0]=='R' else WRITE,{'complete':0,'abort':1,'pop':2}[name[1:]])]
            self.enter(fn,0,irq=True)
        self.signals.append((name,self.event_mask))
    def event(self):
        self.n=min(8192,self.cap-1)
        seq=['Rcomplete','JP','Wcomplete']
        if self.case=='exact':self.n=self.cap
        if self.case=='reverse':seq=['Wcomplete','JP','Rcomplete']
        if self.case=='reverse_pop':seq=['Wcomplete','JP','Rcomplete','Wpop']
        if self.case=='reverse_full':
            self.n=self.cap
            seq=['Wcomplete','JP','Rcomplete']
        if self.case=='timeout':seq=[]
        if self.case=='jp_error':seq=['JPerr']
        if self.case=='early':seq=['Rcomplete','Wcomplete']
        if self.case=='write_pop':seq=['Rcomplete','JP','Wpop']
        if self.case=='write_abort':seq=['Rcomplete','JP','Wabort']
        if self.case=='tiny':self.n=0
        if self.case=='retry' and len(self.attempts)==1:self.n=self.cap+1
        if self.case=='exhaust':self.n=self.cap+1
        if self.case.startswith('cancel'):
            seq={'cancel':['cancel','Rabort','Wabort'],
                 'cancel_R':['Rcomplete','cancel','Wabort'],
                 'cancel_W':['Wcomplete','cancel','Rabort'],
                 'cancel_both':['Wcomplete','Rcomplete','cancel'],
                 'cancel_core':['cancel','JPerr','Wabort','Rabort']}[self.case]
        for name in seq:self.signal(name)
        return 0 if self.event_mask else 9
    def trace(self,u,pc,sz,_):
        if pc in SKIP:return self.ret()
        if pc==BASE+0x2c30cc:
            # Synthetic acknowledgement of the JPEG unit's reset. Not sensor data.
            assert self.val(JP)==0x80000000
            self.write(JP,0x01010000)
            self.write(JP+0x30,0x1ff)
            self.jp_reset+=1
        if pc==0x1192c:self.actions.append('partial'+str(u.reg_read(R)))
        if pc==0x118e4:self.actions.append('abort'+str(u.reg_read(R)))
        if any(a<=pc<b for a,b in ALLOWED):return
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if pc==BASE+0x2580e4:self.write(a,self.cap+8)
        elif pc==BASE+0x23b6f0:
            self.payload=self.read(b,16)
            self.stop='queued';return u.emu_stop()
        elif pc==0x1c378:
            assert c==56
            self.uc.mem_write(a,bytes(self.uc.mem_read(b,c)))
            return self.ret(a)
        elif pc==0x1900:
            self.assertion=c
            self.stop='assert';return u.emu_stop()
        elif pc==BASE+0x2c6b9c:
            assert b==25
            return self.ret(0x1337)
        elif pc==BASE+0x2c7064:
            assert a==0x1337
            self.actions.append('lock')
            return self.ret(int(self.case=='lock_error'))
        elif pc==BASE+0x2c7208:
            assert a==0x1337
            self.actions.append('unlock')
        elif pc in REG:self.cbr[a,REG.index(pc)]=b
        elif pc in UNREG:del self.cbr[a,UNREG.index(pc)]
        elif pc==BASE+0x2c2dcc:return self.ret(1) # permit table copies to the guest RAM page
        elif pc==BASE+0x2c2b0c:
            assert c==8
            self.dma[a]=self.read(b,c)
        elif pc==BASE+0x2c29e8:self.address[a]=b
        elif pc==BASE+0x2c2aa0:pass
        elif pc in (0x1152c,0x115f0):self.routes.append((a,b))
        elif pc==0x11480:
            assert a==WRITE and c==d==0
            self.write_to=b
        elif pc==0x11798:
            self.actions.append('start'+str(a))
            if a==READ:self.capture()
        elif pc==0x12fd8:
            assert b==3
            self.deadlines.append(c)
            self.stop='wait';return u.emu_stop()
        elif pc==0x13164:
            self.callbacks.append(b)
            self.event_mask|=b
        elif pc==0x12f48:self.write(c,self.event_mask)
        elif pc==0x13198:self.event_mask&=~b
        elif pc==0x13344:
            assert b==100
            self.irq=c
        elif pc==BASE+0x4e33b0:self.notices.append(self.uc.mem_read(a,32).split(b'\0')[0].decode())
        elif pc==DONE:
            assert a==0x1234 and self.code is None
            self.code=b
        else:raise RuntimeError(f'unmodelled call {pc:x} from {u.reg_read(LR):x}')
        self.ret()
    def capture(self):
        assert len(self.cbr)==6
        for ch in (READ,WRITE):
            assert len({self.cbr[ch,i] for i in range(3)})==1
        assert self.routes[-2:]==[(WRITE,5),(READ,3)]
        assert self.write_to==OUTPUT
        assert self.actions[-2:]==['start18','start25']
        def channel(n):
            return self.val(self.edmac+4*(n>>4))+((n&15)<<8)
        src=self.address[channel(READ)+8]
        rd=self.dma[channel(READ)+12]
        wr=self.dma[channel(WRITE)+12]
        jp=self.val(JP+128)
        assert self.val(JP)==1 and self.val(JP+64)==0x600
        assert self.jp_reset==2*len(self.attempts)+2
        assert self.val(JP+8)&0xffffff==0x20001
        self.attempts.append(dict(width=jp&65535,height=jp>>16,
            offset=src-(IMAGE&~0x40000000),read=dma_count(rd),write=dma_count(wr),
            scale=self.val(JP+8)>>24))
        self.packets.append((rd,wr))
    def table(self,offset,length):return bytes(self.uc.mem_read(JP+offset,length))

if __name__=='__main__':
    h=Host().trial()
    print(h.attempts,h.actions,h.code,h.result,h.signals)

