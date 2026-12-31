#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run migration, allocation admission and subscription limits on the built ARM code."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

work=Path.home()/'ml700d-work'
project=Path(__file__).resolve().parents[3]
TABLE=20272
HDR=16
BLOCK=0x210000
START=BLOCK+HDR
END=0x190000
SEM=0x78000
MIN_FREE=TABLE+2048+1024*1024
MIN_REGION=TABLE+2048
REG=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)

def check(success,msg):
    if not success:raise AssertionError(msg)

def elf(tree,label):
    path=tree/'platform/700D.115/build/magiclantern'
    with path.open('rb') as f:
        binary=ELFFile(f)
        symbols=binary.get_section_by_name('.symtab')
        names={s.name:s['st_value'] for s in symbols.iter_symbols()}
        names['last_error'],=[s['st_value'] for s in symbols.get_symbol_by_name('last_error') if s['st_size']==4]
        segment,=[s for s in binary.iter_segments() if s['p_type']=='PT_LOAD']
        addr=segment['p_vaddr']
        reserved=names['_bss_end']-addr
        print(label,'reserve',reserved,'ELF',sha256(path.read_bytes()).hexdigest())
        return addr,segment.data(),names,reserved

def trial(image,index,free=MIN_FREE+1,region=MIN_REGION+1,bad=False,props=None):
    addr,data,sym,_=image
    vm=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    vm.mem_map(0,0x400000)
    vm.mem_write(addr,data)
    def rd(name):
        return int.from_bytes(vm.mem_read(sym[name],4),'little')
    def wr(name,value):
        vm.mem_write(sym[name],pack('<I',value))
    def arm(name,*args):
        for r,v in zip(REG,args):vm.reg_write(r,v)
        vm.reg_write(UC_ARM_REG_SP,0x3ff000)
        vm.reg_write(UC_ARM_REG_LR,END)
        vm.emu_start(sym[name],END,count=100000)
        check(vm.reg_read(UC_ARM_REG_PC)==END and vm.reg_read(UC_ARM_REG_SP)==0x3ff000,
              ('bad return',name,hex(vm.reg_read(UC_ARM_REG_PC))))
        return vm.reg_read(UC_ARM_REG_R0)
    def stub(name,target):
        def call(uc,pc,size,ctx):
            result=target(*(uc.reg_read(r) for r in REG))
            uc.reg_write(UC_ARM_REG_R0,result or 0)
            uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
        address=sym[name]&~1
        vm.hook_add(UC_HOOK_CODE,call,begin=address,end=address)

    slot=index%16
    old=bytearray((x%251)+1 for x in range(16*16))
    old[slot*16:slot*16+16]=bytes(16)
    prev=[155+i for i in range(64)]
    wr('mem_sem',SEM)
    wr('history_index',index)
    wr('memcheck_bufpos',(slot+1)%16)
    vm.mem_write(sym['early_checks'],bytes(old))
    vm.mem_write(sym['early_history'],pack('<64H',*prev))
    vm.mem_write(BLOCK-16,b'\x8a'*(TABLE+64))
    # 700D ordinary heap is far below the 512 KiB PIN criterion.
    vm.mem_write(0x4b910,pack('<I',123824))
    vm.mem_write(0x4b924,pack('<I',84568))
    lock=[]
    allocated=[]
    def take(sem,timeout,*args):
        check(not lock and sem==SEM and not timeout,'bad lock')
        lock.append(sem)
    def give(sem,*args):
        check(lock.pop()==sem,'bad unlock')
    def alloc(n,*args):
        check(lock==[SEM] and n==TABLE+2*HDR and not allocated,'unexpected allocation')
        allocated.append(n)
        return 0 if bad else BLOCK
    stub('take_semaphore',take)
    stub('give_semaphore',give)
    stub('GetFreeMemForAllocateMemory',lambda *_:free)
    stub('GetMaxRegionForAllocateMemory',lambda *_:region)
    stub('_AllocateMemory',alloc)
    stub('get_current_task_name',lambda *_:0x6a000)
    stub('format_memory_size_and_flags',lambda *_:0)
    stub('snprintf',lambda *_:0)
    stub('bmp_printf',lambda *_:0)
    stub('_shoot_get_free_space',lambda *_:check(False,'shooting pool queried'))
    check(not rd('studio_tables') and rd('memcheck_entries')==sym['early_checks']
          and rd('history')==sym['early_history'],'early pointers')
    arm('prop_add_handler',0xccc,0xaaaa)
    check(not rd('actual_num_handlers') and not rd('actual_num_properties'),'early callbacks')
    result=arm('studio_tables_init')
    check(not lock and not rd('studio_rt_spare_bytes'),'dangling lock or photo bytes')
    check(len(allocated)==int(free>MIN_FREE and region>MIN_REGION),'wrong reserve')
    if bad or not allocated:
        check(not result and not rd('studio_tables') and rd('memcheck_entries')==sym['early_checks']
              and rd('history')==sym['early_history'],'partially migrated')
        check(rd('history_index')==index and rd('history_mask')==63 and rd('check_count')==16,'bootstrap damage')
        check(rd('studio_rt_denied')==1 and not rd('studio_rt_blocks'),'denial count')
        return
    check(result==1 and rd('studio_tables')==START and rd('memcheck_entries')==START,'active table')
    check(rd('history')==START+4096 and rd('history_index')==64 and rd('history_mask')==1023
          and rd('check_count')==256,'active history')
    check(rd('studio_rt_live_bytes')==TABLE and rd('studio_rt_blocks')==1
          and not rd('studio_rt_denied') and not rd('last_error'),'accounting')
    check(unpack('<HHII',vm.mem_read(BLOCK,12))==(1,16,TABLE,slot),'record ID changed')
    before=vm.mem_read(sym['early_checks'],256)
    check(int.from_bytes(before[16*slot:16*slot+4],'little')==BLOCK,'bootstrap monitor did not record allocation')
    check(vm.mem_read(START,256)==before and not any(vm.mem_read(START+256,4096-256)),'audit copies')
    # The allocator has just added its own sample, including both red zones.
    prev[index]=(TABLE+2*HDR)//1024
    prev=prev[index+1:]+prev[:index+1]
    check(vm.mem_read(START+4096,128)==pack('<64H',*prev),'chronology')
    check(not any(vm.mem_read(START+4096+128,TABLE-4096-128)),'stale table data')
    check(arm('studio_tables_init')==1 and len(allocated)==1,'initialized twice')
    if props:
        for i in range(258):arm('prop_add_handler',0x100+i%props,0xa000+i)
        check(rd('actual_num_handlers')==256 and rd('actual_num_properties')==props,'subscriber limits')
        check(vm.mem_read(START+6144,3072)==b''.join(pack('<III',0x100+i%props,0,0xa000+i)
              for i in range(256)),'subscriber body')
        expected_ids=b''.join(pack('<I',0x100+i) for i in range(props))
        check(vm.mem_read(START+9216,TABLE-9216)==expected_ids.ljust(TABLE-9216,b'\0'),'ID overflow')
    check(vm.mem_read(BLOCK-16,16)==b'\x8a'*16 and vm.mem_read(START+TABLE,32)==b'\xa5'*16+b'\x8a'*16,
          'table boundary damaged')

def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--tree',type=Path)
    args=parser.parse_args()
    tree=args.tree or Path((work/'s28.path').read_text().strip())
    if not args.tree:
        check((tree/'platform/700D.115/build/autoexec.bin').read_bytes()==
              (project/'build/700D.115-s28/autoexec.bin').read_bytes(),'release mismatch')
    before=elf(Path((work/'s26.path').read_text().strip()),'S26')
    image=elf(tree,'target')
    print('reclaimed',before[3]-image[3],'bytes of DryOS heap')
    for i in range(64):
        trial(image,i,props={0:1,37:72,63:256}.get(i))
    print('PASS 64 cursors, 16 bootstrap slot IDs, red zones, zero fill, locks, accounting, one initialization')
    print('PASS property table bounds with 1, 72, 256 distinct IDs and 258 requests per case')
    trial(image,63,free=MIN_FREE)
    trial(image,0,region=MIN_REGION)
    trial(image,5,bad=True)
    print('PASS strict reserve, region threshold, physical allocator denial; no shooting memory')

if __name__=='__main__':main()
