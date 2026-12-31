"""Replay retained S34 geometry through the final S35 ELF. No real camera.
Only addresses inside the isolated Unicorn machine are mapped. The color
words are synthetic coordinate sentinels, never presented as observed pixels.
"""
from pathlib import Path
from struct import pack,unpack
from hashlib import sha256
from elftools.elf.elffile import ELFFile
from unicorn import *
from unicorn.arm_const import *
import json
root=Path(__file__).resolve().parents[3]
tree=Path((Path.home()/'ml700d-work/s35.path').read_text().strip())
binpath=tree/'platform/700D.115/build'
assert __debug__ and (binpath/'zip/autoexec.bin').read_bytes()==(root/'build/700D.115-s35/autoexec.bin').read_bytes()
with (binpath/'magiclantern').open('rb') as f:
    elf=ELFFile(f)
    sym={s.name:s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
    seg,=[s for s in elf.iter_segments() if s['p_type']=='PT_LOAD']
    base,image=seg['p_vaddr'],seg.data()
vm=Uc(UC_ARCH_ARM,UC_MODE_ARM)
vm.mem_map(0,0x400000)
vm.mem_write(base,image)
vm.mem_map(0xc0400000,0x1000)
vm.mem_map(0xc0f26000,0x1000)
vm.mem_map(0xff2c2000,0x1000)
vm.mem_write(sym['shamem_read'],pack('<I',0xe12fff1e))
stack,stop,tab,entry,line=0x3e0000,0x3f0000,0x200000,0x208000,0x210000
start=tab+22704
pixel=start+3200+284+592+4
regs={}
seen=[]; peak=0; allowed=set()
def put(a,*xs):vm.mem_write(a,pack('<%dI'%len(xs),*xs))
def get(a):return unpack('<I',vm.mem_read(a,4))[0]
def reg(vm,pc,size,arg):
    r=vm.reg_read(UC_ARM_REG_R0)
    vm.reg_write(UC_ARM_REG_R0,regs[r])
def store(vm,access,a,n,value,arg):
    global peak
    if stack-1024<=a<=stack-n:
        peak=max(peak,stack-a)
    else:assert pixel<=a and a+n<=tab+28848,hex(a)
def read(vm,access,a,n,value,arg):
    assert n==4 and a in allowed,hex(a)
    seen.append(a)
def call(name,*args):
    vm.reg_write(UC_ARM_REG_SP,stack)
    vm.reg_write(UC_ARM_REG_LR,stop)
    for i,v in enumerate(args):vm.reg_write(UC_ARM_REG_R0+i,v)
    vm.emu_start(sym[name],stop,count=50000)
    assert vm.reg_read(UC_ARM_REG_PC)==stop and vm.reg_read(UC_ARM_REG_SP)==stack
vm.hook_add(UC_HOOK_CODE,reg,begin=sym['shamem_read'],end=sym['shamem_read'])
vm.hook_add(UC_HOOK_MEM_WRITE,store)
vm.hook_add(UC_HOOK_MEM_READ,read,begin=0x40000000,end=0x5fffffff)
for name,v in dict(studio_tables=tab,h33_armed=23,lab_job_serial=3,lab_job_done=3,rs_keep=1,sl_keep=2,sl_access=2,rs_lab=3).items():
    put(sym[name],v)
put(0xc0400008,2)
for ch in (25,28,18,22):put(0xc0f26000+(ch-16)*256,1)
for i in range(256):
    x,y=320+640*(i%8),104+216*((i%128)//8)
    if i>=128:x,y=x*3//8,y*3//8
    else:y%=1728
    addr=(0x42000000,0x44000000,0x46000000)[min(2,i//64)]+(y*(1944 if i>=128 else 5184)+x)*2
    if not any(a>>12==addr>>12 for a in allowed):vm.mem_map(addr&~4095,4096)
    allowed.add(addr)
    put(addr,0xa5000000+i)
def event(row,tick):
    words=[x|(y<<16) for x,y in row['read_dims']+row['write_dims']]
    rd,wr=row['read'],row['write']
    route=int.from_bytes(bytes(row['shadow']),'little')
    for j,offset in enumerate((0x2c,0x34,0x38)):regs[0xc0f05000+offset]=row['shadow'][j]
    regs[0xc0f05200+4*(wr-17)]=row['shadow'][3]
    put(entry,tick,1,(wr<<16)|(rd<<8)|3,route,*words,row['rflags'],row['wflags'],0)
    put(start+16,tick)
    call('s35_tap',entry,0xc0f26000+(rd-16)*256)
for sample in ('20261222-222508-546411','20261222-223014-568092'):
    vm.mem_write(start,bytes(6144))
    put(start+4,23);put(start+3200+12,3);put(start+3200+28,3221);put(pixel+4,23)
    seen.clear()
    obj=json.loads((root/'private/studio-link/samples'/sample/'digic.json').read_text())
    rows=[r for r in obj['rows'] if r['rd'] and r['wr']]
    first,thumb,second=[r for r in rows if r['read']==28 and r['write']==22]
    prior,after=[r for r in rows if r['read']==25 and r['shadow'][-1]==3]
    regs[0xc0f26c08]=0xff000000
    event(first,first['first_tick'])
    assert not seen
    for row,addr in ((first,0x02000000),(thumb,0x47000000),(second,0x44000000)):
        regs[0xc0f26c08]=addr
        for i in range(min(10,row['samples'])):event(row,row['first_tick']+i)
    assert len(seen)==256
    regs[0xc0f26208]=0x06000000
    event(prior,prior['first_tick'])
    regs[0xc0f26908]=0x46001000
    event(after,after['first_tick'])
    assert len(seen)==256
    regs[0xc0f26908]=0x46000000
    put(sym['rs_keep'],0);event(after,after['first_tick']+1);assert len(seen)==256
    put(sym['rs_keep'],1)
    for j in range(2,12):event(after,after['first_tick']+j)
    assert len(seen)==512 and set(seen)==allowed
    assert [get(pixel+24+4*i) for i in range(3)]==[255]*3
    assert [get(pixel+128+4*i) for i in range(256)]==list(range(0xa5000000,0xa5000100))
    expected=bytearray(768)
    for y in range(3456):
        if (y-104)%216 in (0,1):
            sub=(y-104)%216;row=y//216
            for x in range(8):
                val=bytes((x,row,sub+17))
                vm.mem_write(line+3*(320+x*640+sub),val)
                offset=sub*384+row*24+x*3
                expected[offset:offset+3]=val
        call('s35_ref',y,line)
    assert bytes(vm.mem_read(pixel+1152,768))==expected
    assert get(pixel+48)==get(pixel+52)==65535
    print('PASS',sample,'256 signed-grid words read twice, 3456 RGB rows, 3 refusals, peak stack',peak)
