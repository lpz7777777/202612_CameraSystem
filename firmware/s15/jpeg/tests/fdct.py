# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys,struct,random
sys.path.insert(0,'../../s11/jpeg/tests')
from arm import Arm
path=Path(sys.argv[1])
s14,s15= [Arm(path/(n+'.elf')) for n in ('s14','s15')]
def run(arm,src):
 m=arm.uc
 m.mem_write(0x85000,src)
 m.mem_write(0x86000,struct.pack('<8I',*[0x85000+8*i for i in range(8)]))
 arm.call('jpeg_fdct_islow',0x88000,0x86000,0)
 return struct.unpack('<64i',m.mem_read(0x88000,256))
rng=random.Random(700)
for t in range(5000):
 data=rng.randbytes(64)
 old=run(s14,data)
 new=run(s15,data)
 if old!=new:
  print(t,data.hex(),[(i,a,b) for i,(a,b) in enumerate(zip(old,new)) if a!=b])
  raise AssertionError(t)
else: print('PASS 5000 random 8x8 FDCTs vs S14')
