"""Full ARMv5TE conversion cost on the actual 3200 render. No time conversion."""
import ctypes as c,json,subprocess,sys
from pathlib import Path
from hashlib import sha256
import unicorn.unicorn as un
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_BLOCK
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
from elftools.elf.elffile import ELFFile
here=Path(__file__).resolve().parent
d=Path(sys.argv[1])
assert __debug__ and (d/'count.so').exists()
subprocess.run(['arm-none-eabi-gcc','-mcpu=arm946e-s','-marm','-O3','-ffreestanding','-DS35_BENCH',
    '-nostdlib','-Wl,-Ttext=0x10000','-Wl,-e,s35_pack',here/'pack.c',here/'unpack.c',here/'fast.c','-o',d/'pair.elf'],check=True)
vm=Uc(UC_ARCH_ARM,UC_MODE_ARM)
vm.mem_map(0,0x100000)
with (d/'pair.elf').open('rb') as f:
    elf=ELFFile(f)
    for s in elf.iter_segments():
        if s['p_type']=='PT_LOAD': vm.mem_write(s['p_vaddr'],s.data())
    syms={s.name:s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
subprocess.run(['gcc','-O2','-shared','-fPIC',here/'pack.c','-o',d/'pack.so'],check=True)
cpack=c.CDLL(str(d/'pack.so')).s35_pack
cpack.argtypes=[c.c_char_p,c.c_void_p,c.c_uint]
cpack.restype=None
counter=c.CDLL(str(d/'count.so'))
total=(c.c_uint64*(0x80000//4))()
hook=un.uc_hook_h()
assert un._uc.uc_hook_add(vm._uch,c.byref(hook),UC_HOOK_BLOCK,
                          counter.count,c.byref(total),0x10000,0x7ffff)==0
src,dst,stack,stop=0x81000,0x88000,0xf0000,0xd0000
def call(name,w):
    for i,v in enumerate([src,dst,w]):vm.reg_write(UC_ARM_REG_R0+i,v)
    vm.reg_write(UC_ARM_REG_SP,stack);vm.reg_write(UC_ARM_REG_LR,stop)
    vm.emu_start(syms[name],stop)
    assert vm.reg_read(UC_ARM_REG_PC)==stop and vm.reg_read(UC_ARM_REG_SP)==stack
call('s35_setup',0)
result={'setup':sum(total)}
for name,file,ins,outs in [('s35_unpack','decoded.uyvy',2,3),('s35_pack','graded.rgb',3,2),('s35_fast_unpack','decoded.uyvy',2,3),('s35_fast_pack','graded.rgb',3,2)]:
    with (d/file).open('rb') as inp,(d/'reference.rgb').open('rb') as ref:
        h=sha256()
        left=sum(total)
        for i in range(3456):
            a=inp.read(5184*ins)
            assert len(a)==5184*ins
            if outs==3:
                expect=ref.read(5184*outs)
            else:
                b=c.create_string_buffer(5184*outs)
                cpack(a,b,5184)
                expect=b.raw
            vm.mem_write(src,a)
            vm.mem_write(dst-4,b'ABCD');vm.mem_write(dst+len(expect),b'EFGH')
            call(name,5184)
            assert vm.mem_read(dst,len(expect))==expect
            assert vm.mem_read(dst-4,4)==b'ABCD' and vm.mem_read(dst+len(expect),4)==b'EFGH'
            h.update(expect)
        assert not inp.read(1)
        result[name]=dict(sha256=h.hexdigest(),slots=sum(total)-left,rows=3456)
print(json.dumps(result))
