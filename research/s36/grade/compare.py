#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys
import ctypes as c
import unicorn.unicorn as un
from unicorn import UC_HOOK_BLOCK
import json,hashlib
from elftools.elf.elffile import ELFFile
here=Path(__file__).resolve().parent
d=Path(sys.argv[1])
num=int(sys.argv[2])
key=sys.argv[3]
probe=(here/'probe.py').read_text()
code=probe[:probe.index("assert hashlib.sha256")]
env={'__file__':str(here/'probe.py')}
exec(compile(code,str(here/'probe.py'),'exec'),env)
tests=env['tests']
target=tests.Target.__new__(tests.Target)
target.size=256*1024
target.a=a=env['Arm'](d/(key+'.elf'))
a.uc.mem_map(target.WORK,0x200000)
lib=c.CDLL(str(d/'counter.so'))
hook=un.uc_hook_h()
totals=(c.c_uint64*(0x80000//4+256))()
assert un._uc.uc_hook_add(a.uc._uch,c.byref(hook),UC_HOOK_BLOCK,lib.count,c.byref(totals),0x10000,0x7ffff)==0
target.run(env['orig'],env['stock'],env['expect'])
assert a.out.getvalue()==env['expect']
with (d/(key+'.elf')).open('rb') as f:
    e=ELFFile(f)
    sym=e.get_section_by_name('.symtab').get_symbol_by_name('sf31_color_arm')[0]
    first=sym['st_value']
    nx=first+sym['st_size']
stats=dict(number=num,version=key,jpeg_sha256=hashlib.sha256(a.out.getvalue()).hexdigest(),
           total=sum(totals),rgb=sum(totals[first//4:nx//4]),
           slots={hex(i):totals[i//4] for i in range(first,nx,4) if totals[i//4]})
(d/f'{key}-{num}.json').write_text(json.dumps(stats,indent=2))
print(num,key,stats['total'],stats['rgb'])