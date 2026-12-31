#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise experimental ARMv5TE packers in Unicorn against the IJG grid."""
import random,sys,os,subprocess,tempfile
from pathlib import Path
from bridge import HERE,ROOT,Host,archive,rgb_capture,build,JPEG
from stripes import need,W,H,parse,SOI
sys.path.insert(0,str(JPEG/'tests'))
from arm import Arm,ARENA
from unicorn import UC_HOOK_BLOCK

def run(tmp):
    build(tmp)
    test_elf=tmp/'pack.elf'
    subprocess.run(['arm-none-eabi-gcc','-march=armv5te','-marm','-mfloat-abi=soft',
                    '-nostdlib','-Wl,-Ttext=0x10000,-epack_unsigned',HERE/'pack422.S',
                    '-o',test_elf],env=dict(os.environ,TMPDIR=str(tmp)),check=True)
    arm=Arm(str(test_elf))
    host=Host(tmp)
    src,dst=ARENA,ARENA+65536
    rng=random.Random(700115)
    def convert(row,unsigned,offset=0):
        n=len(row)//3
        guard=b'\x5d'*16
        buf=guard+row+guard
        arm.uc.mem_write(src+offset-16,buf)
        arm.uc.mem_write(dst-16,guard+bytes(2*n)+guard)
        name='pack_unsigned' if unsigned else 'pack_centered'
        need(arm.call(name,src+offset,dst,n)==1,'ARM execution')
        need(arm.uc.mem_read(src+offset-16,len(buf))==buf,'source modified')
        result=bytes(arm.uc.mem_read(dst-16,2*n+32))
        need(result[:16]==result[-16:]==guard,'guard')
        return result[16:-16]
    for unsigned in (True,False):
        name='pack_unsigned' if unsigned else 'pack_centered'
        for a,b,n in [(0,dst,W),(src,0,W),(src,dst+2,W),
                      (src,dst,0),(src,dst,2),(src,dst,W+4)]:
            need(not arm.call(name,a,b,n),'invalid parameters accepted')
        print('PASS',name,'six dimension/pointer checks')
    for k in range(160):
        samples=rng.randbytes(3*W) if k%5 else bytes((255,0,255,0,255,0))*(W//2)
        n=[4,8,16,160,W][(k//4)%5]
        expected=host.pack(samples)[:2*n]
        need(convert(samples[:3*n],True,k%4)==expected,'unsigned')
        shifted=bytearray(expected)
        shifted[::2]=bytes(x^128 for x in expected[::2])
        need(convert(samples[:3*n],False,k%4)==shifted,'centered')
    print('PASS 160 rows per packer, 4 alignments, row canaries')
    # Unicorn instruments translated blocks at first execution. Start a
    # fresh CPU so previously cached blocks cannot bypass the counter.
    arm=Arm(str(test_elf))
    slots=[]
    def tap(uc,address,size,opaque):
        slots.append(size//4)
    token=arm.uc.hook_add(UC_HOOK_BLOCK,tap)
    for unsigned in (True,False):
        slots.clear()
        convert(samples,unsigned)
        need(sum(slots)>W,'missing ARM trace')
        print('ARM instruction slots for 5184 pixels',('unsigned' if unsigned else 'centered'),sum(slots),
              'per frame',sum(slots)*H)
    arm.uc.hook_del(token)
    v,s,ref,lut=archive(3172)
    rgb=rgb_capture(tmp,v,s,ref,lut)
    packed=b''.join(convert(rgb[i:i+W*3],True) for i in range(0,len(rgb),3*W))
    need(packed==host.pack(rgb),'packed bytes differ')
    jpeg=host.encode(packed,H)
    need(SOI+parse(ref).meta+jpeg[2:]==ref,'JPEG mismatch')
    print('PASS 3172 all 3456 ARM UYVY rows,',len(packed),'bytes, host encode identical to S28 device output')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=HERE,prefix='arm-') as folder:
        run(Path(folder))
