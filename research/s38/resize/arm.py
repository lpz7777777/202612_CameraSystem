"""Run the unmodified 700D 1.1.5 PTP handlers and RD submission with fake OS and imaging service. No camera."""
import hashlib, struct, json
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0 as R, UC_ARM_REG_SP as SP, UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC

rom=(Path(__file__).resolve().parents[3]/"private/rom/ROM1.BIN").read_bytes()
assert hashlib.sha256(rom).hexdigest()=="6efb4b0c16e89d99b711f756e6b497f2901886bb25fe96e3e5135b4c5916e7b3"
ENTRY,READ,CLOSE=0xff290bfc,0xff290fe4,0xff2910d0
assert struct.unpack_from('<6I',rom,0x1df568)==(ENTRY,0x912d,READ,0x912e,CLOSE,0x912f)
STATE,RD,MSG,CTX,RESP,STOP,TOP=0x60fa4,0x6a000,0x6c000,0x74000,0x75000,0x80000,0x90000
HANDLE,NSRC=0x9190cac2,6376912
SRC,DST=0xa0000,0xb0000

class Run:
    def __init__(self,fault=''):
        self.fault=fault
        self.u=u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.mem_map(0xff000000,0x1000000)
        u.mem_write(0xff000000,rom)
        u.mem_map(0x1000,0xf0000)
        self.w(CTX,1,0,0,RESP)
        self.w(0x23b2c,RD)
        self.w(RD,1,2)
        self.live={}
        self.modes=[]
        self.locked=False
        self.sem=False
        self.sent=[]
        u.hook_add(UC_HOOK_CODE,self.hook)
    def w(self,p,*xs):self.u.mem_write(p,struct.pack('<%dI'%len(xs),*xs))
    def rd(self,p,n=1):return struct.unpack('<%dI'%n,self.u.mem_read(p,4*n))
    def hook(self,u,pc,size,user):
        if ENTRY<=pc<0xff29118c or 0xff125608<=pc<0xff1256b0 or 0xff290bbc<=pc<ENTRY:return
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        sp=u.reg_read(SP)
        ret=0
        if pc==0x1c45c:u.mem_write(a,bytes(b))
        elif pc==0x395c:pass
        elif pc==0xff2a8b90:ret=3 if self.fault=='lv' else 0
        elif pc==0xff0feb0c:
            assert c==2 and b!=self.locked
            ret=int(self.fault=='lock')
            self.locked=bool(b and not ret)
        elif pc==0xff11b774:
            assert a==HANDLE
            self.w(b+8,NSRC)
            ret=int(self.fault=='object')
        elif pc==0x6178:
            assert not self.sem
            self.sem=True
            ret=99
        elif pc==0x6220:
            assert a==99 and self.sem
            self.sem=False
        elif pc==0xff13c7d8:
            assert b==0xff290bac and self.locked
            addr={7:SRC,8:DST}[d]
            assert addr not in self.live
            if addr==SRC:assert a==NSRC
            self.live[addr]=a
            self.w(c,addr)
        elif pc==0x62d8:
            assert a==99 and self.sem and b in (1000,10000)
            if b==10000:
                if self.fault=='timeout':ret=1
                else:
                    # Execute Canon's actual callback, return to the caller of takeSemaphore.
                    assert self.rd(RD+44,2)==(0xff290bbc,STATE)
                    for i,x in enumerate([STATE,int(self.fault=='service'),0,self.dims[0]]):u.reg_write(R+i,x)
                    self.w(sp,self.dims[1])
                    u.reg_write(PC,0xff290bbc)
                    return
        elif pc==0x63c4:assert a==99
        elif pc==0xff2996f4:
            assert (b,c,d,self.rd(sp)[0])==(HANDLE,SRC,0,NSRC)
            ret=int(self.fault=='input')
        elif pc==0x76f8:
            assert a==12
            ret=MSG
        elif pc==0x16c44:
            assert (a,b,c,d,self.rd(sp)[0])==(2,RD,3,MSG,0)
            mode,source,target=self.rd(MSG,3)
            assert source==SRC and target==DST
            self.modes.append(mode)
            self.dims=[(1632,1088),(640,480)][mode]
            self.live[DST]=39103
        elif pc==0x8c08:
            assert a==DST
            ret=self.live[a]
        elif pc==0xff13c8f0:
            assert not self.locked and a in self.live
            del self.live[a]
        elif pc==0xff45ac48:
            assert a==CTX and b==DST and c+d<=self.live[b] and self.rd(sp)[0]==d
            self.sent.append([c,d])
        elif pc==RESP:
            fields=self.rd(b,9)
            assert self.response is None and fields[1:3]==(11,37)
            self.response=(fields[0],list(fields[4:4+fields[3]]))
        else:raise AssertionError((hex(pc),hex(u.reg_read(LR))))
        u.reg_write(R,ret)
        u.reg_write(PC,u.reg_read(LR))
    def call(self,pc,handle=HANDLE,*args):
        u=self.u
        for i,x in enumerate([5,CTX,0,11]):u.reg_write(R+i,x)
        u.reg_write(SP,TOP)
        u.reg_write(LR,STOP)
        self.w(TOP,37,handle,*args)
        self.response=None
        u.emu_start(pc,STOP,count=4000)
        assert u.reg_read(PC)==STOP and self.response and not self.locked and not self.sem
        return self.response

if __name__=='__main__':
    results=[]
    for w,h,mode in [(640,480,1),(640,1088,1),(1632,480,1),(641,481,0),(1632,1088,0)]:
        m=Run()
        cap=(2 if mode else 4)<<20
        code,args=m.call(ENTRY,HANDLE,w,h,cap)
        assert (code,args)==(0x2001,[*m.dims,39103]) and m.modes==[mode] and m.live=={DST:39103}
        assert m.call(ENTRY,HANDLE,w,h,cap)[0]==0x2019
        assert m.call(READ,HANDLE+1,0,100)[0]==m.call(CLOSE,HANDLE+1)[0]==0x2002
        assert m.live=={DST:39103} and not m.sent
        for off in range(0,39103,16384):
            n=min(16384,39103-off)
            assert m.call(READ,HANDLE,off,n)[0]==0x2001 and m.sent[-1]==[off,n]
        assert m.call(CLOSE)[0]==0x2001 and not m.live and m.rd(STATE+8,3)==(0,0,0)
        results.append(dict(request=[w,h],mode=mode,reply=args))
    for f in ['lv','lock','input','service','timeout']:
        m=Run(f)
        assert m.call(ENTRY,HANDLE,640,480,2<<20)[0]==0x2019 and not m.live
    print(json.dumps(dict(modes=results,errors=5,model='OS, IO, media output and time mocked. Timeout does not prove physical drain.')))
