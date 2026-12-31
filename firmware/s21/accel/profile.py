#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline, in-memory ARM replay with real S20 camera images as expected outputs."""
import sys, os, ctypes as c, subprocess, hashlib, json
from pathlib import Path
from collections import defaultdict
import unicorn.unicorn as un
from unicorn import UC_HOOK_BLOCK
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/"private/organization"))
sys.path.insert(0,str(root/"firmware/s11/jpeg/tests"))
import diagnose_s12_jpeg as tests
from arm import Arm
from elftools.elf.elffile import ELFFile

p=Path(sys.argv[1])
number=int(sys.argv[2])
tests.LUT_ID={3100:2,3101:7,3102:9}[number]
name=f'IMG_{number}.JPG'
card=root/'private/organization/s20-inspect/card'
orig=(card/'ML/FILM/BACKUP/100CANON'/name).read_bytes()
expect=(card/'DCIM/100CANON'/name).read_bytes()
stock=(root/'build/700D.115-s20/ML/FILM'/f'{tests.LUT_ID:02d}.BIN').read_bytes()
lib=c.CDLL(str(p/'count.so'))
ver=sys.argv[3]
target=tests.Target.__new__(tests.Target)
target.size=256*1024
target.a=a=Arm(p/(ver+'.elf'))
a.uc.mem_map(target.WORK,0x200000)
hook=un.uc_hook_h()
totals=(c.c_uint64*(0x80000//4))()
assert un._uc.uc_hook_add(a.uc._uch,c.byref(hook),UC_HOOK_BLOCK,
                          lib.count,c.byref(totals),0x10000,0x7ffff)==0
if '--calibrated' in sys.argv:
    expect=(root/'private/organization/s21-tests/golden'/f'{number}.jpg').read_bytes()
target.run(orig,stock,expect)
with (p/(ver+'.elf')).open('rb') as f:
    e=ELFFile(f)
    out={}
    for sym in e.get_section_by_name(".symtab").iter_symbols():
        if sym['st_info']['type']=='STT_FUNC':
            i=sym['st_value']//4
            n=sum(totals[i:i+sym['st_size']//4])
            if n: out[sym.name]=out.get(sym.name,0)+n
print('instructions',sum(totals),sorted(out.items(),key=lambda x:-x[1])[:18],flush=True)
stats=dict(total=sum(totals),functions=out,jpg_sha256=hashlib.sha256(expect).hexdigest())
(p/f'{ver}-{number}.json').write_text(json.dumps(stats,indent=2))
