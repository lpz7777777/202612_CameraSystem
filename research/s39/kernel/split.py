#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole-camera reference, split JPEG pages and three independently placed LUT pages."""
from pathlib import Path
import sys,hashlib,json
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'research/s38/bridge'))
from exercise import source
sys.path.insert(0,str(root/'firmware/s28/accel'))
from segments import Camera,pages,tests,UC_PROT_NONE
assert __debug__
d=Path(sys.argv[1]).resolve()
n=int(sys.argv[2])
src,dst,lut,film,_=source(n)
tests.LUT_ID=film
target=tests.Target.__new__(tests.Target)
target.size=256*1024
a=target.a=Camera(d/'s28.elf',n)
a.uc.mem_map(target.WORK,0x200000)
a.uc.mem_map(0x600000,0x100000)
desc,guards=pages(a.uc,lut,[11]*3,0x600000,seed=n)
a.uc.mem_protect(target.BIN+4096,0x35000,UC_PROT_NONE)
expected=dst.read_bytes()
target.run(src.read_bytes(),desc,expected)
a.finish_checks()
assert a.out.getvalue()==expected
assert a.uc.mem_read(target.BIN,len(desc))==desc
assert all(a.uc.mem_read(addr,len(page))==page for addr,page in guards)
result=dict(exact=True,film=film,hash=hashlib.sha256(expected).hexdigest(),bytes=len(expected),checks=a.checks,peak=a.peak)
(d/f'split-{n}.json').write_text(json.dumps(result,indent=2)+'\n')
print('PASS split',n,result)
