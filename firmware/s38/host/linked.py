"""Run the linked S38 chart code (including its IRQ-safe notification) on simulated workers.
Image bytes, clocks and physical peripherals are models. No USB and no physical fault injection."""
import hashlib, struct
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0 as R, UC_ARM_REG_SP as SP, UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC

paired=globals().get("paired",False)
version="s38a" if paired else "s38"
tree=Path((Path.home()/'ml700d-work'/f'{version}.path').read_text().strip())
with (tree/'platform/700D.115/build/magiclantern').open('rb') as f:
    elf=ELFFile(f)
    sy={x.name:x.entry.st_value for x in elf.get_section_by_name('.symtab').iter_symbols()}
    segments=[(s['p_vaddr'],s.data()) for s in elf.iter_segments() if s['p_type']=='PT_LOAD']
PLAY=0x27e4c
AREA=0x43000100
SRC,YUV,GRADE,DST=AREA+4096,AREA+24576,AREA+67072,AREA+109568
SIZE=109568+262144+4096
SUITE=0x230000
STOP=0x2f0000
def pairs():
    for y in range(120):
        for x in range(0,160,2):
            i,j=x//16,y//8
            a=48+16*((i+3*j)%10)
            yield ((-32+8*((5*i+j)%9))%256,a,(-28+8*((i+2*j)%8))%256,a)
reference=bytes(z for pair in pairs() for z in pair)
witness=bytes((v+(-5,8,5,8)[i%4])%256 for i,v in enumerate(reference))
assert hashlib.sha256(reference).hexdigest()=='15367788fd84d7c279f099137678d91f1e58d84aab7427334fe2b0f2f69c8b7f'

class Test:
    def __init__(self,fault):
        self.f=fault
        self.calls=[]
        self.disposed=[]
        self.clock=1000
        self.u=u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.mem_map(0,0x300000)
        u.mem_map(0x43000000,0x60000)
        u.mem_map(0xff230000,0x10000)
        if paired:u.mem_map(0xff3f0000,0x10000)
        for addr,data in segments:u.mem_write(addr,data)
        u.mem_write(AREA-8,b'BEFORE!!')
        u.mem_write(AREA+SIZE,b'AFTER!!!')
        self.w(PLAY,4,4,7 if fault=='occupied' else 0,1,2,3,4,1,0,0,5,65536 if (fault=='paused')!=paired else 0)
        if paired:
            self.w(0x38fac,int(fault=='owner'))
            self.w(0x431b4,*[7]*9)
            if fault=='aux':self.w(0x431b4+16,0x12340)
            if fault=='listener':self.w(0x431b4+44,0x12340)
        self.w(sy['icu_uilock'],95)
        self.w(sy['battery_level_bars'],1 if fault=='low' else 2)
        self.w(sy['rs_seq'],5)
        self.w(sy['j38']+4,5)
        self.w(sy['j38_used'],1)
        self.mocks={sy[k]:v for k,v in dict(h34_enabled=1,sl_grant=1,rs_available=1,sl_busy=0,gui_menu_shown=0,
            sl_panel_on=0,GetFreeMemForMalloc=18000 if fault=='small' else 26056,GetFreeMemForAllocateMemory=0x180000,
            studio_lab_max_region=0x80000).items()}
        for addr in [*self.mocks,*map(sy.get,['__mem_malloc','CreateMemorySuite','msleep','get_us_clock']),
                     0xff3fb664,0xff3fb680,0xff23bb38,0xff23bb5c,0xff23b660,0xff23b6f0,0xff23b774]:
            u.hook_add(UC_HOOK_CODE,self.hook,begin=addr,end=addr)
    def w(self,a,*words):self.u.mem_write(a,struct.pack('<%dI'%len(words),*words))
    def rd(self,a,n):return struct.unpack('<%dI'%n,self.u.mem_read(a,n*4))
    def hook(self,u,pc,sz,_):
        a,b,c,d=[u.reg_read(R+i) for i in range(4)]
        out=0
        if pc in self.mocks:out=self.mocks[pc]
        elif pc==sy['get_us_clock']:
            out=self.clock
            u.reg_write(R+1,0)
        elif pc==sy['__mem_malloc']:
            assert a==SIZE+255
            if self.f!='alloc':out=AREA-255
        elif pc==sy['CreateMemorySuite']:
            assert (a,b,c)==(SRC,16384,0)
            if self.f!='suite':
                self.w(SUITE,1,16384,1)
                out=SUITE
        elif pc==sy['msleep']:self.clock+=a*1000
        elif pc==0xff3fb664:
            assert self.rd(PLAY+44,1)==(65536,) and self.rd(0x38fac,1)==(0,)
            self.w(0x38fac,2 if self.f=='shared' else 1)
            if self.f!='no_wake':self.w(PLAY+44,0)
        elif pc==0xff3fb680:
            assert len(self.disposed)==len(self.calls)
            assert self.rd(PLAY+44,1)==(0,) and self.rd(0x38fac,1)==(1,)
            self.w(0x38fac,0)
            if self.f!='no_pause':self.w(PLAY+44,65536)
        elif pc==0xff23bb38:
            self.w(PLAY+32,1)
            out=PLAY+32
            if self.f=='race':self.w(PLAY+44,65536)
        elif pc==0xff23bb5c:
            assert a==PLAY+32
            self.w(a,0)
        elif pc==0xff23b774:
            assert a==len(self.calls)*4 and self.rd(PLAY+32,1)==(0,)
            self.disposed.append(a)
        else:
            assert a==PLAY+32 and c==sy['j38_notify'] and d==sy['j38_e']+12*len(self.calls)
            self.calls.append(pc)
            if pc==0xff23b660:
                assert self.rd(b,17)==(SUITE,1793,160,120,1,YUV,160,0,0,160,120,1,1,1,1,1,1)
                self.jpeg=bytes(u.mem_read(SRC,1793))
                assert hashlib.sha256(self.jpeg).hexdigest()=='5dcd0539c513f1e5c194d9363b2843909b94f2166c40e186b5d8d3ed5278d956'
                if self.f!='empty':u.mem_write(YUV,reference)
                if self.f=='damage':u.mem_write(YUV+38400,b'!')
                if self.f=='wrong':u.mem_write(YUV+38399,b'!')
                if self.f=='revoke':self.mocks[sy['sl_grant']]=0
            else:
                assert self.rd(b,16)==(1,GRADE,160,0,0,160,120,1,1,8,8,DST,262144,0,2,sy['j38_len'])
                assert bytes(u.mem_read(GRADE,38400))==witness
                u.mem_write(DST,self.jpeg)
                self.w(sy['j38_len'],262145 if self.f=='large' else len(self.jpeg))
                if self.f=='tail':u.mem_write(DST+1792,b'!')
                if self.f=='damage2':u.mem_write(DST+262144,b'!')
            self.clock+=1250
            # Emulate the asynchronous notice before the producer returns,
            # including its real register ABI. Preserve producer callee saves.
            out=len(self.calls)*4
            if self.f!='timeout' and not (self.f=='late' and out==8):
                # Run the linked callback on a separate CPU with the event bytes shared.
                cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
                cpu.mem_map(0,0x300000)
                for addr,data in segments:cpu.mem_write(addr,data)
                cpu.mem_write(d,bytes(u.mem_read(d,12)))
                cpu.hook_add(UC_HOOK_CODE,self.hook,begin=sy['get_us_clock'],end=sy['get_us_clock'])
                cpu.reg_write(R,d)
                cpu.reg_write(R+1,int(self.f=='error'))
                cpu.reg_write(SP,0x240000)
                cpu.reg_write(LR,STOP)
                cpu.emu_start(c,STOP,count=200)
                assert cpu.reg_read(PC)==STOP
                u.mem_write(d,bytes(cpu.mem_read(d,12)))
        u.reg_write(R,out)
        u.reg_write(PC,u.reg_read(LR))
    def run(self):
        u=self.u
        u.reg_write(SP,0x290000)
        u.reg_write(LR,STOP)
        u.emu_start(sy['j38_task'],STOP,count=10000000)
        assert u.reg_read(PC)==STOP and u.reg_read(SP)==0x290000
        report=self.rd(sy['j38'],24)
        assert report[15]==1 and self.rd(PLAY+32,1)==(0,)
        assert u.mem_read(AREA-8,8)==b'BEFORE!!' and u.mem_read(AREA+SIZE,8)==b'AFTER!!!'
        if paired and not report[3]:
            assert self.rd(sy['j38']+96,8)==(65536,1,1,65536,0,0,0,0)
        return report

cases=dict(ok=0,low=1,small=1,paused=1,occupied=1,alloc=3,suite=5,race=12,timeout=13,error=14,revoke=15,damage=16,
           empty=17,wrong=17,late=33,damage2=36,large=37,tail=38)
if paired:cases.update(owner=1,aux=2,listener=2,shared=7,no_wake=8,no_pause=42)
for case,expected in cases.items():
    t=Test(case)
    rep=t.run()
    assert rep[3]==expected,(case,rep)
    assert len(t.calls)==(0 if expected<=12 and expected else 1 if 13<=expected<=17 else 2)
    assert len(t.disposed)==len(t.calls)-(case in ('timeout','late'))
    if not expected:assert rep[2]==6 and rep[13]==2 and rep[18:20]==(1250,1250)
    print('PASS',case,'fail=',rep[3],'jobs=',len(t.calls),'returned=',len(t.disposed))
print('PASS',len(cases),'linked ARM chart cases. Modeled OS and JPEG, no physical camera.')
