#!/usr/bin/env python3
"""Offline only. Replay the bounded FileCache counter and 700D.115 ARM code."""
import argparse, sys, subprocess, tempfile
from pathlib import Path
from hashlib import sha256
from struct import unpack, pack
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_CODE, UC_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
                               UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_CPSR)
from elftools.elf.elffile import ELFFile

root=Path(__file__).resolve().parents[3]
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('--linked',action='store_true',help='use the existing linked S35 ELF instead of an isolated ARMv5 build')
cli.add_argument('--virtual',action='store_true',help='also test with a snapshot from a disposable virtual card')
arg=cli.parse_args()
ver='s35' if arg.linked else 's34'
tree=Path((Path.home()/'ml700d-work'/f'{ver}.path').read_text().strip())
rom=(root/'private/rom/ROM1.BIN').read_bytes()
assert __debug__ and sha256(rom).hexdigest()=='6efb4b0c16e89d99b711f756e6b497f2901886bb25fe96e3e5135b4c5916e7b3'
def elf(p):
    with p.open('rb') as f:
        binary=ELFFile(f)
        segment,=[s for s in binary.iter_segments() if s['p_type']=='PT_LOAD' and s['p_filesz']]
        return (segment['p_vaddr'],segment.data(),
                {s.name:s['st_value'] for s in binary.get_section_by_name('.symtab').iter_symbols()})
release=tree/'platform/700D.115/build/magiclantern'
addr,image,sym=elf(release)
native=sym['_bss_end']
if not arg.linked:
    with tempfile.TemporaryDirectory() as td:
        td=Path(td)
        c=td/'counter.c'
        c.write_text('#include <stdint.h>\n#define CONFIG_700D_115\n#define MALLOC_STRUCT_ADDR 0x4b908\n'
                     'extern uint32_t _bss_end[];\n#include "cache_counts.inc"\n')
        subprocess.run(['arm-none-eabi-gcc','-Os','-march=armv5te','-marm','-Wall','-Werror','-nostdlib',
            f'-Wl,-Ttext=0x210000,-e,studio_cache_counts,--defsym,_bss_end={native}',
            '-I',root/'firmware/s35/cache',c,'-o',td/'test'],check=True)
        addr,image,sym=elf(td/'test')
assert native==sym['_bss_end']
vm=Uc(UC_ARCH_ARM,UC_MODE_ARM)
vm.mem_map(0,0xe00000)
vm.mem_map(0xff000000,0x1000000)
vm.mem_write(0xff000000,rom)
vm.mem_write(0x1900,rom[0xa5e8b8:0xa5e8b8+0x4acdc-0x1900])
vm.mem_write(addr,image)
vm.reg_write(UC_ARM_REG_CPSR,0x13)
regs=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
pc,lr=UC_ARM_REG_PC,UC_ARM_REG_LR
sp,stop=0x3ff000,0x190000
rom_base=0xff000000
pool=0x44c000
bad=0xffffffff
manager=0x23800
m=0x4b908
cache=creating=ctrl=0
reading=False
peak=0
race=None
returns={0x2ddc:0,0x2d7c:0,0x395c:0,0x16ac4:pool+0x1200,0xff341138:pool+0x1300}
def put(a,*v):vm.mem_write(a,pack('<%dI'%len(v),*v))
def get(a):return unpack('<I',vm.mem_read(a,4))[0]
def call(f,*args):
    vm.reg_write(UC_ARM_REG_SP,sp)
    vm.reg_write(lr,stop)
    for reg,value in zip(regs,args):
        vm.reg_write(reg,value)
    try:
        vm.emu_start(f,stop,count=100000)
    except Exception:
        print('halt',hex(f),hex(vm.reg_read(pc)))
        raise
    assert vm.reg_read(pc)==stop and vm.reg_read(UC_ARM_REG_SP)==sp
    assert vm.reg_read(UC_ARM_REG_CPSR)&0xc0==0
    return vm.reg_read(regs[0])

def stub(uc,p,size,_):
    assert not reading
    if p in (0x2ddc,0x2d7c):assert uc.reg_read(regs[0])==get(m+36)
    uc.reg_write(regs[0],returns[p])
    uc.reg_write(pc,uc.reg_read(lr))

def audit(uc,kind,a,n,val,_):
    global peak,race
    if not reading:return
    if sp-256<=a and a+n<=sp:
        peak=max(peak,sp-a)
        return
    assert kind!=UC_MEM_WRITE,'probe wrote outside stack'
    assert any(lo<=a and a+n<=lo+size for lo,size in [(addr,len(image)),(manager,4),
        (0x244a4,4),(pool,44),(pool+88,0x8f0000-100)]),('unexpected read',hex(a))
    if race and a==race[0]:
        race[1]-=1
        if not race[1]:put(a,race[2])
for p in returns:vm.hook_add(UC_HOOK_CODE,stub,None,p,p)
vm.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,audit)
def snapshot(expected):
    global reading
    reading=True
    try:result=call(sym['studio_cache_counts'])
    finally:reading=False
    assert result==expected,(hex(result),hex(expected))
    return result

def init():
    global cache,creating,ctrl
    put(0x54820,native,0)
    put(m+36,0xb0004)
    put(sp,2)
    call(0xde9c,m,native,0x13f7b8-native,8)
    put(manager,0)
    put(0x244a4,5,0x22d9b)
    assert call(0x6fc4,pool,pool+0x8f0000)==0  # DryOS pool constructor
    snapshot(bad)
    assert call(0xff0efc48,0x8e,0)==0
    ctrl=get(manager)
    cache,creating=get(ctrl+20),get(ctrl+24)
    assert get(ctrl)==0xffa5a872 and get(cache)==get(creating)==0xffa5b6f2
    snapshot(0)

def add(number,nrefs=0):
    # Synthetic opaque payloads, zero resource callbacks. No access to images.
    for t in (7,8,9):
        put(sp,0,0,nrefs,0)
        assert call(0xff227fd4,creating,number*16+t,0,0)==0
        snapshot(get(cache+12)|((t-6)<<16))

def move(number):
    assert call(0xff0f0a18,number*16)==0
    assert not get(creating+12)
    return snapshot(get(cache+12))

init()
print('PASS original pool/manager/list constructor, empty and absent',flush=True)
for i in range(1,41):
    add(i)
    n=move(i)
    assert n==min(93,i*3)
    assert get(m+32)==n and get(m+28)==n*64
    if i in (1,30,31,32,40):print('unreferenced model',i,n,get(m+28))
print('PASS ARM transfer and trim with synthetic entries and null callbacks')

init()
for i in range(1,41):
    add(i,1)
    assert move(i)==i*3
print('PASS retained model, 40 groups, 120 items, no false 90-entry hard cap')
init()
def reject(cases,expect):
    rejected=0
    for addr,candidates in cases.items():
        before=get(addr)
        for val in candidates:
            assert val!=before,(hex(addr),hex(val))
            put(addr,val)
            try:snapshot(bad)
            except AssertionError:
                print('unexpectedly accepted',hex(addr),hex(val))
                raise
            rejected+=1
        put(addr,before)
        snapshot(expect)
    return rejected
bogus=(0,1,pool+96,ctrl+1,0xd3bfe8,0xd3bff4,0x40001000,0xc0f26000,0xffffffff)
tests={
    0x244a4:(0,pool+4),pool+28:(0,0x900000),pool+40:(0,0x22d9a),
    manager:bogus+(cache,creating,),ctrl:(0,0xffa5b6f2),ctrl-4:(28,39,41,56,0xffffffff),
    ctrl+8:(0,143),ctrl+20:bogus+(ctrl,creating,),ctrl+24:bogus+(ctrl,cache,),
}
for a in (cache,creating):
    tests[a]=(0,0xffa5a872)
    tests[a-4]=(0,24,29,44,0xfffffffc)
    tests[a+4]=(0,a+8)
    tests[a+8]=(0,a+8)
    tests[a+12]=(1,2,0x10000)
n=reject(tests,0)
add(1)
n+=reject({creating+4:(0,1,native,0x13f7b0,get(creating+8)),creating+8:(0,
    get(creating+4),0x40000000),creating+12:(0,1,641,bad)},3<<16)
assert move(1)==3
add(2)
n+=reject({cache+12:(638,640),creating+12:(638,640)},3<<16|3)
print('PASS',n,'invalid allocator, roots, objects, links and bounds rejected')
for a,new in ((cache+12,4),(creating+12,5),(ctrl+20,creating),(ctrl+24,cache),
              (manager,0),(ctrl,0),(cache,0),(creating-4,29)):
    old=get(a)
    race=[a,2,new]
    snapshot(bad)
    assert not race[1]
    race=None
    put(a,old)
    snapshot(3<<16|3)
print('PASS double reads reject 8 injected concurrent changes, no writes outside stack, stack',peak)

if arg.virtual:
    # Work only in a private QEMU guest with a temporary virtual card.
    # Read the documented fixed roots. Never follow either list's nodes.
    sys.path.insert(0,str(root/f'firmware/{ver}/tests'))
    import body
    build=body.Release(ver)
    assert release.resolve()==build.elf.resolve()
    with tempfile.TemporaryDirectory() as td:
        body.OUTPUT=Path(td)
        with body.report('cache',build) as (folder,log),body.virtual_body(build.build) as media,body.boot(media,folder,log,build) as b:
            b.snap('idle',0,home=True)
            def memory(fields):
                b.addresses=fields
                data,_=b.read()
                for k,(a,n) in fields.items():
                    blob=bytes.fromhex(data[k]) if n!=4 else pack('<I',data[k])
                    assert len(blob)==n
                    vm.mem_write(a,blob)
            def accept(a,n):
                assert not a%4 and pool+100<=a<=0xd3bff4-n
                return a-12,n+12
            body.run.send(b.proc,'stop')
            try:
                vm.mem_write(pool,bytes(0x8f0000))
                memory({'root':(manager,4),'pool':(pool,44),'base':(0x244a4,8)})
                a=get(manager)
                memory({'ctrl':accept(a,28)})
                assert get(a)==0xffa5a872 and get(a+8)==0x8e
                cache,creating=get(a+20),get(a+24)
                memory({'cache':accept(cache,16),'creating':accept(creating,16)})
                snapshot(0)
                print('PASS isolated',ver,'QEMU snapshot, CacheList=CreateList=0')
            finally:
                body.run.send(b.proc,'cont')
